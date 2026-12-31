"""Persistent SQLite storage for universal series/episode metadata and settings."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import logging
from typing import Any

from animelab.core.config import settings
from animelab.db.sqlite_conn import sqlite_connection
from animelab.services.metadata.locales import SUPPORTED_METADATA_LOCALES, normalize_metadata_locale

logger = logging.getLogger("animelab.metadata.store")

METADATA_SETTINGS_PREF_KEY = "metadata_enrichment_settings_v1"
EPISODE_MATCHER_VERSION = 1

_TTL_FINISHED_DAYS = 14
_TTL_ONGOING_HOURS = 24
_TTL_UNMATCHED_DAYS = 3

_SCHEMA_ENSURED_PATHS: set[str] = set()


def _ensure_tables(conn: Any) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS app_preferences (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS series_metadata_links (
            series_url TEXT PRIMARY KEY,
            source TEXT NOT NULL DEFAULT '',
            raw_title TEXT NOT NULL DEFAULT '',
            canonical_key TEXT NOT NULL DEFAULT '',
            season_number INTEGER NOT NULL DEFAULT 1,
            manual_override INTEGER NOT NULL DEFAULT 0,
            disabled INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS canonical_metadata_cache (
            canonical_key TEXT NOT NULL,
            locale TEXT NOT NULL,
            matcher_version INTEGER NOT NULL DEFAULT 1,
            provider TEXT NOT NULL DEFAULT '',
            series_json TEXT NOT NULL DEFAULT '{}',
            episodes_json TEXT NOT NULL DEFAULT '{}',
            updated_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            PRIMARY KEY (canonical_key, locale)
        )
        """
    )


def _read_pref(key: str, default: Any = None) -> Any:
    try:
        with sqlite_connection() as conn:
            _ensure_tables(conn)
            row = conn.execute("SELECT value FROM app_preferences WHERE key=?", (key,)).fetchone()
            if not row:
                return default
            return json.loads(row["value"])
    except Exception:
        return default


def _write_pref(key: str, value: Any) -> None:
    payload = json.dumps(value, ensure_ascii=False)
    with sqlite_connection() as conn:
        _ensure_tables(conn)
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "INSERT INTO app_preferences(key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, payload),
        )


def read_metadata_settings(*, include_secret: bool = False) -> dict[str, Any]:
    """Read persisted metadata enrichment settings merged with environment defaults."""
    raw = _read_pref(METADATA_SETTINGS_PREF_KEY, {})
    if not isinstance(raw, dict):
        raw = {}

    enabled = bool(raw.get("enabled", True))
    stored_key = str(raw.get("tmdbApiKey") or "").strip()
    env_key = str(settings.TMDB_API_KEY or "").strip()
    effective_key = stored_key or env_key

    pref_lang = str(raw.get("preferredLanguage") or "auto").strip()
    if pref_lang != "auto" and pref_lang not in SUPPORTED_METADATA_LOCALES:
        pref_lang = normalize_metadata_locale(pref_lang, default="auto")

    anti_spoiler = bool(raw.get("antiSpoiler", False))
    preview = f"••••{effective_key[-4:]}" if len(effective_key) >= 4 else ("••••" if effective_key else "")

    result: dict[str, Any] = {
        "enabled": enabled,
        "hasTmdbApiKey": bool(effective_key),
        "tmdbKeyPreview": preview,
        "tmdbFromEnv": bool(env_key and not stored_key),
        "preferredLanguage": pref_lang,
        "antiSpoiler": anti_spoiler,
    }
    if include_secret:
        result["tmdbApiKey"] = effective_key
    return result


def get_effective_tmdb_api_key() -> str:
    """Return user-configured TMDB API key (Preferences) or environment TMDB_API_KEY."""
    cfg = read_metadata_settings(include_secret=True)
    if not cfg.get("enabled", True):
        return ""
    return str(cfg.get("tmdbApiKey") or "").strip()


def update_metadata_settings(patch: dict[str, Any]) -> dict[str, Any]:
    """Update metadata enrichment settings cleanly without clobbering untouched fields."""
    raw = _read_pref(METADATA_SETTINGS_PREF_KEY, {})
    if not isinstance(raw, dict):
        raw = {}
    updated = dict(raw)

    if "enabled" in patch and patch["enabled"] is not None:
        updated["enabled"] = bool(patch["enabled"])
    if "antiSpoiler" in patch and patch["antiSpoiler"] is not None:
        updated["antiSpoiler"] = bool(patch["antiSpoiler"])
    if "preferredLanguage" in patch and patch["preferredLanguage"] is not None:
        lang_val = str(patch["preferredLanguage"]).strip()
        if lang_val.lower() == "auto" or not lang_val:
            updated["preferredLanguage"] = "auto"
        else:
            updated["preferredLanguage"] = normalize_metadata_locale(lang_val)
    if "tmdbApiKey" in patch and patch["tmdbApiKey"] is not None:
        updated["tmdbApiKey"] = str(patch["tmdbApiKey"]).strip()

    _write_pref(METADATA_SETTINGS_PREF_KEY, updated)
    return read_metadata_settings(include_secret=False)


def resolve_effective_locale(requested_lang: str | None) -> str:
    """Combine user preference ('auto' or explicit locale) with current request/app locale."""
    cfg = read_metadata_settings(include_secret=False)
    pref = str(cfg.get("preferredLanguage") or "auto")
    if pref != "auto":
        return normalize_metadata_locale(pref)
    return normalize_metadata_locale(requested_lang, default="en")


def normalize_series_link_url(series_url: str) -> str:
    url = (series_url or "").strip()
    if url.startswith(("http://", "https://")):
        return url.rstrip("/")
    return url


def get_series_link(series_url: str) -> dict[str, Any] | None:
    norm = normalize_series_link_url(series_url)
    if not norm:
        return None
    try:
        with sqlite_connection() as conn:
            _ensure_tables(conn)
            row = conn.execute(
                "SELECT * FROM series_metadata_links WHERE series_url=?",
                (norm,),
            ).fetchone()
            if not row:
                return None
            return {
                "seriesUrl": str(row["series_url"]),
                "source": str(row["source"] or ""),
                "rawTitle": str(row["raw_title"] or ""),
                "canonicalKey": str(row["canonical_key"] or ""),
                "seasonNumber": int(row["season_number"] or 1),
                "manualOverride": bool(row["manual_override"]),
                "disabled": bool(row["disabled"]),
                "updatedAt": str(row["updated_at"] or ""),
            }
    except Exception as exc:
        logger.debug("Unable to read series_metadata_links for %s: %s", norm, exc)
        return None


def upsert_series_link(
    series_url: str,
    *,
    source: str = "",
    raw_title: str = "",
    canonical_key: str = "",
    season_number: int = 1,
    manual_override: bool = False,
    disabled: bool = False,
) -> None:
    norm = normalize_series_link_url(series_url)
    if not norm:
        return
    now_iso = datetime.now(timezone.utc).isoformat()
    with sqlite_connection() as conn:
        _ensure_tables(conn)
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """
            INSERT INTO series_metadata_links(
                series_url, source, raw_title, canonical_key, season_number,
                manual_override, disabled, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(series_url) DO UPDATE SET
                source=excluded.source,
                raw_title=excluded.raw_title,
                canonical_key=excluded.canonical_key,
                season_number=excluded.season_number,
                manual_override=excluded.manual_override,
                disabled=excluded.disabled,
                updated_at=excluded.updated_at
            """,
            (
                norm,
                (source or "").strip(),
                (raw_title or "").strip(),
                (canonical_key or "").strip(),
                max(1, int(season_number or 1)),
                1 if manual_override else 0,
                1 if disabled else 0,
                now_iso,
            ),
        )


def delete_series_link(series_url: str) -> None:
    norm = normalize_series_link_url(series_url)
    if not norm:
        return
    with sqlite_connection() as conn:
        _ensure_tables(conn)
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DELETE FROM series_metadata_links WHERE series_url=?", (norm,))


def get_canonical_cache(
    canonical_key: str,
    locale: str,
    *,
    allow_expired: bool = False,
) -> dict[str, Any] | None:
    if not canonical_key:
        return None
    norm_locale = normalize_metadata_locale(locale)
    try:
        with sqlite_connection() as conn:
            _ensure_tables(conn)
            row = conn.execute(
                "SELECT * FROM canonical_metadata_cache WHERE canonical_key=? AND locale=?",
                (canonical_key, norm_locale),
            ).fetchone()
            if not row:
                return None
            expires_at_str = str(row["expires_at"] or "")
            is_expired = False
            if expires_at_str:
                try:
                    if datetime.fromisoformat(expires_at_str) <= datetime.now(timezone.utc):
                        is_expired = True
                except ValueError:
                    is_expired = True
            if is_expired and not allow_expired:
                return None
            series_data = json.loads(row["series_json"] or "{}")
            episodes_data = json.loads(row["episodes_json"] or "{}")
            return {
                "canonicalKey": str(row["canonical_key"]),
                "locale": str(row["locale"]),
                "matcherVersion": int(row["matcher_version"] or 1),
                "provider": str(row["provider"] or ""),
                "series": series_data if isinstance(series_data, dict) else {},
                "episodes": episodes_data if isinstance(episodes_data, dict) else {},
                "updatedAt": str(row["updated_at"] or ""),
                "expiresAt": expires_at_str,
                "expired": is_expired,
            }
    except Exception as exc:
        logger.debug("Unable to read canonical_metadata_cache for %s/%s: %s", canonical_key, norm_locale, exc)
        return None


def upsert_canonical_cache(
    canonical_key: str,
    locale: str,
    *,
    provider: str,
    series: dict[str, Any],
    episodes: dict[str, Any],
    status: str = "",
    unmatched: bool = False,
) -> None:
    if not canonical_key:
        return
    norm_locale = normalize_metadata_locale(locale)
    now = datetime.now(timezone.utc)
    if unmatched:
        expires = now + timedelta(days=_TTL_UNMATCHED_DAYS)
    elif str(status or "").upper() in ("FINISHED", "COMPLETED", "CANCELLED") or str(
        series.get("format") or ""
    ).upper() == "MOVIE":
        expires = now + timedelta(days=_TTL_FINISHED_DAYS)
    else:
        expires = now + timedelta(hours=_TTL_ONGOING_HOURS)

    with sqlite_connection() as conn:
        _ensure_tables(conn)
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """
            INSERT INTO canonical_metadata_cache(
                canonical_key, locale, matcher_version, provider,
                series_json, episodes_json, updated_at, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(canonical_key, locale) DO UPDATE SET
                matcher_version=excluded.matcher_version,
                provider=excluded.provider,
                series_json=excluded.series_json,
                episodes_json=excluded.episodes_json,
                updated_at=excluded.updated_at,
                expires_at=excluded.expires_at
            """,
            (
                canonical_key,
                norm_locale,
                EPISODE_MATCHER_VERSION,
                (provider or "").strip(),
                json.dumps(series or {}, ensure_ascii=False),
                json.dumps(episodes or {}, ensure_ascii=False),
                now.isoformat(),
                expires.isoformat(),
            ),
        )
