"""Portable full-state backup/restore and .tachibk/.proto.gz migration (#46).

Exports and imports library entries, watch progress, playback resume checkpoints,
extension repository URLs (Aniyomi & Seanime), and portable preferences without
ever leaking machine-specific file paths, cookies, credentials, or APK trust.
"""

from __future__ import annotations

from datetime import datetime, timezone
import gzip
import io
import json
import re
import struct
import uuid
import zlib
from typing import Any
from urllib.parse import urlparse

from animelab.db.sqlite_conn import sqlite_connection

BACKUP_FORMAT = "animelab-full-backup"
BACKUP_VERSION = 1
MAX_RAW_BACKUP_BYTES = 32 * 1024 * 1024  # 32 MiB
MAX_UNCOMPRESSED_BYTES = 48 * 1024 * 1024  # 48 MiB gzip-bomb guard
MAX_ITEMS_PER_SECTION = 50_000

PORTABLE_STARTUP_KEYS = frozenset({
    "theme",
    "palette",
    "checkUpdates",
    "updateChannel",
    "cpuAllocationPercent",
    "hardwareAcceleration",
    "longPressLibrary",
})

PORTABLE_DOWNLOAD_KEYS = frozenset({
    "max_concurrent",
    "global_limit",
    "plex_org",
    "default_server",
})

_SENSITIVE_KEY_RE = re.compile(
    r"(cookie|token|secret|password|passwd|auth|session|credential|bearer|api[_-]?key|private[_-]?key|proxy)",
    re.IGNORECASE,
)


def _ensure_schema() -> None:
    from animelab.db.database import init_db

    init_db()


def _is_safe_url(value: Any, *, allow_relative: bool = False) -> bool:
    if not isinstance(value, str):
        return False
    stripped = value.strip()
    if not stripped or len(stripped) > 4096:
        return False
    if any(ch in stripped for ch in ("\r", "\n", "\x00")):
        return False
    parsed = urlparse(stripped)
    if parsed.scheme in ("http", "https"):
        return bool(parsed.netloc)
    if parsed.scheme == "tachibk":
        return bool(parsed.netloc)
    if allow_relative and not parsed.scheme and stripped.startswith("/"):
        return True
    return False


def _sanitize_nested_settings(value: Any) -> Any:
    """Recursively drop keys that may carry secrets, cookies, or tokens."""
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for k, v in value.items():
            if not isinstance(k, str) or _SENSITIVE_KEY_RE.search(k):
                continue
            cleaned[k] = _sanitize_nested_settings(v)
        return cleaned
    if isinstance(value, list):
        return [_sanitize_nested_settings(item) for item in value[:500]]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _iso_or_none(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    text = str(value).strip()
    return text or None


def _parse_dt(value: Any) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def _safe_gunzip(raw: bytes) -> bytes:
    """Decompress gzip payload while enforcing a hard output size cap."""
    out = io.BytesIO()
    total = 0
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(raw), mode="rb") as gz:
            while True:
                chunk = gz.read(65_536)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_UNCOMPRESSED_BYTES:
                    raise ValueError("Decompressed backup exceeds maximum allowed size.")
                out.write(chunk)
    except (OSError, EOFError, ValueError, zlib.error) as exc:
        if isinstance(exc, ValueError) and "maximum allowed size" in str(exc):
            raise
        raise ValueError("Invalid or truncated gzip backup archive.") from exc
    return out.getvalue()


def export_full_backup() -> dict[str, Any]:
    """Build a portable, schema-versioned AnimeLab backup dictionary."""
    _ensure_schema()

    favorites: list[dict[str, Any]] = []
    watch_progress: list[dict[str, Any]] = []
    playback_progress: list[dict[str, Any]] = []
    aniyomi_repos: list[dict[str, Any]] = []
    seanime_repos: list[dict[str, Any]] = []
    appearance_prefs: dict[str, Any] = {}
    download_prefs: dict[str, Any] = {}
    source_settings: dict[str, Any] = {}

    with sqlite_connection() as conn:
        tables = {
            row["name"]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }

        if "favorites" in tables:
            for row in conn.execute(
                "SELECT url, title, imageUrl, source, lastKnownEpisode, autoDownload, "
                "autoDownloadVersion, autoDownloadSubtitles, autoDownloadServer, "
                "autoDownloadQuality, addedAt FROM favorites ORDER BY id ASC"
            ).fetchall():
                favorites.append({
                    "url": row["url"],
                    "title": row["title"],
                    "imageUrl": row["imageUrl"] or "",
                    "source": row["source"] or "",
                    "lastKnownEpisode": int(row["lastKnownEpisode"] or 0),
                    "autoDownload": bool(row["autoDownload"]),
                    "autoDownloadVersion": row["autoDownloadVersion"] or "",
                    "autoDownloadSubtitles": bool(row["autoDownloadSubtitles"]),
                    "autoDownloadServer": row["autoDownloadServer"],
                    "autoDownloadQuality": row["autoDownloadQuality"],
                    "addedAt": _iso_or_none(row["addedAt"]),
                })

        if "watch_progress" in tables:
            for row in conn.execute(
                "SELECT animeUrl, animeName, episodeNumber, version, watched, watchedAt "
                "FROM watch_progress WHERE watched = 1 ORDER BY id ASC"
            ).fetchall():
                watch_progress.append({
                    "animeUrl": row["animeUrl"],
                    "animeName": row["animeName"] or "",
                    "episodeNumber": int(row["episodeNumber"]),
                    "version": row["version"] or "",
                    "watched": bool(row["watched"]),
                    "watchedAt": _iso_or_none(row["watchedAt"]),
                })

        if "playback_progress" in tables:
            for row in conn.execute(
                "SELECT source, animeUrl, episodeNumber, version, positionSeconds, "
                "durationSeconds, selectionJson, updatedAt FROM playback_progress ORDER BY id ASC"
            ).fetchall():
                try:
                    selection = json.loads(row["selectionJson"] or "{}")
                    if not isinstance(selection, dict):
                        selection = {}
                except ValueError:
                    selection = {}
                playback_progress.append({
                    "source": row["source"] or "",
                    "animeUrl": row["animeUrl"],
                    "episodeNumber": int(row["episodeNumber"]),
                    "version": row["version"] or "",
                    "positionSeconds": float(row["positionSeconds"] or 0),
                    "durationSeconds": float(row["durationSeconds"] or 0),
                    "selection": _sanitize_nested_settings(selection),
                    "updatedAt": _iso_or_none(row["updatedAt"]),
                })

        if "extension_repos" in tables:
            for row in conn.execute(
                "SELECT url, name FROM extension_repos ORDER BY id ASC"
            ).fetchall():
                url = str(row["url"] or "").strip()
                if not url or url == "android:installed":
                    continue
                if _is_safe_url(url):
                    aniyomi_repos.append({
                        "url": url,
                        "name": str(row["name"] or url),
                    })

        if "seanime_repos" in tables:
            for row in conn.execute(
                "SELECT url, name, kind FROM seanime_repos ORDER BY id ASC"
            ).fetchall():
                url = str(row["url"] or "").strip()
                if _is_safe_url(url):
                    seanime_repos.append({
                        "url": url,
                        "name": str(row["name"] or url),
                        "kind": str(row["kind"] or "marketplace"),
                    })

        if "app_preferences" in tables:
            pref_row = conn.execute(
                "SELECT value FROM app_preferences WHERE key='startup'"
            ).fetchone()
            if pref_row:
                try:
                    loaded = json.loads(pref_row["value"])
                    if isinstance(loaded, dict):
                        appearance_prefs = {
                            k: loaded[k]
                            for k in PORTABLE_STARTUP_KEYS
                            if k in loaded
                        }
                except ValueError:
                    pass

        if "download_preferences" in tables:
            dl_row = conn.execute(
                "SELECT max_concurrent, global_limit, plex_org, default_server "
                "FROM download_preferences WHERE id=1"
            ).fetchone()
            if dl_row:
                download_prefs = {
                    "max_concurrent": int(dl_row["max_concurrent"]),
                    "global_limit": int(dl_row["global_limit"]),
                    "plex_org": bool(dl_row["plex_org"]),
                    "default_server": str(dl_row["default_server"] or ""),
                }

        if "source_settings" in tables:
            for row in conn.execute(
                "SELECT source_id, settings_json FROM source_settings ORDER BY source_id ASC"
            ).fetchall():
                try:
                    parsed = json.loads(row["settings_json"] or "{}")
                except ValueError:
                    continue
                sanitized = _sanitize_nested_settings(parsed)
                if isinstance(sanitized, dict) and sanitized:
                    source_settings[str(row["source_id"])] = sanitized

    return {
        "format": BACKUP_FORMAT,
        "version": BACKUP_VERSION,
        "exportedAt": datetime.now(timezone.utc).isoformat(),
        "includesCredentials": False,
        "includesLocalPaths": False,
        "includesTrust": False,
        "library": {
            "favorites": favorites,
            "watchProgress": watch_progress,
            "playbackProgress": playback_progress,
        },
        "repositories": {
            "aniyomi": aniyomi_repos,
            "seanime": seanime_repos,
        },
        "preferences": {
            "appearance": appearance_prefs,
            "downloads": download_prefs,
            "sourceSettings": source_settings,
        },
    }


# ---------------------------------------------------------------------------
# Minimal stdlib Protobuf wire-format decoder for .tachibk / .proto.gz
# ---------------------------------------------------------------------------


def _read_varint(buf: bytes, pos: int) -> tuple[int, int]:
    result = 0
    shift = 0
    length = len(buf)
    while pos < length:
        b = buf[pos]
        pos += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result, pos
        shift += 7
        if shift > 70:
            raise ValueError("Malformed protobuf varint.")
    raise ValueError("Truncated protobuf varint.")


def _iter_proto_fields(buf: bytes) -> list[tuple[int, int, Any]]:
    fields: list[tuple[int, int, Any]] = []
    pos = 0
    length = len(buf)
    while pos < length:
        tag, pos = _read_varint(buf, pos)
        field_num = tag >> 3
        wire_type = tag & 0x07
        if field_num <= 0:
            raise ValueError("Invalid protobuf field number.")
        if wire_type == 0:  # varint
            val, pos = _read_varint(buf, pos)
            fields.append((field_num, wire_type, val))
        elif wire_type == 1:  # 64-bit
            if pos + 8 > length:
                raise ValueError("Truncated 64-bit protobuf field.")
            fields.append((field_num, wire_type, buf[pos : pos + 8]))
            pos += 8
        elif wire_type == 2:  # length-delimited
            size, pos = _read_varint(buf, pos)
            if size < 0 or pos + size > length:
                raise ValueError("Truncated length-delimited protobuf field.")
            fields.append((field_num, wire_type, buf[pos : pos + size]))
            pos += size
        elif wire_type == 5:  # 32-bit
            if pos + 4 > length:
                raise ValueError("Truncated 32-bit protobuf field.")
            fields.append((field_num, wire_type, buf[pos : pos + 4]))
            pos += 4
        else:
            raise ValueError(f"Unsupported protobuf wire type: {wire_type}")
    return fields


def _proto_str(raw: Any) -> str:
    if isinstance(raw, bytes):
        return raw.decode("utf-8", errors="replace").strip()
    return ""


def _proto_float(raw: Any) -> float:
    if isinstance(raw, bytes) and len(raw) == 4:
        return float(struct.unpack("<f", raw)[0])
    return 0.0


def _decode_signed_varint(val: int) -> int:
    if val >= (1 << 63):
        return val - (1 << 64)
    return val


def _parse_tachibk_to_document(proto_bytes: bytes) -> tuple[dict[str, Any], list[str]]:
    """Decode an Aniyomi/Anikku/Tachiyomi/Mihon protobuf Backup into our portable schema."""
    root_fields = _iter_proto_fields(proto_bytes)
    if not root_fields:
        raise ValueError("Empty or invalid .tachibk backup payload.")

    warnings: list[str] = []
    anime_sources: dict[int, str] = {}
    manga_sources: dict[int, str] = {}
    aniyomi_repos: list[dict[str, Any]] = []
    raw_anime_msgs: list[bytes] = []
    raw_manga_msgs: list[bytes] = []

    for field_num, wire_type, value in root_fields:
        if wire_type != 2 or not isinstance(value, bytes):
            continue
        if field_num == 500:  # Aniyomi / Anikku backupAnime
            raw_anime_msgs.append(value)
        elif field_num == 1:  # Tachiyomi / Mihon backupManga
            raw_manga_msgs.append(value)
        elif field_num == 502:  # backupAnimeSources
            src_name, src_id = "", 0
            for sf, sw, sv in _iter_proto_fields(value):
                if sf == 1 and sw == 2:
                    src_name = _proto_str(sv)
                elif sf == 2 and sw == 0:
                    src_id = _decode_signed_varint(sv)
            if src_id:
                anime_sources[src_id] = src_name or f"source-{src_id}"
        elif field_num == 101:  # backupSources (Tachiyomi/Mihon)
            src_name, src_id = "", 0
            for sf, sw, sv in _iter_proto_fields(value):
                if sf == 1 and sw == 2:
                    src_name = _proto_str(sv)
                elif sf == 2 and sw == 0:
                    src_id = _decode_signed_varint(sv)
            if src_id:
                manga_sources[src_id] = src_name or f"source-{src_id}"
        elif field_num == 504:  # backupAnimeExtensionRepo
            repo_url, repo_name = "", ""
            for rf, rw, rv in _iter_proto_fields(value):
                if rf == 1 and rw == 2:
                    repo_url = _proto_str(rv)
                elif rf == 2 and rw == 2:
                    repo_name = _proto_str(rv)
            if repo_url:
                normalized_url = (
                    repo_url
                    if repo_url.endswith(".json")
                    else repo_url.rstrip("/") + "/index.min.json"
                )
                if _is_safe_url(normalized_url):
                    aniyomi_repos.append({
                        "url": normalized_url,
                        "name": repo_name or normalized_url,
                    })

    entries_to_parse = raw_anime_msgs
    source_map = anime_sources
    if not entries_to_parse and raw_manga_msgs:
        entries_to_parse = raw_manga_msgs
        source_map = manga_sources
        warnings.append("No anime entries found; imported manga entries as library items.")

    if not entries_to_parse and not aniyomi_repos:
        raise ValueError("No compatible anime entries or repositories found in .tachibk backup.")

    favorites: list[dict[str, Any]] = []
    watch_progress: list[dict[str, Any]] = []
    playback_progress: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    for entry_bytes in entries_to_parse[:MAX_ITEMS_PER_SECTION]:
        source_id = 0
        raw_url = ""
        title = ""
        thumb = ""
        episode_msgs: list[bytes] = []

        for ef, ew, ev in _iter_proto_fields(entry_bytes):
            if ef == 1 and ew == 0:
                source_id = _decode_signed_varint(ev)
            elif ef == 2 and ew == 2:
                raw_url = _proto_str(ev)
            elif ef == 3 and ew == 2:
                title = _proto_str(ev)
            elif ef == 7 and ew == 2:
                thumb = _proto_str(ev)
            elif ef == 16 and ew == 2:
                episode_msgs.append(ev)

        if not title and not raw_url:
            continue

        source_name = source_map.get(source_id, f"tachibk-{abs(source_id)}" if source_id else "tachibk")
        source_slug = re.sub(r"[^a-z0-9]+", "-", source_name.lower()).strip("-") or "imported"

        if _is_safe_url(raw_url):
            canonical = raw_url
        else:
            rel_part = (raw_url or title).lstrip("/")
            canonical = f"tachibk://{source_slug}/{rel_part}"

        if canonical in seen_urls:
            continue
        seen_urls.add(canonical)

        safe_thumb = thumb if _is_safe_url(thumb) else ""
        favorites.append({
            "url": canonical,
            "title": title or raw_url,
            "imageUrl": safe_thumb,
            "source": source_name,
            "lastKnownEpisode": len(episode_msgs),
            "autoDownload": False,
            "autoDownloadVersion": "",
            "autoDownloadSubtitles": False,
            "autoDownloadServer": None,
            "autoDownloadQuality": None,
            "addedAt": datetime.now(timezone.utc).isoformat(),
        })

        for idx, ep_bytes in enumerate(episode_msgs, start=1):
            seen = False
            ep_num_float = 0.0
            last_ms = 0
            total_ms = 0
            for cpf, cpw, cpv in _iter_proto_fields(ep_bytes):
                if cpf == 5 and cpw == 0:
                    seen = bool(cpv)
                elif cpf == 7 and cpw == 0:
                    last_ms = max(0, _decode_signed_varint(cpv))
                elif cpf == 8 and cpw == 0:
                    total_ms = max(0, _decode_signed_varint(cpv))
                elif cpf == 9 and cpw == 5:
                    ep_num_float = _proto_float(cpv)
            ep_num = int(round(ep_num_float)) if ep_num_float >= 1 else idx

            if seen:
                watch_progress.append({
                    "animeUrl": canonical,
                    "animeName": title or raw_url,
                    "episodeNumber": ep_num,
                    "version": "",
                    "watched": True,
                    "watchedAt": datetime.now(timezone.utc).isoformat(),
                })
            if last_ms > 0:
                playback_progress.append({
                    "source": source_name,
                    "animeUrl": canonical,
                    "episodeNumber": ep_num,
                    "version": "",
                    "positionSeconds": round(last_ms / 1000.0, 2),
                    "durationSeconds": round(total_ms / 1000.0, 2) if total_ms > 0 else 0.0,
                    "selection": {},
                    "updatedAt": datetime.now(timezone.utc).isoformat(),
                })

    doc = {
        "format": BACKUP_FORMAT,
        "version": BACKUP_VERSION,
        "library": {
            "favorites": favorites,
            "watchProgress": watch_progress,
            "playbackProgress": playback_progress,
        },
        "repositories": {
            "aniyomi": aniyomi_repos,
            "seanime": [],
        },
        "preferences": {
            "appearance": {},
            "downloads": {},
            "sourceSettings": {},
        },
    }
    return doc, warnings


def _validate_document(doc: Any) -> dict[str, Any]:
    if not isinstance(doc, dict):
        raise ValueError("Backup payload must be a JSON object.")
    if doc.get("format") != BACKUP_FORMAT or doc.get("version") != BACKUP_VERSION:
        raise ValueError("Unsupported backup format or schema version.")

    library = doc.get("library")
    repositories = doc.get("repositories")
    preferences = doc.get("preferences")
    if not isinstance(library, dict) or not isinstance(repositories, dict) or not isinstance(preferences, dict):
        raise ValueError("Backup is missing required sections (library, repositories, preferences).")

    validated_favs: list[dict[str, Any]] = []
    raw_favs = library.get("favorites", [])
    if not isinstance(raw_favs, list) or len(raw_favs) > MAX_ITEMS_PER_SECTION:
        raise ValueError("Invalid favorites list in backup.")
    for item in raw_favs:
        if not isinstance(item, dict):
            raise ValueError("Invalid favorite entry in backup.")
        url = str(item.get("url") or "").strip()
        title = str(item.get("title") or "").strip()
        if not _is_safe_url(url, allow_relative=True) or not title:
            raise ValueError("Favorite entry has an invalid URL or missing title.")
        img = str(item.get("imageUrl") or "").strip()
        validated_favs.append({
            "url": url,
            "title": title[:512],
            "imageUrl": img if _is_safe_url(img, allow_relative=True) else "",
            "source": str(item.get("source") or "")[:128],
            "lastKnownEpisode": max(0, int(item.get("lastKnownEpisode") or 0)),
            "autoDownload": bool(item.get("autoDownload", False)),
            "autoDownloadVersion": str(item.get("autoDownloadVersion") or "")[:40],
            "autoDownloadSubtitles": bool(item.get("autoDownloadSubtitles", False)),
            "autoDownloadServer": (
                str(item["autoDownloadServer"])[:100]
                if item.get("autoDownloadServer") is not None
                else None
            ),
            "autoDownloadQuality": (
                str(item["autoDownloadQuality"])[:100]
                if item.get("autoDownloadQuality") is not None
                else None
            ),
            "addedAt": _iso_or_none(item.get("addedAt")) or datetime.now(timezone.utc).isoformat(),
        })

    validated_watch: list[dict[str, Any]] = []
    raw_watch = library.get("watchProgress", [])
    if not isinstance(raw_watch, list) or len(raw_watch) > MAX_ITEMS_PER_SECTION:
        raise ValueError("Invalid watchProgress list in backup.")
    for item in raw_watch:
        if not isinstance(item, dict):
            raise ValueError("Invalid watchProgress entry in backup.")
        url = str(item.get("animeUrl") or "").strip()
        if not _is_safe_url(url, allow_relative=True):
            raise ValueError("watchProgress entry has an invalid animeUrl.")
        validated_watch.append({
            "animeUrl": url,
            "animeName": str(item.get("animeName") or "")[:512],
            "episodeNumber": int(item.get("episodeNumber", 0)),
            "version": str(item.get("version") or "")[:40],
            "watched": bool(item.get("watched", True)),
            "watchedAt": _iso_or_none(item.get("watchedAt")) or datetime.now(timezone.utc).isoformat(),
        })

    validated_playback: list[dict[str, Any]] = []
    raw_playback = library.get("playbackProgress", [])
    if not isinstance(raw_playback, list) or len(raw_playback) > MAX_ITEMS_PER_SECTION:
        raise ValueError("Invalid playbackProgress list in backup.")
    for item in raw_playback:
        if not isinstance(item, dict):
            raise ValueError("Invalid playbackProgress entry in backup.")
        url = str(item.get("animeUrl") or "").strip()
        if not _is_safe_url(url, allow_relative=True):
            raise ValueError("playbackProgress entry has an invalid animeUrl.")
        selection = item.get("selection")
        validated_playback.append({
            "source": str(item.get("source") or "")[:128],
            "animeUrl": url,
            "episodeNumber": int(item.get("episodeNumber", 0)),
            "version": str(item.get("version") or "")[:40],
            "positionSeconds": max(0.0, float(item.get("positionSeconds") or 0.0)),
            "durationSeconds": max(0.0, float(item.get("durationSeconds") or 0.0)),
            "selection": _sanitize_nested_settings(selection) if isinstance(selection, dict) else {},
            "updatedAt": _iso_or_none(item.get("updatedAt")) or datetime.now(timezone.utc).isoformat(),
        })

    validated_aniyomi: list[dict[str, str]] = []
    for repo in repositories.get("aniyomi", []):
        if not isinstance(repo, dict):
            raise ValueError("Invalid aniyomi repository entry.")
        url = str(repo.get("url") or "").strip()
        if not _is_safe_url(url):
            raise ValueError("Invalid aniyomi repository URL.")
        validated_aniyomi.append({"url": url, "name": str(repo.get("name") or url)[:256]})

    validated_seanime: list[dict[str, str]] = []
    for repo in repositories.get("seanime", []):
        if not isinstance(repo, dict):
            raise ValueError("Invalid seanime repository entry.")
        url = str(repo.get("url") or "").strip()
        if not _is_safe_url(url):
            raise ValueError("Invalid seanime repository URL.")
        kind = str(repo.get("kind") or "marketplace")
        if kind not in ("marketplace", "direct"):
            kind = "marketplace"
        validated_seanime.append({
            "url": url,
            "name": str(repo.get("name") or url)[:256],
            "kind": kind,
        })

    raw_appearance = preferences.get("appearance", {})
    appearance = (
        {k: raw_appearance[k] for k in PORTABLE_STARTUP_KEYS if k in raw_appearance}
        if isinstance(raw_appearance, dict)
        else {}
    )
    raw_downloads = preferences.get("downloads", {})
    downloads: dict[str, Any] = {}
    if isinstance(raw_downloads, dict):
        if "max_concurrent" in raw_downloads:
            downloads["max_concurrent"] = max(1, min(16, int(raw_downloads["max_concurrent"])))
        if "global_limit" in raw_downloads:
            downloads["global_limit"] = max(0, int(raw_downloads["global_limit"]))
        if "plex_org" in raw_downloads:
            downloads["plex_org"] = bool(raw_downloads["plex_org"])
        if "default_server" in raw_downloads:
            downloads["default_server"] = str(raw_downloads["default_server"] or "")[:100]

    raw_source_settings = preferences.get("sourceSettings", {})
    source_settings: dict[str, dict[str, Any]] = {}
    if isinstance(raw_source_settings, dict):
        for sid, cfg in raw_source_settings.items():
            if isinstance(sid, str) and isinstance(cfg, dict):
                cleaned = _sanitize_nested_settings(cfg)
                if cleaned:
                    source_settings[sid[:128]] = cleaned

    return {
        "favorites": validated_favs,
        "watchProgress": validated_watch,
        "playbackProgress": validated_playback,
        "aniyomiRepos": validated_aniyomi,
        "seanimeRepos": validated_seanime,
        "appearance": appearance,
        "downloads": downloads,
        "sourceSettings": source_settings,
    }


def import_full_backup(raw: bytes, *, mode: str = "merge") -> dict[str, Any]:
    """Validate and restore an AnimeLab portable backup or .tachibk/.proto.gz file."""
    if mode not in ("merge", "replace"):
        raise ValueError("Import mode must be 'merge' or 'replace'.")
    if not raw or len(raw) > MAX_RAW_BACKUP_BYTES:
        raise ValueError("Backup file is empty or exceeds the 32 MB limit.")

    warnings: list[str] = []
    source_format = BACKUP_FORMAT

    payload = raw
    if raw[:2] == b"\x1f\x8b":
        payload = _safe_gunzip(raw)

    stripped = payload.lstrip()
    if stripped.startswith(b"{"):
        try:
            parsed_json = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise ValueError("Invalid or truncated JSON backup file.") from exc
        validated = _validate_document(parsed_json)
    else:
        source_format = "tachibk"
        tachibk_doc, tachibk_warnings = _parse_tachibk_to_document(payload)
        warnings.extend(tachibk_warnings)
        validated = _validate_document(tachibk_doc)

    _ensure_schema()

    favs_imported = 0
    watch_imported = 0
    playback_imported = 0
    repos_imported = 0
    prefs_updated = False

    with sqlite_connection() as conn:
        tables = {
            row["name"]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        conn.execute("BEGIN IMMEDIATE")

        if mode == "replace":
            if "favorites" in tables:
                conn.execute("DELETE FROM favorites")
            if "watch_progress" in tables:
                conn.execute("DELETE FROM watch_progress WHERE downloaded = 0")
                conn.execute("UPDATE watch_progress SET watched = 0, watchedAt = NULL WHERE downloaded = 1")
            if "playback_progress" in tables:
                conn.execute("DELETE FROM playback_progress")

        if "favorites" in tables:
            for fav in validated["favorites"]:
                cur = conn.execute(
                    "INSERT INTO favorites("
                    "url, title, imageUrl, source, lastKnownEpisode, autoDownload, "
                    "autoDownloadVersion, autoDownloadSubtitles, autoDownloadServer, "
                    "autoDownloadQuality, autoDownloadInitialized, addedAt"
                    ") VALUES (?,?,?,?,?,?,?,?,?,?,0,?) "
                    "ON CONFLICT(url) DO NOTHING",
                    (
                        fav["url"],
                        fav["title"],
                        fav["imageUrl"],
                        fav["source"],
                        fav["lastKnownEpisode"],
                        int(fav["autoDownload"]),
                        fav["autoDownloadVersion"],
                        int(fav["autoDownloadSubtitles"]),
                        fav["autoDownloadServer"],
                        fav["autoDownloadQuality"],
                        fav["addedAt"],
                    ),
                )
                if cur.rowcount > 0:
                    favs_imported += 1

        if "watch_progress" in tables:
            for wp in validated["watchProgress"]:
                cur = conn.execute(
                    "INSERT INTO watch_progress("
                    "animeUrl, animeName, episodeNumber, version, downloaded, watched, watchedAt"
                    ") VALUES (?,?,?,?,0,?,?) "
                    "ON CONFLICT(animeUrl, episodeNumber, version) DO UPDATE SET "
                    "watched = CASE WHEN excluded.watched = 1 THEN 1 ELSE watch_progress.watched END, "
                    "watchedAt = COALESCE(watch_progress.watchedAt, excluded.watchedAt)",
                    (
                        wp["animeUrl"],
                        wp["animeName"],
                        wp["episodeNumber"],
                        wp["version"],
                        int(wp["watched"]),
                        wp["watchedAt"],
                    ),
                )
                if cur.rowcount > 0:
                    watch_imported += 1

        if "playback_progress" in tables:
            for pb in validated["playbackProgress"]:
                existing = conn.execute(
                    "SELECT id, positionSeconds, updatedAt FROM playback_progress "
                    "WHERE source=? AND animeUrl=? AND episodeNumber=? AND version=?",
                    (pb["source"], pb["animeUrl"], pb["episodeNumber"], pb["version"]),
                ).fetchone()
                should_write = existing is None
                if existing is not None:
                    inc_dt = _parse_dt(pb["updatedAt"])
                    cur_dt = _parse_dt(str(existing["updatedAt"]))
                    if float(existing["positionSeconds"] or 0) <= 0:
                        should_write = True
                    elif inc_dt and (cur_dt is None or inc_dt > cur_dt):
                        should_write = True
                if should_write:
                    conn.execute(
                        "INSERT INTO playback_progress("
                        "source, animeUrl, episodeNumber, version, positionSeconds, "
                        "durationSeconds, selectionJson, sessionId, lastSequence, updatedAt"
                        ") VALUES (?,?,?,?,?,?,?,?,0,?) "
                        "ON CONFLICT(source, animeUrl, episodeNumber, version) DO UPDATE SET "
                        "positionSeconds=excluded.positionSeconds, "
                        "durationSeconds=excluded.durationSeconds, "
                        "selectionJson=excluded.selectionJson, "
                        "updatedAt=excluded.updatedAt",
                        (
                            pb["source"],
                            pb["animeUrl"],
                            pb["episodeNumber"],
                            pb["version"],
                            pb["positionSeconds"],
                            pb["durationSeconds"],
                            json.dumps(pb["selection"], ensure_ascii=False),
                            uuid.uuid4().hex,
                            pb["updatedAt"],
                        ),
                    )
                    playback_imported += 1

        if "extension_repos" in tables:
            for repo in validated["aniyomiRepos"]:
                cur = conn.execute(
                    "INSERT INTO extension_repos(url, name, is_active) VALUES (?,?,0) "
                    "ON CONFLICT(url) DO NOTHING",
                    (repo["url"], repo["name"]),
                )
                if cur.rowcount > 0:
                    repos_imported += 1

        if "seanime_repos" in tables:
            for repo in validated["seanimeRepos"]:
                cur = conn.execute(
                    "INSERT INTO seanime_repos(url, name, kind, is_active) VALUES (?,?,?,1) "
                    "ON CONFLICT(url) DO NOTHING",
                    (repo["url"], repo["name"], repo["kind"]),
                )
                if cur.rowcount > 0:
                    repos_imported += 1

        if validated["appearance"] and "app_preferences" in tables:
            row = conn.execute(
                "SELECT value FROM app_preferences WHERE key='startup'"
            ).fetchone()
            current = json.loads(row["value"]) if row else {}
            if not isinstance(current, dict):
                current = {}
            merged_startup = {**current, **validated["appearance"]}
            conn.execute(
                "INSERT INTO app_preferences(key, value) VALUES('startup', ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (json.dumps(merged_startup),),
            )
            prefs_updated = True

        if validated["downloads"] and "download_preferences" in tables:
            existing_dl = conn.execute(
                "SELECT max_concurrent, global_limit, plex_org, user_agent, default_server "
                "FROM download_preferences WHERE id=1"
            ).fetchone()
            dl = validated["downloads"]
            if existing_dl:
                conn.execute(
                    "UPDATE download_preferences SET max_concurrent=?, global_limit=?, "
                    "plex_org=?, default_server=? WHERE id=1",
                    (
                        dl.get("max_concurrent", existing_dl["max_concurrent"]),
                        dl.get("global_limit", existing_dl["global_limit"]),
                        int(dl.get("plex_org", bool(existing_dl["plex_org"]))),
                        dl.get("default_server", existing_dl["default_server"]),
                    ),
                )
            else:
                conn.execute(
                    "INSERT INTO download_preferences(id, max_concurrent, global_limit, plex_org, user_agent, default_server) "
                    "VALUES (1, ?, ?, ?, '', ?)",
                    (
                        dl.get("max_concurrent", 3),
                        dl.get("global_limit", 0),
                        int(dl.get("plex_org", False)),
                        dl.get("default_server", ""),
                    ),
                )
            prefs_updated = True

        if validated["sourceSettings"] and "source_settings" in tables:
            for sid, cfg in validated["sourceSettings"].items():
                conn.execute(
                    "INSERT INTO source_settings(source_id, settings_json) VALUES (?, ?) "
                    "ON CONFLICT(source_id) DO UPDATE SET settings_json=excluded.settings_json, "
                    "updated_at=CURRENT_TIMESTAMP",
                    (sid, json.dumps(cfg, ensure_ascii=False)),
                )
            prefs_updated = True

    return {
        "success": True,
        "format": source_format,
        "mode": mode,
        "favoritesImported": favs_imported,
        "watchProgressImported": watch_imported,
        "playbackProgressImported": playback_imported,
        "repositoriesImported": repos_imported,
        "preferencesUpdated": prefs_updated,
        "warnings": warnings,
    }
