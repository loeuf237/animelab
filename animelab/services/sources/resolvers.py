"""Generic plugin-driven source resolution registry (zero hardcoded scraped sites)."""
from dataclasses import replace
import asyncio
import inspect
import json
import logging
from pathlib import Path
import re
import shutil
from urllib.parse import urlparse

from animelab.services.network.http import VerificationRequired
from animelab.errors import APIProblem
from animelab.errors.base import MediaUnavailableError
from animelab.services.extractors import extractor_registry
from animelab.services.media.contracts import ResolvedMedia, merge_stream_metadata

logger = logging.getLogger(__name__)


def _lookup_source_provider(source_id: str, url: str = ""):
    """Find the active source plugin or imported extension matching *source_id* or *url*."""
    sid = (source_id or "").strip().lower()
    u_host = (urlparse(url or "").hostname or "").lower()

    try:
        from animelab.services.sources.registry import source_registry

        natives = source_registry.natives()
        if sid and sid in natives:
            return natives[sid]
        if url and natives:
            for src in natives.values():
                matches_fn = getattr(src, "matches_url", None)
                if callable(matches_fn):
                    try:
                        if matches_fn(url):
                            return src
                    except Exception:
                        pass
                domains = list(getattr(src, "domains", ()) or ()) + list(getattr(src, "media_domains", ()) or ())
                base_host = (urlparse(str(getattr(src, "base_url", "") or "")).hostname or "").lower()
                if base_host:
                    domains.append(base_host)
                if u_host and any(d and (u_host == d or u_host.endswith("." + d)) for d in domains):
                    return src
    except Exception:
        pass

    try:
        from animelab.services.sources.plugins import native_plugin_manager

        if sid:
            candidate = native_plugin_manager.get_source_by_id(sid, include_disabled=True)
            if candidate is not None:
                return candidate
        if url:
            for src in native_plugin_manager.get_active_sources().values():
                matches_fn = getattr(src, "matches_url", None)
                if callable(matches_fn):
                    try:
                        if matches_fn(url):
                            return src
                    except Exception:
                        pass
                domains = list(getattr(src, "domains", ()) or ()) + list(getattr(src, "media_domains", ()) or ())
                base_host = (urlparse(str(getattr(src, "base_url", "") or "")).hostname or "").lower()
                if base_host:
                    domains.append(base_host)
                if u_host and any(d and (u_host == d or u_host.endswith("." + d)) for d in domains):
                    return src
    except Exception:
        pass

    try:
        from animelab.services.extensions.service import extension_service

        if sid:
            matched = extension_service.get_container_source_by_id(sid)
            if matched is not None:
                return matched
        if not sid and u_host:
            for cs in extension_service.get_enabled_container_sources():
                source_host = (urlparse(cs.base_url).hostname or "").lower()
                if source_host and (u_host == source_host or u_host.endswith("." + source_host)):
                    return cs
    except (VerificationRequired, APIProblem):
        raise
    except Exception:
        pass

    try:
        from animelab.services.extensions.seanime.service import seanime_service

        if sid:
            matched = seanime_service.get_source_by_id(sid)
            if matched is not None:
                return matched
        elif url:
            for s_src in seanime_service.get_enabled_sources():
                if s_src.has_reference(url):
                    return s_src
                source_host = (urlparse(s_src.base_url).hostname or "").lower()
                if source_host and u_host and (u_host == source_host or u_host.endswith("." + source_host)):
                    return s_src
    except Exception:
        pass

    return None


async def resolve_plugin(ctx, task, direct_url, skip_local):
    """Unified resolver for native SDK plugins, JSON recipes, Android APKs, and Seanime extensions."""
    chunks_json = "[]"
    is_known_embed = extractor_registry.is_known_embed(direct_url or "")
    matched = _lookup_source_provider(task.source or "", direct_url or task.fileUrl or "")

    if not matched and ((task.source or "").startswith("aniyomi:") or (task.source or "").startswith("seanime:")):
        raise APIProblem("source_not_found", status=404, category="not_found")

    # Reset stale partial buffers if repeated server errors force server fallback
    consec_errs = getattr(task, "consecutiveServerErrors", 0)
    client_offline = getattr(task, "clientOffline", False)
    has_html_err = "html" in (getattr(task, "error", "") or "").lower()
    pref_srv = task.selectedServer
    if not client_offline and (consec_errs >= 2 or has_html_err):
        if pref_srv and task.savePath:
            part_clean = Path(task.savePath + ".part")
            if part_clean.exists():
                part_clean.unlink(missing_ok=True)
            segments_clean = Path(task.savePath).parent / f".{Path(task.savePath).stem}_segments"
            if segments_clean.exists():
                shutil.rmtree(segments_clean, ignore_errors=True)
            task.downloadedBytes = 0
            task.progress = 0.0
        pref_srv = None
        task.selectedServer = None
        task.selectedQuality = None

    # 1. Plugin implements direct `resolve_episode_stream(...)` (SDK Python plugins)
    if matched is not None and callable(getattr(matched, "resolve_episode_stream", None)):
        info = await matched.resolve_episode_stream(
            direct_url,
            preferred_server=pref_srv,
            preferred_quality=task.selectedQuality,
            for_playback=False,
        )
        video_url = (info or {}).get("videoUrl", "")
        if video_url:
            server_type = (info or {}).get("serverType") or task.selectedServer or "plugin"
            chunks_json = (info or {}).get("videoChunks", "[]")
            task.selectedServer = server_type
            if (info or {}).get("selectedQuality"):
                task.selectedQuality = info["selectedQuality"]
            task.directDownloadUrl = video_url
            if (skip_local or not task.subtitleUrl) and (info or {}).get("subtitleUrl"):
                task.subtitleUrl = info["subtitleUrl"]
            task.requestHeaders = dict((info or {}).get("headers") or {})
            task.mediaJson = json.dumps({
                **json.loads(task.mediaJson),
                **{key: (info or {}).get(key, default) for key, default in (("audioTracks", []), ("requirements", []), ("format", ""))},
            })
            if skip_local or not task.subtitlesJson or task.subtitlesJson == "[]":
                ctx._update_resolved_subtitles(task, (info or {}).get("subtitles", []), task.fileUrl)
            if (info or {}).get("size") and task.totalBytes <= 0:
                task.totalBytes = int(info["size"])
            return video_url, server_type, chunks_json

    # 2. Legacy synchronous `extract_download_info(...)` on plugin
    if matched is not None and callable(getattr(matched, "extract_download_info", None)):
        fn = matched.extract_download_info
        sig_params = inspect.signature(fn).parameters
        call_kwargs = {}
        if "preferred_server" in sig_params:
            call_kwargs["preferred_server"] = pref_srv
        if "preferred_quality" in sig_params:
            call_kwargs["preferred_quality"] = task.selectedQuality
        info = await asyncio.to_thread(fn, direct_url, **call_kwargs)
        video_url = (info or {}).get("videoUrl", "")
        if video_url:
            server_type = (info or {}).get("serverType") or task.selectedServer or "plugin"
            chunks_json = (info or {}).get("videoChunks", "[]")
            task.selectedServer = server_type
            task.directDownloadUrl = video_url
            if (skip_local or not task.subtitleUrl) and (info or {}).get("subtitleUrl"):
                task.subtitleUrl = info["subtitleUrl"]
            task.requestHeaders = dict((info or {}).get("headers") or {})
            task.mediaJson = json.dumps({
                **json.loads(task.mediaJson),
                **{key: (info or {}).get(key, default) for key, default in (("audioTracks", []), ("requirements", []))},
            })
            ctx._update_resolved_subtitles(task, (info or {}).get("subtitles", []), task.fileUrl)
            return video_url, server_type, chunks_json

    # 3. Candidate-based resolution (`get_episode_sources` + extractor / native candidate)
    native = getattr(matched, "runtime", "") in ("android-apk", "seanime")
    target_url = task.fileUrl if native else direct_url
    video_sources = []
    if matched and (native or not is_known_embed or urlparse(target_url).fragment):
        if getattr(matched, "runtime", "") == "seanime":
            video_sources = await matched.get_episode_sources(target_url, preferred_server=pref_srv)
        else:
            video_sources = await matched.get_episode_sources(target_url)

    from animelab.services.extensions.media import prioritize_candidates

    candidates = prioritize_candidates(video_sources, pref_srv, task.selectedQuality)
    if not candidates and not native:
        candidates = [{"url": target_url}]

    resolved = None
    failures = []
    for candidate in candidates:
        try:
            if native:
                result = await matched.resolve_candidate(candidate)
            else:
                result = await ctx.resolve_imported_video_stream(
                    candidate.get("url") or target_url,
                    referer=task.fileUrl,
                    preferred_quality=task.selectedQuality,
                    source_info=candidate,
                )
            if result and result.get("videoUrl"):
                resolved = merge_stream_metadata(result, candidate, task.fileUrl)
                break
        except VerificationRequired:
            raise
        except Exception as failure:
            failures.append(failure)

    if not resolved or not resolved.get("videoUrl"):
        if native:
            if failures:
                raise failures[0]
            kind = "Seanime" if getattr(matched, "runtime", "") == "seanime" else "APK"
            raise ValueError(f"Cette extension {kind} n’a renvoyé aucun flux vidéo pour cet épisode.")
        unavailable = next((f for f in failures if isinstance(f, MediaUnavailableError)), None)
        if unavailable is not None:
            raise unavailable
        clean_t = target_url.split("#")[0].strip()
        if re.search(r"\.(mp4|m3u8|webm|mkv)(\?.*)?$", clean_t, re.IGNORECASE):
            resolved = {"videoUrl": clean_t, "serverType": "direct", "selectedQuality": task.selectedQuality or "HD"}
        else:
            raise ValueError(f"Impossible de résoudre le flux vidéo pour {task.fileName}")

    task.requestHeaders = dict(resolved.get("headers") or {})
    task.mediaJson = json.dumps({
        **json.loads(task.mediaJson),
        **{key: resolved.get(key, default) for key, default in (("audioTracks", []), ("requirements", []), ("format", ""))},
    })
    direct_url = resolved["videoUrl"]
    server_type = resolved.get("serverType", "imported")
    task.selectedServer = server_type
    task.selectedQuality = resolved.get("selectedQuality") or task.selectedQuality
    task.directDownloadUrl = direct_url
    ctx._update_resolved_subtitles(task, resolved.get("subtitles", []), target_url)
    task.subtitleUrl = resolved.get("subtitleUrl") or task.subtitleUrl
    if resolved.get("size") and task.totalBytes <= 0:
        task.totalBytes = resolved["size"]
    return direct_url, server_type, chunks_json


resolve_imported = resolve_plugin


async def resolve_direct(ctx, task, direct_url, skip_local):
    task.directDownloadUrl = direct_url
    return direct_url, task.selectedServer or "direct", "[]"


class SourceResolverRegistry:
    def __init__(self):
        self.handlers = dict(plugin=resolve_plugin, imported=resolve_plugin, direct=resolve_direct)

    def select(self, ctx, task, url):
        if task.source or extractor_registry.is_known_embed(url) or ctx._needs_scraping_resolution(url):
            return "plugin"
        return "direct"

    async def resolve(self, ctx, task, *, need_resolve, skip_local):
        url = (task.fileUrl or "").strip()
        cached_valid = bool(task.directDownloadUrl) and not ctx._needs_scraping_resolution(task.directDownloadUrl)
        if cached_valid and not need_resolve:
            direct, server, chunks = task.directDownloadUrl, task.selectedServer or "direct", "[]"
        else:
            handler = self.handlers[self.select(ctx, task, url)]
            direct, server, chunks = await handler(ctx, task, url, skip_local)
        info = json.loads(task.mediaJson)
        info.update(videoUrl=direct, subtitles=json.loads(task.subtitlesJson), headers=task.requestHeaders)
        media = ResolvedMedia.from_info(info, task.fileUrl)
        if chunks and chunks != "[]":
            parsed_chunks = json.loads(chunks)
            if isinstance(parsed_chunks, list) and len(parsed_chunks) > 1:
                media = replace(media, protocol="chunks", chunks=tuple(parsed_chunks))
        return media
