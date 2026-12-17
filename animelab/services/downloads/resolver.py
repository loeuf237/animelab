"""Episode stream resolution, remote file sizing, and HLS size estimation."""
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
from animelab.services.sources.french_manga import scraping_service
from animelab.services.sources.voiranime import voiranime_service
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
    if re.search(r"\.(mp4|mkv|avi|webm|m3u8)(\?.*)?$", url):
        return False
    if extractor_registry.is_known_embed(url):
        return False
    from animelab.services.sources.french_stream import is_french_stream_url

    if (
        "vidzy.live" in url
        or "vidzy.org" in url
        or "vidzy.lol" in url
        or "luluvdo." in url
        or "french-manga.net" in url
        or is_french_stream_url(url)
    ):
        return True
    if "vidzy.cc" in url and any(x in url for x in ["/e/", "/d/", "embed-"]):
        return True
    return not bool(re.search(r"\.(mp4|mkv|avi|webm|ts|m4v|m3u8)(\?.*)?$", url))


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

            # Essai Range: bytes=0-0 pour les serveurs rejetant HEAD (ex: Sibnet)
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
    req_headers = headers or manager.get_headers_for_url(m3u8_url, server_type or "myTV")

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

            # Cas 1: Master playlist (#EXT-X-STREAM-INF)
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

            # Cas 2: Analyse de la variante
            durations = [float(d) for d in re.findall(r"#EXTINF:([\d.]+)", text)]
            total_duration = sum(durations)
            segs = [l.strip() for l in text.splitlines() if l.strip() and not l.strip().startswith("#")]

            if not segs:
                return -1

            if total_duration <= 0:
                td_m = re.search(r"#EXT-X-TARGETDURATION:(\d+)", text)
                target_dur = float(td_m.group(1)) if td_m else 10.0
                total_duration = len(segs) * target_dur

            if est_bandwidth > 0 and total_duration > 0:
                return int((est_bandwidth * total_duration) / 8)

            # Fallback: échantillonnage parallèle HEAD de 2 à 3 segments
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
    """
    Résout l'URL directe (m3u8 ou mp4) pour les sources importées et hébergeurs vidéo
    en déléguant au hub modulaire d'extracteurs vidéo.
    """
    if not url:
        return None

    clean_url = url.split("#")[0].strip()

    # 1. Si l'URL est déjà un flux vidéo direct (mp4, m3u8, webm, mkv ou format explicite)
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

    # 2. Délégation aux extracteurs dédiés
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
    eff_server_key = preferred_server or manager.voiranime_default_server
    cache_key = f"{download_page_url}::{source or ''}::{eff_server_key}::{preferred_quality or ''}"
    if cache_key in manager.resolved_info_cache:
        return manager.resolved_info_cache[cache_key]

    async with manager._info_semaphore:
        if cache_key in manager.resolved_info_cache:
            return manager.resolved_info_cache[cache_key]

        try:
            info = ResolvedVideoInfo()
            parsed_u = urlparse(download_page_url)
            u_host = (parsed_u.hostname or "").lower()
            clean_page_url = download_page_url.split("#")[0].strip()
            norm_source = (source or "").strip().lower()
            is_builtin_source = norm_source in ("french-manga", "french-stream", "voir-anime", "animepahe")
            is_known_embed = extractor_registry.is_known_embed(clean_page_url)
            is_imported = bool(norm_source and not is_builtin_source) or (
                is_known_embed
                and norm_source not in ("animepahe", "voir-anime")
                and "animepahe" not in clean_page_url.lower()
            )

            matched_container = None
            try:
                from animelab.services.extensions.service import extension_service

                if source and source not in ("french-manga", "french-stream", "voir-anime", "animepahe"):
                    matched_container = extension_service.get_container_source_by_id(source)
                if not matched_container and not source and u_host:
                    for cs in extension_service.get_enabled_container_sources():
                        source_host = (urlparse(cs.base_url).hostname or "").lower()
                        if source_host and (u_host == source_host or u_host.endswith("." + source_host)):
                            matched_container = cs
                            break
            except VerificationRequired:
                raise
            except Exception:
                pass
            if not matched_container and source not in ("french-manga", "french-stream", "voir-anime", "animepahe"):
                try:
                    from animelab.services.extensions.seanime.service import seanime_service

                    if source:
                        matched_container = seanime_service.get_source_by_id(source)
                    elif download_page_url:
                        for s_src in seanime_service.get_enabled_sources():
                            if s_src.has_reference(download_page_url):
                                matched_container = s_src
                                break
                            source_host = (urlparse(s_src.base_url).hostname or "").lower()
                            if source_host and u_host and (u_host == source_host or u_host.endswith("." + source_host)):
                                matched_container = s_src
                                break
                except VerificationRequired:
                    raise
                except Exception:
                    pass

            if matched_container:
                is_imported = True

            dl_url_lower = download_page_url.lower()
            is_voir_anime = not is_imported and (
                source == "voir-anime" or "voir-anime" in dl_url_lower or "voiranime" in dl_url_lower
            )
            is_animepahe = not is_imported and (
                source == "animepahe" or any(k in download_page_url for k in ["animepahe", "kwik.", "pahe."])
            )

            if is_imported:
                target_url = download_page_url
                avail_servers = []
                qualities = {}
                video_sources = []
                target = None
                if matched_container and (
                    not is_known_embed
                    or parsed_u.fragment
                    or getattr(matched_container, "runtime", "") in ("android-apk", "seanime")
                ):
                    try:
                        if getattr(matched_container, "runtime", "") == "seanime":
                            video_sources = await matched_container.get_episode_sources(
                                download_page_url,
                                preferred_server=preferred_server,
                            )
                        else:
                            video_sources = await matched_container.get_episode_sources(download_page_url)
                    except VerificationRequired:
                        raise
                    except Exception as e:
                        logger.debug("[download_manager] Error getting episode sources: %s", e)
                        video_sources = []

                    if video_sources:
                        for vs in video_sources:
                            s_name = vs.get("server") or vs.get("name")
                            if s_name and s_name not in avail_servers:
                                avail_servers.append(s_name)
                            qualities[s_name or "Serveur"] = vs.get("url", "")

                    from animelab.services.extensions.media import prioritize_candidates

                    video_sources = prioritize_candidates(video_sources, preferred_server, preferred_quality)
                    if video_sources:
                        target = video_sources[0]
                    if target and target.get("url"):
                        target_url = target.get("url", "")

                # Résolution du flux direct via resolve_imported_video_stream avec repli
                resolved = None
                candidates = ([target] if target else []) + [row for row in video_sources if row is not target]
                if not candidates and getattr(matched_container, "runtime", "") not in ("android-apk", "seanime"):
                    candidates = [{"url": target_url}]
                for candidate in candidates:
                    try:
                        if matched_container and getattr(matched_container, "runtime", "") in ("android-apk", "seanime"):
                            cand_res = await matched_container.resolve_candidate(candidate)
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
                    raise ValueError("Aucun flux vidéo résolu pour cette extension.")
                info.server_type = dl_info.get("serverType", "imported")
                info.available_servers = avail_servers if avail_servers else [info.server_type]
                info.video_qualities_json = dl_info.get("videoQualities", "{}")
                info.selected_server = info.server_type
                info.selected_quality = dl_info.get("selectedQuality", "HD")
                if dl_info.get("size"):
                    info.size = dl_info["size"]
            elif is_voir_anime:
                eff_server = preferred_server or manager.voiranime_default_server
                dl_info = await asyncio.to_thread(
                    voiranime_service.extract_download_info,
                    download_page_url,
                    preferred_server=eff_server,
                    preferred_quality=preferred_quality,
                )
                info.server_type = dl_info.get("serverType", "unknown")
                info.video_chunks_json = dl_info.get("videoChunks", "[]")
                info.video_qualities_json = dl_info.get("videoQualities", "{}")
                raw_avail = dl_info.get("availableServers", "[]")
                if isinstance(raw_avail, str):
                    try:
                        info.available_servers = json.loads(raw_avail)
                    except VerificationRequired:
                        raise
                    except Exception:
                        info.available_servers = []
                elif isinstance(raw_avail, list):
                    info.available_servers = raw_avail
                info.selected_server = dl_info.get("serverType", "")
                info.selected_quality = dl_info.get("selectedQuality", "")
                info.qualities_sizes_json = dl_info.get("qualitiesSizes", "{}")

                if dl_info.get("size") and int(dl_info.get("size", -1)) > 0:
                    info.size = int(dl_info["size"])
            elif is_animepahe:
                from animelab.services.sources.animepahe import animepahe_service

                info.server_type = "kwik"
                info.available_servers = ["kwik"]

                if ("kwik." in download_page_url or "pahe." in download_page_url) and (
                    "/e/" in download_page_url or "/d/" in download_page_url
                ):
                    direct_url = await animepahe_service.extract_kwik_stream(download_page_url)
                    dl_info = {
                        "videoUrl": direct_url or "",
                        "serverType": "kwik",
                        "selectedQuality": preferred_quality or "HD",
                        "videoQualities": json.dumps({preferred_quality or "HD": download_page_url}),
                    }
                elif preferred_server and ("kwik." in preferred_server or "pahe." in preferred_server):
                    direct_url = await animepahe_service.extract_kwik_stream(preferred_server)
                    dl_info = {
                        "videoUrl": direct_url or "",
                        "serverType": "kwik",
                        "selectedQuality": preferred_quality or "HD",
                    }
                else:
                    sources = await animepahe_service.get_episode_sources(download_page_url)
                    qualities = {}
                    qualities_sizes = {}
                    target = None
                    for s in sources:
                        q_name = s.get("name") or f"{s.get('quality', 'HD')} ({s.get('audio', 'sub')})"
                        raw_q = (s.get("quality") or "").lower()
                        qualities[q_name] = s.get("url", "")

                        if "360" in raw_q or "360" in q_name:
                            est_bytes = 95 * 1024 * 1024
                        elif "1080" in raw_q or "1080" in q_name:
                            est_bytes = 420 * 1024 * 1024
                        else:
                            est_bytes = 220 * 1024 * 1024
                        qualities_sizes[q_name] = format_bytes(est_bytes)

                        if preferred_quality and (
                            preferred_quality.lower() in q_name.lower() or preferred_quality.lower() in raw_q
                        ):
                            if not target:
                                target = s
                    if not target and sources:
                        target = sources[0]

                    sel_q = preferred_quality or "HD"
                    target_url = ""
                    target_size = 220 * 1024 * 1024
                    if target:
                        sel_q = target.get("name") or target.get("quality", "HD")
                        target_url = target.get("url", "")
                        raw_tq = (target.get("quality") or "").lower()
                        if "360" in raw_tq or "360" in sel_q:
                            target_size = 95 * 1024 * 1024
                        elif "1080" in raw_tq or "1080" in sel_q:
                            target_size = 420 * 1024 * 1024
                        else:
                            target_size = 220 * 1024 * 1024

                    dl_info = {
                        "videoUrl": target_url,
                        "serverType": "kwik",
                        "selectedQuality": sel_q,
                        "videoQualities": json.dumps(qualities),
                        "qualitiesSizes": json.dumps(qualities_sizes),
                        "size": target_size,
                    }
                info.video_qualities_json = dl_info.get("videoQualities", "{}")
                info.qualities_sizes_json = dl_info.get("qualitiesSizes", "{}")
                info.selected_server = "kwik"
                info.selected_quality = dl_info.get("selectedQuality", "")
                if dl_info.get("size"):
                    info.size = dl_info["size"]
            else:
                if "preferred_quality" in inspect.signature(scraping_service.extract_download_info).parameters:
                    dl_info = await asyncio.to_thread(
                        scraping_service.extract_download_info,
                        download_page_url,
                        preferred_quality=preferred_quality,
                    )
                else:
                    dl_info = await asyncio.to_thread(scraping_service.extract_download_info, download_page_url)
                info.server_type = "vidzy"
                if dl_info.get("videoQualities"):
                    info.video_qualities_json = dl_info["videoQualities"]
                if dl_info.get("selectedQuality"):
                    info.selected_quality = dl_info["selectedQuality"]

            info.media_json = json.dumps(
                {key: dl_info.get(key, default) for key, default in (("audioTracks", []), ("requirements", []))}
            )
            info.headers = dl_info.get("headers") or {}
            info.direct_url = dl_info.get("videoUrl", "")
            info.subtitle_url = dl_info.get("subtitleUrl", "")
            info.subtitles_json = json.dumps(normalize_subtitles(dl_info.get("subtitles", []), download_page_url))

            if info.size <= 0 and info.direct_url:
                if ".m3u8" in info.direct_url.lower() or info.server_type == "myTV":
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
