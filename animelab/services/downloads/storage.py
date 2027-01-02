"""Filename normalization, destination conflict checks, and Android private storage cleanup."""
from __future__ import annotations

import errno
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import stat
import time
from typing import Dict, List, Optional, Tuple

from animelab.core import platform_events
from animelab.core.environment import getenv
from animelab.errors import DownloadFolderNotWritable
from animelab.models.download_task import DownloadStatus, DownloadTask, ExportStatus
from animelab.security.policy import anonymize_path, is_safe_path
from animelab.services.downloads.stages.state import transition
from animelab.services.library.service import library_service

logger = logging.getLogger("animelab.download_manager")

VIDEO_EXTENSIONS = {".mp4", ".mkv", ".webm", ".avi", ".mov", ".ts", ".m4v", ".flv"}
WRITE_REFUSED = (errno.EACCES, errno.EPERM, errno.EROFS)


def make_download_folder(download_dir: str, folder: Path) -> None:
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        if exc.errno not in WRITE_REFUSED:
            raise
        _log_refused_write(download_dir, folder, exc)
        raise DownloadFolderNotWritable(download_dir) from None


def _log_refused_write(download_dir: str, folder: Path, exc: OSError) -> None:
    reason = errno.errorcode[exc.errno]
    if getenv("ANIMELAB_SHARED_WORKER") == "1":
        logger.warning("Download folder not writable: %s (%s)", reason, exc.strerror)
        return
    # The closest existing folder is the one whose owner or mode refused the write.
    existing, details = folder, "unavailable"
    try:
        while not existing.exists() and existing != existing.parent:
            existing = existing.parent
        info = existing.stat()
        details = f"owner_uid={info.st_uid} mode={stat.S_IMODE(info.st_mode):o}"
        if hasattr(os, "getuid"):
            details += f" process_uid={os.getuid()}"
    except OSError:
        pass
    logger.warning(
        "Download folder not writable: %s (%s) download_dir=%s target=%s checked=%s %s",
        reason, exc.strerror, anonymize_path(download_dir), anonymize_path(str(folder)),
        anonymize_path(str(existing)), details,
    )


def sanitize_file_name(name: str) -> str:
    if not name:
        return "download"
    clean = name.replace("\0", "")
    clean = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", clean)
    clean = re.sub(r"\.{2,}", "_", clean)
    clean = re.sub(r"\s+", " ", clean).strip(" .")
    return clean or "download"


def split_media_filename(name: str) -> Tuple[str, str]:
    clean = sanitize_file_name(name)
    raw_ext = Path(clean).suffix
    if raw_ext.lower() in VIDEO_EXTENSIONS:
        return clean[: -len(raw_ext)], raw_ext
    return clean, ".mp4"


def extract_season_number(text: str, url: str = "") -> Optional[int]:
    combined = f"{text} {url}"
    match = (
        re.search(r"(?i)\bS(\d{1,2})E\d+", combined)
        or re.search(r"(?i)(?:saison|season)[\s\-_]*(\d+)", combined)
        or re.search(r"(?:^|[\s\-_/])(\d{1,2})x(\d{1,4})(?:$|[\s\-_/])", url)
    )
    if not match:
        return None
    val = int(match.group(1))
    return val if val > 0 else None


def version_suffix(version: str) -> str:
    clean = sanitize_file_name(version) if version else ""
    return f" [{clean}]" if clean else ""


def versioned_filename(name: str, version: str) -> str:
    suffix = version_suffix(version)
    stem, ext = split_media_filename(name)
    if suffix and not stem.endswith(suffix):
        return f"{stem}{suffix}{ext}"
    return f"{stem}{ext}"


def pause_destination_conflict(manager, task: DownloadTask) -> None:
    task.paused = True
    transition(task, DownloadStatus.PAUSED)
    task.speed = 0
    task.error = "Plusieurs liens partagent ce fichier. Relancez la version souhaitée depuis la fiche animé."
    library_service.save_task(task)
    manager.broadcast_update(task)


def has_destination_conflict(manager, task: DownloadTask) -> bool:
    return bool(
        task.savePath
        and any(
            other.id != task.id
            and other.savePath == task.savePath
            and other.status != DownloadStatus.CANCELLED
            and (other.downloadPageUrl or other.fileUrl) != (task.downloadPageUrl or task.fileUrl)
            for other in manager.tasks.values()
        )
    )


def path_claimed_by_other(
    manager,
    path_str: str,
    url: str,
    reserved_paths: Optional[Dict[str, str]] = None,
) -> bool:
    if reserved_paths and path_str in reserved_paths and reserved_paths[path_str] != url:
        return True
    return any(
        other.savePath == path_str
        and other.status != DownloadStatus.CANCELLED
        and (other.downloadPageUrl or other.fileUrl) != url
        for other in manager.tasks.values()
    )


def active_episode_task(manager, url: str, source: str, version: str):
    active = {
        DownloadStatus.PENDING,
        DownloadStatus.DOWNLOADING,
        DownloadStatus.SCHEDULED,
        DownloadStatus.PAUSED,
        DownloadStatus.RETRYING,
        DownloadStatus.MUXING,
        DownloadStatus.VERIFICATION_REQUIRED,
    }
    return next(
        (
            task
            for task in manager.tasks.values()
            if task.status in active
            and task.downloadPageUrl == url
            and task.source == source
            and task.version == version
            and not (task.status == DownloadStatus.PAUSED and manager._has_destination_conflict(task))
        ),
        None,
    )


def cancel_conflicted_paused_tasks(manager, url: str, source: str) -> None:
    if not url:
        return
    for task in list(manager.tasks.values()):
        if (
            task.status == DownloadStatus.PAUSED
            and task.downloadPageUrl == url
            and task.source == source
            and manager._has_destination_conflict(task)
        ):
            task.cancelled = True
            task.paused = False
            transition(task, DownloadStatus.CANCELLED)
            task.speed = 0
            library_service.save_task(task)
            manager.broadcast_update(task)


def ensure_unique_save_path(
    manager,
    anime_dir: Path,
    final_file_name: str,
    url: str,
    reserved_paths: Optional[Dict[str, str]] = None,
    season: Optional[int] = None,
) -> Tuple[str, str]:
    candidate_name = final_file_name
    candidate_path = str(anime_dir / candidate_name)
    if not manager._path_claimed_by_other(candidate_path, url, reserved_paths):
        return candidate_name, candidate_path

    stem, ext = manager._split_media_filename(final_file_name)
    version_match = re.search(r"(\s+\[[^\[\]]+\])$", stem)
    base_stem = stem[: version_match.start()] if version_match else stem
    version_tag = version_match.group(1) if version_match else ""

    if season is not None and not re.search(rf"(?i)\bS0*{season}\b", base_stem):
        season_name = f"{base_stem} S{season:02d}{version_tag}{ext}"
        season_path = str(anime_dir / season_name)
        if not manager._path_claimed_by_other(season_path, url, reserved_paths):
            return season_name, season_path

    index = 2
    while True:
        alt_name = f"{base_stem} ({index}){version_tag}{ext}"
        alt_path = str(anime_dir / alt_name)
        if not manager._path_claimed_by_other(alt_path, url, reserved_paths):
            return alt_name, alt_path
        index += 1


def check_existing_file(
    manager,
    anime_name: str,
    file_name: str,
    episode_number: int,
    version: str = "",
) -> Optional[Path]:
    if not anime_name or not file_name:
        return None

    file_name = manager._versioned_filename(file_name, version)
    clean_anime = manager.sanitize_file_name(anime_name)
    if manager.plex_organization:
        season = manager._extract_season_number(file_name) or 1
        anime_dir = Path(manager.download_dir) / clean_anime / f"Season {season:02d}"
        _, ext = manager._split_media_filename(file_name)
        final_name = f"{clean_anime} - S{season:02d}E{episode_number:02d}{manager._version_suffix(version)}{ext}"
    else:
        anime_dir = Path(manager.download_dir) / clean_anime
        final_name = manager.sanitize_file_name(file_name)

    exact_file = anime_dir / final_name
    if exact_file.exists():
        return exact_file

    base_name = re.sub(r"\.(mp4|mkv|avi)$", "", final_name)
    for ext in (".mp4", ".mkv", ".avi"):
        alt = anime_dir / f"{base_name}{ext}"
        if alt.exists():
            return alt

    return None


def prune_empty_download_parents(download_dir: str, file_path: Path) -> None:
    try:
        root = Path(download_dir).resolve()
        parent = file_path.resolve().parent
        while parent != root and is_safe_path(parent, [root]):
            if any(parent.iterdir()):
                break
            parent.rmdir()
            parent = parent.parent
    except OSError:
        pass


def release_private_paths(manager, raw_paths) -> tuple[int, int]:
    removed = 0
    freed = 0
    for raw in dict.fromkeys(str(p) for p in raw_paths if p):
        path = Path(raw)
        if not is_safe_path(path, [manager.download_dir]):
            continue
        try:
            if path.is_file() or path.is_symlink():
                size = path.stat().st_size if not path.is_symlink() else 0
                path.unlink(missing_ok=True)
                manager._prune_empty_download_parents(path)
                removed += 1
                freed += size
        except OSError:
            pass
    return (removed, freed)


def anime_subtitles_dir(video_path: Path) -> Path:
    """Return `<anime_dir>/subtitles` for a video file (handles optional `Season XX` subfolder)."""
    parent = video_path.parent
    if re.match(r"(?i)^(?:season|saison)\s*0*\d{1,2}$", parent.name):
        anime_dir = parent.parent
    else:
        anime_dir = parent
    return anime_dir / "subtitles"


def numbered_subtitle_filename(
    task: DownloadTask,
    lang: str,
    ext: str,
    *,
    video_path: Optional[Path] = None,
    track_index: int = 0,
    total_same_lang: int = 1,
) -> str:
    """Build a deterministic episode-numbered subtitle filename for `<anime_dir>/subtitles/`."""
    from animelab.services.subtitles.service import subtitle_language

    clean_ext = ext if ext.startswith(".") else f".{ext}"
    if clean_ext.lower() not in {".srt", ".vtt", ".ass", ".ssa", ".ttml"}:
        clean_ext = ".srt"
    clean_anime = sanitize_file_name(task.animeName or "")
    if not clean_anime and video_path is not None:
        clean_anime = sanitize_file_name(video_path.stem)
    ep_num = int(getattr(task, "episodeNumber", 0) or 0)
    season = extract_season_number(
        f"{task.fileName or ''} {video_path.parent.name if video_path is not None else ''}",
        task.animeUrl or "",
    )
    if season is not None and ep_num > 0:
        ep_tag = f"S{season:02d}E{ep_num:02d}"
    elif ep_num > 0:
        ep_tag = f"Episode {ep_num:02d}"
    else:
        ep_tag = sanitize_file_name(video_path.stem) if video_path is not None else "Episode 01"
    ver_tag = version_suffix(getattr(task, "version", "") or "")
    lang_code = subtitle_language(lang or "und")
    dup_tag = f".{track_index + 1}" if total_same_lang > 1 else ""
    prefix = f"{clean_anime} - {ep_tag}" if clean_anime and clean_anime != ep_tag else ep_tag
    return sanitize_file_name(f"{prefix}{ver_tag}.{lang_code}{dup_tag}") + clean_ext


def publish_task_subtitles_folder(
    task: DownloadTask,
    tracks_with_paths: List[Tuple[Path, str]],
    download_dir: str,
    *,
    video_path: Optional[Path] = None,
) -> List[Path]:
    """Copy available episode subtitles into `<anime_dir>/subtitles/` numbered by episode.

    Creates the `subtitles/` directory ONLY when at least one valid non-empty
    subtitle file is available. Never creates empty folders.
    """
    valid_items: List[Tuple[Path, str]] = []
    for raw_path, lang in tracks_with_paths:
        p = Path(raw_path)
        try:
            if p.is_file() and p.stat().st_size > 0:
                valid_items.append((p, lang or "und"))
        except OSError:
            continue
    if not valid_items:
        return []

    vpath = video_path or (Path(task.savePath) if task.savePath else None)
    if vpath is None:
        return []
    sub_dir = anime_subtitles_dir(vpath)
    if not is_safe_path(sub_dir, [download_dir]):
        return []
    sub_dir.mkdir(parents=True, exist_ok=True)

    from animelab.services.subtitles.service import subtitle_language

    lang_counts: Dict[str, int] = {}
    for _, lang in valid_items:
        code = subtitle_language(lang)
        lang_counts[code] = lang_counts.get(code, 0) + 1

    lang_seen: Dict[str, int] = {}
    published: List[Path] = []
    for src_path, lang in valid_items:
        code = subtitle_language(lang)
        idx = lang_seen.get(code, 0)
        lang_seen[code] = idx + 1
        out_name = numbered_subtitle_filename(
            task,
            code,
            src_path.suffix or ".srt",
            video_path=vpath,
            track_index=idx,
            total_same_lang=lang_counts[code],
        )
        dest = sub_dir / out_name
        if not is_safe_path(dest, [sub_dir]):
            continue
        if src_path.resolve() == dest.resolve():
            published.append(dest)
            continue
        tmp = dest.with_name(f".{dest.name}.tmp")
        try:
            tmp.write_bytes(src_path.read_bytes())
            tmp.replace(dest)
            published.append(dest)
        finally:
            tmp.unlink(missing_ok=True)

    if published:
        try:
            info = json.loads(task.mediaJson or "{}")
            if not isinstance(info, dict):
                info = {}
        except (TypeError, ValueError):
            info = {}
        existing_list = [str(x) for x in (info.get("subtitleFolderFiles") or []) if isinstance(x, str)]
        merged = list(dict.fromkeys([*existing_list, *(str(p) for p in published)]))
        info["subtitleFolderFiles"] = merged
        task.mediaJson = json.dumps(info)
    return published


def task_private_media_paths(download_dir: str, task: DownloadTask) -> List[Path]:
    candidates: List[str] = []
    try:
        candidates.extend(platform_events.export_paths(task))
    except Exception:
        pass
    if task.savePath:
        candidates.append(task.savePath)
        candidates.append(task.savePath + ".part")
        candidates.append(task.savePath + ".part.resume.json")
        candidates.append(str(Path(task.savePath).with_suffix(".tmp.mp4")))
    if task.savePathSubtitle:
        try:
            parsed = json.loads(task.savePathSubtitle)
            candidates.extend(parsed if isinstance(parsed, list) else [str(parsed)])
        except (ValueError, TypeError):
            candidates.append(task.savePathSubtitle)
    if task.subtitlesJson:
        try:
            for track in json.loads(task.subtitlesJson):
                if isinstance(track, dict) and track.get("path"):
                    candidates.append(str(track["path"]))
        except (ValueError, TypeError):
            pass
    paths: List[Path] = []
    for raw in dict.fromkeys(candidates):
        p = Path(raw)
        if is_safe_path(p, [download_dir]):
            paths.append(p)
    return paths


def task_workspace_dirs(manager, task: DownloadTask) -> List[Path]:
    dirs: List[Path] = []
    if task.savePath:
        out_p = Path(task.savePath)
        seg_d = out_p.parent / f".{out_p.stem}_segments"
        if is_safe_path(seg_d, [manager.download_dir]):
            dirs.append(seg_d)
    try:
        out_state = manager.media_pipeline.output_processor.state(task)
        src = out_state.get("source") or task.savePath
        if src:
            key = hashlib.sha256(task.id.encode()).hexdigest()[:20]
            ws = Path(src).parent / (".animelab-media-" + key)
            if is_safe_path(ws, [manager.download_dir]):
                dirs.append(ws)
    except Exception:
        pass
    return dirs


def classify_android_private_storage(manager):
    root = Path(manager.download_dir)
    protected_files: set[Path] = set()
    protected_dirs: set[Path] = set()
    exported_tasks: list[tuple[DownloadTask, list[Path]]] = []
    seen_ids: set[str] = set()
    all_tasks: list[DownloadTask] = []
    for tid in list(manager.task_order):
        t = manager.tasks.get(tid)
        if t is not None:
            seen_ids.add(t.id)
            all_tasks.append(t)
    for entity in library_service.get_all_tasks_snapshot():
        if entity.id not in seen_ids:
            seen_ids.add(entity.id)
            all_tasks.append(entity.to_task())
    active_statuses = {
        DownloadStatus.PENDING,
        DownloadStatus.SCHEDULED,
        DownloadStatus.DOWNLOADING,
        DownloadStatus.RETRYING,
        DownloadStatus.PAUSED,
        DownloadStatus.VERIFICATION_REQUIRED,
        DownloadStatus.MUXING,
    }
    pending_export_statuses = {ExportStatus.PENDING, ExportStatus.EXPORTING, ExportStatus.EXPORT_FAILED}
    for task in all_tasks:
        task_paths = manager._task_private_media_paths(task)
        is_protected = (
            task.status in active_statuses
            or (task.status == DownloadStatus.COMPLETED and task.exportStatus in pending_export_statuses)
        )
        if is_protected:
            for p in task_paths:
                try:
                    protected_files.add(p.resolve())
                except OSError:
                    pass
            for d in manager._task_workspace_dirs(task):
                try:
                    protected_dirs.add(d.resolve())
                except OSError:
                    pass
        elif task.status == DownloadStatus.COMPLETED and task.exportStatus == ExportStatus.EXPORTED:
            exported_tasks.append((task, task_paths))
    exported_path_set: set[Path] = set()
    for _, paths in exported_tasks:
        for p in paths:
            try:
                resolved = p.resolve()
                if resolved not in protected_files:
                    exported_path_set.add(resolved)
            except OSError:
                pass
    download_bytes = 0
    exported_bytes = 0
    exported_count = 0
    orphan_files: list[Path] = []
    orphan_bytes = 0
    if root.is_dir():
        for entry in root.rglob("*"):
            try:
                if entry.is_symlink() or not entry.is_file():
                    continue
                size = entry.stat().st_size
                download_bytes += size
                resolved = entry.resolve()
                if resolved in protected_files or any(d == resolved or d in resolved.parents for d in protected_dirs):
                    continue
                if resolved in exported_path_set:
                    exported_count += 1
                    exported_bytes += size
                else:
                    orphan_files.append(entry)
                    orphan_bytes += size
            except OSError:
                pass
    return {
        "download_bytes": download_bytes,
        "exported_bytes": exported_bytes,
        "exported_count": exported_count,
        "orphan_files": orphan_files,
        "orphan_bytes": orphan_bytes,
        "exported_tasks": exported_tasks,
        "protected_files": protected_files,
        "protected_dirs": protected_dirs,
    }


def android_private_storage_summary(manager) -> Dict[str, int]:
    from animelab.services.extensions import android as android_extensions
    from animelab.services.extensions.service import extension_service

    info = manager._classify_android_private_storage()
    active_hashes = extension_service._active_staged_hashes(android_extensions.staged_operations_sync())
    apk_count, apk_bytes = extension_service.staged_apk_storage_summary(active_hashes)
    reclaimable = info["exported_bytes"] + info["orphan_bytes"] + apk_bytes
    return {
        "privateStorageBytes": info["download_bytes"] + apk_bytes,
        "reclaimableBytes": reclaimable,
        "exportedPrivateCount": info["exported_count"],
        "orphanedPrivateCount": len(info["orphan_files"]),
        "stagedApkCount": apk_count,
        "stagedApkBytes": apk_bytes,
    }


def cleanup_android_private_storage(
    manager,
    *,
    exported_only_if_missing_uri_fn=None,
    min_orphan_age_seconds: float = 0.0,
) -> Dict[str, int]:
    if platform_events.completed_handler is None:
        return {"removedFiles": 0, "freedBytes": 0}
    from animelab.services.extensions import android as android_extensions
    from animelab.services.extensions.service import extension_service

    info = manager._classify_android_private_storage()
    protected_files = info["protected_files"]
    protected_dirs = info["protected_dirs"]
    to_delete: list[Path] = []
    for task, paths in info["exported_tasks"]:
        should_clean = True
        if exported_only_if_missing_uri_fn is not None:
            try:
                uris = [u for u in json.loads(task.exportUrisJson or "[]") if isinstance(u, str) and u]
            except (ValueError, TypeError):
                uris = []
            # Clean automatically on startup only if none of the shared copies exist anymore.
            should_clean = bool(uris) and all(not exported_only_if_missing_uri_fn(u) for u in uris)
        if should_clean:
            for p in paths:
                try:
                    resolved = p.resolve()
                    if resolved not in protected_files and not any(d in resolved.parents for d in protected_dirs):
                        to_delete.append(p)
                except OSError:
                    pass
    now = time.time()
    for entry in info["orphan_files"]:
        try:
            if min_orphan_age_seconds > 0.0:
                age = max(0.0, now - entry.stat().st_mtime)
                if age < min_orphan_age_seconds:
                    continue
            to_delete.append(entry)
        except OSError:
            pass
    removed, freed = manager._release_private_paths(to_delete)
    ops = android_extensions.staged_operations_sync()
    apk_removed, apk_freed = extension_service.prune_staged_apks(ops, min_age_seconds=60.0)
    return {"removedFiles": removed + apk_removed, "freedBytes": freed + apk_freed}
