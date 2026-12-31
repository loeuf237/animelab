"""Read-only local video folder / NAS scanner (#77).

Discovers existing .mp4/.mkv/.webm collections from operator-registered local
folders without ever moving, renaming, or modifying source files. Exposes
scanned series under the distinct ``local`` source with deterministic IDs
playable directly through AnimeLab's local media streaming endpoints.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
from typing import Any

from animelab.db.sqlite_conn import sqlite_connection
from animelab.models.auto_download import episode_version
from animelab.security.policy import anonymize_path, is_safe_path
from animelab.services.media.local import (
    LocalMediaEntry,
    discover_sidecar_subtitles,
    local_media,
)

WATCH_FOLDERS_PREF_KEY = "local_watch_folders"
SCAN_INDEX_PREF_KEY = "local_scan_index"

VIDEO_EXTENSIONS = frozenset({".mp4", ".mkv", ".webm", ".avi", ".mov", ".m4v"})
MAX_SCAN_DEPTH = 4
MAX_SCANNED_FILES = 10_000
MAX_WATCH_FOLDERS = 32

_SEASON_DIR_RE = re.compile(r"(?i)^(?:season|saison|s)[\s._-]*0*(\d{1,2})$")
_SXE_RE = re.compile(r"(?i)\bS0*(\d{1,2})[\s._-]*E0*(\d{1,4})(?!\d)")
_X_EP_RE = re.compile(r"(?i)\b(\d{1,2})x0*(\d{1,4})(?!\d)")
_EP_KEYWORD_RE = re.compile(r"(?i)\b(?:episode|épisode|ep|e)[\s._-]*0*(\d{1,4})(?!\d)")
_DASH_EP_RE = re.compile(r"(?:^|[\s._])[-–—][\s._]*0*(\d{1,4})(?:v\d)?(?:\b|[\s._\[\(]|$)")
_LEADING_NUM_RE = re.compile(r"^0*(\d{1,4})(?:v\d)?(?:[\s._-]+|$)")
_TRAILING_NUM_RE = re.compile(r"[\s._-]+0*(\d{1,4})(?:v\d)?$")

_BRACKET_TAG_RE = re.compile(r"\[[^\]]*\]|\([^)]*\)")
_VERSION_TOKEN_RE = re.compile(r"(?i)\b(VOSTFR|VF|VFF|VFQ|VO|MULTI|DUAL[\s._-]?AUDIO|DUB|SUB)\b")
_NOISE_TOKEN_RE = re.compile(
    r"(?i)\b(?:"
    r"2160p|1080p|720p|576p|480p|4k|uhd|fhd|hd|"
    r"hevc|av1|x265|x264|h\.?265|h\.?264|10bit|8bit|hdr10|hdr|"
    r"web[\s._-]?dl|webrip|bluray|blu[\s._-]?ray|bdrip|dvdrip|remux|"
    r"flac|aac|opus|ac3|eac3|dts|truehd|"
    r"uncensored|repack|proper|multi|dual[\s._-]?audio|vostfr|vf|vff|vfq|vo|dub|sub"
    r")\b"
)

_FORBIDDEN_ROOTS = frozenset({
    "/",
    "/bin",
    "/boot",
    "/dev",
    "/etc",
    "/lib",
    "/lib64",
    "/proc",
    "/root",
    "/run",
    "/sbin",
    "/sys",
    "/usr",
    "/var",
})


def _ensure_schema() -> None:
    from animelab.db.database import init_db

    init_db()


def _read_pref_json(key: str, default: Any) -> Any:
    _ensure_schema()
    with sqlite_connection() as conn:
        row = conn.execute("SELECT value FROM app_preferences WHERE key=?", (key,)).fetchone()
    if not row:
        return default
    try:
        return json.loads(row["value"])
    except ValueError:
        return default


def _write_pref_json(key: str, value: Any) -> None:
    _ensure_schema()
    with sqlite_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "INSERT INTO app_preferences(key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, json.dumps(value, ensure_ascii=False)),
        )


def validate_watch_folder_path(raw_path: str) -> Path:
    """Validate and resolve a read-only local watch folder path safely."""
    if not isinstance(raw_path, str):
        raise ValueError("Folder path must be a string.")
    cleaned = raw_path.strip()
    if not cleaned or "\x00" in cleaned or len(cleaned) > 4096:
        raise ValueError("Invalid folder path.")

    candidate = Path(cleaned)
    if not candidate.is_absolute():
        raise ValueError("Watch folder path must be an absolute local path.")
    if ".." in candidate.parts:
        raise ValueError("Path traversal segments ('..') are not allowed.")

    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise ValueError("Folder does not exist or cannot be accessed.") from exc

    if not resolved.is_dir():
        raise ValueError("Path must point to an existing directory.")

    posix_str = resolved.as_posix().rstrip("/") or "/"
    if posix_str in _FORBIDDEN_ROOTS:
        raise ValueError("System root directories cannot be registered as watch folders.")
    # Windows drive root guard (e.g. C:\ or C:\Windows)
    if os.name == "nt":
        upper = str(resolved).upper().rstrip("\\")
        if len(upper) <= 2 or upper.endswith(":\\WINDOWS") or upper.endswith(":\\SYSTEM32"):
            raise ValueError("System root directories cannot be registered as watch folders.")

    return resolved


def _folder_id(resolved: Path) -> str:
    return hashlib.sha256(str(resolved).encode("utf-8")).hexdigest()[:16]


def _series_url(title: str) -> str:
    norm = re.sub(r"\s+", " ", title.strip().lower())
    slug = re.sub(r"[^a-z0-9]+", "-", norm).strip("-")[:48] or "series"
    digest = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:8]
    return f"local://{slug}-{digest}"


def _clean_title(raw: str) -> str:
    text = _BRACKET_TAG_RE.sub(" ", raw)
    text = text.replace("_", " ").replace(".", " ")
    text = _NOISE_TOKEN_RE.sub(" ", text)
    text = re.sub(r"[\s\-–—]+$", "", text)
    text = re.sub(r"^[\s\-–—]+", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def parse_local_episode_filename(video_path: Path, watch_root: Path) -> dict[str, Any]:
    """Parse anime title, season, episode number, and version from filename + folder context."""
    stem = video_path.stem
    version = ""
    ver_match = _VERSION_TOKEN_RE.search(stem)
    if ver_match:
        version = episode_version(ver_match.group(1))

    # Strip bracketed fansub group / codec / CRC tags before numeric matching
    unbracketed = _BRACKET_TAG_RE.sub(" ", stem)
    unbracketed = re.sub(r"\s+", " ", unbracketed).strip()

    season: int | None = None
    episode: int | None = None
    title_from_file = ""

    # 1. Standard SxxExx (e.g. "Frieren S01E04 1080p")
    m = _SXE_RE.search(unbracketed)
    if m:
        season = int(m.group(1))
        episode = int(m.group(2))
        title_from_file = _clean_title(unbracketed[: m.start()])

    # 2. 1x04 notation
    if episode is None:
        m = _X_EP_RE.search(unbracketed)
        if m:
            season = int(m.group(1))
            episode = int(m.group(2))
            title_from_file = _clean_title(unbracketed[: m.start()])

    # 3. Explicit Episode / Ep keyword
    if episode is None:
        m = _EP_KEYWORD_RE.search(unbracketed)
        if m:
            episode = int(m.group(1))
            title_from_file = _clean_title(unbracketed[: m.start()])

    # 4. Fansub dash separator: "Title - 05"
    if episode is None:
        m = _DASH_EP_RE.search(unbracketed)
        if m:
            episode = int(m.group(1))
            title_from_file = _clean_title(unbracketed[: m.start()])

    # 5. Leading episode number (e.g. "01.mkv" or "01 - Opening.mkv" inside a series folder)
    if episode is None:
        m = _LEADING_NUM_RE.match(unbracketed)
        if m:
            episode = int(m.group(1))

    # 6. Trailing episode number (e.g. "Title 12")
    if episode is None:
        cleaned_before = _clean_title(unbracketed)
        m = _TRAILING_NUM_RE.search(cleaned_before)
        if m:
            episode = int(m.group(1))
            title_from_file = _clean_title(cleaned_before[: m.start()])

    # Derive folder context (Season folder + Series folder)
    folder_series = ""
    try:
        rel = video_path.relative_to(watch_root)
        dir_parts = list(rel.parts[:-1])
    except ValueError:
        dir_parts = []

    if dir_parts:
        last_dir = dir_parts[-1]
        season_match = _SEASON_DIR_RE.match(last_dir)
        if season_match:
            if season is None:
                season = int(season_match.group(1))
            if len(dir_parts) >= 2:
                folder_series = _clean_title(dir_parts[-2])
        else:
            folder_series = _clean_title(last_dir)

    series_title = folder_series or title_from_file or _clean_title(stem) or video_path.stem
    ep_num = episode if episode is not None and episode >= 0 else 1

    return {
        "seriesTitle": series_title,
        "season": season or 1,
        "episodeNumber": ep_num,
        "version": version,
        "episodeTitle": f"Episode {ep_num}" if season in (None, 1) else f"S{season:02d}E{ep_num:02d}",
    }


def list_watch_folders(*, include_raw_paths: bool = True) -> list[dict[str, Any]]:
    raw = _read_pref_json(WATCH_FOLDERS_PREF_KEY, [])
    if not isinstance(raw, list):
        return []
    result: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict) or not item.get("path"):
            continue
        entry = dict(item)
        if not include_raw_paths:
            entry["path"] = anonymize_path(str(entry["path"]))
        result.append(entry)
    return result


def _active_watch_roots() -> list[tuple[str, Path]]:
    roots: list[tuple[str, Path]] = []
    for item in list_watch_folders(include_raw_paths=True):
        try:
            p = Path(str(item["path"])).resolve(strict=True)
            if p.is_dir():
                roots.append((str(item["id"]), p))
        except OSError:
            continue
    return roots


def scan_watch_folders() -> dict[str, Any]:
    """Scan all registered watch folders read-only, register episodes, and update library."""
    from animelab.services.library.local_metadata import (
        discover_local_poster,
        read_all_local_metadata,
        series_cover_hash,
        write_all_local_metadata,
    )

    existing_metadata = read_all_local_metadata()
    metadata_dirty = False
    folders = list_watch_folders(include_raw_paths=True)
    series_map: dict[str, dict[str, Any]] = {}
    task_index: dict[str, dict[str, Any]] = {}
    total_files = 0
    now_iso = datetime.now(timezone.utc).isoformat()

    updated_folders: list[dict[str, Any]] = []
    for folder in folders:
        fid = str(folder["id"])
        raw_path = str(folder["path"])
        try:
            root = Path(raw_path).resolve(strict=True)
            if not root.is_dir():
                updated_folders.append({**folder, "error": "Folder unavailable", "seriesCount": 0, "episodeCount": 0})
                continue
        except OSError:
            updated_folders.append({**folder, "error": "Folder unavailable", "seriesCount": 0, "episodeCount": 0})
            continue

        folder_series_urls: set[str] = set()
        folder_ep_count = 0

        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            current = Path(dirpath)
            try:
                depth = len(current.relative_to(root).parts)
            except ValueError:
                dirnames[:] = []
                continue
            # Prune hidden directories and overly deep trees
            dirnames[:] = sorted(
                d for d in dirnames if not d.startswith(".") and depth < MAX_SCAN_DEPTH
            )

            for fname in sorted(filenames):
                if fname.startswith("."):
                    continue
                if total_files >= MAX_SCANNED_FILES:
                    break
                candidate = current / fname
                if candidate.suffix.lower() not in VIDEO_EXTENSIONS:
                    continue
                if not is_safe_path(candidate, [root]):
                    continue
                try:
                    if not candidate.is_file() or candidate.stat().st_size <= 0:
                        continue
                except OSError:
                    continue

                total_files += 1
                resolved_file = candidate.resolve()
                meta = parse_local_episode_filename(resolved_file, root)
                s_title = str(meta["seriesTitle"])
                s_url = _series_url(s_title)

                reg_entry = local_media.register(
                    resolved_file,
                    anime_name=s_title,
                    episode_number=int(meta["episodeNumber"]),
                    version=str(meta["version"]),
                    anime_url=s_url,
                    source="local",
                    allowed_root=root,
                )

                sidecars = discover_sidecar_subtitles(resolved_file, root)
                ep_record = {
                    "number": int(meta["episodeNumber"]),
                    "season": int(meta["season"]),
                    "title": str(meta["episodeTitle"]),
                    "version": str(meta["version"]),
                    "downloadTaskId": reg_entry.id,
                    "downloaded": True,
                    "isLocal": True,
                    "playerUrl": f"/api/media/stream/{reg_entry.id}",
                    "fileName": resolved_file.name,
                    "hasSubtitles": len(sidecars) > 0,
                    "folderId": fid,
                }

                if s_url not in series_map:
                    existing_meta = existing_metadata.get(s_url) or {}
                    local_poster_path = discover_local_poster(resolved_file, root)
                    local_poster_url = (
                        f"/api/media/local-cover/{series_cover_hash(s_url)}"
                        if local_poster_path
                        else ""
                    )
                    if local_poster_path and not existing_meta.get("localPosterPath"):
                        existing_meta = {
                            **existing_meta,
                            "rawTitle": s_title,
                            "localPosterPath": str(local_poster_path),
                            "coverUrl": local_poster_url,
                            "provider": existing_meta.get("provider") or "local_file",
                            "matchStatus": existing_meta.get("matchStatus") or "pending",
                            "updatedAt": now_iso,
                        }
                        existing_metadata[s_url] = existing_meta
                        metadata_dirty = True

                    display_title = str(existing_meta.get("canonicalTitle") or s_title).strip() or s_title
                    display_cover = str(existing_meta.get("coverUrl") or local_poster_url or "").strip()
                    series_map[s_url] = {
                        "url": s_url,
                        "title": s_title,
                        "rawTitle": s_title,
                        "displayTitle": display_title,
                        "source": "local",
                        "imageUrl": display_cover,
                        "folderIds": [fid],
                        "episodes": [],
                    }
                elif fid not in series_map[s_url]["folderIds"]:
                    series_map[s_url]["folderIds"].append(fid)

                series_map[s_url]["episodes"].append(ep_record)
                task_index[reg_entry.id] = {
                    "filePath": str(resolved_file),
                    "allowedRoot": str(root),
                    "animeName": s_title,
                    "episodeNumber": int(meta["episodeNumber"]),
                    "version": str(meta["version"]),
                    "animeUrl": s_url,
                    "folderId": fid,
                }
                folder_series_urls.add(s_url)
                folder_ep_count += 1

        updated_folders.append({
            **folder,
            "error": None,
            "lastScannedAt": now_iso,
            "seriesCount": len(folder_series_urls),
            "episodeCount": folder_ep_count,
        })

    # Sort episodes consistently within each scanned series
    for series in series_map.values():
        series["episodes"].sort(key=lambda e: (e["season"], e["number"], e["fileName"].lower()))

    if metadata_dirty:
        write_all_local_metadata(existing_metadata)

    _write_pref_json(WATCH_FOLDERS_PREF_KEY, updated_folders)
    _write_pref_json(
        SCAN_INDEX_PREF_KEY,
        {"scannedAt": now_iso, "series": series_map, "tasks": task_index},
    )

    # Sync scanned series into favorites under source='local' (preserving cached covers & canonical titles)
    with sqlite_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing_local = {
            row["url"]
            for row in conn.execute("SELECT url FROM favorites WHERE source='local'").fetchall()
        }
        current_urls = set(series_map.keys())
        # Remove orphaned local favorites no longer present in any active watch folder
        for stale_url in existing_local - current_urls:
            conn.execute("DELETE FROM favorites WHERE url=? AND source='local'", (stale_url,))

        for s_url, series in series_map.items():
            max_ep = max((int(e["number"]) for e in series["episodes"]), default=0)
            display_title = str(series.get("displayTitle") or series["title"])
            display_cover = str(series.get("imageUrl") or "")
            conn.execute(
                "INSERT INTO favorites(url, title, imageUrl, source, lastKnownEpisode, autoDownload, addedAt) "
                "VALUES (?, ?, ?, 'local', ?, 0, ?) "
                "ON CONFLICT(url) DO UPDATE SET "
                "title=excluded.title, "
                "imageUrl=CASE WHEN excluded.imageUrl != '' THEN excluded.imageUrl ELSE favorites.imageUrl END, "
                "lastKnownEpisode=excluded.lastKnownEpisode",
                (s_url, display_title, display_cover, max_ep, now_iso),
            )

    return {
        "success": True,
        "foldersScanned": len(updated_folders),
        "seriesCount": len(series_map),
        "episodeCount": total_files,
        "scannedAt": now_iso,
    }


def add_watch_folder(raw_path: str, label: str = "") -> dict[str, Any]:
    resolved = validate_watch_folder_path(raw_path)
    from animelab.services.library.local_metadata import (
        discover_local_poster,
        read_all_local_metadata,
        series_cover_hash,
        write_all_local_metadata,
    )

    existing_metadata = read_all_local_metadata()
    metadata_dirty = False
    folders = list_watch_folders(include_raw_paths=True)
    if len(folders) >= MAX_WATCH_FOLDERS:
        raise ValueError(f"Maximum of {MAX_WATCH_FOLDERS} watch folders reached.")

    fid = _folder_id(resolved)
    if any(str(f.get("id")) == fid for f in folders):
        scan_result = scan_watch_folders()
        return {"folder": next(f for f in list_watch_folders() if f["id"] == fid), "scan": scan_result}

    entry = {
        "id": fid,
        "path": str(resolved),
        "label": (label.strip() or resolved.name or str(resolved))[:120],
        "addedAt": datetime.now(timezone.utc).isoformat(),
        "lastScannedAt": None,
        "seriesCount": 0,
        "episodeCount": 0,
    }
    folders.append(entry)
    _write_pref_json(WATCH_FOLDERS_PREF_KEY, folders)
    scan_result = scan_watch_folders()
    saved = next((f for f in list_watch_folders() if f["id"] == fid), entry)
    return {"folder": saved, "scan": scan_result}


def remove_watch_folder(folder_id: str) -> dict[str, Any]:
    from animelab.services.library.local_metadata import (
        discover_local_poster,
        read_all_local_metadata,
        series_cover_hash,
        write_all_local_metadata,
    )

    existing_metadata = read_all_local_metadata()
    metadata_dirty = False
    folders = list_watch_folders(include_raw_paths=True)
    remaining = [f for f in folders if str(f.get("id")) != folder_id]
    if len(remaining) == len(folders):
        raise KeyError("Watch folder not found.")
    _write_pref_json(WATCH_FOLDERS_PREF_KEY, remaining)
    scan_result = scan_watch_folders()
    return {"removed": True, "id": folder_id, "scan": scan_result}


def resolve_persisted_entry(entry_id: str) -> LocalMediaEntry | None:
    """Re-hydrate a local-<hash> entry from the persisted scan index after cold restart."""
    if not entry_id or not entry_id.startswith("local-"):
        return None
    index = _read_pref_json(SCAN_INDEX_PREF_KEY, {})
    tasks = index.get("tasks") if isinstance(index, dict) else None
    if not isinstance(tasks, dict):
        return None
    meta = tasks.get(entry_id)
    if not isinstance(meta, dict):
        return None

    active_roots = {str(root) for _, root in _active_watch_roots()}
    allowed_root_str = str(meta.get("allowedRoot") or "")
    if not allowed_root_str or allowed_root_str not in active_roots:
        return None

    file_path = Path(str(meta.get("filePath") or ""))
    allowed_root = Path(allowed_root_str)
    if not is_safe_path(file_path, [allowed_root]):
        return None
    try:
        if not file_path.is_file() or file_path.stat().st_size <= 0:
            return None
    except OSError:
        return None

    return local_media.register(
        file_path,
        anime_name=str(meta.get("animeName") or file_path.stem),
        episode_number=int(meta.get("episodeNumber") or 1),
        version=str(meta.get("version") or ""),
        anime_url=str(meta.get("animeUrl") or ""),
        source="local",
        allowed_root=allowed_root,
    )


def get_local_series_detail(series_url: str) -> dict[str, Any] | None:
    """Build a contract-compliant AnimeDetail payload for a scanned ``local://`` series offline."""
    if not series_url or not series_url.startswith("local://"):
        return None
    index = _read_pref_json(SCAN_INDEX_PREF_KEY, {})
    series_map = index.get("series") if isinstance(index, dict) else None
    if not isinstance(series_map, dict):
        return None
    series = series_map.get(series_url)
    if not isinstance(series, dict):
        return None

    watched_nums: set[int] = set()
    is_favorite = False
    with sqlite_connection() as conn:
        fav_row = conn.execute("SELECT id FROM favorites WHERE url=?", (series_url,)).fetchone()
        is_favorite = fav_row is not None
        for row in conn.execute(
            "SELECT episodeNumber FROM watch_progress WHERE animeUrl=? AND watched=1",
            (series_url,),
        ).fetchall():
            watched_nums.add(int(row["episodeNumber"]))

    # Ensure every episode's local_media entry is registered in memory (supports cold restarts)
    live_episodes: list[dict[str, Any]] = []
    downloaded_nums: set[int] = set()
    for ep in series.get("episodes", []):
        if not isinstance(ep, dict):
            continue
        tid = str(ep.get("downloadTaskId") or "")
        entry = local_media.get(tid) or resolve_persisted_entry(tid)
        if entry is None:
            continue
        num = int(ep.get("number") or 1)
        downloaded_nums.add(num)
        live_episodes.append({
            "number": num,
            "season": int(ep.get("season") or 1),
            "title": str(ep.get("title") or f"Episode {num}"),
            "version": str(ep.get("version") or ""),
            "playerUrl": f"/api/media/stream/{entry.id}",
            "downloadPageUrl": "",
            "downloadTaskId": entry.id,
            "isDownloaded": True,
            "isWatched": num in watched_nums,
            "fileName": entry.fileName,
            "hasSubtitles": bool(entry.savePathSubtitle),
        })

    if not live_episodes:
        return None

    from animelab.services.library.local_metadata import get_series_metadata

    meta = get_series_metadata(series_url) or {}
    raw_title = str(series.get("rawTitle") or series.get("title") or series_url)
    display_title = str(meta.get("canonicalTitle") or series.get("displayTitle") or raw_title).strip() or raw_title
    cover_url = str(meta.get("coverUrl") or series.get("imageUrl") or "").strip()
    banner_url = str(meta.get("bannerUrl") or "").strip()
    genres = [str(g) for g in (meta.get("genres") or []) if isinstance(g, str) and g.strip()]
    year = meta.get("year")
    score = meta.get("score")

    versions = sorted({e["version"] for e in live_episodes if e["version"]})
    anime_payload = {
        "title": display_title,
        "originalTitle": raw_title,
        "url": series_url,
        "source": "local",
        "imageUrl": cover_url,
        "bannerUrl": banner_url,
        "backdropUrl": banner_url,
        "synopsis": str(meta.get("synopsis") or "").strip(),
        "genres": genres,
        "releaseDate": str(year) if year else "",
        "score": score,
        "status": "Local",
        "metadataProvider": str(meta.get("provider") or "none"),
        "metadataStatus": str(meta.get("matchStatus") or "pending"),
        "availableVersions": versions,
        "episodes": live_episodes,
    }
    return {
        "anime": anime_payload,
        "source": "local",
        "sourceName": "Local",
        "isFavorite": is_favorite,
        "autoDownload": False,
        "downloadedEpisodes": sorted(downloaded_nums),
        "watchedEpisodes": sorted(watched_nums),
        "totalEpisodes": len(live_episodes),
        "downloadedCount": len(live_episodes),
        "watchedCount": sum(1 for e in live_episodes if e["isWatched"]),
        "fromCache": True,
        "cachedAt": index.get("scannedAt") if isinstance(index, dict) else None,
    }


def list_local_series(query: str = "", order: str = "source") -> list[dict[str, Any]]:
    """Return scanned local series as AnimeResult-compatible dicts for Sources catalogue browsing."""
    index = _read_pref_json(SCAN_INDEX_PREF_KEY, {})
    series_map = index.get("series") if isinstance(index, dict) else None
    if not isinstance(series_map, dict):
        return []

    from animelab.services.library.local_metadata import read_all_local_metadata

    all_meta = read_all_local_metadata()
    q = (query or "").strip().casefold()
    items: list[dict[str, Any]] = []
    for s_url, series in series_map.items():
        if not isinstance(series, dict):
            continue
        meta = all_meta.get(s_url) or {}
        raw_title = str(series.get("rawTitle") or series.get("title") or "").strip()
        title = str(meta.get("canonicalTitle") or series.get("displayTitle") or raw_title).strip()
        if not title:
            continue
        if q and q not in title.casefold() and q not in raw_title.casefold():
            continue
        episodes = series.get("episodes") if isinstance(series.get("episodes"), list) else []
        if not episodes:
            continue
        items.append({
            "title": title,
            "url": str(series.get("url") or s_url),
            "source": "local",
            "imageUrl": str(meta.get("coverUrl") or series.get("imageUrl") or ""),
            "episodeInfo": f"{len(episodes)} ep.",
            "version": "",
        })

    if order == "title_desc":
        items.sort(key=lambda item: item["title"].casefold(), reverse=True)
    else:
        items.sort(key=lambda item: item["title"].casefold())
    return items


def browse_local_directories(raw_path: str = "") -> dict[str, Any]:
    """List child directories of a local path safely for the host-only folder import picker."""
    cleaned = (raw_path or "").strip()
    if not cleaned:
        target = Path.home().resolve()
    else:
        candidate = Path(cleaned)
        if not candidate.is_absolute() or ".." in candidate.parts or "\x00" in cleaned:
            raise ValueError("Invalid directory path.")
        try:
            target = candidate.resolve(strict=True)
        except OSError as exc:
            raise ValueError("Directory does not exist or cannot be accessed.") from exc
        if not target.is_dir():
            raise ValueError("Path must point to an existing directory.")

    entries: list[dict[str, Any]] = []
    try:
        for child in sorted(target.iterdir(), key=lambda p: p.name.casefold()):
            if child.name.startswith("."):
                continue
            try:
                if not child.is_dir() or child.is_symlink():
                    continue
                entries.append({"name": child.name, "path": str(child.resolve())})
            except OSError:
                continue
            if len(entries) >= 200:
                break
    except OSError as exc:
        raise ValueError("Unable to list directory contents.") from exc

    parent = str(target.parent) if target.parent != target else None
    return {
        "currentPath": str(target),
        "parentPath": parent,
        "directories": entries,
    }
