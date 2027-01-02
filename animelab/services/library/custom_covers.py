"""User-uploaded custom cover images for any series in the library (local or remote)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import time
from typing import Any

from animelab.core.config import settings
from animelab.db.sqlite_conn import sqlite_connection
from animelab.security.policy import is_safe_path

CUSTOM_COVERS_PREF_KEY = "custom_library_covers_v1"
MAX_CUSTOM_COVER_BYTES = 10 * 1024 * 1024  # 10 MB
_VALID_HASH_RE = re.compile(r"^[0-9a-f]{8,32}$")


def custom_covers_dir() -> Path:
    db_parent = Path(settings.DATABASE_PATH).resolve().parent
    base = db_parent.parent if db_parent.name == "db" else db_parent
    return base / "custom_covers"


def custom_cover_hash(series_url: str) -> str:
    return hashlib.sha256((series_url or "").strip().encode("utf-8")).hexdigest()[:16]


def sniff_image_type(raw: bytes) -> tuple[str, str] | None:
    """Validate supported raster image magic bytes without external dependencies."""
    if not raw or len(raw) < 12:
        return None
    if raw[:3] == b"\xff\xd8\xff":
        return (".jpg", "image/jpeg")
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return (".png", "image/png")
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return (".webp", "image/webp")
    if raw[:6] in (b"GIF87a", b"GIF89a"):
        return (".gif", "image/gif")
    if raw[4:8] == b"ftyp" and any(brand in raw[8:16] for brand in (b"avif", b"avis", b"mif1")):
        return (".avif", "image/avif")
    return None


def _read_all_custom_covers() -> dict[str, dict[str, Any]]:
    from animelab.services.library.local_scanner import _read_pref_json

    raw = _read_pref_json(CUSTOM_COVERS_PREF_KEY, {})
    if not isinstance(raw, dict):
        return {}
    return {str(k): dict(v) for k, v in raw.items() if isinstance(v, dict)}


def _write_all_custom_covers(data: dict[str, dict[str, Any]]) -> None:
    from animelab.services.library.local_scanner import _write_pref_json

    _write_pref_json(CUSTOM_COVERS_PREF_KEY, data)


def _lookup_record(url: str, records: dict[str, dict[str, Any]] | None = None) -> tuple[str, dict[str, Any]] | None:
    clean = (url or "").strip()
    if not clean:
        return None
    data = records if records is not None else _read_all_custom_covers()
    if clean in data:
        return (clean, data[clean])
    from animelab.services.library.service import equivalent_url_variants

    for variant in equivalent_url_variants(clean):
        if variant in data:
            return (variant, data[variant])
    return None


def get_custom_cover_url(series_url: str) -> str | None:
    """Return `/api/media/custom-cover/<hash>?v=<ts>` if the user set a custom cover for this series."""
    found = _lookup_record(series_url)
    if found is None:
        return None
    _, meta = found
    cover_hash = str(meta.get("hash") or "").strip()
    ext = str(meta.get("ext") or "").strip()
    if not cover_hash or not _VALID_HASH_RE.match(cover_hash) or not ext.startswith("."):
        return None
    base_dir = custom_covers_dir().resolve()
    target = base_dir / f"{cover_hash}{ext}"
    try:
        if not is_safe_path(target, [base_dir]) or not target.is_file() or target.stat().st_size <= 0:
            return None
    except OSError:
        return None
    version = int(meta.get("version") or 0)
    return f"/api/media/custom-cover/{cover_hash}?v={version}" if version else f"/api/media/custom-cover/{cover_hash}"


def resolve_custom_cover_file(cover_hash: str) -> tuple[Path, str] | None:
    """Resolve `/api/media/custom-cover/{hash}` safely to its stored file and MIME type."""
    if not cover_hash or not _VALID_HASH_RE.match(cover_hash):
        return None
    base_dir = custom_covers_dir().resolve()
    if not base_dir.is_dir():
        return None
    records = _read_all_custom_covers()
    for meta in records.values():
        if str(meta.get("hash") or "") != cover_hash:
            continue
        ext = str(meta.get("ext") or "")
        mime = str(meta.get("mime") or "image/jpeg")
        candidate = base_dir / f"{cover_hash}{ext}"
        try:
            if is_safe_path(candidate, [base_dir]) and candidate.is_file() and candidate.stat().st_size > 0:
                return (candidate.resolve(), mime)
        except OSError:
            continue
    return None


def _sync_cover_to_stores(series_url: str, cover_url: str) -> None:
    from animelab.services.library.local_scanner import (
        SCAN_INDEX_PREF_KEY,
        _read_pref_json,
        _write_pref_json,
    )
    from animelab.services.library.service import equivalent_url_variants

    variants = equivalent_url_variants(series_url) or [series_url]
    with sqlite_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        placeholders = ",".join("?" for _ in variants)
        conn.execute(
            f"UPDATE favorites SET imageUrl=? WHERE url IN ({placeholders})",
            (cover_url, *variants),
        )

    if series_url.startswith("local://"):
        index = _read_pref_json(SCAN_INDEX_PREF_KEY, {})
        if isinstance(index, dict) and isinstance(index.get("series"), dict):
            entry = index["series"].get(series_url)
            if isinstance(entry, dict):
                entry["imageUrl"] = cover_url
                _write_pref_json(SCAN_INDEX_PREF_KEY, index)


def save_custom_cover(series_url: str, raw_bytes: bytes) -> dict[str, Any]:
    """Validate and save a user-uploaded custom cover image for any library series."""
    clean_url = (series_url or "").strip()
    if not clean_url:
        raise ValueError("Missing series URL.")
    if not raw_bytes:
        raise ValueError("Image file is empty.")
    if len(raw_bytes) > MAX_CUSTOM_COVER_BYTES:
        raise ValueError("Image exceeds the 10 MB limit.")

    detected = sniff_image_type(raw_bytes)
    if detected is None:
        raise ValueError("Unsupported image format. Please choose a JPG, PNG, WebP, GIF, or AVIF image.")
    ext, mime = detected

    base_dir = custom_covers_dir()
    base_dir.mkdir(parents=True, exist_ok=True)
    base_resolved = base_dir.resolve()
    cover_hash = custom_cover_hash(clean_url)

    # Clean up any previous file for the same series with a different extension
    for old_ext in (".jpg", ".png", ".webp", ".gif", ".avif"):
        if old_ext == ext:
            continue
        old_path = base_resolved / f"{cover_hash}{old_ext}"
        if is_safe_path(old_path, [base_resolved]):
            old_path.unlink(missing_ok=True)

    target = base_resolved / f"{cover_hash}{ext}"
    if not is_safe_path(target, [base_resolved]):
        raise ValueError("Invalid cover storage target.")

    tmp = target.with_name(f".{target.name}.tmp")
    try:
        tmp.write_bytes(raw_bytes)
        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)

    version = int(time.time() * 1000)
    records = _read_all_custom_covers()
    existing_match = _lookup_record(clean_url, records)
    if existing_match and existing_match[0] != clean_url:
        records.pop(existing_match[0], None)
    records[clean_url] = {
        "hash": cover_hash,
        "ext": ext,
        "mime": mime,
        "version": version,
        "sizeBytes": len(raw_bytes),
    }
    _write_all_custom_covers(records)

    cover_url = f"/api/media/custom-cover/{cover_hash}?v={version}"
    _sync_cover_to_stores(clean_url, cover_url)
    return {
        "coverUrl": cover_url,
        "hash": cover_hash,
        "mime": mime,
        "sizeBytes": len(raw_bytes),
        "hasCustomCover": True,
    }


def delete_custom_cover(series_url: str) -> dict[str, Any]:
    """Remove a user's custom cover and restore the series' original cover URL."""
    clean_url = (series_url or "").strip()
    if not clean_url:
        raise ValueError("Missing series URL.")

    records = _read_all_custom_covers()
    found = _lookup_record(clean_url, records)
    if found is not None:
        key, meta = found
        records.pop(key, None)
        _write_all_custom_covers(records)
        cover_hash = str(meta.get("hash") or "")
        ext = str(meta.get("ext") or "")
        base_resolved = custom_covers_dir().resolve()
        if cover_hash and ext:
            target = base_resolved / f"{cover_hash}{ext}"
            if is_safe_path(target, [base_resolved]):
                target.unlink(missing_ok=True)

    # Restore original cover from local metadata or cached anime detail snapshot
    restored = ""
    if clean_url.startswith("local://"):
        from animelab.services.library.local_metadata import get_series_metadata, series_cover_hash

        meta = get_series_metadata(clean_url) or {}
        restored = str(meta.get("coverUrl") or "").strip()
        if not restored and meta.get("localPosterPath"):
            restored = f"/api/media/local-cover/{series_cover_hash(clean_url)}"
    else:
        from animelab.services.library.service import library_service

        snap = library_service.get_anime_detail_snapshot(clean_url)
        if snap and snap.detailJson:
            try:
                payload = json.loads(snap.detailJson)
                if isinstance(payload, dict):
                    restored = str(payload.get("imageUrl") or payload.get("image_url") or "").strip()
            except ValueError:
                restored = ""

    _sync_cover_to_stores(clean_url, restored)
    return {"coverUrl": restored, "hasCustomCover": False}
