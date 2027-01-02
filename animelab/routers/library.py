from animelab.api.contracts import ContractRoute
import asyncio
import logging
lazy import shutil
from pathlib import Path
from typing import Any, Optional
from pydantic import BaseModel, Field
from fastapi import APIRouter, Request, Query, HTTPException
from fastapi.responses import JSONResponse

from animelab.core.config import settings
lazy from animelab.services.library.service import library_service
lazy from animelab.security.policy import anonymize_path
lazy from animelab.core import platform_events

logger = logging.getLogger("animelab.router.library")
router = APIRouter(route_class=ContractRoute)
download_manager: Any = None


def _get_download_manager() -> Any:
    if download_manager is not None:
        return download_manager
    from animelab.services.downloads.manager import download_manager as default_manager

    return default_manager


class AutoDownloadRequest(BaseModel):
    url: str = Field(min_length=1, max_length=4096)
    autoDownload: Optional[bool] = None
    autoDownloadVersion: str = Field(default="", max_length=40)
    autoDownloadSubtitles: bool = False
    autoDownloadServer: Optional[str] = Field(default=None, max_length=100)
    autoDownloadQuality: Optional[str] = Field(default=None, max_length=100)


class FavoriteRequest(AutoDownloadRequest):
    title: str = ""
    imageUrl: str = ""
    source: str = ""


class BulkRemoveFavoritesRequest(BaseModel):
    urls: list[str] = Field(default_factory=list, max_length=500)
    deleteDiskFiles: bool = False


class BulkWatchedFavoritesRequest(BaseModel):
    urls: list[str] = Field(default_factory=list, max_length=500)
    watched: bool = True


class RestoreHiddenLocalRequest(BaseModel):
    urls: Optional[list[str]] = Field(default=None, max_length=500)


# -------------------------------------------------------------------------
# Favoris API
# -------------------------------------------------------------------------

@router.post("/api/favorites")
async def add_favorite(body: FavoriteRequest):
    if body.url.startswith("local://"):
        from animelab.services.library.local_scanner import unhide_local_series

        await asyncio.to_thread(unhide_local_series, [body.url])
    fav = library_service.add_favorite(body.url, body.title, body.imageUrl, body.source, body.autoDownloadVersion)
    options = body.model_dump(exclude_unset=True, include={"autoDownloadVersion", "autoDownloadSubtitles",
                                                         "autoDownloadServer", "autoDownloadQuality"})
    if body.autoDownload is not None or options:
        fav = library_service.update_auto_download(body.url,
            body.autoDownload if body.autoDownload is not None else fav.autoDownload, **options)
    return {"success": True, "id": fav.id, "message": "Favori ajouté", "favorite": fav.to_dict()}

@router.delete("/api/favorites")
async def remove_favorite(request: Request):
    body = await request.json()
    url = body.get("url")
    if url:
        library_service.remove_favorite(url)
        if isinstance(url, str) and url.startswith("local://"):
            from animelab.services.library.local_scanner import hide_local_series

            await asyncio.to_thread(hide_local_series, [url])
    return {"success": True}

@router.post("/api/favorites/bulk-remove")
async def bulk_remove_favorites(body: BulkRemoveFavoritesRequest):
    """Remove selected library entries. Never deletes disk files by default."""
    from animelab.security.policy import is_safe_path
    from animelab.services.library.local_scanner import hide_local_series
    from animelab.services.media.local import discover_sidecar_subtitles, local_media

    urls = list(dict.fromkeys(str(u).strip() for u in body.urls if isinstance(u, str) and str(u).strip()))
    if not urls:
        return {"success": True, "removedCount": 0, "deletedFilesCount": 0, "hiddenLocalUrls": []}

    removed_urls = await asyncio.to_thread(library_service.remove_favorites_bulk, urls)
    local_urls = [u for u in urls if u.startswith("local://")]
    if local_urls:
        await asyncio.to_thread(hide_local_series, local_urls)

    deleted_files_count = 0
    if body.deleteDiskFiles:
        # Strictly delete ONLY AnimeLab-downloaded files for non-local remote series; NEVER touch local watch folders
        dm = _get_download_manager()
        download_root = Path(settings.DOWNLOAD_DIR).resolve()
        for remote_url in [u for u in urls if not u.startswith("local://")]:
            tasks = await asyncio.to_thread(library_service.find_downloaded_tasks_for_anime, remote_url)
            for rec in tasks:
                if rec.savePath:
                    vp = Path(rec.savePath)
                    if is_safe_path(vp, [download_root]) and vp.is_file():
                        for sc in discover_sidecar_subtitles(vp, download_root):
                            scp = Path(sc)
                            if is_safe_path(scp, [download_root]) and scp.is_file():
                                try:
                                    scp.unlink()
                                    deleted_files_count += 1
                                except OSError:
                                    pass
                        try:
                            vp.unlink()
                            deleted_files_count += 1
                        except OSError:
                            pass
                try:
                    import json as _json

                    export_uris = _json.loads(getattr(rec, "exportUrisJson", "[]") or "[]")
                    if isinstance(export_uris, list):
                        for uri in export_uris:
                            if isinstance(uri, str) and uri.startswith("content://"):
                                if await asyncio.to_thread(platform_events.delete_exported_copy, uri):
                                    deleted_files_count += 1
                except Exception:
                    pass
                try:
                    await asyncio.to_thread(dm.remove_task, rec.id)
                except Exception:
                    pass
                library_service.clear_downloaded(
                    remote_url,
                    int(rec.episodeNumber or 0),
                    version=str(rec.version or ""),
                    anime_name=str(rec.animeName or ""),
                )
        with local_media._lock:
            stale = [
                eid
                for eid, entry in local_media._entries.items()
                if entry.animeUrl in urls and not entry.animeUrl.startswith("local://")
            ]
            for eid in stale:
                local_media._entries.pop(eid, None)

    return {
        "success": True,
        "removedCount": len(removed_urls),
        "deletedFilesCount": deleted_files_count,
        "hiddenLocalUrls": local_urls,
    }


@router.post("/api/favorites/bulk-watched")
async def bulk_mark_favorites_watched(body: BulkWatchedFavoritesRequest):
    """Mark all known episodes of the selected series as watched or unwatched."""
    res = await asyncio.to_thread(library_service.mark_series_watched_bulk, body.urls, body.watched)
    return {"success": True, **res}


@router.post("/api/favorites/cover")
async def upload_favorite_custom_cover(
    request: Request,
    url: str = Query(..., min_length=1, max_length=4096),
):
    """Upload a user-selected custom cover image for any library series (local or remote)."""
    from animelab.services.library.custom_covers import (
        MAX_CUSTOM_COVER_BYTES,
        save_custom_cover,
    )

    clean_url = (url or "").strip()
    if not clean_url:
        raise HTTPException(400, "Missing series URL.")
    chunks = bytearray()
    async for chunk in request.stream():
        chunks.extend(chunk)
        if len(chunks) > MAX_CUSTOM_COVER_BYTES:
            raise HTTPException(413, "Cover image exceeds the 10 MB limit.")
    raw = bytes(chunks)
    if not raw:
        raise HTTPException(400, "Missing cover image file.")
    try:
        result = await asyncio.to_thread(save_custom_cover, clean_url, raw)
        return {"success": True, **result}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.delete("/api/favorites/cover")
async def reset_favorite_custom_cover(url: str = Query(..., min_length=1, max_length=4096)):
    """Remove a user's custom cover image and restore the default cover."""
    from animelab.services.library.custom_covers import delete_custom_cover

    try:
        result = await asyncio.to_thread(delete_custom_cover, url)
        return {"success": True, **result}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/api/favorites/check")
async def check_favorite(url: str = Query(...)):
    return {"isFavorite": library_service.is_favorite(url)}

@router.get("/api/favorites")
async def get_favorites():
    from animelab.services.library.custom_covers import get_custom_cover_url
    from animelab.services.library.local_metadata import (
        has_pending_local_enrichment,
        register_enrichment_loop,
        schedule_local_enrichment,
    )
    from animelab.services.library.local_scanner import ensure_watch_folders_fresh

    register_enrichment_loop(asyncio.get_running_loop())
    rescanned = False
    try:
        fresh_res = await asyncio.to_thread(ensure_watch_folders_fresh)
        rescanned = bool(isinstance(fresh_res, dict) and fresh_res.get("rescanned"))
    except Exception as exc:
        logger.debug("Auto local watch refresh skipped: %s", exc)

    if rescanned or await asyncio.to_thread(has_pending_local_enrichment):
        schedule_local_enrichment()

    items = [f.to_dict() for f in library_service.get_all_favorites()]
    for item in items:
        custom_url = get_custom_cover_url(str(item.get("url") or ""))
        if custom_url:
            item["imageUrl"] = custom_url
            item["hasCustomCover"] = True
    return items

@router.patch("/api/favorites/auto-download")
async def toggle_auto_download(body: AutoDownloadRequest):
    current = library_service.get_favorite(body.url)
    if current is None:
        raise HTTPException(404, "Ajoutez cet animé à la bibliothèque avant d'activer le suivi.")
    options = body.model_dump(exclude_unset=True, exclude={"url", "autoDownload"})
    fav = library_service.update_auto_download(body.url,
        body.autoDownload if body.autoDownload is not None else current.autoDownload, **options)
    return {"success": True, "favorite": fav.to_dict()}

@router.delete("/api/favorites/all")
async def clear_all_favorites():
    from animelab.services.library.local_scanner import hide_local_series

    existing_local_urls = [
        f.url for f in library_service.get_all_favorites() if isinstance(f.url, str) and f.url.startswith("local://")
    ]
    library_service.remove_all_favorites()
    if existing_local_urls:
        await asyncio.to_thread(hide_local_series, existing_local_urls)
    return {"success": True, "message": "Bibliothèque vidée"}

# -------------------------------------------------------------------------
# Progression API
# -------------------------------------------------------------------------

@router.post("/api/progress/watched")
async def mark_watched(request: Request):
    body = await request.json()
    anime_url = body.get("animeUrl")
    anime_name = body.get("animeName", "")
    ep_num = int(body.get("episodeNumber", 0))
    version = body.get("version", "")
    watched = body.get("watched", True)
    if not isinstance(watched, bool):
        return JSONResponse(status_code=400, content={"error": "watched doit être un booléen"})
    if anime_url:
        library_service.mark_as_watched(anime_url, anime_name, ep_num, version, watched=watched)
    return {"success": True}

@router.get("/api/progress")
async def get_progress(animeUrl: str = Query(...)):
    return [p.to_dict() for p in library_service.get_progress_for_anime(animeUrl)]

@router.get("/api/progress/downloaded")
async def get_downloaded_set(animeUrl: str = Query(...)):
    return list(library_service.get_downloaded_episodes_set(animeUrl))

# -------------------------------------------------------------------------
# Historique API
# -------------------------------------------------------------------------

@router.get("/api/history")
async def get_history(animeName: Optional[str] = Query(None)):
    return library_service.get_enriched_history(anime_name=animeName)

@router.delete("/api/history/{task_id}")
async def delete_history_entry(task_id: str):
    if task_id.startswith("watch:"):
        try:
            pb_id = int(task_id.split(":", 1)[1])
        except ValueError:
            return JSONResponse(status_code=400, content={"error": "Entrée introuvable"})
        if library_service.delete_playback_history_entry(pb_id):
            return {"success": True}
        return JSONResponse(status_code=400, content={"error": "Entrée introuvable"})
    dm = _get_download_manager()
    try:
        success = dm.remove_task(task_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if success:
        return {"success": True}
    return JSONResponse(status_code=400, content={"error": "Entrée introuvable"})

@router.delete("/api/history")
async def clear_history(
    status: Optional[str] = Query(None),
    animeName: Optional[str] = Query(None)
):
    dm = _get_download_manager()
    clearable = (
        library_service.get_clearable_history(status=status, anime_name=animeName)
        if platform_events.completed_handler is not None
        else []
    )
    library_service.clear_history(status=status, anime_name=animeName)
    dm.clear_history_tasks(status=status, anime_name=animeName)
    for entity in clearable:
        task = entity.to_task()
        try:
            dm.media_pipeline.output_processor.cleanup(task)
        except OSError:
            pass
        dm.purge_private_task_artifacts(task)
    return {"success": True, "message": "Historique nettoyé"}

# -------------------------------------------------------------------------
# Système & Stockage API
# -------------------------------------------------------------------------

@router.get("/api/system/storage")
async def get_system_storage():
    download_dir = Path(settings.DOWNLOAD_DIR)
    try:
        download_dir.mkdir(parents=True, exist_ok=True)
        total, used, free = shutil.disk_usage(download_dir)
        percent = round((used / total) * 100, 1) if total > 0 else 0
        return {
            "totalBytes": total,
            "usedBytes": used,
            "freeBytes": free,
            "usedPercent": percent,
            "downloadDir": anonymize_path(str(download_dir)),
            "native": await asyncio.to_thread(platform_events.storage_status),
        }
    except Exception as e:
        logger.error("Error reading disk usage: %s", e)
        return {
            "totalBytes": None,
            "usedBytes": None,
            "freeBytes": None,
            "usedPercent": None,
            "downloadDir": anonymize_path(str(download_dir)),
            "error": str(e),
            "native": await asyncio.to_thread(platform_events.storage_status),
        }


@router.get("/api/system/android/storage")
async def android_storage_status():
    status = await asyncio.to_thread(platform_events.storage_status)
    if isinstance(status, dict) and status.get("android"):
        dm = _get_download_manager()
        summary = await asyncio.to_thread(dm.android_private_storage_summary)
        return {**status, **summary}
    return status


@router.post("/api/system/android/storage/cleanup")
async def android_storage_cleanup():
    if platform_events.completed_handler is None:
        raise HTTPException(404, "Android storage cleanup is unavailable")
    dm = _get_download_manager()
    result = await asyncio.to_thread(dm.cleanup_android_private_storage)
    storage = await android_storage_status()
    return {"success": True, **result, "storage": storage}


@router.post("/api/system/android/storage")
async def android_storage_action(request: Request):
    body = await request.json()
    if not isinstance(body, dict):
        raise HTTPException(400, "Invalid permission request")
    action = body.get("action")
    if not isinstance(action, str) or action not in {"choose_directory", "use_downloads", "notifications", "app_settings", "open_downloads", "install_apps", "battery"}:
        raise HTTPException(400, "Unknown permission action")
    if platform_events.storage_action_handler is None:
        raise HTTPException(404, "Android storage controls are unavailable")
    try:
        return await asyncio.to_thread(platform_events.storage_action_handler, action)
    except Exception as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/api/system/android/export")
async def android_export_download(request: Request):
    if platform_events.completed_handler is None:
        raise HTTPException(404, "Android export is unavailable")
    body = await request.json()
    if not isinstance(body, dict):
        raise HTTPException(400, "Invalid export request")
    task_id = body.get("taskId")
    if not isinstance(task_id, str) or len(task_id) > 36:
        raise HTTPException(400, "Invalid download ID")
    from animelab.models.download_task import DownloadStatus
    dm = _get_download_manager()
    task = dm.get_task(task_id)
    if task is None:
        raise HTTPException(404, "Download not found")
    if task.status != DownloadStatus.COMPLETED:
        raise HTTPException(409, "Complete and verify the download before exporting it")
    try:
        result = await dm.export_task(task, manual=True)
    except Exception as exc:
        return JSONResponse(status_code=409, content={"success": False, "code": "export_failed",
            "error": str(exc), "task": task.to_dict()})
    return {"success": True, **result, "task": task.to_dict()}

@router.post("/api/watchdog/check")
async def trigger_watchdog_check():
    try:
        from animelab.services.library.watchdog import watchdog_service
        new_count = await watchdog_service.check_new_episodes()
        return {"success": True, "newEpisodes": new_count}
    except Exception as e:
        logger.error("Error running manual watchdog check: %s", e)
        return JSONResponse(status_code=500, content={"success": False, "error": str(e)})


# -------------------------------------------------------------------------
# Portable Full-State Backup & .tachibk Migration API (#46)
# -------------------------------------------------------------------------

@router.get("/api/system/backup/export")
async def export_portable_backup() -> Any:
    from datetime import datetime, timezone
    import json
    from fastapi.responses import Response
    from animelab.services.app.backup import export_full_backup

    document = await asyncio.to_thread(export_full_backup)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    body = json.dumps(document, ensure_ascii=False, indent=2).encode("utf-8")
    return Response(
        content=body,
        media_type="application/json; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="animelab-backup-{stamp}.json"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/api/system/backup/import")
async def import_portable_backup(
    request: Request,
    mode: str = Query("merge"),
) -> dict[str, Any]:
    from animelab.services.app.backup import MAX_RAW_BACKUP_BYTES, import_full_backup

    content_type = (request.headers.get("content-type") or "").lower()
    if "multipart/form-data" in content_type:
        form = await request.form()
        upload = form.get("file")
        if upload is None or not hasattr(upload, "read"):
            raise HTTPException(400, "Missing backup file upload.")
        raw = await upload.read(MAX_RAW_BACKUP_BYTES + 1)
    else:
        chunks = bytearray()
        async for chunk in request.stream():
            chunks.extend(chunk)
            if len(chunks) > MAX_RAW_BACKUP_BYTES:
                raise HTTPException(413, "Backup file exceeds the 32 MB limit.")
        raw = bytes(chunks)

    if len(raw) > MAX_RAW_BACKUP_BYTES:
        raise HTTPException(413, "Backup file exceeds the 32 MB limit.")

    try:
        return await asyncio.to_thread(import_full_backup, raw, mode=mode)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


# -------------------------------------------------------------------------
# Local Video Folder / NAS Watch Folders API (#77)
# -------------------------------------------------------------------------

class LocalWatchFolderRequest(BaseModel):
    path: str = Field(min_length=1, max_length=4096)
    label: str = Field(default="", max_length=120)


@router.get("/api/system/local-folders")
async def list_local_watch_folders(request: Request) -> dict[str, Any]:
    from animelab.security.request_origin import is_local
    from animelab.services.library.local_scanner import list_hidden_local_series, list_watch_folders

    local_client = is_local(request)
    folders = await asyncio.to_thread(list_watch_folders, include_raw_paths=local_client)
    hidden = await asyncio.to_thread(list_hidden_local_series)
    return {
        "success": True,
        "editable": local_client,
        "folders": folders,
        "hiddenCount": len(hidden),
    }


@router.post("/api/system/local-folders/restore-hidden")
async def restore_hidden_local_watch_series(
    request: Request,
    body: Optional[RestoreHiddenLocalRequest] = None,
) -> dict[str, Any]:
    from animelab.security.request_origin import is_local
    from animelab.services.library.local_scanner import scan_watch_folders, unhide_local_series

    if not is_local(request):
        raise HTTPException(403, "Local watch folders can only be configured from the host machine.")
    urls = body.urls if body and body.urls else None
    remaining = await asyncio.to_thread(unhide_local_series, urls)
    scan_res = await asyncio.to_thread(scan_watch_folders)
    return {"success": True, "remainingHiddenCount": len(remaining), "scan": scan_res}


@router.post("/api/system/local-folders")
async def register_local_watch_folder(
    request: Request,
    body: LocalWatchFolderRequest,
) -> dict[str, Any]:
    from animelab.security.request_origin import is_local
    from animelab.services.library.local_metadata import schedule_local_enrichment
    from animelab.services.library.local_scanner import add_watch_folder

    if not is_local(request):
        raise HTTPException(403, "Local watch folders can only be configured from the host machine.")
    try:
        result = await asyncio.to_thread(add_watch_folder, body.path, body.label)
        enrichment_started = schedule_local_enrichment()
        return {"success": True, "enrichmentStarted": enrichment_started, **result}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.delete("/api/system/local-folders/{folder_id}")
async def unregister_local_watch_folder(
    request: Request,
    folder_id: str,
) -> dict[str, Any]:
    from animelab.security.request_origin import is_local
    from animelab.services.library.local_scanner import remove_watch_folder

    if not is_local(request):
        raise HTTPException(403, "Local watch folders can only be configured from the host machine.")
    try:
        result = await asyncio.to_thread(remove_watch_folder, folder_id)
        return {"success": True, **result}
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/api/system/local-folders/scan")
async def trigger_local_watch_folders_scan(request: Request) -> dict[str, Any]:
    from animelab.security.request_origin import is_local
    from animelab.services.library.local_metadata import schedule_local_enrichment
    from animelab.services.library.local_scanner import scan_watch_folders

    if not is_local(request):
        raise HTTPException(403, "Local folder scans can only be triggered from the host machine.")
    result = await asyncio.to_thread(scan_watch_folders)
    enrichment_started = schedule_local_enrichment()
    return {**result, "enrichmentStarted": enrichment_started}


@router.get("/api/system/local-folders/browse")
async def browse_local_watch_directories(
    request: Request,
    path: str = Query(""),
) -> dict[str, Any]:
    from animelab.security.request_origin import is_local
    from animelab.services.library.local_scanner import browse_local_directories

    if not is_local(request):
        raise HTTPException(403, "Local filesystem browsing is only available on the host machine.")
    try:
        data = await asyncio.to_thread(browse_local_directories, path)
        return {"success": True, **data}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


class LocalMetadataEnrichRequest(BaseModel):
    seriesUrl: Optional[str] = Field(default=None, max_length=512)
    force: bool = False


class LocalMetadataOverrideRequest(BaseModel):
    seriesUrl: str = Field(min_length=8, max_length=512)
    action: str = Field(default="apply", max_length=24)
    candidate: Optional[dict[str, Any]] = None


class MetadataSettingsUpdateRequest(BaseModel):
    enabled: Optional[bool] = None
    tmdbApiKey: Optional[str] = Field(default=None, max_length=128)
    preferredLanguage: Optional[str] = Field(default=None, max_length=24)
    antiSpoiler: Optional[bool] = None


@router.get("/api/system/metadata-settings")
async def get_metadata_settings() -> dict[str, Any]:
    from animelab.services.metadata.store import read_metadata_settings

    return {"success": True, **read_metadata_settings(include_secret=False)}


@router.put("/api/system/metadata-settings")
async def put_metadata_settings(body: MetadataSettingsUpdateRequest) -> dict[str, Any]:
    from animelab.services.metadata.store import update_metadata_settings

    patch = body.model_dump(exclude_unset=True)
    updated = await asyncio.to_thread(update_metadata_settings, patch)
    return {"success": True, **updated}


@router.post("/api/system/local-folders/enrich")
async def trigger_local_metadata_enrichment(
    body: Optional[LocalMetadataEnrichRequest] = None,
) -> dict[str, Any]:
    from animelab.services.library.local_metadata import (
        get_enrichment_status,
        schedule_local_enrichment,
    )

    urls = [body.seriesUrl] if body and body.seriesUrl else None
    force = bool(body.force) if body else False
    started = schedule_local_enrichment(series_urls=urls, force=force)
    return {"success": True, "started": started, "status": get_enrichment_status()}


@router.get("/api/system/local-folders/enrich/status")
async def local_metadata_enrichment_status() -> dict[str, Any]:
    from animelab.services.library.local_metadata import get_enrichment_status

    return {"success": True, **get_enrichment_status()}


@router.get("/api/system/local-metadata/search")
async def search_local_metadata(
    q: str = Query(..., min_length=1, max_length=200),
    season: int = Query(1, ge=1, le=50),
) -> dict[str, Any]:
    from animelab.services.library.local_metadata import search_metadata_candidates

    candidates = await search_metadata_candidates(q, season=season)
    return {"success": True, "results": candidates}


@router.put("/api/system/local-metadata")
async def override_local_metadata(body: LocalMetadataOverrideRequest) -> dict[str, Any]:
    from animelab.services.library.local_metadata import apply_manual_local_metadata
    from animelab.services.library.local_scanner import get_local_series_detail

    if body.action not in {"apply", "reset", "auto"}:
        raise HTTPException(400, "Unsupported metadata action.")
    try:
        meta = await apply_manual_local_metadata(
            body.seriesUrl,
            action=body.action,
            candidate=body.candidate,
        )
        detail = await asyncio.to_thread(get_local_series_detail, body.seriesUrl)
        return {"success": True, "metadata": meta, "detail": detail}
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
