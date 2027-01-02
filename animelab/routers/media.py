from animelab.api.contracts import ContractRoute
from animelab.errors import APIProblem
lazy from animelab.services.network.http import source_http, VerificationRequired
import asyncio
import json
import logging
import mimetypes
import re
import urllib.parse
from pathlib import Path
from typing import List, Dict, Any, Literal, Optional
from fastapi import APIRouter, Request, Header, HTTPException, Response, Query
from fastapi.responses import StreamingResponse, FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

lazy import httpx
from animelab.core import config as app_config
lazy from animelab.core import platform_events
from animelab.core.config import settings
lazy from animelab.security.policy import is_safe_url, is_safe_url_async, is_safe_path
lazy from animelab.media.policy import validate_media_url
lazy from animelab.routers.network import is_local
lazy from animelab.services.downloads.manager import download_manager
lazy from animelab.services.media.external_player import (
    append_media_ticket,
    build_player_command,
    external_media_tickets,
    external_player,
    extract_local_task_id,
    local_loopback_origin,
    sanitize_title,
    spawn_desktop_player,
    valid_ticket_format,
    validate_local_media_url,
)
lazy from animelab.services.network.proxy import proxy_service
lazy from animelab.services.library.service import library_service
lazy from animelab.services.media.local import discover_sidecar_subtitles, local_media
lazy from animelab.services.subtitles.service import fetch_hls_webvtt, is_hls_playlist, subtitle_language
lazy from animelab.media import tools as media_tools
lazy from animelab.services.extensions.service import extension_service
lazy from animelab.services.extractors import extractor_registry
lazy from animelab.services.sources.registry import source_registry
lazy from animelab.services.sources.resolvers import _lookup_source_provider

import hashlib

logger = logging.getLogger("animelab.router.media")
router = APIRouter(route_class=ContractRoute)

import os
import threading
import weakref
from collections import OrderedDict

IMAGE_CACHE: OrderedDict[str, tuple[bytes, str]] = OrderedDict()
IMAGE_CACHE_CURRENT_BYTES = 0
MAX_IMAGE_CACHE_BYTES = 50 * 1024 * 1024  # 50 Mo max en mémoire vive
MAX_IMAGE_CACHE_ITEMS = 200
IMAGE_DISK_CACHE_DIR = settings.CACHE_DIR / "images"
IMAGE_DISK_CACHE_DIR.mkdir(parents=True, exist_ok=True)
MAX_IMAGE_DISK_CACHE_BYTES = 50 * 1024 * 1024
MAX_IMAGE_DISK_CACHE_FILES = 400
MAX_IMAGE_SIZE = 10 * 1024 * 1024  # 10 Mo max pour prévenir les attaques OOM
CACHE_HEADERS = {"Cache-Control": "public, max-age=604800, immutable"}
_IMAGE_FETCH_LOCKS: dict[tuple[int, str], list[Any]] = {}
_IMAGE_SEMAPHORES: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = weakref.WeakKeyDictionary()


def _image_fetch_semaphore() -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    sem = _IMAGE_SEMAPHORES.get(loop)
    if sem is None:
        sem = asyncio.Semaphore(4)
        _IMAGE_SEMAPHORES[loop] = sem
    return sem

def _get_memory_cached_image(url: str) -> Optional[tuple[bytes, str]]:
    global IMAGE_CACHE
    if url in IMAGE_CACHE:
        IMAGE_CACHE.move_to_end(url)
        return IMAGE_CACHE[url]
    return None

def _put_memory_cached_image(url: str, content: bytes, ctype: str):
    global IMAGE_CACHE, IMAGE_CACHE_CURRENT_BYTES
    if url in IMAGE_CACHE:
        old_data, _ = IMAGE_CACHE.pop(url)
        IMAGE_CACHE_CURRENT_BYTES -= len(old_data)

    item_len = len(content)
    while IMAGE_CACHE and (IMAGE_CACHE_CURRENT_BYTES + item_len > MAX_IMAGE_CACHE_BYTES or len(IMAGE_CACHE) >= MAX_IMAGE_CACHE_ITEMS):
        _, (evicted_data, _) = IMAGE_CACHE.popitem(last=False)
        IMAGE_CACHE_CURRENT_BYTES -= len(evicted_data)

    IMAGE_CACHE[url] = (content, ctype)
    IMAGE_CACHE_CURRENT_BYTES += item_len

def _get_disk_cached_image(url: str) -> Optional[tuple[bytes, str]]:
    try:
        url_hash = hashlib.sha256(url.encode()).hexdigest()
        cache_bin = IMAGE_DISK_CACHE_DIR / f"{url_hash}.bin"
        cache_meta = IMAGE_DISK_CACHE_DIR / f"{url_hash}.meta"
        if cache_bin.exists() and cache_meta.exists():
            content = cache_bin.read_bytes()
            ctype = cache_meta.read_text(encoding="utf-8").strip() or "image/jpeg"
            return content, ctype
    except Exception as e:
        logger.debug("[media] Error reading image disk cache: %s", e)
    return None

def _pinned_library_image_hashes() -> set[str]:
    try:
        from animelab.services.library.service import library_service

        pinned: set[str] = set()
        for fav in library_service.get_all_favorites():
            raw = (getattr(fav, "imageUrl", None) or "").strip()
            if raw:
                pinned.add(hashlib.sha256(raw.encode()).hexdigest())
        return pinned
    except Exception:
        return set()


def _prune_disk_image_cache():
    try:
        entries = []
        total_bytes = 0
        for bin_path in IMAGE_DISK_CACHE_DIR.glob("*.bin"):
            try:
                stat = bin_path.stat()
                total_bytes += stat.st_size
                entries.append((stat.st_mtime, stat.st_size, bin_path))
            except OSError:
                continue
        if len(entries) <= MAX_IMAGE_DISK_CACHE_FILES and total_bytes <= MAX_IMAGE_DISK_CACHE_BYTES:
            return
        pinned_hashes = _pinned_library_image_hashes()
        entries.sort(key=lambda item: (item[2].stem in pinned_hashes, item[0]))
        count = len(entries)
        for _, size, bin_path in entries:
            if count <= MAX_IMAGE_DISK_CACHE_FILES and total_bytes <= MAX_IMAGE_DISK_CACHE_BYTES:
                break
            if bin_path.stem in pinned_hashes:
                continue
            bin_path.unlink(missing_ok=True)
            bin_path.with_suffix(".meta").unlink(missing_ok=True)
            total_bytes -= size
            count -= 1
    except Exception as e:
        logger.debug("[media] Error pruning image disk cache: %s", e)


def _save_disk_cached_image(url: str, content: bytes, ctype: str):
    try:
        IMAGE_DISK_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        url_hash = hashlib.sha256(url.encode()).hexdigest()
        cache_bin = IMAGE_DISK_CACHE_DIR / f"{url_hash}.bin"
        cache_meta = IMAGE_DISK_CACHE_DIR / f"{url_hash}.meta"
        tmp_bin = IMAGE_DISK_CACHE_DIR / f"{url_hash}.bin.tmp.{os.getpid()}"
        tmp_meta = IMAGE_DISK_CACHE_DIR / f"{url_hash}.meta.tmp.{os.getpid()}"
        tmp_bin.write_bytes(content)
        tmp_meta.write_text(ctype, encoding="utf-8")
        os.replace(tmp_bin, cache_bin)
        os.replace(tmp_meta, cache_meta)
        _prune_disk_image_cache()
    except Exception as e:
        logger.debug("[media] Error writing image disk cache: %s", e)

async def _validate_media_request(request: httpx.Request):
    # HTTPX runs request hooks for every redirect, before sending it.
    await asyncio.to_thread(validate_media_url, str(request.url))
    if not await is_safe_url_async(str(request.url)):
        raise HTTPException(status_code=400, detail="URL non autorisée ou non sécurisée")


def _get_media_async_client(timeout: float = 10.0) -> httpx.AsyncClient:
    return source_http.async_client(timeout=timeout, follow_redirects=True,
                                    url_validator=validate_media_url,
                                    event_hooks={"request": [_validate_media_request]})


@router.get("/api/media/custom-cover/{cover_hash}")
async def get_custom_cover(cover_hash: str):
    """Serve a user-uploaded custom cover image stored in DATA_DIR/custom_covers."""
    from animelab.services.library.custom_covers import resolve_custom_cover_file

    resolved = await asyncio.to_thread(resolve_custom_cover_file, cover_hash)
    if resolved is None:
        raise HTTPException(status_code=404, detail="Couverture personnalisée introuvable")
    target, mime = resolved
    return FileResponse(
        path=str(target),
        media_type=mime,
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.get("/api/media/local-cover/{cover_hash}")
async def get_local_cover(cover_hash: str):
    """Serve a local series poster (folder poster.*, Android SAF poster URI, or FFmpeg fallback thumbnail)."""
    from animelab.services.library.local_metadata import resolve_local_cover_file

    target = await asyncio.to_thread(resolve_local_cover_file, cover_hash)
    if target is None:
        raise HTTPException(status_code=404, detail="Couverture locale introuvable")
    if isinstance(target, str) and target.startswith("content://"):
        if platform_events.read_exported_copy_handler is None:
            raise HTTPException(status_code=404, detail="Couverture locale indisponible")
        size = platform_events.exported_copy_size(target)
        if not size or size <= 0 or size > MAX_IMAGE_SIZE:
            raise HTTPException(status_code=404, detail="Couverture locale introuvable")
        raw = b"".join(_read_exported_bytes(target, 0, size))
        if not raw:
            raise HTTPException(status_code=404, detail="Couverture locale introuvable")
        ctype = mimetypes.guess_type(urllib.parse.unquote(target))[0] or "image/jpeg"
        return Response(
            content=raw,
            media_type=ctype,
            headers={"Cache-Control": "public, max-age=3600"},
        )
    ctype = mimetypes.guess_type(str(target))[0] or "image/jpeg"
    return FileResponse(
        path=str(target),
        media_type=ctype,
        headers={"Cache-Control": "public, max-age=3600"},
    )


@router.api_route('/api/media/extension-resource/{token}', methods=['GET', 'HEAD'])
async def extension_resource(token: str, request: Request):
    from animelab.services.extensions.media import extension_media
    from animelab.services.subtitles.service import to_webvtt
    try:
        resource = extension_media.get(token)
    except ValueError as error:
        raise HTTPException(410, str(error)) from error
    headers = dict(resource.headers)
    if request.headers.get('range'):
        headers['Range'] = request.headers['range']
    client = _get_media_async_client(timeout=60)
    stream = client.stream(request.method, resource.url, headers=headers)
    response = None
    handed_off = False
    try:
        response = await stream.__aenter__()
        ctype = response.headers.get('content-type', 'application/octet-stream')
        path = urllib.parse.urlsplit(str(response.url)).path.lower()
        manifest = path.endswith('.m3u8') or 'mpegurl' in ctype.lower()
        if response.status_code >= 400:
            raise HTTPException(response.status_code, 'Ressource média indisponible.')
        output_headers = {'Cache-Control':'private, no-store'}
        for key in ('content-range', 'accept-ranges'):
            if key in response.headers:
                output_headers[key] = response.headers[key]
        if request.method == 'HEAD':
            if 'content-length' in response.headers:
                output_headers['Content-Length'] = response.headers['content-length']
            return Response(status_code=response.status_code, headers=output_headers, media_type=ctype)
        if manifest or resource.kind == 'subtitle':
            body = bytearray()
            async for chunk in response.aiter_bytes():
                body.extend(chunk)
                if len(body) > 8*1024*1024:
                    raise HTTPException(413, 'Playlist ou sous-titre trop volumineux.')
            if manifest:
                params = getattr(request, 'query_params', {}) or {}
                ticket = valid_ticket_format(params.get('media_ticket'))
                suffix = f'?media_ticket={ticket}' if ticket else ''
                content = extension_media.playlist(
                    body.decode('utf-8-sig'), resource, str(response.url), query_suffix=suffix
                )
                ctype = 'application/vnd.apple.mpegurl'
            else:
                content = to_webvtt(body.decode('utf-8-sig'), format_hint=path.rsplit('.', 1)[-1])
                ctype = 'text/vtt'
            return Response(content=content, media_type=ctype, headers=output_headers)
        if path.endswith('.mpd') or 'dash+xml' in ctype.lower():
            raise HTTPException(422, 'La lecture DASH avec en-têtes APK n’est pas encore prise en charge.')
        if 'content-length' in response.headers:
            output_headers['Content-Length'] = response.headers['content-length']
        upstream = response
        async def body_stream():
            try:
                async for chunk in upstream.aiter_bytes():
                    yield chunk
            finally:
                await stream.__aexit__(None, None, None)
                await client.aclose()
        result = StreamingResponse(body_stream(), status_code=response.status_code, media_type=ctype, headers=output_headers)
        response = None  # body_stream now owns the upstream stream and client.
        handed_off = True
        return result
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    finally:
        if not handed_off:
            if response is not None:
                await stream.__aexit__(None, None, None)
            await client.aclose()

def _validate_image_url_policy(url: str, *, require_dns: bool) -> None:
    if require_dns:
        validate_media_url(url)
        return
    try:
        validate_media_url(url, require_dns=False)
    except TypeError:
        # Preserve compatibility with callers/tests monkeypatching validate_media_url as 1-arg lambda.
        validate_media_url(url)


@router.get("/api/media/image-proxy")
async def proxy_image(url: str):
    if not url or not url.startswith("http"):
        raise HTTPException(status_code=400, detail="URL d'image invalide")
    url = source_registry.normalize_url(url)
    # Enforce domain & literal policy before checking local caches so
    # unapproved shared-mode URLs never leak cached items offline.
    await asyncio.to_thread(_validate_image_url_policy, url, require_dns=False)

    # 1. Cache mémoire ultra-rapide (0 ms)
    mem_data = _get_memory_cached_image(url)
    if mem_data:
        content, ctype = mem_data
        return Response(content=content, media_type=ctype, headers=CACHE_HEADERS)

    # 2. Cache disque persistant (survit aux redémarrages et mode hors ligne)
    disk_data = await asyncio.to_thread(_get_disk_cached_image, url)
    if disk_data:
        content, ctype = disk_data
        _put_memory_cached_image(url, content, ctype)
        return Response(content=content, media_type=ctype, headers=CACHE_HEADERS)

    # Protection SSRF DNS sur cache miss avant toute requête réseau sortante
    await asyncio.to_thread(validate_media_url, url)
    if not await is_safe_url_async(url):
        logger.warning("SSRF blocked on image-proxy for URL: %s", url)
        raise HTTPException(status_code=400, detail="URL d'image non autorisée ou non sécurisée")

    lock_key = (id(asyncio.get_running_loop()), url)
    lock_entry = _IMAGE_FETCH_LOCKS.get(lock_key)
    if lock_entry is None:
        lock_entry = [asyncio.Lock(), 0]
        _IMAGE_FETCH_LOCKS[lock_key] = lock_entry
    lock_entry[1] += 1
    try:
        async with lock_entry[0]:
            mem_data = _get_memory_cached_image(url)
            if mem_data:
                content, ctype = mem_data
                return Response(content=content, media_type=ctype, headers=CACHE_HEADERS)

            disk_data = await asyncio.to_thread(_get_disk_cached_image, url)
            if disk_data:
                content, ctype = disk_data
                _put_memory_cached_image(url, content, ctype)
                return Response(content=content, media_type=ctype, headers=CACHE_HEADERS)

            parsed_url = urllib.parse.urlparse(url)
            host = (parsed_url.hostname or "").lower()
            matched_source = None
            referer = f"{parsed_url.scheme}://{parsed_url.netloc}/" if parsed_url.scheme and parsed_url.netloc else ""
            if host in ("themoviedb.org", "image.tmdb.org", "api.themoviedb.org") or host.endswith(".tmdb.org") or host.endswith(".themoviedb.org"):
                referer = "https://www.themoviedb.org/"
            else:
                for provider in source_registry.all():
                    svc = provider.service
                    extra_domains = list(getattr(svc, "domains", ()) or ()) + list(getattr(svc, "media_domains", ()) or ())
                    base_host = (urllib.parse.urlparse(provider.base_url or "").hostname or "").lower()
                    all_d = [d for d in [base_host, *extra_domains] if d]
                    matches_fn = getattr(svc, "matches_url", None)
                    matched_here = bool(callable(matches_fn) and matches_fn(url)) or any(
                        host == d or host.endswith("." + d) for d in all_d
                    )
                    if matched_here:
                        matched_source = svc
                        if provider.base_url:
                            referer = provider.base_url.rstrip("/") + "/"
                        break

            async with _image_fetch_semaphore():
                fetch_bytes_fn = getattr(matched_source, "fetch_media_bytes", None) if matched_source is not None else None
                if callable(fetch_bytes_fn) and os.getenv('ANIMELAB_SHARED_WORKER') != '1':
                    media_data = await fetch_bytes_fn(url, referer=referer)
                    if media_data:
                        final_bytes, ctype = media_data
                        if len(final_bytes) > MAX_IMAGE_SIZE:
                            raise HTTPException(status_code=413, detail="Image trop volumineuse (max 10 Mo)")
                        await asyncio.to_thread(_save_disk_cached_image, url, final_bytes, ctype)
                        _put_memory_cached_image(url, final_bytes, ctype)
                        return Response(content=final_bytes, media_type=ctype, headers=CACHE_HEADERS)

                user_agent = (
                    "AnimeLab/2.0 (https://github.com/loeuf237/animelab)"
                    if host.endswith("wikimedia.org") or host.endswith("wikipedia.org")
                    else proxy_service.get_user_agent()
                )
                headers = {
                    "User-Agent": user_agent,
                    "Referer": referer,
                    "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
                }
                async with _get_media_async_client(timeout=30.0) as client:
                    async with client.stream("GET", url, headers=headers) as resp:
                        if resp.status_code != 200:
                            raise HTTPException(status_code=resp.status_code, detail="Image inaccessible")

                        ctype = resp.headers.get("content-type", "image/jpeg")
                        if not (ctype.startswith("image/") or ctype == "application/octet-stream"):
                            raise HTTPException(status_code=400, detail="Le contenu distant n'est pas une image valide")

                        clength = resp.headers.get("content-length")
                        if clength and int(clength) > MAX_IMAGE_SIZE:
                            raise HTTPException(status_code=413, detail="Image trop volumineuse (max 10 Mo)")

                        content = bytearray()
                        async for chunk in resp.aiter_bytes(65536):
                            content.extend(chunk)
                            if len(content) > MAX_IMAGE_SIZE:
                                raise HTTPException(status_code=413, detail="Image trop volumineuse (max 10 Mo)")

                        final_bytes = bytes(content)
                        await asyncio.to_thread(_save_disk_cached_image, url, final_bytes, ctype)
                        _put_memory_cached_image(url, final_bytes, ctype)

                        return Response(content=final_bytes, media_type=ctype, headers=CACHE_HEADERS)
    except HTTPException:
        raise
    except VerificationRequired:
        raise
    except Exception as e:
        logger.debug("Error in image-proxy: %s", e)
        raise HTTPException(status_code=502, detail="Erreur proxy image")
    finally:
        lock_entry[1] -= 1
        if lock_entry[1] <= 0 and _IMAGE_FETCH_LOCKS.get(lock_key) is lock_entry:
            _IMAGE_FETCH_LOCKS.pop(lock_key, None)

def parse_subtitle_paths(path_field: Optional[str]) -> List[str]:
    if not path_field:
        return []
    if path_field.startswith("[") and path_field.endswith("]"):
        try:
            return json.loads(path_field)
        except Exception:
            pass
    return [path_field]


def _exported_android_uris(task) -> list[str]:
    try:
        raw = json.loads(getattr(task, "exportUrisJson", "[]") or "[]")
        if isinstance(raw, list):
            return [u for u in raw if isinstance(u, str) and u.startswith("content://")]
    except (TypeError, ValueError):
        pass
    return []


def _task_allowed_roots(task) -> Optional[list[Path]]:
    """Return explicit allowed root for watch-folder entries, or None for default DOWNLOAD_DIR."""
    root = getattr(task, "_allowed_root", None)
    if isinstance(root, Path):
        return [root]
    return None


def _resolve_local_media_record(task_id: str):
    """Resolve a task from active download manager, persisted DB rows, or disk registry."""
    task = download_manager.get_task(task_id)
    if task is not None:
        return task
    try:
        entity = library_service.get_task_entity(task_id)
        if entity is not None:
            return entity.to_task()
    except Exception:
        pass
    entry = local_media.get(task_id)
    if entry is not None:
        return entry
    if isinstance(task_id, str) and task_id.startswith("local-"):
        try:
            from animelab.services.library.local_scanner import resolve_persisted_entry

            return resolve_persisted_entry(task_id)
        except Exception:
            return None
    return None


def _is_task_record_playable(task) -> bool:
    save_path = getattr(task, "savePath", None)
    if save_path:
        path = Path(save_path)
        if is_safe_path(path, _task_allowed_roots(task)):
            try:
                if path.is_file() and path.stat().st_size > 0:
                    return True
            except OSError:
                pass
    for uri in _exported_android_uris(task):
        if platform_events.exported_copy_exists(uri) is True:
            return True
    return False


def _subtitle_content_type(suffix: str) -> str:
    ext = suffix.lower()
    if ext == ".srt":
        return "text/srt"
    if ext == ".ass":
        return "text/ass"
    if ext == ".ssa":
        return "text/ssa"
    return "text/vtt"


def _read_exported_bytes(uri: str, offset: int, total_bytes: int, chunk_size: int = 262144):
    pos = offset
    remaining = total_bytes
    while remaining > 0:
        data = platform_events.read_exported_copy(uri, pos, min(chunk_size, remaining))
        if not data:
            break
        pos += len(data)
        remaining -= len(data)
        yield data


_LOCAL_TRACKS_CACHE: OrderedDict[tuple[str, int, int], dict[str, Any]] = OrderedDict()
_MAX_LOCAL_TRACKS_CACHE = 300
_LOCAL_TRACKS_DISK_LOCK = threading.Lock()
_LOCAL_TRACKS_DISK_LOADED = False
_LOCAL_TRACKS_DISK_FILE = settings.CACHE_DIR / "media_probes_v1.json"


def _load_local_tracks_disk_cache() -> None:
    global _LOCAL_TRACKS_DISK_LOADED
    if _LOCAL_TRACKS_DISK_LOADED:
        return
    with _LOCAL_TRACKS_DISK_LOCK:
        if _LOCAL_TRACKS_DISK_LOADED:
            return
        _LOCAL_TRACKS_DISK_LOADED = True
        try:
            if not _LOCAL_TRACKS_DISK_FILE.is_file():
                return
            raw = json.loads(_LOCAL_TRACKS_DISK_FILE.read_text(encoding="utf-8"))
            if not isinstance(raw, list):
                return
            for entry in raw[-_MAX_LOCAL_TRACKS_CACHE:]:
                if (
                    isinstance(entry, dict)
                    and isinstance(entry.get("k"), list)
                    and len(entry["k"]) == 3
                    and isinstance(entry.get("v"), dict)
                ):
                    key = (str(entry["k"][0]), int(entry["k"][1]), int(entry["k"][2]))
                    _LOCAL_TRACKS_CACHE[key] = entry["v"]
        except Exception as exc:
            logger.debug("[media] Could not load persistent probe cache: %s", exc)


def _save_local_tracks_disk_cache() -> None:
    with _LOCAL_TRACKS_DISK_LOCK:
        try:
            _LOCAL_TRACKS_DISK_FILE.parent.mkdir(parents=True, exist_ok=True)
            items = [
                {"k": [k[0], k[1], k[2]], "v": v}
                for k, v in list(_LOCAL_TRACKS_CACHE.items())[-_MAX_LOCAL_TRACKS_CACHE:]
            ]
            tmp = _LOCAL_TRACKS_DISK_FILE.with_suffix(f".tmp.{os.getpid()}")
            tmp.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, _LOCAL_TRACKS_DISK_FILE)
        except Exception as exc:
            logger.debug("[media] Could not save persistent probe cache: %s", exc)
_TEXT_SUBTITLE_CODECS = frozenset({"subrip", "srt", "ass", "ssa", "webvtt", "mov_text", "text", "utf8"})
_MP4_COPY_AUDIO_CODECS = frozenset({"aac", "mp3", "opus"})
_LANG_DISPLAY_NAMES = {
    "fra": "Français",
    "fre": "Français",
    "fr": "Français",
    "jpn": "Japonais",
    "ja": "Japonais",
    "eng": "Anglais",
    "en": "Anglais",
    "deu": "Allemand",
    "ger": "Allemand",
    "de": "Allemand",
    "spa": "Espagnol",
    "es": "Espagnol",
    "ita": "Italien",
    "it": "Italien",
    "por": "Portugais",
    "pt": "Portugais",
    "ara": "Arabe",
    "ar": "Arabe",
    "rus": "Russe",
    "ru": "Russe",
    "zho": "Chinois",
    "chi": "Chinois",
    "zh": "Chinois",
    "kor": "Coréen",
    "ko": "Coréen",
}


def _display_track_label(title: str, lang: str, fallback_prefix: str, ordinal: int) -> str:
    clean_title = (title or "").strip()
    norm_lang = subtitle_language(lang) if lang else "und"
    lang_name = _LANG_DISPLAY_NAMES.get(norm_lang, "")
    if clean_title:
        if lang_name and lang_name.lower() not in clean_title.lower() and norm_lang != "und":
            return f"{clean_title} ({lang_name})"
        return clean_title
    if lang_name:
        return lang_name
    if norm_lang and norm_lang != "und":
        return f"{fallback_prefix} ({norm_lang.upper()})"
    return f"{fallback_prefix} {ordinal}"


def _normalize_media_target(file_or_target: Path | dict[str, Any]) -> Optional[dict[str, Any]]:
    if isinstance(file_or_target, dict):
        media_input = str(file_or_target.get("input") or "").strip()
        cache_key = file_or_target.get("cache_key")
        if not media_input or not isinstance(cache_key, tuple) or len(cache_key) != 3:
            return None
        return file_or_target
    if not isinstance(file_or_target, Path) or not file_or_target.is_file():
        return None
    try:
        st = file_or_target.stat()
    except OSError:
        return None
    if st.st_size <= 0:
        return None
    return {
        "input": str(file_or_target),
        "path": file_or_target,
        "uri": None,
        "container": file_or_target.suffix.lstrip(".").lower(),
        "cache_key": (str(file_or_target), st.st_mtime_ns, st.st_size),
    }


_CHAPTER_INTRO_RE = re.compile(
    r"(?:^|[\s\-_:\[\(])(?:op(?:\s*\d+)?|opening(?:\s*\d+)?|intro(?:duction)?|générique(?:\s+de\s+début)?|avant[- ]propos|title\s*sequence)(?:$|[\s\-_:\]\)])",
    re.IGNORECASE,
)
_CHAPTER_OUTRO_RE = re.compile(
    r"(?:^|[\s\-_:\[\(])(?:ed(?:\s*\d+)?|ending(?:\s*\d+)?|outro|credits?|crédits?|générique\s+de\s+fin)(?:$|[\s\-_:\]\)])",
    re.IGNORECASE,
)
_CHAPTER_RECAP_RE = re.compile(
    r"(?:^|[\s\-_:\[\(])(?:recap|récap|résumé|previously\s+on)(?:$|[\s\-_:\]\)])",
    re.IGNORECASE,
)
_CHAPTER_PREVIEW_RE = re.compile(
    r"(?:^|[\s\-_:\[\(])(?:preview|next\s+episode|aperçu|prochain\s+épisode)(?:$|[\s\-_:\]\)])",
    re.IGNORECASE,
)


def _classify_media_chapter(title: str) -> Literal["intro", "outro", "recap", "preview", "chapter"]:
    cleaned = (title or "").strip()
    if not cleaned:
        return "chapter"
    if _CHAPTER_OUTRO_RE.search(cleaned):
        return "outro"
    if _CHAPTER_INTRO_RE.search(cleaned):
        return "intro"
    if _CHAPTER_RECAP_RE.search(cleaned):
        return "recap"
    if _CHAPTER_PREVIEW_RE.search(cleaned):
        return "preview"
    return "chapter"


def _annotate_media_chapters(raw_chapters: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_chapters, list):
        return []
    annotated: list[dict[str, Any]] = []
    for item in raw_chapters:
        if not isinstance(item, dict):
            continue
        try:
            start_s = float(item.get("startSeconds", 0))
            end_s = float(item.get("endSeconds", 0))
        except (TypeError, ValueError):
            continue
        if not (0 <= start_s < end_s):
            continue
        title = str(item.get("title") or "").strip()
        kind = item.get("kind")
        if kind not in ("intro", "outro", "recap", "preview", "chapter"):
            kind = _classify_media_chapter(title)
        annotated.append({
            "startSeconds": round(start_s, 3),
            "endSeconds": round(end_s, 3),
            "title": title,
            "kind": kind,
        })
    return annotated


def _probe_local_media_tracks(file_or_target: Path | dict[str, Any]) -> dict[str, Any]:
    """Inspect embedded audio & text subtitle streams of a local or SAF-exported MKV/MP4 via ffprobe (cached)."""
    target = _normalize_media_target(file_or_target)
    container = (
        target.get("container") or ""
        if target is not None
        else (file_or_target.suffix.lstrip(".").lower() if isinstance(file_or_target, Path) else "")
    )
    empty: dict[str, Any] = {"container": container, "audioTracks": [], "embeddedSubtitles": [], "chapters": []}
    if target is None:
        return empty

    _load_local_tracks_disk_cache()
    cache_key = target["cache_key"]
    cached = _LOCAL_TRACKS_CACHE.get(cache_key)
    if cached is not None:
        _LOCAL_TRACKS_CACHE.move_to_end(cache_key)
        return cached

    ffprobe = media_tools.which("ffprobe")
    if not ffprobe:
        return empty

    try:
        proc = media_tools.run(
            [
                ffprobe,
                "-v",
                "quiet",
                "-show_streams",
                "-show_format",
                "-show_chapters",
                "-of",
                "json",
                target["input"],
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        raw_stdout = (proc.stdout or "").strip()
        if proc.returncode != 0 or not raw_stdout:
            return empty
        try:
            payload = json.loads(raw_stdout)
        except ValueError:
            first_brace = raw_stdout.find("{")
            last_brace = raw_stdout.rfind("}")
            if first_brace < 0 or last_brace <= first_brace:
                return empty
            payload = json.loads(raw_stdout[first_brace : last_brace + 1])
    except Exception:
        return empty

    if not container:
        fmt_name = str((payload.get("format") or {}).get("format_name") or "").lower()
        if "matroska" in fmt_name:
            container = "mkv"
        elif "mp4" in fmt_name:
            container = "mp4"
        elif "webm" in fmt_name:
            container = "webm"

    streams = payload.get("streams") or []
    fmt_obj = payload.get("format") if isinstance(payload.get("format"), dict) else {}
    video_info: dict[str, Any] = {}
    audio_tracks: list[dict[str, Any]] = []
    embedded_subs: list[dict[str, Any]] = []
    audio_idx = 0
    sub_idx = 0
    for stream in streams:
        if not isinstance(stream, dict):
            continue
        codec_type = str(stream.get("codec_type") or "").lower()
        codec_name = str(stream.get("codec_name") or "").lower()
        stream_index = stream.get("index")
        if not isinstance(stream_index, int):
            continue
        tags = stream.get("tags") if isinstance(stream.get("tags"), dict) else {}
        disp = stream.get("disposition") if isinstance(stream.get("disposition"), dict) else {}
        raw_lang = str(tags.get("language") or tags.get("LANGUAGE") or "und")
        norm_lang = subtitle_language(raw_lang)
        raw_title = str(tags.get("title") or tags.get("TITLE") or "")
        is_default = bool(disp.get("default"))
        is_forced = bool(disp.get("forced"))

        if codec_type == "video" and not disp.get("attached_pic") and not video_info:
            fps_val: Optional[float] = None
            raw_fps = str(stream.get("avg_frame_rate") or stream.get("r_frame_rate") or "").strip()
            if "/" in raw_fps:
                try:
                    num_s, den_s = raw_fps.split("/", 1)
                    num_f, den_f = float(num_s), float(den_s)
                    if den_f > 0 and num_f > 0:
                        fps_val = round(num_f / den_f, 2)
                except ValueError:
                    fps_val = None
            elif raw_fps:
                try:
                    v = float(raw_fps)
                    if v > 0:
                        fps_val = round(v, 2)
                except ValueError:
                    fps_val = None
            try:
                v_bitrate = int(stream.get("bit_rate") or 0) or None
            except (TypeError, ValueError):
                v_bitrate = None
            video_info = {
                "codec": codec_name,
                "width": int(stream.get("width") or 0),
                "height": int(stream.get("height") or 0),
                "fps": fps_val,
                "pixelFormat": str(stream.get("pix_fmt") or ""),
                "bitrate": v_bitrate,
            }
        elif codec_type == "audio":
            audio_tracks.append({
                "index": audio_idx,
                "streamIndex": stream_index,
                "kind": "audio",
                "srclang": norm_lang,
                "label": _display_track_label(raw_title, raw_lang, "Audio", audio_idx + 1),
                "codec": codec_name,
                "channels": int(stream.get("channels") or 0),
                "default": is_default,
            })
            audio_idx += 1
        elif codec_type == "subtitle" and codec_name in _TEXT_SUBTITLE_CODECS:
            label = _display_track_label(raw_title, raw_lang, "Sous-titres", sub_idx + 1)
            if is_forced and "forc" not in label.lower():
                label = f"{label} (Forcés)"
            embedded_subs.append({
                "index": sub_idx,
                "streamIndex": stream_index,
                "kind": "captions",
                "srclang": norm_lang,
                "label": label,
                "codec": codec_name,
                "default": is_default,
                "forced": is_forced,
                "embedded": True,
            })
            sub_idx += 1

    if audio_tracks and not any(t["default"] for t in audio_tracks):
        audio_tracks[0]["default"] = True

    chapters: list[dict[str, Any]] = []
    for raw_chap in payload.get("chapters") or []:
        if not isinstance(raw_chap, dict):
            continue
        raw_start = raw_chap.get("start_time")
        raw_end = raw_chap.get("end_time")
        if raw_start is None or raw_end is None:
            continue
        try:
            start_s = float(str(raw_start))
            end_s = float(str(raw_end))
        except (TypeError, ValueError):
            continue
        if not (0 <= start_s < end_s):
            continue
        raw_c_tags = raw_chap.get("tags")
        c_tags: dict[str, Any] = raw_c_tags if isinstance(raw_c_tags, dict) else {}
        c_title = str(c_tags.get("title") or c_tags.get("TITLE") or "").strip()
        chapters.append({
            "startSeconds": round(start_s, 3),
            "endSeconds": round(end_s, 3),
            "title": c_title,
            "kind": _classify_media_chapter(c_title),
        })

    try:
        fmt_duration = float(fmt_obj.get("duration") or 0) or None
    except (TypeError, ValueError):
        fmt_duration = None
    try:
        fmt_bitrate = int(fmt_obj.get("bit_rate") or 0) or None
    except (TypeError, ValueError):
        fmt_bitrate = None

    result = {
        "container": container,
        "durationSeconds": fmt_duration,
        "overallBitrate": fmt_bitrate,
        "video": video_info,
        "audioTracks": audio_tracks,
        "embeddedSubtitles": embedded_subs,
        "chapters": chapters,
    }
    _LOCAL_TRACKS_CACHE[cache_key] = result
    while len(_LOCAL_TRACKS_CACHE) > _MAX_LOCAL_TRACKS_CACHE:
        _LOCAL_TRACKS_CACHE.popitem(last=False)
    _save_local_tracks_disk_cache()
    return result


def _local_task_file_path(task) -> Optional[Path]:
    save_path = getattr(task, "savePath", None)
    if not save_path:
        return None
    candidate = Path(save_path)
    if is_safe_path(candidate, _task_allowed_roots(task)) and candidate.is_file():
        return candidate
    return None


def _local_task_media_target(task) -> Optional[dict[str, Any]]:
    """Return a disk Path target or an Android MediaStore/SAF content:// URI target for probing/remuxing."""
    disk_path = _local_task_file_path(task)
    if disk_path is not None:
        return _normalize_media_target(disk_path)
    export_uris = _exported_android_uris(task)
    if export_uris and platform_events.exported_copy_size_handler is not None:
        uri = export_uris[0]
        exported_size = platform_events.exported_copy_size(uri)
        if exported_size is not None and exported_size > 0:
            name_hint = getattr(task, "fileName", None) or getattr(task, "savePath", None) or ""
            container = Path(name_hint).suffix.lstrip(".").lower() if name_hint else ""
            return {
                "input": uri,
                "path": None,
                "uri": uri,
                "container": container,
                "cache_key": (uri, 0, int(exported_size)),
            }
    return None


def _extract_embedded_subtitle_vtt(file_or_target: Path | dict[str, Any], stream_index: int) -> bytes:
    ffmpeg = media_tools.which("ffmpeg")
    if not ffmpeg:
        raise HTTPException(status_code=503, detail="FFmpeg indisponible pour extraire les sous-titres embarqués")

    target_info = _normalize_media_target(file_or_target)
    if target_info is None:
        raise HTTPException(status_code=404, detail="Fichier vidéo local introuvable")

    cache_id, mtime_ns, size_bytes = target_info["cache_key"]
    cache_dir = Path(settings.CACHE_DIR) / "local_subtitles"
    cache_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(f"{cache_id}:{mtime_ns}:{size_bytes}:{stream_index}".encode()).hexdigest()[:32]
    target = cache_dir / f"{digest}.vtt"
    if target.is_file() and target.stat().st_size > 0:
        return target.read_bytes()

    tmp_out = cache_dir / f".tmp-{digest}-{os.getpid()}.vtt"
    try:
        proc = media_tools.run(
            [
                ffmpeg,
                "-v",
                "error",
                "-y",
                "-i",
                target_info["input"],
                "-map",
                f"0:{stream_index}",
                "-c:s",
                "webvtt",
                "-f",
                "webvtt",
                str(tmp_out),
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode != 0 or not tmp_out.is_file():
            raise HTTPException(status_code=500, detail="Impossible d'extraire la piste de sous-titres embarquée")
        data = tmp_out.read_bytes()
        tmp_out.replace(target)
        # Prune oldest cached VTTs beyond 200 entries
        try:
            existing = sorted(cache_dir.glob("*.vtt"), key=lambda p: p.stat().st_mtime)
            for stale in existing[:-200]:
                stale.unlink(missing_ok=True)
        except OSError:
            pass
        return data
    finally:
        tmp_out.unlink(missing_ok=True)


def _remux_local_audio_track(
    file_or_target: Path | dict[str, Any],
    audio_index: int,
    audio_codec: str = "",
) -> Path:
    ffmpeg = media_tools.which("ffmpeg")
    if not ffmpeg:
        raise HTTPException(status_code=503, detail="FFmpeg indisponible pour basculer la piste audio")

    target_info = _normalize_media_target(file_or_target)
    if target_info is None:
        raise HTTPException(status_code=404, detail="Fichier vidéo local introuvable")

    cache_id, mtime_ns, size_bytes = target_info["cache_key"]
    cache_dir = Path(settings.CACHE_DIR) / "local_audio_remux"
    cache_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(f"{cache_id}:{mtime_ns}:{size_bytes}:a{audio_index}".encode()).hexdigest()[:32]
    target = cache_dir / f"{digest}.mp4"
    if target.is_file() and target.stat().st_size > 0:
        try:
            os.utime(target, None)
        except OSError:
            pass
        return target

    tmp_out = cache_dir / f".tmp-{digest}-{os.getpid()}.mp4"
    a_codec = "copy" if (audio_codec or "").lower() in _MP4_COPY_AUDIO_CODECS else "aac"
    cmd = [
        ffmpeg,
        "-v",
        "error",
        "-y",
        "-i",
        target_info["input"],
        "-map",
        "0:v:0",
        "-map",
        f"0:a:{audio_index}",
        "-sn",
        "-c:v",
        "copy",
        "-c:a",
        a_codec,
    ]
    if a_codec == "aac":
        cmd.extend(["-b:a", "192k"])
    cmd.extend(["-movflags", "+faststart", str(tmp_out)])

    try:
        proc = media_tools.run(cmd, capture_output=True, text=True, timeout=60)
        if proc.returncode != 0 or not tmp_out.is_file() or tmp_out.stat().st_size <= 0:
            raise HTTPException(status_code=500, detail="Impossible de préparer la piste audio sélectionnée")
        tmp_out.replace(target)
        # Keep at most 6 remuxed audio files cached on disk
        try:
            existing = sorted(cache_dir.glob("*.mp4"), key=lambda p: p.stat().st_mtime)
            for stale in existing[:-6]:
                stale.unlink(missing_ok=True)
        except OSError:
            pass
        return target
    finally:
        tmp_out.unlink(missing_ok=True)


def _serve_byte_stream(
    *,
    request: Request,
    range_header: Optional[str],
    file_size: int,
    content_type: str,
    iter_full,
    iter_range,
) -> Response:
    if request.method == "HEAD":
        return Response(
            media_type=content_type,
            headers={"Content-Length": str(file_size), "Accept-Ranges": "bytes"},
        )
    if not range_header:
        return StreamingResponse(
            iter_full(),
            media_type=content_type,
            headers={"Content-Length": str(file_size), "Accept-Ranges": "bytes"},
        )
    range_match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
    if not range_match or not any(range_match.groups()) or file_size == 0:
        return Response(status_code=416, headers={"Content-Range": f"bytes */{file_size}"})
    first, last = range_match.groups()
    if first:
        start = int(first)
        end = min(int(last), file_size - 1) if last else file_size - 1
    else:
        suffix_length = int(last)
        start = max(0, file_size - suffix_length)
        end = file_size - 1
    if start >= file_size or start > end:
        return Response(status_code=416, headers={"Content-Range": f"bytes */{file_size}"})
    content_length = end - start + 1
    return StreamingResponse(
        iter_range(start, content_length),
        status_code=206,
        media_type=content_type,
        headers={
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Accept-Ranges": "bytes",
            "Content-Length": str(content_length),
        },
    )


@router.get("/api/media/stream/resolve")
async def resolve_stream(
    animeName: str = Query(...),
    episodeNumber: int = Query(...),
    episodeUrl: str = Query(""),
    animeUrl: Optional[str] = Query(""),
    version: Optional[str] = Query(""),
    source: Optional[str] = Query(""),
    server: Optional[str] = Query(None),
    quality: Optional[str] = Query(None),
    taskId: Optional[str] = Query(None),
):
    """
    Résout le flux de lecture pour un épisode :
    1. Si l'épisode est déjà téléchargé sur le disque dur, renvoie le flux local (/api/media/stream/{task_id}).
    2. S'il n'est pas téléchargé, résout le flux en ligne direct sur les serveurs d'hébergement.
    """
    logger.info("Streaming resolution: %s - Ep %s (source=%s, server=%s, quality=%s)",
                animeName, episodeNumber, source, server, quality)

    # 1. Vérification si l'épisode est déjà téléchargé (taskId explicite, base de données ou disque dur)
    local_task = None
    if taskId:
        candidate = await asyncio.to_thread(_resolve_local_media_record, taskId)
        if candidate is not None and await asyncio.to_thread(_is_task_record_playable, candidate):
            local_task = candidate

    if local_task is None:
        local_task = await asyncio.to_thread(
            library_service.find_downloaded_episode,
            anime_name=animeName,
            episode_number=episodeNumber,
            version=version or "",
            episode_url=episodeUrl,
            anime_url=animeUrl or "",
            source=source or "",
        )

    if local_task is None:
        local_task = await asyncio.to_thread(
            local_media.find_and_register,
            anime_name=animeName,
            episode_number=episodeNumber,
            version=version or "",
            anime_url=animeUrl or "",
            source=source or "",
        )

    if local_task:
        logger.info("Episode found locally: %s (task_id=%s)", local_task.savePath or local_task.fileName, local_task.id)
        # Récupérer les sous-titres locaux (sidecars + pistes embarquées MKV/MP4)
        subtitles = []
        try:
            subtitles = await get_subtitles_list(local_task.id)
        except VerificationRequired:
            raise
        except Exception:
            pass

        local_target = _local_task_media_target(local_task)
        probed = await asyncio.to_thread(_probe_local_media_tracks, local_target) if local_target else {
            "container": "",
            "audioTracks": [],
            "embeddedSubtitles": [],
        }
        audio_tracks = [
            {
                **track,
                "src": f"/api/media/stream/{local_task.id}?audioTrack={track['index']}",
            }
            for track in probed.get("audioTracks") or []
        ]

        return {
            "success": True,
            "isDownloaded": True,
            "isHls": False,
            "sourceType": "local",
            "taskId": local_task.id,
            "streamUrl": f"/api/media/stream/{local_task.id}",
            "filePath": local_task.savePath or "",
            "container": probed.get("container") or "",
            "title": f"{animeName} - Épisode {episodeNumber}",
            "subtitles": subtitles,
            "audioTracks": audio_tracks,
            "chapters": _annotate_media_chapters(probed.get("chapters")),
            "serverType": "Disque dur (Local)",
            "selectedQuality": "Original (Local)",
            "qualities": {},
        }

    if not (episodeUrl or "").strip():
        return JSONResponse(
            status_code=404,
            content={
                "success": False,
                "error": "Aucun lien de streaming disponible pour cet épisode.",
                "isDownloaded": False,
                "sourceType": "remote",
                "serverType": server or "auto",
            },
        )

    # 2. Épisode non téléchargé -> Résolution du streaming direct sur les serveurs d'hébergement
    logger.info("Episode not downloaded on hard disk. Extracting remote stream...")
    video_url = ""
    audio_stream_url = ""
    server_type = server or "auto"
    selected_quality = quality or "auto"
    qualities_dict: Dict[str, str] = {}
    available_servers: List[str] = []
    tracks: List[Dict[str, Any]] = []
    native_media = None

    container_source = _lookup_source_provider(source or "", episodeUrl)
    stream_resolved_headers: Dict[str, str] = {}
    stream_is_hls_hint = False

    if container_source and callable(getattr(container_source, "resolve_episode_stream", None)):
        try:
            resolved = await container_source.resolve_episode_stream(
                episodeUrl,
                preferred_server=server if (server and server != "auto") else None,
                preferred_quality=quality if (quality and quality != "auto") else None,
                for_playback=True,
            )
            if resolved and (resolved.get("playbackUrl") or resolved.get("videoUrl")):
                video_url = resolved.get("playbackUrl") or resolved["videoUrl"]
                server_type = resolved.get("serverType") or getattr(container_source, "name", None) or server_type
                selected_quality = resolved.get("selectedQuality") or selected_quality
                stream_resolved_headers = dict(resolved.get("headers") or {})
                raw_q = resolved.get("videoQualities")
                if isinstance(raw_q, str):
                    try:
                        qualities_dict = json.loads(raw_q)
                    except Exception:
                        qualities_dict = {}
                elif isinstance(raw_q, dict):
                    qualities_dict = raw_q
                raw_avail = resolved.get("availableServers")
                if isinstance(raw_avail, str):
                    try:
                        available_servers = json.loads(raw_avail)
                    except Exception:
                        available_servers = []
                elif isinstance(raw_avail, list):
                    available_servers = [str(s) for s in raw_avail if s]
                raw_subs = resolved.get("subtitles")
                parsed_subs = []
                if isinstance(raw_subs, str):
                    try:
                        parsed_subs = json.loads(raw_subs)
                    except Exception:
                        parsed_subs = []
                elif isinstance(raw_subs, list):
                    parsed_subs = raw_subs
                for idx, st in enumerate(parsed_subs):
                    if isinstance(st, dict) and st.get("url"):
                        tracks.append({
                            "kind": "captions",
                            "label": st.get("label") or "Français",
                            "srclang": st.get("lang") or "fr",
                            "src": f"/api/media/subtitle-proxy?url={urllib.parse.quote(st['url'])}",
                            "default": idx == 0,
                        })
                if not tracks and resolved.get("subtitleUrl"):
                    tracks.append({
                        "kind": "captions",
                        "label": "Français",
                        "srclang": "fr",
                        "src": f"/api/media/subtitle-proxy?url={urllib.parse.quote(resolved['subtitleUrl'])}",
                        "default": True,
                    })
                if resolved.get("audioTracks") and "separate_audio" in (resolved.get("requirements") or ()):
                    from animelab.services.extensions.media import extension_media
                    v_headers = dict(stream_resolved_headers)
                    video_url = extension_media.issue(video_url, v_headers)
                    first_audio = next(
                        (t for t in resolved["audioTracks"] if isinstance(t, dict) and t.get("url")),
                        None,
                    )
                    if first_audio is not None:
                        a_headers = {**v_headers, **dict(first_audio.get("headers") or {})}
                        audio_stream_url = extension_media.issue(first_audio["url"], a_headers)
                elif stream_resolved_headers and ".m3u8" in video_url.lower():
                    from animelab.services.extensions.media import extension_media
                    stream_is_hls_hint = True
                    video_url = extension_media.issue(video_url, stream_resolved_headers)
                    qualities_dict = {
                        k: extension_media.issue(v, stream_resolved_headers) if isinstance(v, str) and v.startswith("http") else v
                        for k, v in qualities_dict.items()
                    }
        except (VerificationRequired, APIProblem):
            raise
        except Exception as ex:
            logger.debug("[media] Plugin resolve_episode_stream error: %s", ex)

    if not video_url and container_source:
        try:
            if getattr(container_source, 'runtime', '') == 'seanime':
                pref_srv = server if (server and server != "auto") else None
                container_sources = await container_source.get_episode_sources(
                    episodeUrl,
                    preferred_server=pref_srv,
                )
            else:
                container_sources = await container_source.get_episode_sources(episodeUrl)
        except (VerificationRequired, APIProblem):
            raise
        except Exception as e:
            logger.warning("[media] Error getting episode sources from container: %s", e)
            container_sources = []

        if container_sources:
            for idx, vs in enumerate(container_sources):
                srv_name = vs.get("server") if isinstance(vs, dict) else getattr(vs, "server", None)
                q_name = vs.get("quality") if isinstance(vs, dict) else getattr(vs, "quality", None)
                if srv_name and str(srv_name) not in available_servers:
                    available_servers.append(str(srv_name))
                label = srv_name or q_name or f"Serveur {idx + 1}"
                v_url = vs.get("url") if isinstance(vs, dict) else getattr(vs, "url", "")
                if label not in qualities_dict:
                    qualities_dict[label] = v_url
            if getattr(container_source, 'runtime', '') == 'seanime':
                for srv_name in getattr(container_source, 'episode_servers', []) or []:
                    if srv_name and str(srv_name) not in available_servers:
                        available_servers.append(str(srv_name))

            candidates = list(container_sources)
            from animelab.services.extensions.media import prioritize_candidates
            candidates = prioritize_candidates(candidates, server, quality)

            candidate_failures = []
            for cand in candidates:
                cand_url = cand.get("url") if isinstance(cand, dict) else getattr(cand, "url", "")
                cand_srv = cand.get("server") if isinstance(cand, dict) else getattr(cand, "server", "imported")
                cand_q = cand.get("quality") if isinstance(cand, dict) else getattr(cand, "quality", "HD")

                if not cand_url:
                    continue

                try:
                    if getattr(container_source, 'runtime', '') in ('android-apk', 'seanime'):
                        resolved = await container_source.resolve_candidate(cand)
                    else:
                        resolved = await download_manager.resolve_imported_video_stream(
                            cand_url, referer=episodeUrl, preferred_quality=quality or cand_q)
                    if resolved and resolved.get("videoUrl"):
                        if getattr(container_source, 'runtime', '') in ('android-apk', 'seanime'):
                            native_media = resolved
                        video_url = resolved["videoUrl"]
                        server_type = resolved.get("serverType") or cand_srv
                        selected_quality = resolved.get("selectedQuality") or cand_q or "HD"
                        if (
                            native_media is None
                            and resolved.get("audioTracks")
                            and "separate_audio" in (resolved.get("requirements") or ())
                        ):
                            from animelab.services.extensions.media import extension_media
                            v_headers = dict(resolved.get("headers") or {})
                            video_url = extension_media.issue(video_url, v_headers)
                            first_audio = next(
                                (t for t in resolved["audioTracks"] if isinstance(t, dict) and t.get("url")),
                                None,
                            )
                            if first_audio is not None:
                                a_headers = {**v_headers, **dict(first_audio.get("headers") or {})}
                                audio_stream_url = extension_media.issue(first_audio["url"], a_headers)
                        break
                except VerificationRequired:
                    raise
                except APIProblem as ex:
                    candidate_failures.append(ex)
                except Exception as ex:
                    logger.debug("[media] Error resolving candidate %s: %s", cand_url, ex)
            if not video_url and candidate_failures:
                raise candidate_failures[0]

    if not video_url and episodeUrl and getattr(container_source, 'runtime', '') not in ('android-apk', 'seanime'):
        try:
            ref = (getattr(container_source, "base_url", "") or "").rstrip("/") + "/" if getattr(container_source, "base_url", "") else episodeUrl
            resolved = await download_manager.resolve_imported_video_stream(
                episodeUrl,
                referer=ref,
                preferred_quality=quality,
            )
            if resolved and resolved.get("videoUrl"):
                video_url = resolved["videoUrl"]
                server_type = resolved.get("serverType") or (container_source.name if container_source else "imported")
                selected_quality = resolved.get("selectedQuality") or "HD"
                if resolved.get("audioTracks") and "separate_audio" in (resolved.get("requirements") or ()):
                    from animelab.services.extensions.media import extension_media
                    v_headers = dict(resolved.get("headers") or {})
                    video_url = extension_media.issue(video_url, v_headers)
                    first_audio = next(
                        (t for t in resolved["audioTracks"] if isinstance(t, dict) and t.get("url")),
                        None,
                    )
                    if first_audio is not None:
                        a_headers = {**v_headers, **dict(first_audio.get("headers") or {})}
                        audio_stream_url = extension_media.issue(first_audio["url"], a_headers)
        except VerificationRequired:
            raise
        except Exception as ex:
            logger.debug("[media] Generic resolve error: %s", ex)

    if not video_url:
        logger.warning("No direct video stream found for remote episode: %s", episodeUrl)
        return JSONResponse(
            status_code=404,
            content={
                "success": False,
                "error": "Impossible de trouver un flux vidéo direct sur les serveurs d'hébergement.",
                "isDownloaded": False,
                "sourceType": "remote",
                "serverType": server_type,
            }
        )

    is_hls = bool(
        video_url
        and (
            ".m3u8" in video_url.lower()
            or stream_is_hls_hint
        )
    )

    if native_media:
        from animelab.services.extensions.media import extension_media
        if native_media.get('unsupportedArguments'):
            raise HTTPException(422, 'Cette vidéo exige des options de lecteur non prises en charge.')
        if urllib.parse.urlsplit(video_url).path.lower().endswith('.mpd'):
            raise HTTPException(422, 'La lecture DASH avec en-têtes APK exige un lecteur compatible.')
        if native_media.get('audioTracks'):
            raise HTTPException(422, 'La lecture de pistes audio APK séparées n’est pas encore prise en charge.')
        video_url = extension_media.issue(video_url, native_media['headers'])
        tracks = [{'kind':'captions', 'label':track['label'], 'srclang':track['lang'],
                   'src':extension_media.issue(track['url'], {**native_media['headers'], **track['headers']}, kind='subtitle'),
                   'default':index==0} for index, track in enumerate(native_media['subtitles'])]
        qualities_dict = {}
    elif video_url and (".m3u8" in video_url.lower()) and (
        extractor_registry.is_cdn_url(video_url) or bool(extractor_registry.get_stream_headers_for_url(video_url))
    ):
        video_url = f"/api/media/hls-proxy/playlist.m3u8?url={urllib.parse.quote(video_url)}"
    elif (
        video_url
        and video_url.startswith("http")
        and not video_url.lower().endswith(".m3u8")
        and ".m3u8" not in video_url.lower()
    ):
        video_url = f"/api/media/stream-proxy?url={urllib.parse.quote(video_url)}&server={urllib.parse.quote(server_type or 'imported')}"

    payload: Dict[str, Any] = {
        "success": True,
        "isDownloaded": False,
        "isHls": is_hls,
        "sourceType": "remote",
        "streamUrl": video_url,
        "serverType": server_type,
        "selectedQuality": selected_quality,
        "qualities": qualities_dict,
        "title": f"{animeName} - Épisode {episodeNumber}",
        "subtitles": tracks,
    }
    if audio_stream_url:
        payload["audioStreamUrl"] = audio_stream_url
    if available_servers:
        payload["availableServers"] = available_servers
    return payload

@router.api_route("/api/media/stream/{task_id}", methods=["GET", "HEAD"])
async def stream_video(
    task_id: str,
    request: Request,
    range: Optional[str] = Header(None),
    audioTrack: Optional[int] = Query(None, ge=0),
):
    task = _resolve_local_media_record(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Vidéo introuvable")

    safe_disk = True
    if task.savePath:
        file_path = Path(task.savePath)
        safe_disk = is_safe_path(file_path, _task_allowed_roots(task))
        if safe_disk and file_path.is_file():
            target_path = file_path
            selected_audio = audioTrack if isinstance(audioTrack, int) else None
            if selected_audio is not None:
                probed = await asyncio.to_thread(_probe_local_media_tracks, file_path)
                audio_list = probed.get("audioTracks") or []
                if selected_audio >= len(audio_list):
                    raise HTTPException(status_code=404, detail="Piste audio introuvable")
                if len(audio_list) > 1 or selected_audio > 0 or file_path.suffix.lower() == ".mkv":
                    selected_codec = str(audio_list[selected_audio].get("codec") or "")
                    target_path = await asyncio.to_thread(
                        _remux_local_audio_track, file_path, selected_audio, selected_codec
                    )

            file_size = target_path.stat().st_size
            content_type = mimetypes.guess_type(target_path.name)[0] or "application/octet-stream"

            def iter_full():
                with open(target_path, "rb") as f:
                    while chunk := f.read(65536):
                        yield chunk

            def iter_range(start: int, content_length: int):
                with open(target_path, "rb") as f:
                    f.seek(start)
                    remaining = content_length
                    chunk_size = 65536
                    while remaining > 0:
                        data = f.read(min(chunk_size, remaining))
                        if not data:
                            break
                        remaining -= len(data)
                        yield data

            return _serve_byte_stream(
                request=request,
                range_header=range,
                file_size=file_size,
                content_type=content_type,
                iter_full=iter_full,
                iter_range=iter_range,
            )

    # Fallback Android : lecture directe depuis le stockage partagé MediaStore / SAF
    export_uris = _exported_android_uris(task)
    if export_uris and platform_events.read_exported_copy_handler is not None:
        uri = export_uris[0]
        exported_size = platform_events.exported_copy_size(uri)
        if exported_size is not None and exported_size > 0:
            selected_audio = audioTrack if isinstance(audioTrack, int) else None
            if selected_audio is not None:
                media_target = _local_task_media_target(task)
                if media_target is not None:
                    probed = await asyncio.to_thread(_probe_local_media_tracks, media_target)
                    audio_list = probed.get("audioTracks") or []
                    if selected_audio >= len(audio_list):
                        raise HTTPException(status_code=404, detail="Piste audio introuvable")
                    if len(audio_list) > 1 or selected_audio > 0 or (media_target.get("container") == "mkv"):
                        selected_codec = str(audio_list[selected_audio].get("codec") or "")
                        remuxed = await asyncio.to_thread(
                            _remux_local_audio_track, media_target, selected_audio, selected_codec
                        )
                        remux_size = remuxed.stat().st_size
                        remux_type = mimetypes.guess_type(remuxed.name)[0] or "video/mp4"

                        def iter_remux_full():
                            with open(remuxed, "rb") as f:
                                while chunk := f.read(65536):
                                    yield chunk

                        def iter_remux_range(start: int, content_length: int):
                            with open(remuxed, "rb") as f:
                                f.seek(start)
                                remaining = content_length
                                while remaining > 0:
                                    data = f.read(min(65536, remaining))
                                    if not data:
                                        break
                                    remaining -= len(data)
                                    yield data

                        return _serve_byte_stream(
                            request=request,
                            range_header=range,
                            file_size=remux_size,
                            content_type=remux_type,
                            iter_full=iter_remux_full,
                            iter_range=iter_remux_range,
                        )
            total_export_size = exported_size
            name_hint = getattr(task, "fileName", None) or task.savePath or ""
            content_type = mimetypes.guess_type(name_hint)[0] or "application/octet-stream"
            return _serve_byte_stream(
                request=request,
                range_header=range,
                file_size=total_export_size,
                content_type=content_type,
                iter_full=lambda: _read_exported_bytes(uri, 0, total_export_size),
                iter_range=lambda start, length: _read_exported_bytes(uri, start, length),
            )

    if task.savePath and not safe_disk:
        logger.warning("Path Traversal blocked on streaming: %s", task.savePath)
        raise HTTPException(status_code=403, detail="Accès refusé : fichier hors du répertoire autorisé")

    raise HTTPException(status_code=404, detail="Fichier vidéo introuvable sur le disque")


@router.get("/api/media/stream/{task_id}/embedded-subtitle/{stream_idx}")
async def stream_embedded_subtitle(task_id: str, stream_idx: int):
    task = _resolve_local_media_record(task_id)
    if not task or stream_idx < 0:
        raise HTTPException(status_code=404, detail="Sous-titre embarqué introuvable")
    media_target = _local_task_media_target(task)
    if media_target is None:
        raise HTTPException(status_code=404, detail="Fichier vidéo local introuvable")
    probed = await asyncio.to_thread(_probe_local_media_tracks, media_target)
    valid_indices = {s["streamIndex"] for s in probed.get("embeddedSubtitles") or []}
    if stream_idx not in valid_indices:
        raise HTTPException(status_code=404, detail="Piste de sous-titres embarquée invalide")
    vtt_bytes = await asyncio.to_thread(_extract_embedded_subtitle_vtt, media_target, stream_idx)
    return Response(
        content=vtt_bytes,
        media_type="text/vtt; charset=utf-8",
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.get("/api/media/tracks/{task_id}")
async def get_local_media_tracks(task_id: str):
    """Return embedded audio tracks, container type, and subtitles (sidecar + embedded) for a local task."""
    task = _resolve_local_media_record(task_id)
    if not task:
        return {"container": "", "audioTracks": [], "subtitles": [], "chapters": []}
    subtitles = await get_subtitles_list(task_id)
    media_target = _local_task_media_target(task)
    probed = await asyncio.to_thread(_probe_local_media_tracks, media_target) if media_target else {
        "container": "",
        "audioTracks": [],
        "embeddedSubtitles": [],
        "chapters": [],
    }
    audio_tracks = [
        {
            **track,
            "src": f"/api/media/stream/{task_id}?audioTrack={track['index']}",
        }
        for track in probed.get("audioTracks") or []
    ]
    return {
        "container": probed.get("container") or "",
        "audioTracks": audio_tracks,
        "subtitles": subtitles,
        "chapters": _annotate_media_chapters(probed.get("chapters")),
    }


def _pretty_codec_name(raw: str) -> str:
    code = (raw or "").strip().lower()
    mapping = {
        "h264": "H.264 (AVC)",
        "avc1": "H.264 (AVC)",
        "hevc": "HEVC (H.265)",
        "h265": "HEVC (H.265)",
        "av1": "AV1",
        "vp9": "VP9",
        "vp8": "VP8",
        "mpeg4": "MPEG-4",
        "aac": "AAC",
        "opus": "Opus",
        "flac": "FLAC",
        "ac3": "AC-3",
        "eac3": "E-AC-3",
        "dts": "DTS",
        "mp3": "MP3",
        "vorbis": "Vorbis",
    }
    return mapping.get(code, code.upper() if code else "")


@router.get("/api/media/info/{task_id}")
async def get_local_media_info(task_id: str, request: Request):
    """Return technical & storage details for a local/downloaded video (name, path, date, size, codecs, resolution)."""
    from datetime import datetime, timezone
    from animelab.security.policy import anonymize_path

    task = await asyncio.to_thread(_resolve_local_media_record, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Média local introuvable")

    local_client = is_local(request)
    disk_path = _local_task_file_path(task)
    export_uris = _exported_android_uris(task)

    file_name = str(getattr(task, "fileName", "") or "")
    location = ""
    size_bytes: Optional[int] = None
    created_at: Optional[str] = None
    modified_at: Optional[str] = None

    if disk_path is not None:
        try:
            resolved = disk_path.resolve()
            st = resolved.stat()
            file_name = file_name or resolved.name
            if local_client:
                location = str(resolved)
            else:
                try:
                    location = str(resolved.relative_to(Path(settings.DOWNLOAD_DIR).resolve()))
                except ValueError:
                    location = anonymize_path(str(resolved))
                    if location == str(resolved):
                        location = f"{resolved.parent.name}/{resolved.name}" if resolved.parent.name else resolved.name
            size_bytes = int(st.st_size)
            birth = getattr(st, "st_birthtime", None)
            created_ts = float(birth) if isinstance(birth, (int, float)) and birth > 0 else float(min(st.st_ctime, st.st_mtime))
            created_at = datetime.fromtimestamp(created_ts, tz=timezone.utc).isoformat()
            modified_at = datetime.fromtimestamp(float(st.st_mtime), tz=timezone.utc).isoformat()
        except OSError:
            pass
    elif export_uris:
        uri = export_uris[0]
        meta = await asyncio.to_thread(platform_events.exported_copy_metadata, uri)
        if isinstance(meta, dict) and meta:
            if meta.get("fileName"):
                file_name = str(meta["fileName"])
            if meta.get("location"):
                loc_str = str(meta["location"])
                location = loc_str if local_client else anonymize_path(loc_str)
            raw_size = meta.get("sizeBytes")
            if isinstance(raw_size, (int, float)) and raw_size >= 0:
                size_bytes = int(raw_size)
            raw_mod_ms = meta.get("lastModifiedMs")
            if isinstance(raw_mod_ms, (int, float)) and raw_mod_ms > 0:
                iso = datetime.fromtimestamp(float(raw_mod_ms) / 1000.0, tz=timezone.utc).isoformat()
                created_at = iso
                modified_at = iso
        if size_bytes is None:
            fallback_size = await asyncio.to_thread(platform_events.exported_copy_size, uri)
            if fallback_size is not None and fallback_size >= 0:
                size_bytes = int(fallback_size)
        if not location:
            dest = str(getattr(task, "exportDestination", "") or "").strip()
            location = f"{dest}/{file_name}" if dest and file_name else (dest or uri)

    if not created_at:
        task_created = getattr(task, "completedAt", None) or getattr(task, "createdAt", None)
        if task_created is not None:
            created_at = task_created.isoformat() if hasattr(task_created, "isoformat") else str(task_created)

    media_target = _local_task_media_target(task)
    probed = (
        await asyncio.to_thread(_probe_local_media_tracks, media_target)
        if media_target is not None
        else {}
    )
    subtitles = await get_subtitles_list(task_id)

    video_meta = probed.get("video") if isinstance(probed.get("video"), dict) else {}
    audio_tracks = probed.get("audioTracks") if isinstance(probed.get("audioTracks"), list) else []
    primary_audio = next((a for a in audio_tracks if a.get("default")), audio_tracks[0] if audio_tracks else {})

    width = int(video_meta.get("width") or 0) or None
    height = int(video_meta.get("height") or 0) or None
    resolution = f"{width}×{height}" if width and height else ""
    duration_sec = probed.get("durationSeconds") or getattr(task, "videoDuration", None)
    container = str(probed.get("container") or (Path(file_name).suffix.lstrip(".") if file_name else "")).upper()

    return {
        "success": True,
        "taskId": str(task_id),
        "fileName": file_name or Path(location).name or str(task_id),
        "location": location,
        "sizeBytes": size_bytes,
        "createdAt": created_at,
        "modifiedAt": modified_at,
        "container": container,
        "durationSeconds": float(duration_sec) if isinstance(duration_sec, (int, float)) and duration_sec > 0 else None,
        "width": width,
        "height": height,
        "resolution": resolution,
        "fps": video_meta.get("fps"),
        "videoCodec": _pretty_codec_name(str(video_meta.get("codec") or "")),
        "pixelFormat": str(video_meta.get("pixelFormat") or ""),
        "audioCodec": _pretty_codec_name(str(primary_audio.get("codec") or "")),
        "audioChannels": int(primary_audio.get("channels") or 0) or None,
        "audioTracksCount": len(audio_tracks),
        "subtitleTracksCount": len(subtitles),
        "overallBitrate": probed.get("overallBitrate"),
    }


@router.get("/api/media/subtitles/{task_id}")
async def get_subtitles_list(task_id: str):
    task = _resolve_local_media_record(task_id)
    if not task:
        return []

    paths = parse_subtitle_paths(getattr(task, "savePathSubtitle", None))
    sidecar_exports = _exported_android_uris(task)[1:]
    result = []
    if paths or sidecar_exports:
        video_stem = (
            Path(task.savePath).stem
            if getattr(task, "savePath", None)
            else (Path(task.fileName).stem if getattr(task, "fileName", None) else "")
        )
        try:
            media_payload = json.loads(getattr(task, "mediaJson", "{}") or "{}")
        except (TypeError, ValueError):
            media_payload = {}
        metadata = {
            item["path"]: item
            for item in media_payload.get("outputState", {}).get("sidecarTracks", [])
            if isinstance(item, dict) and "path" in item
        }

        total_slots = max(len(paths), len(sidecar_exports))
        for idx in range(total_slots):
            raw_path = paths[idx] if idx < len(paths) else ""
            sf = Path(raw_path) if raw_path else None
            disk_ok = sf is not None and is_safe_path(sf, _task_allowed_roots(task)) and sf.is_file()
            export_ok = (
                not disk_ok
                and idx < len(sidecar_exports)
                and platform_events.exported_copy_exists(sidecar_exports[idx]) is True
            )
            if not disk_ok and not export_ok:
                continue

            lbl = sf.name.replace(video_stem, "").strip(".") if sf is not None else ""
            track = metadata.get(str(sf), {}) if sf is not None else {}
            if not track and idx < len(sidecar_exports):
                track = metadata.get(sidecar_exports[idx], {})
            if not lbl:
                lbl = track.get("label") or f"Sous-titres {idx + 1}"
            lbl = track.get("label") or lbl
            lang = track.get("lang") or ("fr" if "fr" in lbl.lower() else "und")
            result.append({
                "label": lbl,
                "srclang": lang,
                "src": f"/api/media/subtitle/{task_id}/{idx}",
                "default": bool(track.get("default")) or (len(result) == 0 and idx == 0 and not paths),
            })

    # Append embedded text subtitle tracks from local or SAF-exported MKV/MP4 files (extracted to WebVTT on demand)
    media_target = _local_task_media_target(task)
    if media_target is not None:
        probed = await asyncio.to_thread(_probe_local_media_tracks, media_target)
        for sub in probed.get("embeddedSubtitles") or []:
            result.append({
                "kind": "captions",
                "label": sub["label"],
                "srclang": sub["srclang"],
                "codec": sub["codec"],
                "embedded": True,
                "forced": bool(sub.get("forced")),
                "default": bool(sub.get("default")) and not any(r.get("default") for r in result),
                "src": f"/api/media/stream/{task_id}/embedded-subtitle/{sub['streamIndex']}",
            })

    return result


@router.get("/api/media/subtitle/{task_id}")
async def stream_subtitle_default(task_id: str):
    return await stream_subtitle_at_index(task_id, 0)


@router.get("/api/media/subtitle/{task_id}/{index}")
async def stream_subtitle_at_index(task_id: str, index: int):
    task = _resolve_local_media_record(task_id)
    if not task or index < 0:
        raise HTTPException(status_code=404, detail="Sous-titres introuvables")

    paths = parse_subtitle_paths(getattr(task, "savePathSubtitle", None))
    sidecar_exports = _exported_android_uris(task)[1:]
    if index >= max(len(paths), len(sidecar_exports)):
        raise HTTPException(status_code=404, detail="Index de sous-titre invalide")

    safe_sub = True
    if index < len(paths):
        file_path = Path(paths[index])
        safe_sub = is_safe_path(file_path, _task_allowed_roots(task))
        if safe_sub and file_path.is_file():
            return FileResponse(path=file_path, media_type=_subtitle_content_type(file_path.suffix))

    if index < len(sidecar_exports) and platform_events.read_exported_copy_handler is not None:
        uri = sidecar_exports[index]
        sub_size = platform_events.exported_copy_size(uri)
        if sub_size is not None and sub_size > 0:
            raw_bytes = b"".join(_read_exported_bytes(uri, 0, min(sub_size, 10 * 1024 * 1024)))
            suffix = Path(paths[index]).suffix if index < len(paths) else Path(uri).suffix
            return Response(content=raw_bytes, media_type=_subtitle_content_type(suffix))

    if index < len(paths) and not safe_sub:
        logger.warning("Path Traversal blocked on subtitles: %s", paths[index])
        raise HTTPException(status_code=403, detail="Accès refusé : fichier de sous-titres hors du répertoire autorisé")

    raise HTTPException(status_code=404, detail="Fichier de sous-titres introuvable")

@router.get("/api/media/subtitle-proxy")
async def proxy_subtitle(url: str = Query(...)):
    """
    Proxy pour sous-titres distants avec en-têtes CORS universels pour HTML5 <track>.
    """
    if not url or not url.startswith("http"):
        raise HTTPException(status_code=400, detail="URL de sous-titre invalide")
    url = source_registry.normalize_url(url)
    await asyncio.to_thread(validate_media_url, url)
    if not await is_safe_url_async(url):
        logger.warning("SSRF blocked on subtitle-proxy: %s", url)
        raise HTTPException(status_code=400, detail="URL de sous-titre non autorisée")

    headers = extractor_registry.get_headers_for_url(url)
    try:
        async with _get_media_async_client(timeout=30.0) as client:
            resp = await client.get(url, headers=headers)
            if resp.status_code != 200:
                raise HTTPException(status_code=resp.status_code, detail="Sous-titres distants inaccessibles")
            content = resp.text
            if is_hls_playlist(content):
                content = await fetch_hls_webvtt(client, content, url, headers=headers)
            content_type = "text/vtt; charset=utf-8" if "WEBVTT" in content.upper() else "text/plain; charset=utf-8"
            return Response(
                content=content,
                media_type=content_type,
                headers={
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Allow-Methods": "GET, OPTIONS",
                    "Cache-Control": "public, max-age=86400",
                }
            )
    except HTTPException:
        raise
    except VerificationRequired:
        raise
    except Exception as e:
        logger.debug("Error in subtitle-proxy: %s", e)
        raise HTTPException(status_code=502, detail="Erreur lors de la récupération des sous-titres")


HLS_KEY_CACHE: Dict[str, bytes] = {}


def _hls_proxy_headers(url: str) -> Dict[str, str]:
    """Delegate HLS proxy headers to the active extractor/source plugin matching *url*."""
    return extractor_registry.get_stream_headers_for_url(url)

@router.api_route("/api/media/hls-proxy/playlist.m3u8", methods=["GET", "HEAD"])
async def hls_proxy_playlist(request: Request, url: str = Query(...)):
    """
    Proxy M3U8 pour Kwik / Owocdn :
    - Récupère la playlist avec impersonation TLS Chrome
    - Extrait et met en cache la clé AES-128
    - Retire la directive #EXT-X-KEY (le déchiffrement sera fait par segment.ts)
    - Réécrit les segments vers /api/media/hls-proxy/segment.ts
    """
    await asyncio.to_thread(validate_media_url, url)
    if request.method == "HEAD":
        return Response(content=b"", media_type="application/vnd.apple.mpegurl", headers={"Access-Control-Allow-Origin": "*"})

    if not url or not url.startswith("http"):
        raise HTTPException(status_code=400, detail="URL HLS invalide")
    if not await is_safe_url_async(url):
        logger.warning("SSRF blocked on hls-proxy/playlist: %s", url)
        raise HTTPException(status_code=400, detail="URL non autorisée")

    headers = _hls_proxy_headers(url)

    try:
        async with _get_media_async_client(timeout=20.0) as session:
            resp = await session.get(url, headers=headers, timeout=20.0)
            if resp.status_code != 200:
                raise HTTPException(status_code=resp.status_code, detail="Échec récupération playlist HLS")

            m3u8_text = resp.text
            key_url = ""
            m_key = re.search(r'#EXT-X-KEY:METHOD=AES-128,URI="([^"]+)"', m3u8_text)
            if m_key:
                key_url = urllib.parse.urljoin(url, m_key.group(1))
                await asyncio.to_thread(validate_media_url, key_url)
                if key_url not in HLS_KEY_CACHE:
                    r_k = await session.get(key_url, headers=headers, timeout=15.0)
                    if r_k.status_code == 200 and len(r_k.content) == 16:
                        HLS_KEY_CACHE[key_url] = r_k.content

            params = getattr(request, "query_params", {}) or {}
            ticket = valid_ticket_format(params.get("media_ticket"))
            ticket_param = f"&media_ticket={ticket}" if ticket else ""
            lines = []
            seq = 1
            for line in m3u8_text.splitlines():
                s = line.strip()
                if not s:
                    continue
                if s.startswith("#EXT-X-MEDIA-SEQUENCE"):
                    try:
                        seq = int(s.split(":")[-1])
                    except VerificationRequired:
                        raise
                    except Exception:
                        pass
                    lines.append(line)
                elif s.startswith("#EXT-X-KEY"):
                    # Omission : déchiffrement transparent assuré par le proxy
                    continue
                elif not s.startswith("#"):
                    from animelab.services.media.hls import resolve_hls_uri
                    seg_abs = resolve_hls_uri(url, s)
                    await asyncio.to_thread(validate_media_url, seg_abs)
                    if ".m3u8" in urllib.parse.urlparse(seg_abs).path.lower():
                        lines.append(f"/api/media/hls-proxy/playlist.m3u8?url={urllib.parse.quote(seg_abs)}{ticket_param}")
                    else:
                        key_param = f"&key={urllib.parse.quote(key_url)}" if key_url else ""
                        seg_proxy = f"/api/media/hls-proxy/segment.ts?url={urllib.parse.quote(seg_abs)}{key_param}&seq={seq}{ticket_param}"
                        lines.append(seg_proxy)
                        seq += 1
                else:
                    lines.append(line)

            data = "\n".join(lines).encode("utf-8")
            return Response(
                content=data,
                media_type="application/vnd.apple.mpegurl",
                headers={
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Allow-Methods": "GET, OPTIONS",
                    "Cache-Control": "no-cache",
                    "Content-Length": str(len(data)),
                }
            )
    except HTTPException:
        raise
    except VerificationRequired:
        raise
    except Exception as e:
        logger.error("Error in hls_proxy_playlist: %s", e)
        raise HTTPException(status_code=502, detail="Erreur proxying playlist HLS")


@router.api_route("/api/media/hls-proxy/segment.ts", methods=["GET", "HEAD"])
async def hls_proxy_segment(
    request: Request,
    url: str = Query(...),
    key: Optional[str] = Query(None),
    seq: int = Query(1),
):
    """
    Proxy pour les segments vidéo :
    - Télécharge les chunks .jpg chiffrés via curl_cffi Chrome
    - Déchiffre en AES-128-CBC
    - Retourne les octets propres MPEG-TS (video/MP2T)
    """
    await asyncio.to_thread(validate_media_url, url)
    if key:
        await asyncio.to_thread(validate_media_url, key)
    if request.method == "HEAD":
        return Response(
            content=b"",
            media_type="video/MP2T",
            headers={
                "Content-Length": "550000",
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS",
            }
        )

    if not url or not url.startswith("http"):
        raise HTTPException(status_code=400, detail="URL de segment invalide")
    if not await is_safe_url_async(url):
        logger.warning("SSRF blocked on hls-proxy/segment: %s", url)
        raise HTTPException(status_code=400, detail="URL non autorisée")

    headers = _hls_proxy_headers(url)

    try:
        # Session rapide sans surcoût d'impersonation (téléchargement 2x plus rapide sur les CDN)
        async with _get_media_async_client(timeout=120.0) as session:
            resp = await session.get(url, headers=headers, timeout=120.0)

            if resp.status_code != 200:
                raise HTTPException(status_code=resp.status_code, detail="Échec récupération segment")

            seg_bytes = resp.content

            if key:
                key_bytes = HLS_KEY_CACHE.get(key)
                if not key_bytes:
                    r_k = await session.get(key, headers=headers, timeout=15.0)
                    if r_k.status_code == 200 and len(r_k.content) == 16:
                        key_bytes = r_k.content
                        HLS_KEY_CACHE[key] = key_bytes

                if key_bytes and len(key_bytes) == 16:
                    from animelab.media.tools import decrypt_aes_cbc
                    iv = seq.to_bytes(16, "big")
                    seg_bytes = decrypt_aes_cbc(seg_bytes, key_bytes, iv)

            return Response(
                content=seg_bytes,
                media_type="video/MP2T",
                headers={
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Allow-Methods": "GET, OPTIONS",
                    "Content-Length": str(len(seg_bytes)),
                }
            )
    except HTTPException:
        raise
    except VerificationRequired:
        raise
    except Exception as e:
        logger.error("Error in hls_proxy_segment: %s", e)
        raise HTTPException(status_code=502, detail="Erreur proxying segment")


@router.api_route("/api/media/stream-proxy", methods=["GET", "HEAD", "OPTIONS"])
async def stream_proxy(
    request: Request,
    url: str = Query(...),
    server: Optional[str] = Query(None),
    referer: Optional[str] = Query(None),
    range: Optional[str] = Header(None),
):
    """
    Proxy universel de flux vidéo distant :
    - Injecte les en-têtes requis (Referer, User-Agent) via extractor_registry
    - Gère les requêtes HTTP Range pour le scrubbing / seeking fluide dans le lecteur
    - Évite les blocages CORS et 403 Forbidden des hébergeurs vidéo distants.
    """
    await asyncio.to_thread(validate_media_url, url)
    if request.method == "OPTIONS":
        return Response(
            status_code=200,
            headers={
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS",
                "Access-Control-Allow-Headers": "Range, Content-Range, Accept-Ranges, Content-Type",
                "Access-Control-Expose-Headers": "Content-Range, Content-Length, Accept-Ranges",
            },
        )

    if not url or not url.startswith("http"):
        raise HTTPException(status_code=400, detail="URL de flux vidéo invalide")

    if not await is_safe_url_async(url):
        logger.warning("SSRF blocked on stream-proxy: %s", url)
        raise HTTPException(status_code=400, detail="URL non autorisée ou non sécurisée")

    upstream_headers = extractor_registry.get_headers_for_url(url, server)
    if referer:
        upstream_headers["Referer"] = referer
    if range:
        upstream_headers["Range"] = range

    proxy = proxy_service.get_active_proxy()
    client = source_http.async_client(
        timeout=httpx.Timeout(connect=15.0, read=60.0, write=15.0, pool=60.0),
        follow_redirects=True,
        verify=settings.SSL_VERIFY,
        proxy=proxy,
        url_validator=validate_media_url,
        event_hooks={"request": [_validate_media_request]},
    )

    if request.method == "HEAD":
        try:
            head_resp = await client.head(url, headers=upstream_headers)
            if head_resp.status_code not in (200, 206):
                # Certains hébergeurs distants refusent HEAD -> repli Range: bytes=0-0
                head_resp = await client.get(url, headers={**upstream_headers, "Range": "bytes=0-0"})
        except HTTPException:
            raise
        except VerificationRequired:
            raise
        except Exception as e:
            logger.debug("[stream-proxy] HEAD failed for %s, trying GET range: %s", url, e)
            head_resp = await client.get(url, headers={**upstream_headers, "Range": "bytes=0-0"})
        finally:
            await client.aclose()

        resp_headers = {
            "Accept-Ranges": "bytes",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS",
            "Access-Control-Allow-Headers": "Range, Content-Range, Accept-Ranges, Content-Type",
            "Access-Control-Expose-Headers": "Content-Range, Content-Length, Accept-Ranges",
        }
        if "content-range" in head_resp.headers:
            resp_headers["Content-Range"] = head_resp.headers["content-range"]
        if "content-length" in head_resp.headers:
            resp_headers["Content-Length"] = head_resp.headers["content-length"]
        c_type = head_resp.headers.get("content-type") or "video/mp4"
        return Response(status_code=head_resp.status_code, headers=resp_headers, media_type=c_type)

    try:
        req = client.build_request("GET", url, headers=upstream_headers)
        upstream_resp = await client.send(req, stream=True)

        if upstream_resp.status_code not in (200, 206):
            status = upstream_resp.status_code
            await upstream_resp.aclose()
            await client.aclose()
            raise HTTPException(status_code=status, detail="Erreur du serveur d'hébergement vidéo")

        async def stream_generator():
            try:
                async for chunk in upstream_resp.aiter_bytes(chunk_size=65536):
                    yield chunk
            finally:
                await upstream_resp.aclose()
                await client.aclose()

        resp_headers = {
            "Accept-Ranges": "bytes",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS",
            "Access-Control-Allow-Headers": "Range, Content-Range, Accept-Ranges, Content-Type",
            "Access-Control-Expose-Headers": "Content-Range, Content-Length, Accept-Ranges",
        }
        if "content-range" in upstream_resp.headers:
            resp_headers["Content-Range"] = upstream_resp.headers["content-range"]
        if "content-length" in upstream_resp.headers:
            resp_headers["Content-Length"] = upstream_resp.headers["content-length"]
        c_type = upstream_resp.headers.get("content-type") or "video/mp4"

        return StreamingResponse(
            stream_generator(),
            status_code=upstream_resp.status_code,
            media_type=c_type,
            headers=resp_headers,
        )
    except HTTPException:
        await client.aclose()
        raise
    except VerificationRequired:
        raise
    except Exception as e:
        await client.aclose()
        logger.error("[stream-proxy] Error streaming %s: %s", url, e)
        raise HTTPException(status_code=502, detail="Erreur proxying flux vidéo")


class ExternalPlayerSettingsBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    preset: Literal[
        "none",
        "system",
        "mpv",
        "vlc",
        "celluloid",
        "smplayer",
        "totem",
        "haruna",
        "iina",
        "custom",
    ] = "none"
    customPath: str = Field(default="", max_length=4096)
    preferExternal: bool = False


class ExternalPlayerSubtitleInput(BaseModel):
    model_config = ConfigDict(extra="allow")
    src: str = Field(min_length=1, max_length=4096)
    label: str = Field(default="", max_length=200)
    srclang: str = Field(default="", max_length=32)


class ExternalPlayerLaunchBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    taskId: str | None = Field(default=None, max_length=64)
    streamUrl: str | None = Field(default=None, max_length=4096)
    isHls: bool = False
    title: str = Field(default="", max_length=300)
    subtitles: list[ExternalPlayerSubtitleInput] = Field(default_factory=list, max_length=16)


def _guess_video_mime(filename: str | None) -> str:
    if not filename:
        return "video/*"
    lower = filename.lower()
    if lower.endswith(".mkv"):
        return "video/x-matroska"
    if lower.endswith((".mp4", ".m4v")):
        return "video/mp4"
    if lower.endswith(".webm"):
        return "video/webm"
    guessed = mimetypes.guess_type(filename)[0]
    if guessed and guessed.startswith("video/"):
        return guessed
    return "video/*"


async def _resolve_remote_or_local_subtitles(
    subtitles: list[ExternalPlayerSubtitleInput],
    *,
    origin: str,
    is_android: bool,
) -> list[str]:
    resolved: list[str] = []
    for sub in subtitles:
        src = sub.src.strip()
        if not src:
            continue
        if src.startswith("/api/media/"):
            try:
                scope_kind, scope_value = validate_local_media_url(src, allow_subtitle=True)
            except ValueError:
                continue
            full = f"{origin}{src}"
            if is_android:
                ticket = external_media_tickets.issue(scope_kind, scope_value)
                full = append_media_ticket(full, ticket)
            resolved.append(full)
        elif src.startswith(("http://", "https://")):
            try:
                await asyncio.to_thread(validate_media_url, src)
                if await is_safe_url_async(src):
                    resolved.append(src)
            except ValueError:
                continue
        if is_android and resolved:
            break
    return resolved


@router.get("/api/media/external-player/settings")
async def get_external_player_settings(request: Request):
    return external_player.snapshot(
        client_local=is_local(request),
        is_android=bool(app_config.IS_ANDROID),
    )


@router.post("/api/media/external-player/settings")
async def save_external_player_settings(body: ExternalPlayerSettingsBody, request: Request):
    if not is_local(request):
        raise HTTPException(
            status_code=403,
            detail="Le lecteur externe ne peut être configuré que depuis cette machine",
        )
    try:
        return await asyncio.to_thread(
            external_player.save,
            body.model_dump(),
            is_android=bool(app_config.IS_ANDROID),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/media/external-player/launch")
async def launch_external_player(body: ExternalPlayerLaunchBody, request: Request):
    if not is_local(request):
        raise HTTPException(
            status_code=403,
            detail="Le lecteur externe ne peut être lancé que depuis cette machine",
        )

    is_android = bool(app_config.IS_ANDROID)
    effective_task_id = (body.taskId or "").strip() or extract_local_task_id(body.streamUrl)
    clean_title = sanitize_title(body.title)
    origin = local_loopback_origin(str(request.base_url), settings.PORT)

    if is_android:
        if effective_task_id:
            task = _resolve_local_media_record(effective_task_id)
            if not task:
                raise HTTPException(status_code=404, detail="Vidéo introuvable")
            title = clean_title or sanitize_title(f"{task.animeName} - Épisode {task.episodeNumber}")
            mime_type = _guess_video_mime(task.fileName or task.savePath)
            export_uris = _exported_android_uris(task)
            subtitle_uri: str | None = export_uris[1] if len(export_uris) > 1 else None
            if not subtitle_uri and task.savePathSubtitle:
                for p in parse_subtitle_paths(task.savePathSubtitle):
                    sf = Path(p)
                    if is_safe_path(sf, _task_allowed_roots(task)) and sf.is_file():
                        sub_ticket = external_media_tickets.issue("task", task.id)
                        subtitle_uri = f"{origin}/api/media/subtitle/{urllib.parse.quote(task.id, safe='')}/0?media_ticket={sub_ticket}"
                        break

            if export_uris and platform_events.exported_copy_exists(export_uris[0]) is not False:
                return {
                    "success": True,
                    "mode": "android_intent",
                    "player": "Android",
                    "targetKind": "file",
                    "androidIntent": {
                        "kind": "uri",
                        "target": export_uris[0],
                        "mimeType": mime_type,
                        "title": title,
                        "subtitleUri": subtitle_uri,
                    },
                }

            if not task.savePath:
                raise HTTPException(status_code=404, detail="Fichier vidéo introuvable")
            file_path = Path(task.savePath)
            if not is_safe_path(file_path, _task_allowed_roots(task)):
                raise HTTPException(status_code=403, detail="Accès refusé : fichier hors du répertoire autorisé")
            if not file_path.is_file():
                raise HTTPException(status_code=404, detail="Fichier vidéo introuvable sur le disque")
            return {
                "success": True,
                "mode": "android_intent",
                "player": "Android",
                "targetKind": "file",
                "androidIntent": {
                    "kind": "file",
                    "target": str(file_path.resolve()),
                    "mimeType": mime_type,
                    "title": title,
                    "subtitleUri": subtitle_uri,
                },
            }

        raw_url = (body.streamUrl or "").strip()
        if not raw_url:
            raise HTTPException(status_code=400, detail="Cible vidéo manquante.")
        if raw_url.startswith("/api/media/"):
            try:
                scope_kind, scope_value = validate_local_media_url(raw_url)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            ticket = external_media_tickets.issue(scope_kind, scope_value)
            target_url = append_media_ticket(f"{origin}{raw_url}", ticket)
        else:
            try:
                await asyncio.to_thread(validate_media_url, raw_url)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            if not await is_safe_url_async(raw_url):
                raise HTTPException(status_code=400, detail="URL média non autorisée ou non sécurisée")
            target_url = raw_url

        subs = await _resolve_remote_or_local_subtitles(body.subtitles, origin=origin, is_android=True)
        mime_type = (
            "application/vnd.apple.mpegurl"
            if (body.isHls or ".m3u8" in raw_url.lower())
            else "video/*"
        )
        return {
            "success": True,
            "mode": "android_intent",
            "player": "Android",
            "targetKind": "stream",
            "androidIntent": {
                "kind": "url",
                "target": target_url,
                "mimeType": mime_type,
                "title": clean_title,
                "subtitleUri": subs[0] if subs else None,
            },
        }

    # Desktop launch branch
    is_local_target = bool(effective_task_id)
    try:
        resolved_player = external_player.resolve_configured_executable(
            is_android=False,
            allow_auto_fallback=True,
            for_stream=not is_local_target,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if resolved_player is None:
        raise HTTPException(status_code=409, detail="Aucun lecteur externe n’est configuré.")
    player_label, exe_path = resolved_player

    if effective_task_id:
        task = _resolve_local_media_record(effective_task_id)
        if not task or not task.savePath:
            raise HTTPException(status_code=404, detail="Vidéo introuvable")
        file_path = Path(task.savePath)
        allowed_roots = _task_allowed_roots(task)
        if not is_safe_path(file_path, allowed_roots):
            raise HTTPException(status_code=403, detail="Accès refusé : fichier hors du répertoire autorisé")
        if not file_path.is_file():
            raise HTTPException(status_code=404, detail="Fichier vidéo introuvable sur le disque")
        local_subs = [
            str(Path(p).resolve())
            for p in parse_subtitle_paths(task.savePathSubtitle)
            if p and is_safe_path(Path(p), allowed_roots) and Path(p).is_file()
        ]
        title = clean_title or sanitize_title(f"{task.animeName} - Épisode {task.episodeNumber}")
        try:
            argv = build_player_command(
                exe_path, str(file_path.resolve()), title=title, subtitles=local_subs
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        await asyncio.to_thread(spawn_desktop_player, argv)
        return {
            "success": True,
            "mode": "desktop_process",
            "player": player_label,
            "targetKind": "file",
        }

    raw_url = (body.streamUrl or "").strip()
    if not raw_url:
        raise HTTPException(status_code=400, detail="Cible vidéo manquante.")
    if raw_url.startswith("/api/media/"):
        try:
            validate_local_media_url(raw_url)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        target_url = f"{origin}{raw_url}"
    else:
        try:
            await asyncio.to_thread(validate_media_url, raw_url)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if not await is_safe_url_async(raw_url):
            raise HTTPException(status_code=400, detail="URL média non autorisée ou non sécurisée")
        target_url = raw_url

    desktop_subs = await _resolve_remote_or_local_subtitles(
        body.subtitles, origin=origin, is_android=False
    )
    try:
        argv = build_player_command(exe_path, target_url, title=clean_title, subtitles=desktop_subs)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await asyncio.to_thread(spawn_desktop_player, argv)
    return {
        "success": True,
        "mode": "desktop_process",
        "player": player_label,
        "targetKind": "stream",
    }


class DeleteDownloadedEpisodeBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    taskId: str | None = Field(default=None, max_length=128)
    animeUrl: str = Field(default="", max_length=4096)
    animeName: str = Field(default="", max_length=500)
    episodeUrl: str = Field(default="", max_length=4096)
    episodeNumber: int | None = Field(default=None, ge=0)
    version: str = Field(default="", max_length=40)
    source: str = Field(default="", max_length=255)
    season: int | None = Field(default=None, ge=1)


def _prune_empty_download_dirs(candidate_dirs: set[Path], download_root: Path) -> None:
    try:
        resolved_root = download_root.resolve()
    except OSError:
        return
    ordered = sorted(candidate_dirs, key=lambda p: len(p.parts), reverse=True)
    for directory in ordered:
        cur = directory
        while cur != resolved_root and cur.parent != cur and is_safe_path(cur, [resolved_root]):
            try:
                cur.rmdir()
            except OSError:
                break
            cur = cur.parent


@router.post("/api/media/downloaded/delete")
async def delete_downloaded_episode(body: DeleteDownloadedEpisodeBody):
    """Delete local files, sidecar subtitles, DB tasks, and downloaded flag for one episode."""
    req_task_id = (body.taskId or "").strip()
    db_records: dict[str, Any] = {}
    local_entries: dict[str, Any] = {}

    if req_task_id:
        resolved = await asyncio.to_thread(_resolve_local_media_record, req_task_id)
        if resolved is not None:
            if req_task_id.startswith("local-"):
                local_entries[req_task_id] = resolved
            else:
                db_records[str(resolved.id)] = resolved

    eff_name = (body.animeName or "").strip()
    eff_url = (body.animeUrl or "").strip()
    eff_ep = body.episodeNumber
    eff_version = body.version or ""
    eff_ep_url = (body.episodeUrl or "").strip()
    eff_source = (body.source or "").strip()

    first_rec = next(iter(db_records.values()), None) or next(iter(local_entries.values()), None)
    if first_rec is not None:
        eff_name = eff_name or (getattr(first_rec, "animeName", "") or "").strip()
        eff_url = eff_url or (getattr(first_rec, "animeUrl", "") or "").strip()
        if eff_ep is None:
            eff_ep = getattr(first_rec, "episodeNumber", None)
        eff_version = eff_version or (getattr(first_rec, "version", "") or "")
        eff_source = eff_source or (getattr(first_rec, "source", "") or "")

    if eff_ep is not None and (eff_name or eff_url or eff_ep_url):
        matching_entities = await asyncio.to_thread(
            library_service.find_all_downloaded_episode_tasks,
            anime_name=eff_name,
            episode_number=eff_ep,
            version=eff_version,
            episode_url=eff_ep_url,
            anime_url=eff_url,
            source=eff_source,
        )
        for entity in matching_entities:
            tid = str(entity.id)
            if tid not in db_records:
                db_records[tid] = entity.to_task()

    extra_disk_files: list[Path] = []
    if eff_ep is not None and eff_name:
        extra_disk_files = await asyncio.to_thread(
            local_media.find_all_on_disk,
            anime_name=eff_name,
            episode_number=eff_ep,
            version=eff_version,
            season=body.season,
        )

    if not db_records and not local_entries and not extra_disk_files:
        raise HTTPException(status_code=404, detail="Épisode téléchargé introuvable")

    for tid in db_records:
        if download_manager._export_in_progress(tid):
            raise HTTPException(
                status_code=409,
                detail="Attendez la fin de l’export en cours avant de supprimer cet épisode",
            )

    all_records = [*db_records.values(), *local_entries.values()]
    for rec in all_records:
        save_path = getattr(rec, "savePath", None)
        if save_path and not is_safe_path(Path(save_path)):
            logger.warning("Path traversal blocked on downloaded delete: %s", save_path)
            raise HTTPException(
                status_code=403,
                detail="Accès refusé : fichier hors du répertoire autorisé",
            )

    download_root = Path(settings.DOWNLOAD_DIR).resolve()
    candidate_files: dict[Path, Path] = {}
    candidate_dirs: set[Path] = set()
    export_uris: list[str] = []

    def _add_file_target(raw_path: str | Path | None) -> None:
        if not raw_path:
            return
        try:
            p = Path(raw_path)
        except Exception:
            return
        if not is_safe_path(p):
            return
        try:
            resolved_p = p.resolve()
        except OSError:
            return
        candidate_files[resolved_p] = resolved_p

    for rec in all_records:
        for uri in _exported_android_uris(rec):
            if uri not in export_uris:
                export_uris.append(uri)
        save_path = getattr(rec, "savePath", None)
        if save_path:
            vp = Path(save_path)
            _add_file_target(vp)
            _add_file_target(f"{save_path}.part")
            _add_file_target(f"{save_path}.part.resume.json")
            _add_file_target(vp.with_suffix(".tmp.mp4"))
            if vp.parent.is_dir():
                for sc in discover_sidecar_subtitles(vp, download_root):
                    _add_file_target(sc)
        for sub_path in parse_subtitle_paths(getattr(rec, "savePathSubtitle", None)):
            _add_file_target(sub_path)
        try:
            media_payload = json.loads(getattr(rec, "mediaJson", "{}") or "{}")
            out_state = media_payload.get("outputState", {}) if isinstance(media_payload, dict) else {}
            if isinstance(out_state, dict):
                _add_file_target(out_state.get("source"))
                for sc in out_state.get("sidecars") or []:
                    _add_file_target(sc)
        except (TypeError, ValueError):
            pass

    for dp in extra_disk_files:
        _add_file_target(dp)
        if dp.parent.is_dir():
            for sc in discover_sidecar_subtitles(dp, download_root):
                _add_file_target(sc)

    deleted_files = 0
    for file_target in candidate_files.values():
        try:
            if file_target.is_file():
                file_target.unlink()
                deleted_files += 1
                candidate_dirs.add(file_target.parent)
        except OSError as exc:
            logger.warning("Unable to delete local media file %s: %s", file_target, exc)

    if candidate_dirs:
        await asyncio.to_thread(_prune_empty_download_dirs, candidate_dirs, download_root)

    for uri in export_uris:
        try:
            await asyncio.to_thread(platform_events.delete_exported_copy, uri)
        except Exception as exc:
            logger.debug("Unable to delete exported Android URI %s: %s", uri, exc)

    removed_task_ids: list[str] = []
    for tid in list(db_records):
        try:
            if await asyncio.to_thread(download_manager.remove_task, tid):
                removed_task_ids.append(tid)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    for lid in list(local_entries):
        if local_media.remove(lid) is not None:
            removed_task_ids.append(lid)

    if candidate_files:
        with local_media._lock:
            stale_ids = [
                eid
                for eid, entry in local_media._entries.items()
                if entry.savePath and Path(entry.savePath).resolve() in candidate_files
            ]
            for eid in stale_ids:
                local_media._entries.pop(eid, None)

    if eff_ep is not None and (eff_url or eff_name):
        await asyncio.to_thread(
            library_service.clear_downloaded,
            eff_url,
            eff_ep,
            eff_version,
            eff_name,
        )

    return {
        "success": True,
        "deletedFiles": deleted_files,
        "removedTaskIds": removed_task_ids,
    }


