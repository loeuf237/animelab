"""Hybrid local anime metadata enrichment, disk cover caching & FFmpeg fallback.

Enriches scanned ``local://`` series with official titles, posters, banners,
synopses, and genres using a non-blocking cascade:
  1. Local artwork already present in the series folder (poster/cover/folder.*)
  2. AniList GraphQL (no API key required)
  3. Jikan v4 / MyAnimeList fallback (no API key required)
  4. Optional TMDB fr-FR overlay (when TMDB_API_KEY is configured)
  5. Local FFmpeg frame thumbnail ONLY when online lookup confirmed ``unmatched``

Offline behavior: network failures leave entries ``pending`` so the UI displays
the built-in generic illustrated cover and automatically retries once online.
Matched remote posters are pinned into AnimeLab's disk image cache so covers
remain available 100% offline.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
import hashlib
import html
import logging
import os
from pathlib import Path
import re
import subprocess
from typing import Any
import unicodedata
from urllib.parse import quote_plus

from animelab.core.config import settings
from animelab.db.sqlite_conn import sqlite_connection
from animelab.security.policy import is_safe_path

logger = logging.getLogger("animelab.local_metadata")

LOCAL_METADATA_PREF_KEY = "local_series_metadata_v1"
LOCAL_THUMBS_DIR = settings.CACHE_DIR / "local_thumbs"

_ANILIST_URL = "https://graphql.anilist.co"
_JIKAN_URL = "https://api.jikan.moe/v4/anime"

_ANILIST_SEARCH_QUERY = """
query ($search: String, $perPage: Int) {
  Page(page: 1, perPage: $perPage) {
    media(search: $search, type: ANIME) {
      id
      idMal
      title {
        romaji
        english
        native
      }
      synonyms
      description(asHtml: false)
      coverImage {
        extraLarge
        large
      }
      bannerImage
      genres
      seasonYear
      averageScore
      episodes
      status
    }
  }
}
"""

_LOCAL_POSTER_STEMS = ("poster", "cover", "folder", "fanart", "thumb")
_LOCAL_POSTER_EXTS = (".jpg", ".jpeg", ".png", ".webp")
_MAX_LOCAL_POSTER_BYTES = 10 * 1024 * 1024

_SEASON_EXTRACT_RE = re.compile(
    r"(?i)(?:[\s\-–—:]+)?\b(?:saison|season|s)[\s._-]*0*(\d{1,2})\b"
)
_EXTRA_NOISE_RE = re.compile(
    r"(?i)\b(?:"
    r"op\s*/\s*eng|eng\s*/\s*op|opening|ending|op|ed|ost|amv|ncop|nced|pv|cm|trailer|"
    r"vostfr|vf|vff|vfq|vo|vost|multi|dual[\s._-]?audio|dub|sub|eng|fr|fre|jpn|jap|"
    r"uncensored|uncut|bluray|bdrip|webrip|web[\s._-]?dl|remux|complete|integrale|intégrale|"
    r"1080p|720p|480p|2160p|4k|hd|fhd|uhd|x264|x265|hevc|av1|10bit"
    r")\b"
)
_SEASON_HINT_RE = re.compile(r"(?i)\b(?:season|saison|part|cour|s)[\s._-]*0*(\d{1,2})\b")
_ORDINAL_SEASON_MAP = {
    2: ("2nd", "ii", "season 2", "saison 2", "2"),
    3: ("3rd", "iii", "season 3", "saison 3", "3"),
    4: ("4th", "iv", "season 4", "saison 4", "4"),
    5: ("5th", "v", "season 5", "saison 5", "5"),
}
_HTML_BR_RE = re.compile(r"(?i)<br\s*/?>")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_VALID_HASH_RE = re.compile(r"^[0-9a-f]{8,32}$")

_MIN_CONFIDENT_SCORE = 0.62
_UNMATCHED_RETRY_DAYS = 7

_enrichment_task: asyncio.Task[Any] | None = None
_enrichment_status: dict[str, Any] = {
    "running": False,
    "processed": 0,
    "total": 0,
    "matched": 0,
    "unmatched": 0,
    "offline": False,
    "updatedAt": None,
}


def series_cover_hash(series_url: str) -> str:
    return hashlib.sha256((series_url or "").encode("utf-8")).hexdigest()[:16]


def read_all_local_metadata() -> dict[str, dict[str, Any]]:
    from animelab.services.library.local_scanner import _read_pref_json

    raw = _read_pref_json(LOCAL_METADATA_PREF_KEY, {})
    if not isinstance(raw, dict):
        return {}
    return {str(k): dict(v) for k, v in raw.items() if isinstance(v, dict)}


def write_all_local_metadata(data: dict[str, dict[str, Any]]) -> None:
    from animelab.services.library.local_scanner import _write_pref_json

    _write_pref_json(LOCAL_METADATA_PREF_KEY, data)


def get_series_metadata(series_url: str) -> dict[str, Any] | None:
    if not series_url:
        return None
    return read_all_local_metadata().get(series_url)


def get_enrichment_status() -> dict[str, Any]:
    return dict(_enrichment_status)


def _normalize_text(text: str) -> str:
    norm = unicodedata.normalize("NFD", (text or "").lower())
    norm = "".join(ch for ch in norm if unicodedata.category(ch) != "Mn")
    norm = re.sub(r"[^\w\s]", " ", norm)
    return re.sub(r"\s+", " ", norm).strip()


def _strip_html_synopsis(raw: str | None) -> str:
    if not raw:
        return ""
    text = _HTML_BR_RE.sub("\n", raw)
    text = _HTML_TAG_RE.sub("", text)
    text = html.unescape(text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def parse_local_search_query(raw_title: str) -> dict[str, Any]:
    """Clean a scanned folder name into a high-signal anime search query + season hint."""
    original = (raw_title or "").strip()
    if not original:
        return {"query": "", "baseQuery": "", "season": 1, "skipReason": "empty"}

    # Strip bracketed release tags and punctuation noise
    cleaned = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", original)
    cleaned = cleaned.replace("_", " ").replace(".", " ")

    season = 1
    season_match = _SEASON_EXTRACT_RE.search(cleaned)
    if season_match:
        try:
            season = max(1, int(season_match.group(1)))
        except ValueError:
            season = 1

    # Full cleaned query keeps subtitles (e.g. "Clannad After Story") while removing "Saison 2"
    without_season = _SEASON_EXTRACT_RE.sub(" ", cleaned)
    without_season = _EXTRA_NOISE_RE.sub(" ", without_season)
    without_season = re.sub(r"[\s/\-–—:]+", " ", without_season).strip()

    # Base query before dash/season (e.g. "Fool Night" from "Fool Night - Saison 1")
    before_season = cleaned[: season_match.start()] if season_match else cleaned
    before_season = _EXTRA_NOISE_RE.sub(" ", before_season)
    before_season = re.sub(r"[\s/\-–—:]+", " ", before_season).strip()

    # Reject pure numeric / random ID folders like "2 5449398030639867866"
    letters = sum(1 for ch in without_season if ch.isalpha())
    digits = sum(1 for ch in without_season if ch.isdigit())
    alnum = letters + digits
    if letters < 2 or (alnum >= 8 and digits / max(1, alnum) > 0.65):
        return {"query": "", "baseQuery": "", "season": season, "skipReason": "non_title"}

    primary = without_season or before_season
    return {
        "query": primary,
        "baseQuery": before_season if before_season and len(before_season) >= 2 else primary,
        "season": season,
        "skipReason": None,
    }


def compute_title_similarity(query: str, candidate: str) -> float:
    """Fuzzy title similarity in [0.0, 1.0] resilient to minor typos and punctuation."""
    s1 = _normalize_text(query)
    s2 = _normalize_text(candidate)
    if not s1 or not s2:
        return 0.0
    if s1 == s2:
        return 1.0
    if s1.replace(" ", "") == s2.replace(" ", ""):
        return 0.97

    seq_ratio = SequenceMatcher(None, s1, s2).ratio()
    compact_ratio = SequenceMatcher(None, s1.replace(" ", ""), s2.replace(" ", "")).ratio()

    tokens1 = [tok for tok in s1.split() if len(tok) >= 2]
    tokens2 = [tok for tok in s2.split() if len(tok) >= 2]
    token_score = 0.0
    if tokens1 and tokens2:
        matched_tokens = 0.0
        for t1 in tokens1:
            best_tok = max(
                (1.0 if t1 == t2 else SequenceMatcher(None, t1, t2).ratio() for t2 in tokens2),
                default=0.0,
            )
            if best_tok >= 0.8:
                matched_tokens += best_tok
        token_score = matched_tokens / max(len(tokens1), len(tokens2))

    contain_score = 0.0
    if len(s1) >= 4 and len(s2) >= 4 and (s1 in s2 or s2 in s1):
        shorter = min(len(s1), len(s2))
        longer = max(len(s1), len(s2))
        contain_score = 0.68 + 0.27 * (shorter / longer)

    return min(1.0, max(seq_ratio, compact_ratio * 0.98, token_score * 0.95, contain_score))


def score_candidate_for_query(
    query_info: dict[str, Any],
    candidate: dict[str, Any],
) -> float:
    season = int(query_info.get("season") or 1)
    raw_queries = [q for q in (query_info.get("query"), query_info.get("baseQuery")) if q]
    queries: list[str] = []
    for q in raw_queries:
        if q not in queries:
            queries.append(q)
        # Dual-language folder names like "Food Wars! Shokugeki no Soma" -> also test each clause
        for part in re.split(r"[!:/|]+", q):
            cleaned_part = part.strip()
            if len(cleaned_part) >= 4 and cleaned_part not in queries:
                queries.append(cleaned_part)
        if season >= 2:
            queries.append(f"{q} Season {season}")
            for part in re.split(r"[!:/|]+", q):
                cleaned_part = part.strip()
                if len(cleaned_part) >= 4:
                    queries.append(f"{cleaned_part} Season {season}")

    titles = [str(t) for t in (candidate.get("titles") or []) if t]
    if candidate.get("title"):
        titles.append(str(candidate["title"]))
    if not queries or not titles:
        return 0.0

    best = 0.0
    for q in queries:
        for t in titles:
            sim = compute_title_similarity(q, t)
            if sim > best:
                best = sim

    if season >= 2 and best >= 0.55:
        joined = " ".join(_normalize_text(t) for t in titles)
        hints = _ORDINAL_SEASON_MAP.get(season, (f"season {season}", str(season)))
        if any(re.search(rf"\b{re.escape(h)}\b", joined) for h in hints):
            best = min(1.0, best + 0.12)
        elif not _SEASON_HINT_RE.search(joined):
            best = max(0.0, best - 0.06)

    return round(best, 4)


def discover_local_poster(video_path: Path, allowed_root: Path) -> Path | None:
    """Look for poster/cover/folder artwork already inside the series directory."""
    try:
        resolved_video = video_path.resolve()
        resolved_root = allowed_root.resolve()
    except OSError:
        return None

    dirs_to_check = [resolved_video.parent]
    parent = resolved_video.parent.parent
    if (
        parent != resolved_video.parent
        and is_safe_path(parent, [resolved_root])
        and re.match(r"(?i)^(?:season|saison|s)[\s._-]*0*\d{1,2}$", resolved_video.parent.name)
    ):
        dirs_to_check.append(parent)

    for folder in dirs_to_check:
        if not is_safe_path(folder, [resolved_root]):
            continue
        try:
            entries = {p.name.lower(): p for p in folder.iterdir() if p.is_file()}
        except OSError:
            continue
        for stem in _LOCAL_POSTER_STEMS:
            for ext in _LOCAL_POSTER_EXTS:
                candidate = entries.get(f"{stem}{ext}")
                if candidate is None:
                    continue
                if not is_safe_path(candidate, [resolved_root]):
                    continue
                try:
                    size = candidate.stat().st_size
                    if 0 < size <= _MAX_LOCAL_POSTER_BYTES:
                        return candidate.resolve()
                except OSError:
                    continue
    return None


def resolve_local_cover_file(cover_hash: str) -> Path | None:
    """Resolve a ``/api/media/local-cover/{hash}`` target safely to an image on disk."""
    if not cover_hash or not _VALID_HASH_RE.match(cover_hash):
        return None

    # 1. Check registered local folder poster (e.g. poster.jpg)
    from animelab.services.library.local_scanner import _active_watch_roots

    meta_map = read_all_local_metadata()
    roots = [root for _, root in _active_watch_roots()]
    for s_url, meta in meta_map.items():
        if series_cover_hash(s_url) != cover_hash:
            continue
        local_file = str(meta.get("localPosterPath") or "").strip()
        if local_file and roots:
            candidate = Path(local_file)
            if is_safe_path(candidate, roots):
                try:
                    if candidate.is_file() and 0 < candidate.stat().st_size <= _MAX_LOCAL_POSTER_BYTES:
                        return candidate.resolve()
                except OSError:
                    pass

    # 2. Check FFmpeg-extracted fallback thumbnail under CACHE_DIR/local_thumbs
    thumb_path = LOCAL_THUMBS_DIR / f"{cover_hash}.jpg"
    try:
        if thumb_path.is_file() and thumb_path.stat().st_size > 0:
            resolved = thumb_path.resolve()
            if is_safe_path(resolved, [LOCAL_THUMBS_DIR.resolve()]):
                return resolved
    except OSError:
        pass
    return None


def extract_ffmpeg_thumbnail(video_path: Path, series_url: str) -> str:
    """Extract a single JPEG frame for an unmatched local series; returns cover URL or ''."""
    from animelab.media import tools as media_tools

    ffmpeg_bin = media_tools.find_tool("ffmpeg")
    if not ffmpeg_bin or not video_path.is_file():
        return ""

    cover_hash = series_cover_hash(series_url)
    LOCAL_THUMBS_DIR.mkdir(parents=True, exist_ok=True)
    target = LOCAL_THUMBS_DIR / f"{cover_hash}.jpg"
    if target.is_file() and target.stat().st_size > 1024:
        return f"/api/media/local-cover/{cover_hash}"

    seek_seconds = 5.0
    ffprobe_bin = media_tools.find_tool("ffprobe")
    if ffprobe_bin:
        try:
            probe = subprocess.run(
                [
                    ffprobe_bin,
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=nw=1:nk=1",
                    str(video_path),
                ],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            dur = float((probe.stdout or "").strip() or 0.0)
            if dur > 4.0:
                seek_seconds = min(max(dur * 0.12, 3.0), 45.0)
            elif dur > 0.5:
                seek_seconds = dur * 0.3
        except Exception:
            pass

    tmp_target = LOCAL_THUMBS_DIR / f"{cover_hash}.tmp.{os.getpid()}.jpg"
    try:
        proc = subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-ss",
                f"{seek_seconds:.2f}",
                "-i",
                str(video_path),
                "-frames:v",
                "1",
                "-vf",
                "scale=480:-2",
                "-q:v",
                "4",
                str(tmp_target),
            ],
            capture_output=True,
            timeout=12,
            check=False,
        )
        if proc.returncode == 0 and tmp_target.is_file() and tmp_target.stat().st_size > 512:
            os.replace(tmp_target, target)
            return f"/api/media/local-cover/{cover_hash}"
    except Exception as exc:
        logger.debug("FFmpeg fallback thumbnail skipped for %s: %s", video_path.name, exc)
    finally:
        tmp_target.unlink(missing_ok=True)
    return ""


async def search_anilist_candidates(
    query: str,
    client: Any,
    *,
    limit: int = 6,
) -> tuple[list[dict[str, Any]], bool]:
    """Query AniList GraphQL. Returns (candidates, reachable)."""
    q = (query or "").strip()
    if not q:
        return [], True
    try:
        resp = await client.request(
            "POST",
            _ANILIST_URL,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            json={"query": _ANILIST_SEARCH_QUERY, "variables": {"search": q, "perPage": limit}},
            timeout=4.5,
        )
        if resp.status_code == 429:
            return [], False
        if resp.status_code != 200:
            return [], True
        payload = resp.json()
        media_list = (
            payload.get("data", {}).get("Page", {}).get("media", [])
            if isinstance(payload, dict)
            else []
        )
        if not isinstance(media_list, list):
            return [], True
        results: list[dict[str, Any]] = []
        for item in media_list:
            if not isinstance(item, dict):
                continue
            title_obj = item.get("title") if isinstance(item.get("title"), dict) else {}
            romaji = str(title_obj.get("romaji") or "").strip()
            english = str(title_obj.get("english") or "").strip()
            native = str(title_obj.get("native") or "").strip()
            synonyms = [str(s).strip() for s in (item.get("synonyms") or []) if isinstance(s, str) and s.strip()]
            cover_obj = item.get("coverImage") if isinstance(item.get("coverImage"), dict) else {}
            cover_url = str(cover_obj.get("extraLarge") or cover_obj.get("large") or "").strip()
            canonical = english or romaji or native
            if not canonical:
                continue
            avg_score = item.get("averageScore")
            results.append({
                "provider": "anilist",
                "providerId": str(item.get("id") or ""),
                "malId": int(item.get("idMal") or 0) or None,
                "title": canonical,
                "romajiTitle": romaji,
                "englishTitle": english,
                "titles": [t for t in [english, romaji, native, *synonyms] if t],
                "synopsis": _strip_html_synopsis(item.get("description")),
                "coverUrl": cover_url,
                "bannerUrl": str(item.get("bannerImage") or "").strip(),
                "genres": [str(g).strip() for g in (item.get("genres") or []) if isinstance(g, str) and g.strip()],
                "year": int(item["seasonYear"]) if item.get("seasonYear") else None,
                "score": round(float(avg_score) / 10.0, 1) if isinstance(avg_score, (int, float)) and avg_score > 0 else None,
                "status": str(item.get("status") or "").strip(),
            })
        return results, True
    except Exception as exc:
        logger.debug("AniList lookup unavailable for %r: %s", q, exc)
        return [], False


async def search_jikan_candidates(
    query: str,
    client: Any,
    *,
    limit: int = 5,
) -> tuple[list[dict[str, Any]], bool]:
    """Query Jikan v4 (MyAnimeList) as fallback. Returns (candidates, reachable)."""
    q = (query or "").strip()
    if not q:
        return [], True
    try:
        url = f"{_JIKAN_URL}?q={quote_plus(q)}&limit={limit}"
        resp = await client.get(url, timeout=4.5)
        if resp.status_code == 429:
            return [], False
        if resp.status_code != 200:
            return [], True
        payload = resp.json()
        data_list = payload.get("data", []) if isinstance(payload, dict) else []
        if not isinstance(data_list, list):
            return [], True
        results: list[dict[str, Any]] = []
        for item in data_list:
            if not isinstance(item, dict):
                continue
            title_default = str(item.get("title") or "").strip()
            title_en = str(item.get("title_english") or "").strip()
            title_jp = str(item.get("title_japanese") or "").strip()
            syns = [str(s).strip() for s in (item.get("title_synonyms") or []) if isinstance(s, str) and s.strip()]
            images = item.get("images") if isinstance(item.get("images"), dict) else {}
            jpg = images.get("jpg") if isinstance(images.get("jpg"), dict) else {}
            webp = images.get("webp") if isinstance(images.get("webp"), dict) else {}
            cover_url = str(
                jpg.get("large_image_url")
                or webp.get("large_image_url")
                or jpg.get("image_url")
                or ""
            ).strip()
            canonical = title_en or title_default or title_jp
            if not canonical:
                continue
            genres = [
                str(g.get("name") or "").strip()
                for g in (item.get("genres") or [])
                if isinstance(g, dict) and g.get("name")
            ]
            score_val = item.get("score")
            year_val = item.get("year")
            results.append({
                "provider": "jikan",
                "providerId": str(item.get("mal_id") or ""),
                "malId": int(item.get("mal_id") or 0) or None,
                "title": canonical,
                "romajiTitle": title_default,
                "englishTitle": title_en,
                "titles": [t for t in [title_en, title_default, title_jp, *syns] if t],
                "synopsis": str(item.get("synopsis") or "").strip(),
                "coverUrl": cover_url,
                "bannerUrl": "",
                "genres": genres,
                "year": int(year_val) if isinstance(year_val, int) else None,
                "score": round(float(score_val), 1) if isinstance(score_val, (int, float)) and score_val > 0 else None,
                "status": str(item.get("status") or "").strip(),
            })
        return results, True
    except Exception as exc:
        logger.debug("Jikan lookup unavailable for %r: %s", q, exc)
        return [], False


async def _apply_tmdb_overlay(
    candidate: dict[str, Any],
    query_info: dict[str, Any],
    client: Any,
) -> dict[str, Any]:
    """Optionally enrich a matched candidate with French TMDB overview/banner when TMDB key is configured."""
    from animelab.services.sources.tmdb import TMDB_IMAGE_BASE, tmdb_service

    if not tmdb_service.is_enabled:
        return candidate
    try:
        search_term = str(candidate.get("title") or query_info.get("baseQuery") or "").strip()
        tmdb_hit = await tmdb_service.search_anime(search_term, client)
        if not isinstance(tmdb_hit, dict):
            return candidate
        merged = dict(candidate)
        overview = str(tmdb_hit.get("overview") or "").strip()
        if overview:
            merged["synopsis"] = overview
        poster_path = tmdb_hit.get("poster_path")
        if poster_path and not merged.get("coverUrl"):
            merged["coverUrl"] = f"{TMDB_IMAGE_BASE}/w500{poster_path}"
        backdrop_path = tmdb_hit.get("backdrop_path")
        if backdrop_path and not merged.get("bannerUrl"):
            merged["bannerUrl"] = f"{TMDB_IMAGE_BASE}/original{backdrop_path}"
        merged["tmdbId"] = tmdb_hit.get("id")
        return merged
    except Exception as exc:
        logger.debug("TMDB overlay skipped: %s", exc)
        return candidate


async def pin_remote_cover_to_disk(cover_url: str, client: Any) -> bool:
    """Download and pin a remote cover into AnimeLab's persistent disk image cache."""
    url = (cover_url or "").strip()
    if not url.startswith(("http://", "https://")):
        return False

    from animelab.media.policy import validate_media_url
    from animelab.routers.media import (
        MAX_IMAGE_SIZE,
        _get_disk_cached_image,
        _put_memory_cached_image,
        _save_disk_cached_image,
    )
    from animelab.security.policy import is_safe_url_async

    if _get_disk_cached_image(url) is not None:
        return True
    try:
        await asyncio.to_thread(validate_media_url, url)
        if not await is_safe_url_async(url):
            return False
        resp = await client.get(url, timeout=8.0, follow_redirects=True)
        if resp.status_code != 200:
            return False
        ctype = (resp.headers.get("content-type") or "image/jpeg").split(";", 1)[0].strip().lower()
        if not ctype.startswith("image/"):
            return False
        content = resp.content
        if not content or len(content) > MAX_IMAGE_SIZE:
            return False
        _put_memory_cached_image(url, content, ctype)
        await asyncio.to_thread(_save_disk_cached_image, url, content, ctype)
        return True
    except Exception as exc:
        logger.debug("Cover disk cache failed for %s: %s", url, exc)
        return False


async def search_metadata_candidates(query: str, *, season: int = 1) -> list[dict[str, Any]]:
    """Interactive multi-provider search for the manual Identify modal on local series."""
    from animelab.services.network.http import source_http
    from animelab.services.sources.tmdb import TMDB_IMAGE_BASE, tmdb_service

    q = (query or "").strip()
    if not q:
        return []
    query_info = parse_local_search_query(q)
    effective_query = query_info.get("query") or q
    if season > 1:
        query_info["season"] = season

    results: list[dict[str, Any]] = []
    seen_keys: set[str] = set()

    async with source_http.async_client(
        headers={"User-Agent": "AnimeLab/2.0"},
        timeout=5.0,
    ) as client:
        ani_items, _ = await search_anilist_candidates(effective_query, client, limit=6)
        for item in ani_items:
            key = f"mal:{item['malId']}" if item.get("malId") else f"ani:{item['providerId']}"
            if key in seen_keys:
                continue
            seen_keys.add(key)
            item["matchScore"] = score_candidate_for_query(query_info, item)
            results.append(item)

        if len(results) < 4:
            jikan_items, _ = await search_jikan_candidates(effective_query, client, limit=5)
            for item in jikan_items:
                key = f"mal:{item['malId']}" if item.get("malId") else f"jikan:{item['providerId']}"
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                item["matchScore"] = score_candidate_for_query(query_info, item)
                results.append(item)

        if tmdb_service.is_enabled:
            tmdb_hit = await tmdb_service.search_anime(effective_query, client)
            if isinstance(tmdb_hit, dict):
                t_title = str(
                    tmdb_hit.get("name")
                    or tmdb_hit.get("title")
                    or tmdb_hit.get("original_name")
                    or ""
                ).strip()
                if t_title:
                    poster = tmdb_hit.get("poster_path")
                    backdrop = tmdb_hit.get("backdrop_path")
                    date_str = str(tmdb_hit.get("first_air_date") or tmdb_hit.get("release_date") or "")
                    year = int(date_str[:4]) if len(date_str) >= 4 and date_str[:4].isdigit() else None
                    tmdb_cand = {
                        "provider": "tmdb",
                        "providerId": str(tmdb_hit.get("id") or ""),
                        "malId": None,
                        "title": t_title,
                        "romajiTitle": str(tmdb_hit.get("original_name") or t_title),
                        "englishTitle": t_title,
                        "titles": [t_title, str(tmdb_hit.get("original_name") or "")],
                        "synopsis": str(tmdb_hit.get("overview") or "").strip(),
                        "coverUrl": f"{TMDB_IMAGE_BASE}/w500{poster}" if poster else "",
                        "bannerUrl": f"{TMDB_IMAGE_BASE}/original{backdrop}" if backdrop else "",
                        "genres": [],
                        "year": year,
                        "score": round(float(tmdb_hit.get("vote_average") or 0), 1) or None,
                        "status": "",
                    }
                    tmdb_cand["matchScore"] = score_candidate_for_query(query_info, tmdb_cand)
                    results.append(tmdb_cand)

    results.sort(key=lambda c: float(c.get("matchScore") or 0.0), reverse=True)
    return results[:10]


def _sync_metadata_into_library(series_url: str, meta: dict[str, Any]) -> None:
    """Persist metadata into local_series_metadata_v1, local_scan_index, and SQLite favorites."""
    from animelab.services.library.local_scanner import (
        SCAN_INDEX_PREF_KEY,
        _read_pref_json,
        _write_pref_json,
    )

    all_meta = read_all_local_metadata()
    all_meta[series_url] = meta
    write_all_local_metadata(all_meta)

    display_title = str(meta.get("canonicalTitle") or meta.get("rawTitle") or "").strip()
    display_cover = str(meta.get("coverUrl") or "").strip()

    index = _read_pref_json(SCAN_INDEX_PREF_KEY, {})
    if isinstance(index, dict) and isinstance(index.get("series"), dict):
        series_entry = index["series"].get(series_url)
        if isinstance(series_entry, dict):
            series_entry["imageUrl"] = display_cover
            if display_title:
                series_entry["displayTitle"] = display_title
            _write_pref_json(SCAN_INDEX_PREF_KEY, index)

    with sqlite_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if display_title:
            conn.execute(
                "UPDATE favorites SET title=?, imageUrl=? WHERE url=? AND source='local'",
                (display_title, display_cover, series_url),
            )
        else:
            conn.execute(
                "UPDATE favorites SET imageUrl=? WHERE url=? AND source='local'",
                (display_cover, series_url),
            )


async def apply_manual_local_metadata(
    series_url: str,
    *,
    action: str = "apply",
    candidate: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Manually apply a user-selected match, reset to generic cover, or re-trigger auto match."""
    from animelab.services.library.local_scanner import SCAN_INDEX_PREF_KEY, _read_pref_json
    from animelab.services.network.http import source_http

    if not series_url or not series_url.startswith("local://"):
        raise ValueError("Only local:// series support metadata override.")

    index = _read_pref_json(SCAN_INDEX_PREF_KEY, {})
    series_map = index.get("series") if isinstance(index, dict) else None
    series = series_map.get(series_url) if isinstance(series_map, dict) else None
    if not isinstance(series, dict):
        raise KeyError("Local series not found.")

    raw_title = str(series.get("rawTitle") or series.get("title") or series_url)
    now_iso = datetime.now(timezone.utc).isoformat()

    if action == "reset":
        meta = {
            "rawTitle": raw_title,
            "canonicalTitle": "",
            "synopsis": "",
            "genres": [],
            "coverUrl": "",
            "remoteCoverUrl": "",
            "bannerUrl": "",
            "year": None,
            "score": None,
            "provider": "none",
            "providerId": "",
            "matchStatus": "disabled",
            "manualOverride": True,
            "updatedAt": now_iso,
            "retryAfter": None,
        }
        await asyncio.to_thread(_sync_metadata_into_library, series_url, meta)
        return meta

    if action == "auto":
        existing = read_all_local_metadata()
        existing.pop(series_url, None)
        await asyncio.to_thread(write_all_local_metadata, existing)
        return await enrich_single_local_series(series_url, force=True)

    if not isinstance(candidate, dict):
        raise ValueError("Missing metadata candidate.")

    cover_url = str(candidate.get("coverUrl") or "").strip()
    if cover_url.startswith(("http://", "https://")):
        async with source_http.async_client(
            headers={"User-Agent": "AnimeLab/2.0"},
            timeout=6.0,
        ) as client:
            await pin_remote_cover_to_disk(cover_url, client)

    meta = {
        "rawTitle": raw_title,
        "canonicalTitle": str(candidate.get("title") or raw_title).strip(),
        "synopsis": str(candidate.get("synopsis") or "").strip(),
        "genres": [str(g).strip() for g in (candidate.get("genres") or []) if isinstance(g, str) and g.strip()],
        "coverUrl": cover_url,
        "remoteCoverUrl": cover_url,
        "bannerUrl": str(candidate.get("bannerUrl") or "").strip(),
        "year": candidate.get("year"),
        "score": candidate.get("score"),
        "provider": str(candidate.get("provider") or "manual"),
        "providerId": str(candidate.get("providerId") or ""),
        "matchStatus": "manual",
        "manualOverride": True,
        "updatedAt": now_iso,
        "retryAfter": None,
    }
    await asyncio.to_thread(_sync_metadata_into_library, series_url, meta)
    return meta


def _first_episode_file_and_root(series_url: str) -> tuple[Path | None, Path | None]:
    from animelab.services.library.local_scanner import SCAN_INDEX_PREF_KEY, _read_pref_json

    index = _read_pref_json(SCAN_INDEX_PREF_KEY, {})
    if not isinstance(index, dict):
        return None, None
    series_map = index.get("series")
    tasks = index.get("tasks")
    if not isinstance(series_map, dict) or not isinstance(tasks, dict):
        return None, None
    series = series_map.get(series_url)
    if not isinstance(series, dict):
        return None, None
    for ep in series.get("episodes") or []:
        if not isinstance(ep, dict):
            continue
        tid = str(ep.get("downloadTaskId") or "")
        tmeta = tasks.get(tid)
        if isinstance(tmeta, dict) and tmeta.get("filePath") and tmeta.get("allowedRoot"):
            fp = Path(str(tmeta["filePath"]))
            root = Path(str(tmeta["allowedRoot"]))
            if fp.is_file():
                return fp, root
    return None, None


async def enrich_single_local_series(
    series_url: str,
    *,
    force: bool = False,
    client: Any | None = None,
) -> dict[str, Any]:
    """Run the hybrid enrichment cascade for one ``local://`` series."""
    from animelab.services.library.local_scanner import SCAN_INDEX_PREF_KEY, _read_pref_json
    from animelab.services.network.http import source_http

    index = _read_pref_json(SCAN_INDEX_PREF_KEY, {})
    series_map = index.get("series") if isinstance(index, dict) else None
    series = series_map.get(series_url) if isinstance(series_map, dict) else None
    if not isinstance(series, dict):
        return {"matchStatus": "missing"}

    raw_title = str(series.get("rawTitle") or series.get("title") or series_url)
    existing = get_series_metadata(series_url) or {}
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()

    if existing.get("manualOverride") and not force:
        return existing

    if not force:
        status = existing.get("matchStatus")
        if status in ("matched", "manual", "disabled"):
            return existing
        if status == "unmatched" and existing.get("retryAfter"):
            try:
                if datetime.fromisoformat(str(existing["retryAfter"])) > now:
                    return existing
            except ValueError:
                pass

    # Step 1: Check for poster/cover image already inside the local folder (100% offline!)
    ep_file, allowed_root = await asyncio.to_thread(_first_episode_file_and_root, series_url)
    local_poster_path: Path | None = None
    if ep_file and allowed_root:
        local_poster_path = await asyncio.to_thread(discover_local_poster, ep_file, allowed_root)

    local_cover_url = (
        f"/api/media/local-cover/{series_cover_hash(series_url)}" if local_poster_path else ""
    )

    query_info = parse_local_search_query(raw_title)
    if query_info.get("skipReason") == "non_title":
        # Non-anime / numeric junk folder: do NOT waste online requests; use local poster or FFmpeg thumb
        thumb_url = local_cover_url
        if not thumb_url and ep_file:
            thumb_url = await asyncio.to_thread(extract_ffmpeg_thumbnail, ep_file, series_url)
        meta = {
            "rawTitle": raw_title,
            "canonicalTitle": "",
            "synopsis": "",
            "genres": [],
            "coverUrl": thumb_url,
            "localPosterPath": str(local_poster_path) if local_poster_path else "",
            "remoteCoverUrl": "",
            "bannerUrl": "",
            "year": None,
            "score": None,
            "provider": "local_file" if local_poster_path else ("ffmpeg" if thumb_url else "none"),
            "providerId": "",
            "matchStatus": "unmatched",
            "manualOverride": False,
            "updatedAt": now_iso,
            "retryAfter": (now + timedelta(days=_UNMATCHED_RETRY_DAYS)).isoformat(),
        }
        await asyncio.to_thread(_sync_metadata_into_library, series_url, meta)
        return meta

    # Step 2: Online hybrid cascade (AniList -> Jikan -> optional TMDB FR overlay)
    own_client = client is None
    if own_client:
        http_ctx = source_http.async_client(headers={"User-Agent": "AnimeLab/2.0"}, timeout=5.0)
        client = await http_ctx.__aenter__()
    else:
        http_ctx = None

    try:
        candidates: list[dict[str, Any]] = []
        any_reachable = False

        ani_items, ani_ok = await search_anilist_candidates(query_info["query"], client, limit=6)
        any_reachable = any_reachable or ani_ok
        candidates.extend(ani_items)

        # If season subtitle search yielded nothing, retry with baseQuery
        if not candidates and query_info["baseQuery"] != query_info["query"] and ani_ok:
            ani_base, ani_base_ok = await search_anilist_candidates(
                query_info["baseQuery"], client, limit=6
            )
            any_reachable = any_reachable or ani_base_ok
            candidates.extend(ani_base)

        best_candidate: dict[str, Any] | None = None
        best_score = 0.0
        for cand in candidates:
            s = score_candidate_for_query(query_info, cand)
            if s > best_score:
                best_score = s
                best_candidate = cand

        # Step 3: Jikan (MyAnimeList) fallback if AniList missed or didn't reach threshold
        if best_score < _MIN_CONFIDENT_SCORE:
            jikan_items, jikan_ok = await search_jikan_candidates(
                query_info["baseQuery"], client, limit=5
            )
            any_reachable = any_reachable or jikan_ok
            for cand in jikan_items:
                s = score_candidate_for_query(query_info, cand)
                if s > best_score:
                    best_score = s
                    best_candidate = cand

        # Offline: keep pending + generic cover (or local poster.jpg if present) -> retry when back online
        if not any_reachable:
            meta = {
                "rawTitle": raw_title,
                "canonicalTitle": existing.get("canonicalTitle") or "",
                "synopsis": existing.get("synopsis") or "",
                "genres": existing.get("genres") or [],
                "coverUrl": local_cover_url or existing.get("coverUrl") or "",
                "localPosterPath": str(local_poster_path) if local_poster_path else "",
                "remoteCoverUrl": existing.get("remoteCoverUrl") or "",
                "bannerUrl": existing.get("bannerUrl") or "",
                "year": existing.get("year"),
                "score": existing.get("score"),
                "provider": "local_file" if local_poster_path else (existing.get("provider") or "none"),
                "providerId": existing.get("providerId") or "",
                "matchStatus": "pending",
                "manualOverride": False,
                "updatedAt": now_iso,
                "retryAfter": None,
            }
            if local_cover_url and not existing.get("coverUrl"):
                await asyncio.to_thread(_sync_metadata_into_library, series_url, meta)
            return meta

        if best_candidate is not None and best_score >= _MIN_CONFIDENT_SCORE:
            enriched = await _apply_tmdb_overlay(best_candidate, query_info, client)
            remote_cover = str(enriched.get("coverUrl") or "").strip()
            if remote_cover and not local_cover_url:
                await pin_remote_cover_to_disk(remote_cover, client)
            final_cover = local_cover_url or remote_cover
            meta = {
                "rawTitle": raw_title,
                "canonicalTitle": str(enriched.get("title") or raw_title).strip(),
                "synopsis": str(enriched.get("synopsis") or "").strip(),
                "genres": enriched.get("genres") or [],
                "coverUrl": final_cover,
                "localPosterPath": str(local_poster_path) if local_poster_path else "",
                "remoteCoverUrl": remote_cover,
                "bannerUrl": str(enriched.get("bannerUrl") or "").strip(),
                "year": enriched.get("year"),
                "score": enriched.get("score"),
                "provider": str(enriched.get("provider") or "anilist"),
                "providerId": str(enriched.get("providerId") or ""),
                "matchStatus": "matched",
                "manualOverride": False,
                "updatedAt": now_iso,
                "retryAfter": None,
            }
            await asyncio.to_thread(_sync_metadata_into_library, series_url, meta)
            return meta

        # Confirmed online but NO matching anime -> optional local FFmpeg frame thumbnail
        thumb_url = local_cover_url
        if not thumb_url and ep_file:
            thumb_url = await asyncio.to_thread(extract_ffmpeg_thumbnail, ep_file, series_url)

        meta = {
            "rawTitle": raw_title,
            "canonicalTitle": "",
            "synopsis": "",
            "genres": [],
            "coverUrl": thumb_url,
            "localPosterPath": str(local_poster_path) if local_poster_path else "",
            "remoteCoverUrl": "",
            "bannerUrl": "",
            "year": None,
            "score": None,
            "provider": "local_file" if local_poster_path else ("ffmpeg" if thumb_url else "none"),
            "providerId": "",
            "matchStatus": "unmatched",
            "manualOverride": False,
            "updatedAt": now_iso,
            "retryAfter": (now + timedelta(days=_UNMATCHED_RETRY_DAYS)).isoformat(),
        }
        await asyncio.to_thread(_sync_metadata_into_library, series_url, meta)
        return meta
    finally:
        if http_ctx is not None:
            await http_ctx.__aexit__(None, None, None)


async def enrich_local_library(
    series_urls: list[str] | None = None,
    *,
    force: bool = False,
) -> dict[str, Any]:
    """Enrich all pending local series in the background with polite concurrency & pacing."""
    from animelab.services.library.local_scanner import SCAN_INDEX_PREF_KEY, _read_pref_json
    from animelab.services.network.http import source_http

    index = _read_pref_json(SCAN_INDEX_PREF_KEY, {})
    series_map = index.get("series") if isinstance(index, dict) else None
    if not isinstance(series_map, dict) or not series_map:
        return {
            "running": False,
            "processed": 0,
            "total": 0,
            "matched": 0,
            "unmatched": 0,
            "offline": False,
            "updatedAt": datetime.now(timezone.utc).isoformat(),
        }

    targets = (
        [u for u in series_urls if u in series_map]
        if series_urls
        else list(series_map.keys())
    )
    existing_all = read_all_local_metadata()
    now = datetime.now(timezone.utc)

    pending: list[str] = []
    for url in targets:
        if force:
            if not existing_all.get(url, {}).get("manualOverride"):
                pending.append(url)
            continue
        cur = existing_all.get(url)
        if not cur or cur.get("matchStatus") in (None, "", "pending"):
            pending.append(url)
        elif cur.get("matchStatus") == "unmatched" and cur.get("retryAfter"):
            try:
                if datetime.fromisoformat(str(cur["retryAfter"])) <= now:
                    pending.append(url)
            except ValueError:
                pending.append(url)

    _enrichment_status.update({
        "running": True,
        "processed": 0,
        "total": len(pending),
        "matched": 0,
        "unmatched": 0,
        "offline": False,
        "updatedAt": now.isoformat(),
    })
    if not pending:
        _enrichment_status["running"] = False
        return get_enrichment_status()

    sem = asyncio.Semaphore(2)
    consecutive_offline = 0

    async with source_http.async_client(
        headers={"User-Agent": "AnimeLab/2.0"},
        timeout=5.0,
    ) as client:

        async def _worker(url: str) -> None:
            nonlocal consecutive_offline
            if consecutive_offline >= 3:
                return
            async with sem:
                if consecutive_offline >= 3:
                    return
                res = await enrich_single_local_series(url, force=force, client=client)
                status = res.get("matchStatus")
                _enrichment_status["processed"] += 1
                if status == "matched":
                    consecutive_offline = 0
                    _enrichment_status["matched"] += 1
                elif status == "unmatched":
                    consecutive_offline = 0
                    _enrichment_status["unmatched"] += 1
                elif status == "pending":
                    consecutive_offline += 1
                    if consecutive_offline >= 3:
                        _enrichment_status["offline"] = True
                await asyncio.sleep(0.25)

        await asyncio.gather(*(_worker(u) for u in pending), return_exceptions=True)

    _enrichment_status["running"] = False
    _enrichment_status["updatedAt"] = datetime.now(timezone.utc).isoformat()
    return get_enrichment_status()


def schedule_local_enrichment(
    series_urls: list[str] | None = None,
    *,
    force: bool = False,
) -> bool:
    """Schedule background local metadata enrichment without blocking the caller."""
    global _enrichment_task
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return False

    if _enrichment_task is not None and not _enrichment_task.done():
        return False

    async def _runner() -> None:
        try:
            await enrich_local_library(series_urls=series_urls, force=force)
        except Exception as exc:
            logger.debug("Background local metadata enrichment stopped: %s", exc)
            _enrichment_status["running"] = False

    _enrichment_task = loop.create_task(_runner())
    return True
