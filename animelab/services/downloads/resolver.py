"""Episode stream resolution, remote file sizing, and HLS size estimation (source-agnostic)."""
from __future__ import annotations

import asyncio
import inspect
import json
import logging
import re
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin, urlparse

from animelab.errors import VerificationRequired
from animelab.models.download_task import format_bytes
from animelab.services.extractors import extractor_registry
from animelab.services.media.contracts import merge_stream_metadata
from animelab.services.media.hls import parse_hls_master, select_hls_variant
from animelab.services.sources.resolvers import _lookup_source_provider
from animelab.services.subtitles.service import normalize_subtitles

logger = logging.getLogger("animelab.download_manager")


class ResolvedVideoInfo:
    def __init__(self) -> None:
        self.direct_url: str = ""
        self.subtitle_url: str = ""
        self.subtitles_json: str = "[]"
        self.media_json: str = "{}"
        self.headers: dict = {}
        self.size: int = -1
        self.formatted_size: str = "Taille inconnue"
        self.server_type: str = "unknown"
        self.video_chunks_json: str = "[]"
        self.video_qualities_json: str = "{}"
        self.available_servers: List[str] = []
        self.selected_server: str = ""
        self.selected_quality: str = ""
        self.qualities_sizes_json: str = "{}"


def needs_scraping_resolution(url: str) -> bool:
    if not url:
        return False
    if re.search(r"\.(mp4|mkv|avi|webm|ts|m4v|m3u8)(\?.*)?$", url, re.IGNORECASE):
        return False
    if extractor_registry.is_known_embed(url):
        return False
    return True


async def get_remote_file_size(
    manager,
    url: str,
    headers: Optional[Dict[str, str]] = None,
    server_type: Optional[str] = None,
) -> int:
    if not url:
        return -1
    if ".m3u8" in url.lower():
        return await manager.estimate_hls_size(url, headers=headers, server_type=server_type)

    try:
        req_headers = headers or manager.get_headers_for_url(url, server_type)
        async with manager._create_async_client(
            headers=req_headers,
            timeout=8.0,
            follow_redirects=True,
        ) as client:
            try:
                resp = await client.head(url)
                if resp.status_code == 200:
                    cl = resp.headers.get("Content-Length")
                    if cl and cl.isdigit() and int(cl) > 1024:
                        return int(cl)
            except VerificationRequired:
                raise
            except Exception:
                pass

            try:
                range_resp = await client.get(url, headers={"Range": "bytes=0-0"})
                cr = range_resp.headers.get("Content-Range")
                if cr and "/" in cr:
                    total_str = cr.split("/")[-1].strip()
                    if total_str.isdigit():
                        return int(total_str)
                cl2 = range_resp.headers.get("Content-Length")
                if cl2 and cl2.isdigit() and int(cl2) > 0 and range_resp.status_code == 200:
                    return int(cl2)
            except VerificationRequired:
                raise
            except Exception:
                pass
    except VerificationRequired:
        raise
    except Exception as e:
        logger.debug("Error in get_remote_file_size for %s: %s", url, e)
    return -1


async def estimate_hls_size(
    manager,
    m3u8_url: str,
    headers: Optional[Dict[str, str]] = None,
    bandwidth: Optional[int] = None,
    server_type: Optional[str] = None,
    preferred_quality: Optional[str] = None,
) -> int:
    if not m3u8_url:
        return -1
    req_headers = headers or manager.get_headers_for_url(m3u8_url, server_type)

    try:
        async with manager._create_async_client(
            headers=req_headers,
            timeout=8.0,
            follow_redirects=True,
        ) as client:
            resp = await client.get(m3u8_url)
            if resp.status_code != 200:
                return -1

            text = resp.text
            target_variant_url = m3u8_url
            est_bandwidth = bandwidth or 0

            if "#EXT-X-STREAM-INF:" in text:
                variants, _ = parse_hls_master(text, m3u8_url)
                chosen = select_hls_variant(variants, preferred_quality=preferred_quality)
                if chosen is not None:
                    target_variant_url = chosen.url
                    if chosen.bandwidth > 0:
                        est_bandwidth = chosen.bandwidth
                    v_resp = await client.get(target_variant_url)
                    if v_resp.status_code == 200:
                        text = v_resp.text

            durations = [float(d) for d in re.findall(r"#EXTINF:([\d.]+)", text)]
            total_duration = sum(durations)
            segs = [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]

            if not segs:
                return -1

            if total_duration <= 0:
                td_m = re.search(r"#EXT-X-TARGETDURATION:(\d+)", text)
                target_dur = float(td_m.group(1)) if td_m else 10.0
                total_duration = len(segs) * target_dur

            if est_bandwidth > 0 and total_duration > 0:
                return int((est_bandwidth * total_duration) / 8)

            sample_indices = list(set([0, len(segs) // 2, max(0, len(segs) - 2)]))

            async def sample_seg(idx: int) -> int:
                seg_u = segs[idx]
                if not seg_u.startswith("http"):
                    seg_u = urljoin(target_variant_url, seg_u)
                try:
                    hr = await client.head(seg_u, timeout=5.0)
                    cl = hr.headers.get("Content-Length")
                    if cl and cl.isdigit() and int(cl) > 0:
                        return int(cl)
                except VerificationRequired:
                    raise
                except Exception:
                    pass
                return -1

            sampled_results = await asyncio.gather(*(sample_seg(i) for i in sample_indices), return_exceptions=True)
            valid_samples = [s for s in sampled_results if isinstance(s, int) and s > 0]
            if valid_samples:
                avg_seg_size = sum(valid_samples) / len(valid_samples)
                return int(avg_seg_size * len(segs))

            if total_duration > 0:
                return int((1_800_000 * total_duration) / 8)

    except VerificationRequired:
        raise
    except Exception as e:
        logger.debug("Error in estimate_hls_size for %s: %s", m3u8_url, e)

    return -1


async def resolve_imported_video_stream(
    manager,
    url: str,
    referer: Optional[str] = None,
    preferred_quality: Optional[str] = None,
    source_info: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """Resolve direct video stream (m3u8/mp4) using active extractor plugins + yt-dlp fallback."""
    if not url:
        return None

    clean_url = url.split("#")[0].strip()

    explicit_fmt = str((source_info or {}).get("format") or "").lower()
    if explicit_fmt in ("hls", "mp4") or re.search(r"\.(mp4|m3u8|webm|mkv)(\?.*)?$", clean_url, re.IGNORECASE):
        is_hls = ".m3u8" in clean_url.lower() or explicit_fmt == "hls"
        headers = manager.get_headers_for_url(clean_url, "imported")
        if referer:
            headers["Referer"] = referer
        headers.update((source_info or {}).get("headers") or {})
        sz = (
            await manager.estimate_hls_size(clean_url, headers=headers)
            if is_hls
            else await manager.get_remote_file_size(clean_url, headers=headers, server_type="imported")
        )
        return merge_stream_metadata(
            {
                "videoUrl": clean_url,
                "serverType": "direct",
                "format": "hls" if is_hls else "mp4",
                "selectedQuality": preferred_quality or "HD",
                "videoQualities": json.dumps({"HD": clean_url}),
                "size": sz,
                "headers": headers,
            },
            source_info,
            referer or clean_url,
        )

    res = await extractor_registry.extract(clean_url, referer=referer, preferred_quality=preferred_quality)
    if res and res.video_url:
        info = res.to_download_info()
        if info.get("size", -1) <= 0:
            is_hls = ".m3u8" in info["videoUrl"].lower()
            headers = info.get("headers") or manager.get_headers_for_url(info["videoUrl"], info["serverType"])
            sz = (
                await manager.estimate_hls_size(info["videoUrl"], headers=headers, server_type=info["serverType"])
                if is_hls
                else await manager.get_remote_file_size(info["videoUrl"], headers=headers, server_type=info["serverType"])
            )
            info["size"] = sz
        return merge_stream_metadata(info, source_info, referer or clean_url)

    return None


async def get_or_resolve_episode_info(
    manager,
    download_page_url: str,
    preferred_server: Optional[str] = None,
    preferred_quality: Optional[str] = None,
    source: Optional[str] = None,
) -> Optional[ResolvedVideoInfo]:
    if not download_page_url:
        return None
    eff_server_key = preferred_server or getattr(manager, "default_server", "auto")
    cache_key = f"{download_page_url}::{source or ''}::{eff_server_key}::{preferred_quality or ''}"
    if cache_key in manager.resolved_info_cache:
        return manager.resolved_info_cache[cache_key]

    async with manager._info_semaphore:
        if cache_key in manager.resolved_info_cache:
            return manager.resolved_info_cache[cache_key]

        try:
            info = ResolvedVideoInfo()
            parsed_u = urlparse(download_page_url)
            clean_page_url = download_page_url.split("#")[0].strip()
            is_known_embed = extractor_registry.is_known_embed(clean_page_url)
            matched = _lookup_source_provider(source or "", download_page_url)

            dl_info: Dict[str, Any] = {}
            avail_servers: List[str] = []

            # 1. SDK Python plugin with async `resolve_episode_stream`
            resolve_fn = getattr(matched, "resolve_episode_stream", None) if matched is not None else None
            extract_fn = getattr(matched, "extract_download_info", None) if matched is not None else None
            has_explicit_extract = (
                callable(extract_fn)
                and (
                    not callable(getattr(matched, "get_episode_sources", None))
                    or "extract_download_info" in getattr(matched, "__dict__", {})
                    or "extract_download_info" in type(matched).__dict__
                )
            )
            if inspect.iscoroutinefunction(resolve_fn):
                dl_info = await resolve_fn(
                    download_page_url,
                    preferred_server=preferred_server,
                    preferred_quality=preferred_quality,
                    for_playback=False,
                ) or {}
            # 2. Plugin with synchronous `extract_download_info`
            elif has_explicit_extract:
                fn = extract_fn
                sig_params = inspect.signature(fn).parameters
                call_kwargs: Dict[str, Any] = {}
                if "preferred_server" in sig_params:
                    call_kwargs["preferred_server"] = preferred_server
                if "preferred_quality" in sig_params:
                    call_kwargs["preferred_quality"] = preferred_quality
                dl_info = await asyncio.to_thread(fn, download_page_url, **call_kwargs) or {}
            # 3. Candidate-based source / imported extension / known embed
            else:
                target_url = download_page_url
                video_sources = []
                target = None
                if matched and (
                    not is_known_embed
                    or parsed_u.fragment
                    or getattr(matched, "runtime", "") in ("android-apk", "seanime")
                ):
                    try:
                        if getattr(matched, "runtime", "") == "seanime":
                            video_sources = await matched.get_episode_sources(
                                download_page_url, preferred_server=preferred_server
                            )
                        else:
                            video_sources = await matched.get_episode_sources(download_page_url)
                    except VerificationRequired:
                        raise
                    except Exception as e:
                        logger.debug("[download_manager] Error getting episode sources: %s", e)
                        video_sources = []

                    for vs in video_sources:
                        s_name = vs.get("server") or vs.get("name")
                        if s_name and s_name not in avail_servers:
                            avail_servers.append(s_name)

                    from animelab.services.extensions.media import prioritize_candidates

                    video_sources = prioritize_candidates(video_sources, preferred_server, preferred_quality)
                    if video_sources:
                        target = video_sources[0]
                    if target and target.get("url"):
                        target_url = target.get("url", "")

                resolved = None
                candidates = ([target] if target else []) + [row for row in video_sources if row is not target]
                if not candidates and getattr(matched, "runtime", "") not in ("android-apk", "seanime"):
                    candidates = [{"url": target_url}]
                for candidate in candidates:
                    try:
                        if matched and getattr(matched, "runtime", "") in ("android-apk", "seanime"):
                            cand_res = await matched.resolve_candidate(candidate)
                        else:
                            cand_res = await manager.resolve_imported_video_stream(
                                candidate["url"], referer=download_page_url, preferred_quality=preferred_quality
                            )
                        if cand_res and cand_res.get("videoUrl"):
                            resolved = merge_stream_metadata(cand_res, candidate, download_page_url)
                            break
                    except VerificationRequired:
                        raise
                    except Exception:
                        pass

                if resolved and resolved.get("videoUrl"):
                    dl_info = resolved
                else:
                    raise ValueError("Aucun flux vidéo résolu pour cette source.")

            info.server_type = dl_info.get("serverType") or "unknown"
            info.video_chunks_json = dl_info.get("videoChunks", "[]")
            raw_qualities = dl_info.get("videoQualities", "{}")
            info.video_qualities_json = (
                json.dumps(raw_qualities) if isinstance(raw_qualities, dict) else str(raw_qualities or "{}")
            )
            raw_avail = dl_info.get("availableServers", "[]")
            if isinstance(raw_avail, str):
                try:
                    info.available_servers = json.loads(raw_avail)
                except Exception:
                    info.available_servers = avail_servers or [info.server_type]
            elif isinstance(raw_avail, list):
                info.available_servers = raw_avail
            else:
                info.available_servers = avail_servers or [info.server_type]
            if not info.available_servers:
                info.available_servers = [info.server_type]

            info.selected_server = dl_info.get("serverType") or info.server_type
            info.selected_quality = dl_info.get("selectedQuality") or preferred_quality or "HD"
            raw_qsizes = dl_info.get("qualitiesSizes", "{}")
            info.qualities_sizes_json = (
                json.dumps(raw_qsizes) if isinstance(raw_qsizes, dict) else str(raw_qsizes or "{}")
            )
            if dl_info.get("size") and int(dl_info.get("size", -1)) > 0:
                info.size = int(dl_info["size"])

            info.media_json = json.dumps(
                {key: dl_info.get(key, default) for key, default in (("audioTracks", []), ("requirements", []))}
            )
            info.headers = dl_info.get("headers") or {}
            info.direct_url = dl_info.get("videoUrl", "")
            info.subtitle_url = dl_info.get("subtitleUrl", "")
            info.subtitles_json = json.dumps(normalize_subtitles(dl_info.get("subtitles", []), download_page_url))

            if info.size <= 0 and info.direct_url:
                if ".m3u8" in info.direct_url.lower():
                    info.size = await manager.estimate_hls_size(
                        info.direct_url,
                        headers=info.headers,
                        server_type=info.server_type,
                        preferred_quality=info.selected_quality or preferred_quality,
                    )
                else:
                    info.size = await manager.get_remote_file_size(
                        info.direct_url, headers=info.headers, server_type=info.server_type
                    )

            info.formatted_size = format_bytes(info.size) if info.size > 0 else "Taille inconnue"

            if (not info.qualities_sizes_json or info.qualities_sizes_json == "{}") and info.size > 0:
                info.qualities_sizes_json = json.dumps({info.selected_quality or "HD": info.formatted_size})

            if info.size > 0:
                manager.resolved_info_cache[cache_key] = info

            return info
        except VerificationRequired:
            raise
        except Exception as e:
            logger.error("Error in get_or_resolve_episode_info: %s", e)
            return None
