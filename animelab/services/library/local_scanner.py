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
import threading
import time
from typing import Any
from urllib.parse import unquote

from animelab.core import platform_events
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
HIDDEN_LOCAL_SERIES_PREF_KEY = "local_hidden_series"
LAST_FINGERPRINT_PREF_KEY = "local_watch_fingerprint"

VIDEO_EXTENSIONS = frozenset({".mp4", ".mkv", ".webm", ".avi", ".mov", ".m4v"})
POSTER_NAMES = frozenset({
    "poster.jpg", "poster.jpeg", "poster.png", "poster.webp",
    "cover.jpg", "cover.jpeg", "cover.png", "cover.webp",
    "folder.jpg", "folder.jpeg", "folder.png", "folder.webp",
})
MAX_SCAN_DEPTH = 4
MAX_SCANNED_FILES = 10_000
MAX_WATCH_FOLDERS = 32

_fresh_check_lock = threading.Lock()
_last_fresh_check_mono: float = 0.0

_SEASON_DIR_RE = re.compile(r"(?i)^(?:season|saison|s)[\s._-]*0*(\d{1,2})$")
_SXE_RE = re.compile(r"(?i)\bS0*(\d{1,2})[\s._-]*E0*(\d{1,4})(?!\d)")
_X_EP_RE = re.compile(r"(?i)\b(\d{1,2})x0*(\d{1,4})(?!\d)")
_EP_KEYWORD_RE = re.compile(r"(?i)\b(?:episode|épisode|ep\.?)[\s._-]*0*(\d{1,4})(?!\d)")
_SHORT_E_EP_RE = re.compile(r"(?i)(?:^|[\s._\[(\-])E0*(\d{2,4})(?!\d)")
_DASH_EP_RE = re.compile(r"(?:^|[\s._])[-–—][\s._]*0*(\d{1,4})(?:v\d)?(?:\b|[\s._\[\(]|$)")
_LEADING_NUM_RE = re.compile(r"^0*(\d{1,4})(?:v\d)?(?:[\s._-]+|$)")
_TRAILING_NUM_RE = re.compile(r"[\s._-]+0*(\d{1,4})(?:v\d)?$")
_NUMBER_RANGE_RE = re.compile(r"(?i)\b0*\d{1,3}\s*[-–—_~]\s*0*\d{1,3}\b")
_STANDALONE_CLIP_RE = re.compile(
    r"(?i)\b(?:"
    r"opening(?:\s*#?\d+)?|ending(?:\s*#?\d+)?|op\s*#?\d+|ed\s*#?\d+|ncop|nced|"
    r"ost|soundtrack|amv|music\s+video|official\s+video|lyric\s+video|"
    r"trailer|teaser|pv\s*\d*|promo|commercial|cm\s*\d*|"
    r"all\s+openings?|all\s+endings?|theme\s+song|full\s+song|"
    r"cover\s+by|remix|instrumental|acoustic|live\s+performance|karaoke"
    r")\b"
)
_PLAUSIBLE_RESOLUTIONS = frozenset({240, 360, 480, 576, 720, 1080, 1440, 2160, 4096})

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


def is_saf_tree_uri(raw_path: Any) -> bool:
    return isinstance(raw_path, str) and raw_path.strip().startswith("content://")


def validate_watch_folder_uri(raw_uri: str) -> str:
    """Validate an Android Storage Access Framework content:// tree URI."""
    if not isinstance(raw_uri, str):
        raise ValueError("Folder URI must be a string.")
    cleaned = raw_uri.strip()
    if (
        not cleaned
        or not cleaned.startswith("content://")
        or "\x00" in cleaned
        or "\n" in cleaned
        or "\r" in cleaned
        or len(cleaned) > 4096
    ):
        raise ValueError("Invalid SAF folder URI.")
    if platform_events.scan_saf_folder_handler is None:
        raise ValueError("SAF folder scanning is only available on Android.")
    return cleaned


def _saf_default_label(raw_uri: str) -> str:
    decoded = unquote(raw_uri)
    tail = decoded.rstrip("/").split("/")[-1]
    if ":" in tail:
        tail = tail.split(":", 1)[1]
    leaf = tail.strip("/").split("/")[-1] if tail else ""
    return (leaf or "Android Folder")[:120]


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


def _folder_id(resolved: Path | str) -> str:
    return hashlib.sha256(str(resolved).encode("utf-8")).hexdigest()[:16]


def _is_implausible_episode_num(num: int) -> bool:
    if num < 0 or num > 2500:
        return True
    if 1950 <= num <= 2099:
        return True
    if num in _PLAUSIBLE_RESOLUTIONS:
        return True
    return False


def _clean_track_title(stem: str) -> str:
    """Preserve the real human-readable track/video title for standalone or unnumbered files."""
    text = stem.replace("_", " ")
    # Replace dots used as word separators (when no spaces exist or surrounded by alphanumerics)
    if " " not in text and text.count(".") >= 2:
        text = text.replace(".", " ")
    text = re.sub(r"\s+", " ", text).strip(" -–—.")
    return text or stem


def _natural_sort_key(text: str) -> list[Any]:
    return [int(tok) if tok.isdigit() else tok.casefold() for tok in re.split(r"(\d+)", text or "")]


def list_hidden_local_series() -> list[str]:
    raw = _read_pref_json(HIDDEN_LOCAL_SERIES_PREF_KEY, [])
    if not isinstance(raw, list):
        return []
    return sorted({str(u).strip() for u in raw if isinstance(u, str) and str(u).strip().startswith("local://")})


def hide_local_series(urls: list[str]) -> list[str]:
    to_hide = {str(u).strip() for u in (urls or []) if isinstance(u, str) and str(u).strip().startswith("local://")}
    if not to_hide:
        return list_hidden_local_series()
    current = set(list_hidden_local_series())
    current.update(to_hide)
    ordered = sorted(current)
    _write_pref_json(HIDDEN_LOCAL_SERIES_PREF_KEY, ordered)
    return ordered


def unhide_local_series(urls: list[str] | None = None) -> list[str]:
    if urls is None:
        _write_pref_json(HIDDEN_LOCAL_SERIES_PREF_KEY, [])
        return []
    to_remove = {str(u).strip() for u in urls if isinstance(u, str) and str(u).strip().startswith("local://")}
    if not to_remove:
        return list_hidden_local_series()
    remaining = sorted(set(list_hidden_local_series()) - to_remove)
    _write_pref_json(HIDDEN_LOCAL_SERIES_PREF_KEY, remaining)
    return remaining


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
    """Parse anime title, season, episode number, confidence, and track title from filename + folder context."""
    stem = video_path.stem
    raw_track_title = _clean_track_title(stem)
    version = ""
    ver_match = _VERSION_TOKEN_RE.search(stem)
    if ver_match:
        version = episode_version(ver_match.group(1))

    # Strip bracketed fansub group / codec / CRC tags before numeric matching
    unbracketed = _BRACKET_TAG_RE.sub(" ", stem)
    unbracketed = re.sub(r"\s+", " ", unbracketed).strip()
    is_clip_like = bool(_STANDALONE_CLIP_RE.search(unbracketed))

    season: int | None = None
    episode: int | None = None
    confidence: str = "none"
    title_from_file = ""

    # 1. Standard SxxExx (e.g. "Frieren S01E04 1080p")
    m = _SXE_RE.search(unbracketed)
    if m and not is_clip_like:
        cand = int(m.group(2))
        if not _is_implausible_episode_num(cand):
            season = int(m.group(1))
            episode = cand
            confidence = "high"
            title_from_file = _clean_title(unbracketed[: m.start()])

    # 2. 1x04 notation
    if episode is None and not is_clip_like:
        m = _X_EP_RE.search(unbracketed)
        if m:
            cand = int(m.group(2))
            if not _is_implausible_episode_num(cand):
                season = int(m.group(1))
                episode = cand
                confidence = "high"
                title_from_file = _clean_title(unbracketed[: m.start()])

    # 3. Explicit Episode / Ep keyword (or E01)
    if episode is None and not is_clip_like:
        m = _EP_KEYWORD_RE.search(unbracketed) or _SHORT_E_EP_RE.search(unbracketed)
        if m:
            cand = int(m.group(1))
            if not _is_implausible_episode_num(cand):
                episode = cand
                confidence = "high"
                title_from_file = _clean_title(unbracketed[: m.start()])

    # 4. Fansub dash separator: "Title - 05" (reject ranges like "1-12" and clip titles)
    if episode is None and not is_clip_like:
        m = _DASH_EP_RE.search(unbracketed)
        if m:
            cand = int(m.group(1))
            # Check that the match is not the second half of a range like "1-12"
            before_dash = unbracketed[: m.start()].rstrip()
            looks_like_range = bool(before_dash and before_dash[-1].isdigit())
            if not looks_like_range and not _is_implausible_episode_num(cand):
                episode = cand
                confidence = "high"
                title_from_file = _clean_title(unbracketed[: m.start()])

    # 5. Leading episode number (e.g. "01.mkv" or "01 - Title.mkv" inside a series folder)
    if episode is None and not is_clip_like:
        m = _LEADING_NUM_RE.match(unbracketed)
        if m and not _NUMBER_RANGE_RE.match(unbracketed):
            cand = int(m.group(1))
            if not _is_implausible_episode_num(cand):
                episode = cand
                confidence = "medium"

    # 6. Trailing episode number (e.g. "Title 12")
    if episode is None and not is_clip_like:
        cleaned_before = _clean_title(unbracketed)
        if not _NUMBER_RANGE_RE.search(cleaned_before):
            m = _TRAILING_NUM_RE.search(cleaned_before)
            if m:
                cand = int(m.group(1))
                if 1 <= cand <= 1949 and not _is_implausible_episode_num(cand):
                    episode = cand
                    confidence = "medium"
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
    is_standalone = confidence == "none" or is_clip_like
    ep_title = (
        raw_track_title
        if is_standalone
        else (f"Episode {ep_num}" if season in (None, 1) else f"S{season:02d}E{ep_num:02d}")
    )

    return {
        "seriesTitle": series_title,
        "season": season or 1,
        "episodeNumber": ep_num,
        "parsedEpisodeNumber": episode,
        "episodeConfidence": confidence,
        "isStandalone": is_standalone,
        "preserveTitle": is_standalone,
        "rawTrackTitle": raw_track_title,
        "version": version,
        "episodeTitle": ep_title,
    }


def _classify_series_episodes(series_title: str, episodes: list[dict[str, Any]]) -> None:
    """Apply folder-level episode vs standalone-video classification in place."""
    if not episodes:
        return
    from animelab.services.metadata.episodes import is_non_narrative_playlist

    is_compilation = is_non_narrative_playlist(series_title)
    total = len(episodes)

    if is_compilation:
        treat_as_numbered = False
    elif total == 1:
        treat_as_numbered = episodes[0].get("episodeConfidence") == "high" and not episodes[0].get("isStandalone")
    else:
        high_count = sum(1 for e in episodes if e.get("episodeConfidence") == "high" and not e.get("isStandalone"))
        numbered = [
            e for e in episodes
            if e.get("episodeConfidence") in ("high", "medium") and not e.get("isStandalone")
        ]
        distinct_keys = {
            (int(e.get("season") or 1), int(e.get("number") or 0), str(e.get("version") or ""))
            for e in numbered
        }
        distinct_ratio = (len(distinct_keys) / len(numbered)) if numbered else 0.0
        has_enough_numbered = (high_count / total) >= 0.60 or (len(numbered) / total) >= 0.70
        treat_as_numbered = has_enough_numbered and distinct_ratio >= 0.70

    if not treat_as_numbered:
        episodes.sort(key=lambda e: _natural_sort_key(str(e.get("rawTrackTitle") or e.get("fileName") or "")))
        for idx, ep in enumerate(episodes, start=1):
            track_name = str(ep.get("rawTrackTitle") or Path(str(ep.get("fileName") or "")).stem or f"Video {idx}")
            ep["number"] = idx
            ep["season"] = 1
            ep["title"] = track_name
            ep["isStandalone"] = True
            ep["preserveTitle"] = True
        return

    numbered_eps = [
        e for e in episodes
        if e.get("episodeConfidence") in ("high", "medium") and not e.get("isStandalone")
    ]
    stray_eps = [
        e for e in episodes
        if not (e.get("episodeConfidence") in ("high", "medium") and not e.get("isStandalone"))
    ]
    numbered_eps.sort(key=lambda e: (int(e.get("season") or 1), int(e.get("number") or 0), str(e.get("fileName") or "").lower()))
    for ep in numbered_eps:
        ep["isStandalone"] = False
        ep["preserveTitle"] = False

    max_num = max((int(e.get("number") or 0) for e in numbered_eps), default=0)
    stray_eps.sort(key=lambda e: _natural_sort_key(str(e.get("rawTrackTitle") or e.get("fileName") or "")))
    for offset, ep in enumerate(stray_eps, start=1):
        ep["number"] = max_num + offset
        ep["isStandalone"] = True
        ep["preserveTitle"] = True
        ep["title"] = str(ep.get("rawTrackTitle") or Path(str(ep.get("fileName") or "")).stem or ep.get("title") or "")

    episodes[:] = [*numbered_eps, *stray_eps]


def list_watch_folders(*, include_raw_paths: bool = True) -> list[dict[str, Any]]:
    raw = _read_pref_json(WATCH_FOLDERS_PREF_KEY, [])
    if not isinstance(raw, list):
        return []
    result: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict) or not item.get("path"):
            continue
        entry = dict(item)
        raw_p = str(entry["path"])
        if is_saf_tree_uri(raw_p):
            entry["kind"] = "saf"
            if not include_raw_paths:
                entry["path"] = str(entry.get("label") or _saf_default_label(raw_p))
        else:
            entry["kind"] = "path"
            if not include_raw_paths:
                entry["path"] = anonymize_path(raw_p)
        result.append(entry)
    return result


def _active_watch_roots() -> list[tuple[str, Path]]:
    roots: list[tuple[str, Path]] = []
    for item in list_watch_folders(include_raw_paths=True):
        raw_p = str(item["path"])
        if is_saf_tree_uri(raw_p):
            continue
        try:
            p = Path(raw_p).resolve(strict=True)
            if p.is_dir():
                roots.append((str(item["id"]), p))
        except OSError:
            continue
    return roots


def _active_saf_roots() -> set[str]:
    return {
        str(item["path"]).strip()
        for item in list_watch_folders(include_raw_paths=True)
        if is_saf_tree_uri(item.get("path"))
    }


def compute_watch_folders_fingerprint(folders: list[dict[str, Any]] | None = None) -> str:
    """Fast read-only fingerprint of configured watch folders to detect additions/renames/deletions."""
    items = folders if folders is not None else list_watch_folders(include_raw_paths=True)
    digest = hashlib.sha256()
    for folder in sorted(items, key=lambda f: str(f.get("id") or "")):
        fid = str(folder.get("id") or "")
        raw_path = str(folder.get("path") or "")
        digest.update(f"F|{fid}|{raw_path}\n".encode("utf-8", errors="ignore"))
        if is_saf_tree_uri(raw_path):
            saf_fp = platform_events.saf_folder_fingerprint(raw_path)
            digest.update(f"SAF|{saf_fp or 'missing'}\n".encode("utf-8", errors="ignore"))
            continue
        try:
            root = Path(raw_path).resolve(strict=True)
            if not root.is_dir():
                digest.update(b"MISSING\n")
                continue
        except OSError:
            digest.update(b"MISSING\n")
            continue

        seen_entries = 0

        def _walk_fp(directory: Path, depth: int) -> None:
            nonlocal seen_entries
            if seen_entries >= MAX_SCANNED_FILES:
                return
            try:
                rel_dir = directory.relative_to(root).as_posix()
                dir_stat = directory.stat()
                digest.update(f"D|{rel_dir}|{dir_stat.st_mtime_ns}\n".encode("utf-8", errors="ignore"))
                children = sorted(os.scandir(directory), key=lambda e: e.name.lower())
            except OSError:
                return
            sub_dirs: list[Path] = []
            for entry in children:
                if entry.name.startswith("."):
                    continue
                try:
                    if entry.is_dir(follow_symlinks=False):
                        if depth < MAX_SCAN_DEPTH:
                            sub_dirs.append(Path(entry.path))
                        continue
                    if not entry.is_file(follow_symlinks=False):
                        continue
                    lower_name = entry.name.lower()
                    ext = os.path.splitext(lower_name)[1]
                    if ext not in VIDEO_EXTENSIONS and lower_name not in POSTER_NAMES:
                        continue
                    st = entry.stat(follow_symlinks=False)
                    digest.update(f"V|{rel_dir}/{entry.name}|{st.st_size}|{st.st_mtime_ns}\n".encode("utf-8", errors="ignore"))
                    seen_entries += 1
                    if seen_entries >= MAX_SCANNED_FILES:
                        break
                except OSError:
                    continue
            for sub in sub_dirs:
                _walk_fp(sub, depth + 1)

        _walk_fp(root, 0)

    return digest.hexdigest()


def ensure_watch_folders_fresh(*, min_interval_sec: float = 2.0, force: bool = False) -> dict[str, Any]:
    """Automatically rescan local watch folders when files or series change on disk / SAF."""
    global _last_fresh_check_mono
    folders = list_watch_folders(include_raw_paths=True)
    if not folders:
        return {"checked": False, "rescanned": False}

    now_mono = time.monotonic()
    with _fresh_check_lock:
        if not force and min_interval_sec > 0 and (now_mono - _last_fresh_check_mono) < min_interval_sec:
            return {"checked": False, "rescanned": False}
        _last_fresh_check_mono = now_mono

    current_fp = compute_watch_folders_fingerprint(folders)
    previous_fp = _read_pref_json(LAST_FINGERPRINT_PREF_KEY, "")
    if not force and isinstance(previous_fp, str) and previous_fp == current_fp:
        return {"checked": True, "rescanned": False, "fingerprint": current_fp}

    scan_result = scan_watch_folders()
    try:
        from animelab.services.library.local_metadata import schedule_local_enrichment

        schedule_local_enrichment()
    except Exception:
        pass
    return {"checked": True, "rescanned": True, "fingerprint": current_fp, "scan": scan_result}


def scan_watch_folders(*, unhide_folder_ids: set[str] | None = None) -> dict[str, Any]:
    """Scan all registered watch folders read-only (disk & Android SAF), register episodes, and sync library."""
    global _last_fresh_check_mono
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
    any_folder_error = False
    now_iso = datetime.now(timezone.utc).isoformat()

    def _register_series_entry(
        s_url: str,
        s_title: str,
        fid: str,
        local_poster_value: str,
    ) -> None:
        nonlocal metadata_dirty
        if s_url not in series_map:
            existing_meta = existing_metadata.get(s_url) or {}
            local_poster_url = (
                f"/api/media/local-cover/{series_cover_hash(s_url)}"
                if local_poster_value
                else ""
            )
            if local_poster_value and not existing_meta.get("localPosterPath"):
                existing_meta = {
                    **existing_meta,
                    "rawTitle": s_title,
                    "localPosterPath": local_poster_value,
                    "coverUrl": existing_meta.get("coverUrl") or local_poster_url,
                    "provider": existing_meta.get("provider") or "local_file",
                    "matchStatus": existing_meta.get("matchStatus") or "pending",
                    "updatedAt": now_iso,
                }
                existing_metadata[s_url] = existing_meta
                metadata_dirty = True

            from animelab.services.library.custom_covers import get_custom_cover_url

            display_title = str(existing_meta.get("canonicalTitle") or s_title).strip() or s_title
            display_cover = (
                get_custom_cover_url(s_url)
                or str(existing_meta.get("coverUrl") or local_poster_url or "").strip()
            )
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

    updated_folders: list[dict[str, Any]] = []
    for folder in folders:
        fid = str(folder["id"])
        raw_path = str(folder["path"])
        folder_series_urls: set[str] = set()
        folder_ep_count = 0

        if is_saf_tree_uri(raw_path):
            saf_res = platform_events.scan_saf_folder(raw_path, MAX_SCAN_DEPTH, max(1, MAX_SCANNED_FILES - total_files))
            if not isinstance(saf_res, dict) or not saf_res.get("ok"):
                any_folder_error = True
                err_msg = str((saf_res or {}).get("error") or "Folder unavailable")
                updated_folders.append({**folder, "kind": "saf", "error": err_msg, "seriesCount": 0, "episodeCount": 0})
                continue

            saf_files = saf_res.get("files") if isinstance(saf_res.get("files"), list) else []
            virtual_root = Path("/saf-root")
            for item in saf_files:
                if total_files >= MAX_SCANNED_FILES:
                    break
                if not isinstance(item, dict):
                    continue
                doc_uri = str(item.get("uri") or "").strip()
                fname = str(item.get("name") or "").strip()
                rel_path = str(item.get("relativePath") or fname).strip().lstrip("/")
                if not doc_uri.startswith("content://") or not fname:
                    continue
                if Path(fname).suffix.lower() not in VIDEO_EXTENSIONS:
                    continue

                total_files += 1
                virtual_file = virtual_root / Path(rel_path)
                meta = parse_local_episode_filename(virtual_file, virtual_root)
                s_title = str(meta["seriesTitle"])
                s_url = _series_url(s_title)

                sidecars_raw = item.get("sidecars") if isinstance(item.get("sidecars"), list) else []
                sub_uris = [str(s.get("uri") or "").strip() for s in sidecars_raw if isinstance(s, dict) and str(s.get("uri") or "").startswith("content://")]
                sub_names = [str(s.get("name") or "").strip() for s in sidecars_raw if isinstance(s, dict) and str(s.get("uri") or "").startswith("content://")]
                poster_uri = str(item.get("posterUri") or "").strip()

                reg_entry = local_media.register_saf_entry(
                    doc_uri,
                    file_name=fname,
                    anime_name=s_title,
                    episode_number=int(meta["episodeNumber"]),
                    version=str(meta["version"]),
                    anime_url=s_url,
                    source="local",
                    subtitle_uris=sub_uris,
                    subtitle_names=sub_names,
                    saf_tree_uri=raw_path,
                )

                ep_record = {
                    "number": int(meta["episodeNumber"]),
                    "season": int(meta["season"]),
                    "title": str(meta["episodeTitle"]),
                    "rawTrackTitle": str(meta["rawTrackTitle"]),
                    "episodeConfidence": str(meta["episodeConfidence"]),
                    "isStandalone": bool(meta["isStandalone"]),
                    "preserveTitle": bool(meta["preserveTitle"]),
                    "version": str(meta["version"]),
                    "downloadTaskId": reg_entry.id,
                    "downloaded": True,
                    "isLocal": True,
                    "playerUrl": f"/api/media/stream/{reg_entry.id}",
                    "fileName": fname,
                    "hasSubtitles": len(sub_uris) > 0,
                    "folderId": fid,
                }
                _register_series_entry(s_url, s_title, fid, poster_uri)
                series_map[s_url]["episodes"].append(ep_record)
                task_index[reg_entry.id] = {
                    "safUri": doc_uri,
                    "safTreeUri": raw_path,
                    "fileName": fname,
                    "subtitleUris": sub_uris,
                    "subtitleNames": sub_names,
                    "animeName": s_title,
                    "episodeNumber": int(meta["episodeNumber"]),
                    "version": str(meta["version"]),
                    "animeUrl": s_url,
                    "folderId": fid,
                }
                folder_series_urls.add(s_url)
                folder_ep_count += 1

            resolved_label = str(folder.get("label") or saf_res.get("label") or _saf_default_label(raw_path))[:120]
            updated_folders.append({
                **folder,
                "kind": "saf",
                "label": resolved_label,
                "error": None,
                "lastScannedAt": now_iso,
                "seriesCount": len(folder_series_urls),
                "episodeCount": folder_ep_count,
            })
            continue

        try:
            root = Path(raw_path).resolve(strict=True)
            if not root.is_dir():
                any_folder_error = True
                updated_folders.append({**folder, "kind": "path", "error": "Folder unavailable", "seriesCount": 0, "episodeCount": 0})
                continue
        except OSError:
            any_folder_error = True
            updated_folders.append({**folder, "kind": "path", "error": "Folder unavailable", "seriesCount": 0, "episodeCount": 0})
            continue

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
                    "rawTrackTitle": str(meta["rawTrackTitle"]),
                    "episodeConfidence": str(meta["episodeConfidence"]),
                    "isStandalone": bool(meta["isStandalone"]),
                    "preserveTitle": bool(meta["preserveTitle"]),
                    "version": str(meta["version"]),
                    "downloadTaskId": reg_entry.id,
                    "downloaded": True,
                    "isLocal": True,
                    "playerUrl": f"/api/media/stream/{reg_entry.id}",
                    "fileName": resolved_file.name,
                    "hasSubtitles": len(sidecars) > 0,
                    "folderId": fid,
                }
                local_poster_path = discover_local_poster(resolved_file, root) if s_url not in series_map else None
                _register_series_entry(s_url, s_title, fid, str(local_poster_path) if local_poster_path else "")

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
            "kind": "path",
            "error": None,
            "lastScannedAt": now_iso,
            "seriesCount": len(folder_series_urls),
            "episodeCount": folder_ep_count,
        })

    # Classify & sort episodes consistently within each scanned series and sync task episode numbers
    for series in series_map.values():
        _classify_series_episodes(str(series.get("rawTitle") or series.get("title") or ""), series["episodes"])
        for ep in series["episodes"]:
            tid = str(ep.get("downloadTaskId") or "")
            if tid in task_index:
                task_index[tid]["episodeNumber"] = int(ep["number"])
            mem_entry = local_media.get(tid)
            if mem_entry is not None:
                mem_entry.episodeNumber = int(ep["number"])

    # Update hidden local series list: unhide folders explicitly re-added, prune deleted-from-disk entries
    hidden_set = set(list_hidden_local_series())
    hidden_dirty = False
    if unhide_folder_ids:
        for s_url, series in series_map.items():
            if s_url in hidden_set and set(series.get("folderIds") or []) & unhide_folder_ids:
                hidden_set.discard(s_url)
                hidden_dirty = True
    if not any_folder_error and hidden_set:
        stale_hidden = hidden_set - set(series_map.keys())
        if stale_hidden:
            hidden_set -= stale_hidden
            hidden_dirty = True
    if hidden_dirty:
        _write_pref_json(HIDDEN_LOCAL_SERIES_PREF_KEY, sorted(hidden_set))

    if metadata_dirty:
        write_all_local_metadata(existing_metadata)

    _write_pref_json(WATCH_FOLDERS_PREF_KEY, updated_folders)
    _write_pref_json(
        SCAN_INDEX_PREF_KEY,
        {"scannedAt": now_iso, "series": series_map, "tasks": task_index},
    )
    fingerprint = compute_watch_folders_fingerprint(updated_folders)
    _write_pref_json(LAST_FINGERPRINT_PREF_KEY, fingerprint)
    with _fresh_check_lock:
        _last_fresh_check_mono = time.monotonic()

    # Sync visible (non-hidden) scanned series into favorites under source='local'
    visible_urls = set(series_map.keys()) - hidden_set
    with sqlite_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing_local = {
            row["url"]
            for row in conn.execute("SELECT url FROM favorites WHERE source='local'").fetchall()
        }
        for stale_url in existing_local - visible_urls:
            conn.execute("DELETE FROM favorites WHERE url=? AND source='local'", (stale_url,))

        for s_url in visible_urls:
            series = series_map[s_url]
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
        "seriesCount": len(visible_urls),
        "totalScannedSeries": len(series_map),
        "hiddenSeriesCount": len(hidden_set),
        "episodeCount": total_files,
        "scannedAt": now_iso,
    }


def add_watch_folder(raw_path: str, label: str = "") -> dict[str, Any]:
    if is_saf_tree_uri(raw_path):
        target_str = validate_watch_folder_uri(raw_path)
        kind = "saf"
        default_label = _saf_default_label(target_str)
    else:
        resolved = validate_watch_folder_path(raw_path)
        target_str = str(resolved)
        kind = "path"
        default_label = resolved.name or target_str

    folders = list_watch_folders(include_raw_paths=True)
    if len(folders) >= MAX_WATCH_FOLDERS:
        raise ValueError(f"Maximum of {MAX_WATCH_FOLDERS} watch folders reached.")

    fid = _folder_id(target_str)
    if any(str(f.get("id")) == fid for f in folders):
        scan_result = scan_watch_folders(unhide_folder_ids={fid})
        return {"folder": next(f for f in list_watch_folders() if f["id"] == fid), "scan": scan_result}

    entry = {
        "id": fid,
        "path": target_str,
        "kind": kind,
        "label": (label.strip() or default_label)[:120],
        "addedAt": datetime.now(timezone.utc).isoformat(),
        "lastScannedAt": None,
        "seriesCount": 0,
        "episodeCount": 0,
    }
    folders.append(entry)
    _write_pref_json(WATCH_FOLDERS_PREF_KEY, folders)
    scan_result = scan_watch_folders(unhide_folder_ids={fid})
    saved = next((f for f in list_watch_folders() if f["id"] == fid), entry)
    return {"folder": saved, "scan": scan_result}


def remove_watch_folder(folder_id: str) -> dict[str, Any]:
    folders = list_watch_folders(include_raw_paths=True)
    removed_folder = next((f for f in folders if str(f.get("id")) == folder_id), None)
    if removed_folder is None:
        raise KeyError("Watch folder not found.")
    remaining = [f for f in folders if str(f.get("id")) != folder_id]
    if is_saf_tree_uri(removed_folder.get("path")):
        try:
            platform_events.release_saf_folder(str(removed_folder["path"]))
        except Exception:
            pass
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

    saf_uri = str(meta.get("safUri") or "").strip()
    if saf_uri.startswith("content://"):
        saf_tree = str(meta.get("safTreeUri") or "").strip()
        if not saf_tree or saf_tree not in _active_saf_roots():
            return None
        if platform_events.exported_copy_exists(saf_uri) is not True:
            return None
        return local_media.register_saf_entry(
            saf_uri,
            file_name=str(meta.get("fileName") or "video.mp4"),
            anime_name=str(meta.get("animeName") or "Local"),
            episode_number=int(meta.get("episodeNumber") or 1),
            version=str(meta.get("version") or ""),
            anime_url=str(meta.get("animeUrl") or ""),
            source="local",
            subtitle_uris=[str(u) for u in (meta.get("subtitleUris") or []) if isinstance(u, str)],
            subtitle_names=[str(n) for n in (meta.get("subtitleNames") or []) if isinstance(n, str)],
            saf_tree_uri=saf_tree,
        )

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
        has_saf_subs = bool(ep.get("hasSubtitles"))
        is_standalone = bool(ep.get("isStandalone"))
        preserve_title = bool(ep.get("preserveTitle") or is_standalone)
        live_episodes.append({
            "number": num,
            "season": int(ep.get("season") or 1),
            "title": str(ep.get("title") or f"Episode {num}"),
            "isStandalone": is_standalone,
            "preserveTitle": preserve_title,
            "version": str(ep.get("version") or ""),
            "playerUrl": f"/api/media/stream/{entry.id}",
            "downloadPageUrl": "",
            "downloadTaskId": entry.id,
            "isDownloaded": True,
            "isWatched": num in watched_nums,
            "fileName": entry.fileName,
            "hasSubtitles": bool(entry.savePathSubtitle) or has_saf_subs,
        })

    if not live_episodes:
        return None

    from animelab.services.library.custom_covers import get_custom_cover_url
    from animelab.services.library.local_metadata import get_series_metadata

    meta = get_series_metadata(series_url) or {}
    raw_title = str(series.get("rawTitle") or series.get("title") or series_url)
    display_title = str(meta.get("canonicalTitle") or series.get("displayTitle") or raw_title).strip() or raw_title
    custom_cover = get_custom_cover_url(series_url)
    cover_url = custom_cover or str(meta.get("coverUrl") or series.get("imageUrl") or "").strip()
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
        "hasCustomCover": bool(custom_cover),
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

    from animelab.services.library.custom_covers import get_custom_cover_url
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
            "imageUrl": str(
                get_custom_cover_url(s_url) or meta.get("coverUrl") or series.get("imageUrl") or ""
            ),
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
