"""Hybrid local anime metadata enrichment, disk cover caching & FFmpeg fallback.

Enriches scanned ``local://`` series with official titles, posters, banners,
synopses, and genres using a non-blocking cascade:
  1. Local artwork already present in the series folder (poster/cover/folder.*)
  2. AniList GraphQL (no API key required)
  3. Jikan v4 / MyAnimeList fallback (no API key required)
  4. Free multilingual Wikimedia (FR -> EN) title bridge -> re-query AniList/Jikan
  5. Optional TMDB overlay (when TMDB_API_KEY is configured) & free Wikipedia
     animated film/series fallback (for Western/non-Japanese animation)
  6. Local FFmpeg frame thumbnail ONLY when online lookup confirmed ``unmatched``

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
MATCHER_VERSION = 2

_ANILIST_URL = "https://graphql.anilist.co"
_JIKAN_URL = "https://api.jikan.moe/v4/anime"
_WIKIPEDIA_FR_URL = "https://fr.wikipedia.org/w/api.php"
_WIKIPEDIA_EN_URL = "https://en.wikipedia.org/w/api.php"
_HTTP_USER_AGENT = "AnimeLab/2.0 (https://github.com/loeuf237/animelab)"

_ANILIST_SEARCH_QUERY = """
query ($search: String, $perPage: Int) {
  Page(page: 1, perPage: $perPage) {
    media(search: $search, type: ANIME) {
      id
      idMal
      format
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
_MOVIE_HINT_RE = re.compile(r"(?i)\b(?:le\s+film|the\s+movie|film|movie|gekijouban)\b")
_OVA_HINT_RE = re.compile(r"(?i)\b(?:ova|oav|sp[eé]cial)\b")
_EPISODE_SPECIAL_RE = re.compile(r"(?i)\b(?:[eé]pisode|ep\.?)\s*0*(\d{1,4})\b")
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

_COLLECTION_WORDS = frozenset({
    "musique", "musiques", "music", "ost", "soundtrack", "soundtracks",
    "amv", "amvs", "opening", "openings", "ending", "endings", "op", "ed",
    "clip", "clips", "trailer", "trailers", "pv", "cm", "bonus", "extra",
    "extras", "song", "songs", "chanson", "chansons", "generique", "generiques",
    "short", "shorts",
})
_GENERIC_MEDIA_WORDS = frozenset({
    "anime", "animes", "manga", "mangas", "video", "videos", "film", "films",
    "movie", "movies", "serie", "series", "divers", "misc", "autres", "other",
    "download", "downloads", "telechargement", "telechargements", "dossier", "folder",
})
_STOPWORDS = frozenset({
    "the", "of", "in", "on", "at", "to", "a", "an", "and", "or", "for", "from", "with", "by",
    "le", "la", "les", "de", "du", "des", "un", "une", "et", "ou", "au", "aux", "en", "dans",
    "sur", "par", "pour", "d", "l",
})

# Generic French -> English title-word glosses (no hardcoded anime titles)
_FR_TITLE_GLOSS: dict[str, str] = {
    "film": "movie",
    "epee": "sword",
    "lame": "blade",
    "empereur": "emperor",
    "mage": "wizard",
    "sorcier": "wizard",
    "sorciere": "witch",
    "roi": "king",
    "reine": "queen",
    "prince": "prince",
    "princesse": "princess",
    "chevalier": "knight",
    "chevaliers": "knights",
    "monde": "world",
    "terre": "earth",
    "ciel": "sky",
    "nuit": "night",
    "jour": "day",
    "mort": "death",
    "guerre": "war",
    "ombre": "shadow",
    "ombres": "shadows",
    "lumiere": "light",
    "coeur": "heart",
    "flamme": "flame",
    "feu": "fire",
    "glace": "ice",
    "sang": "blood",
    "couronne": "crown",
    "legende": "legend",
    "chroniques": "chronicles",
    "dernier": "last",
    "derniere": "last",
    "nouveau": "new",
    "nouvelle": "new",
    "partie": "part",
    "mouvement": "movements",
    "titans": "titan",
    "attaque": "attack",
    "demon": "demon",
    "demons": "demons",
    "chasseur": "hunter",
    "chasseurs": "hunters",
    "etoile": "star",
    "etoiles": "stars",
    "reve": "dream",
    "reves": "dreams",
    "temps": "time",
    "souvenir": "memory",
    "souvenirs": "memories",
    "voyage": "journey",
    "royaume": "kingdom",
    "empire": "empire",
    "destin": "fate",
}

_WIKI_SKIP_DESC_RE = re.compile(
    r"(?i)\b(?:"
    r"commune|d[eé]partement|r[eé]gion|ville|village|canton|fleuve|rivi[eè]re|"
    r"personnage de fiction|fictional character|page de liste|wikimedia list|"
    r"liste des|list of|[eé]v[eé]nements li[eé]s|soundtrack|discography|"
    r"footballeur|acteur|actrice|chanteur|chanteuse|homme politique|femme politique"
    r")\b"
)
_WIKI_MEDIA_DESC_RE = re.compile(
    r"(?i)\b(?:"
    r"animated(?:\s+\w+){0,3}\s+(?:film|movie|series|television|feature|short)|"
    r"animation(?:\s+\w+){0,2}\s+(?:film|series|movie)|"
    r"anime(?:\s+\w+){0,2}\s+(?:film|series|television|ova|movie)|"
    r"television\s+series|tv\s+series|feature\s+film|short\s+film|"
    r"film\s+(?:by|directed)|miniseries|original\s+video\s+animation|cartoon|"
    r"film\s+d'animation|s[eé]rie\s+d'animation|s[eé]rie\s+t[eé]l[eé]vis[eé]e"
    r")\b"
)
_WIKI_TITLE_DISAMBIG_RE = re.compile(
    r"\s*\((?:[^)]*(?:film|movie|series|anime|manga|ova|tv|animation|franchise|novel|video game)[^)]*)\)\s*$",
    re.IGNORECASE,
)
_WIKI_YEAR_RE = re.compile(r"\b(19\d{2}|20\d{2})\b")

_MIN_CONFIDENT_SCORE = 0.62
_MIN_WIKI_MEDIA_SCORE = 0.80
_UNMATCHED_RETRY_DAYS = 7

_enrichment_task: asyncio.Task[Any] | None = None
_main_loop: asyncio.AbstractEventLoop | None = None
_enrichment_status: dict[str, Any] = {
    "running": False,
    "processed": 0,
    "total": 0,
    "matched": 0,
    "unmatched": 0,
    "offline": False,
    "updatedAt": None,
}


def register_enrichment_loop(loop: asyncio.AbstractEventLoop | None) -> None:
    """Capture the active FastAPI event loop so worker threads can schedule background enrichment."""
    global _main_loop
    if loop is not None and not loop.is_closed():
        _main_loop = loop


def has_pending_local_enrichment() -> bool:
    """Return True if at least one scanned local series still needs online cover/metadata lookup."""
    from animelab.services.library.local_scanner import SCAN_INDEX_PREF_KEY, _read_pref_json

    index = _read_pref_json(SCAN_INDEX_PREF_KEY, {})
    series_map = index.get("series") if isinstance(index, dict) else None
    if not isinstance(series_map, dict) or not series_map:
        return False
    existing_all = read_all_local_metadata()
    now = datetime.now(timezone.utc)
    return any(_needs_enrichment(existing_all.get(url), now, force=False) for url in series_map)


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
    raw = (text or "").replace("œ", "oe").replace("Œ", "oe").replace("’", "'").replace("‘", "'")
    # Normalize Greek letter notations (e.g., "23β", "Episode 23 (β)", "βéta" -> "beta")
    raw = re.sub(r"β(?:[eé]ta)?", " beta ", raw, flags=re.IGNORECASE)
    raw = re.sub(r"α(?:lpha)?", " alpha ", raw, flags=re.IGNORECASE)
    raw = re.sub(r"γ(?:amma)?", " gamma ", raw, flags=re.IGNORECASE)
    raw = re.sub(r"ω(?:mega)?", " omega ", raw, flags=re.IGNORECASE)
    norm = unicodedata.normalize("NFD", raw.lower())
    norm = "".join(ch for ch in norm if unicodedata.category(ch) != "Mn")
    norm = re.sub(r"[^\w\s]", " ", norm)
    return re.sub(r"\s+", " ", norm).strip()


def _content_tokens(text: str) -> list[str]:
    norm = _normalize_text(text)
    return [tok for tok in norm.split() if len(tok) >= 2 and tok not in _STOPWORDS]


def _gloss_french_title_words(text: str) -> str:
    """Translate generic French title nouns/adjectives to English equivalents for scoring."""
    norm = _normalize_text(text)
    if not norm:
        return ""
    out: list[str] = []
    changed = False
    for tok in norm.split():
        if tok in _STOPWORDS:
            continue
        mapped = _FR_TITLE_GLOSS.get(tok)
        if mapped and mapped != tok:
            out.append(mapped)
            changed = True
        else:
            out.append(tok)
    if not changed:
        return ""
    return " ".join(out)


def _strip_html_synopsis(raw: str | None) -> str:
    if not raw:
        return ""
    text = _HTML_BR_RE.sub("\n", raw)
    text = _HTML_TAG_RE.sub("", text)
    text = html.unescape(text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _is_collection_folder(raw_title: str) -> bool:
    """Detect non-series collection folders like 'Musiques Animés', 'OST Anime', 'AMV'."""
    norm = _normalize_text(raw_title)
    tokens = [tok for tok in norm.split() if tok not in _STOPWORDS]
    if not tokens:
        return False
    has_collection = any(tok in _COLLECTION_WORDS for tok in tokens)
    if not has_collection:
        return False
    return all(tok in _COLLECTION_WORDS or tok in _GENERIC_MEDIA_WORDS for tok in tokens)


def parse_local_search_query(
    raw_title: str,
    *,
    episode_count: int | None = None,
) -> dict[str, Any]:
    """Clean a scanned folder name into high-signal anime search queries & hints."""
    original = (raw_title or "").strip()
    if not original:
        return {
            "query": "",
            "baseQuery": "",
            "seriesPrefix": "",
            "glossedQuery": "",
            "searchVariants": [],
            "fallbackSubQueries": [],
            "season": 1,
            "formatHint": "",
            "episodeHint": "",
            "episodeCount": episode_count,
            "skipReason": "empty",
        }

    # Check non-series media collection folders BEFORE noise stripping removes "ost"/"op"/"ed"
    if _is_collection_folder(original):
        return {
            "query": "",
            "baseQuery": "",
            "seriesPrefix": "",
            "glossedQuery": "",
            "searchVariants": [],
            "fallbackSubQueries": [],
            "season": 1,
            "formatHint": "",
            "episodeHint": "",
            "episodeCount": episode_count,
            "skipReason": "non_title",
        }

    # Normalize smart punctuation & Greek symbols into clean ASCII-friendly equivalents
    cleaned = original.replace("’", "'").replace("‘", "'")
    cleaned = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", cleaned)
    cleaned = cleaned.replace("_", " ").replace(".", " ")
    cleaned = re.sub(r"β(?:[eé]ta)?", "beta", cleaned, flags=re.IGNORECASE)

    season = 1
    season_match = _SEASON_EXTRACT_RE.search(cleaned)
    if season_match:
        try:
            season = max(1, int(season_match.group(1)))
        except ValueError:
            season = 1

    format_hint = ""
    if _MOVIE_HINT_RE.search(cleaned):
        format_hint = "MOVIE"
    elif _OVA_HINT_RE.search(cleaned) or _EPISODE_SPECIAL_RE.search(cleaned):
        format_hint = "OVA"

    ep_match = _EPISODE_SPECIAL_RE.search(cleaned)
    episode_hint = ep_match.group(1) if ep_match else ""

    # Preserve series prefix before explicit dash/colon separator (e.g. "Steins;Gate - Episode 23 βéta")
    series_prefix = ""
    sep_match = re.split(r"\s+[-–—:]\s+", cleaned, maxsplit=1)
    if len(sep_match) == 2:
        cand_prefix = _SEASON_EXTRACT_RE.sub(" ", sep_match[0])
        cand_prefix = _EXTRA_NOISE_RE.sub(" ", cand_prefix)
        cand_prefix = re.sub(r"[\s/\-–—:]+", " ", cand_prefix).strip()
        if len(cand_prefix) >= 2:
            series_prefix = cand_prefix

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
        return {
            "query": "",
            "baseQuery": "",
            "seriesPrefix": "",
            "glossedQuery": "",
            "searchVariants": [],
            "fallbackSubQueries": [],
            "season": season,
            "formatHint": format_hint,
            "episodeHint": episode_hint,
            "episodeCount": episode_count,
            "skipReason": "non_title",
        }

    primary = without_season or before_season
    base_query = before_season if before_season and len(before_season) >= 2 else primary
    if series_prefix and _normalize_text(series_prefix) == _normalize_text(primary):
        series_prefix = ""

    glossed_query = _gloss_french_title_words(primary)

    # Build clean ordered search variants for AniList/Jikan
    variants: list[str] = []

    def _add_variant(val: str) -> None:
        v = re.sub(r"\s+", " ", (val or "").strip())
        if len(v) >= 2 and v.lower() not in {x.lower() for x in variants}:
            variants.append(v)

    _add_variant(primary)

    # Strip "Le Film" / "The Movie" for a cleaner movie subtitle query
    if format_hint == "MOVIE":
        movie_stripped = _MOVIE_HINT_RE.sub(" ", primary)
        movie_stripped = re.sub(r"\s+", " ", movie_stripped).strip()
        if movie_stripped and movie_stripped.lower() != primary.lower():
            _add_variant(movie_stripped)

    if series_prefix:
        if episode_hint:
            _add_variant(f"{series_prefix} {episode_hint}")
        if format_hint == "MOVIE":
            # Prefix + first 2 distinctive subtitle words (e.g. "Steins;Gate Déjà Vu")
            rest = primary[len(series_prefix) :].strip() if primary.lower().startswith(series_prefix.lower()) else ""
            rest = _MOVIE_HINT_RE.sub(" ", rest)
            rest_words = [
                w for w in re.split(r"\s+", rest.strip())
                if len(w) >= 2 and _normalize_text(w) not in _STOPWORDS
            ]
            if len(rest_words) >= 2:
                _add_variant(f"{series_prefix} {' '.join(rest_words[:2])}")
            _add_variant(f"{series_prefix} Movie")
        _add_variant(series_prefix)

    if base_query != primary:
        _add_variant(base_query)

    # Late fallback sub-clauses for long dual-language titles or franchise + French subtitle
    # (e.g. "Red Eyes Sword Akame ga Kill!" -> "Akame ga Kill!",
    #  "Black Clover L'épée de l'empereur-mage" -> "Black Clover")
    fallback_subs: list[str] = []
    words = [w for w in primary.split() if w]
    if len(words) >= 4:
        sub_candidates = (
            " ".join(words[-3:]),
            " ".join(words[:2]),
            " ".join(words[:3]),
            " ".join(words[-2:]),
        )
        for sub in sub_candidates:
            if len(_normalize_text(sub)) >= 5 and sub.lower() not in {v.lower() for v in variants}:
                if sub.lower() not in {s.lower() for s in fallback_subs}:
                    fallback_subs.append(sub)

    return {
        "query": primary,
        "baseQuery": base_query,
        "seriesPrefix": series_prefix,
        "glossedQuery": glossed_query,
        "searchVariants": variants[:5],
        "fallbackSubQueries": fallback_subs[:4],
        "season": season,
        "formatHint": format_hint,
        "episodeHint": episode_hint,
        "episodeCount": episode_count,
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

    # Stopword-free content-token score (handles reordered movie subtitles like
    # "Steins;Gate Déjà Vu in the Load Region" vs "Steins;Gate The Movie Load Region of Déjà Vu")
    content1 = [tok for tok in tokens1 if tok not in _STOPWORDS]
    content2 = [tok for tok in tokens2 if tok not in _STOPWORDS]
    content_score = 0.0
    if len(content1) >= 2 and len(content2) >= 2:
        matched_c = 0.0
        for t1 in content1:
            best_tok = max(
                (1.0 if t1 == t2 else SequenceMatcher(None, t1, t2).ratio() for t2 in content2),
                default=0.0,
            )
            if best_tok >= 0.82:
                matched_c += best_tok
        content_score = matched_c / max(len(content1), len(content2))

    contain_score = 0.0
    if len(s1) >= 4 and len(s2) >= 4 and (s1 in s2 or s2 in s1):
        shorter = min(len(s1), len(s2))
        longer = max(len(s1), len(s2))
        ratio = shorter / longer
        # Require substantial coverage so a short base franchise title (e.g. "Black Clover")
        # does not falsely dominate a much longer movie/OVA subtitle folder.
        if ratio >= 0.50:
            contain_score = 0.66 + 0.29 * ratio
        else:
            contain_score = 0.42 + 0.48 * ratio

    return min(
        1.0,
        max(seq_ratio, compact_ratio * 0.98, token_score * 0.95, content_score * 0.95, contain_score),
    )


def _dual_synonym_coverage_score(query: str, titles: list[str]) -> float:
    """Detect dual-language folder names containing two known aliases of the same anime.

    Example: folder ``Red Eyes Sword Akame ga Kill!`` contains BOTH ``Red Eyes Sword``
    and ``Akame ga Kill!``, which are both aliases of the same AniList entry.
    """
    q_norm = _normalize_text(query)
    q_tokens = _content_tokens(query)
    if len(q_tokens) < 4:
        return 0.0

    matched_spans: list[str] = []
    covered_tokens: set[str] = set()
    for t in titles:
        t_norm = _normalize_text(t)
        if len(t_norm) < 5 or t_norm == q_norm:
            continue
        if t_norm in q_norm:
            t_tokens = _content_tokens(t_norm)
            if len(t_tokens) >= 2 and not set(t_tokens).issubset(covered_tokens):
                matched_spans.append(t_norm)
                covered_tokens.update(t_tokens)

    if len(matched_spans) >= 2:
        coverage = len(covered_tokens) / max(1, len(set(q_tokens)))
        if coverage >= 0.75:
            return min(0.95, 0.78 + 0.17 * coverage)
    return 0.0


def score_candidate_for_query(
    query_info: dict[str, Any],
    candidate: dict[str, Any],
    *,
    extra_queries: list[str] | None = None,
) -> float:
    season = int(query_info.get("season") or 1)
    format_hint = str(query_info.get("formatHint") or "").upper()
    episode_count = query_info.get("episodeCount")

    raw_queries = [
        q
        for q in (
            query_info.get("query"),
            query_info.get("baseQuery"),
            query_info.get("glossedQuery"),
            *(extra_queries or []),
        )
        if q
    ]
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

    dual_score = _dual_synonym_coverage_score(str(query_info.get("query") or ""), titles)
    if dual_score > best:
        best = dual_score

    # Season bonus/penalty for Season 2+
    if season >= 2 and best >= 0.55:
        joined = " ".join(_normalize_text(t) for t in titles)
        hints = _ORDINAL_SEASON_MAP.get(season, (f"season {season}", str(season)))
        if any(re.search(rf"\b{re.escape(h)}\b", joined) for h in hints):
            best = min(1.0, best + 0.12)
        elif not _SEASON_HINT_RE.search(joined):
            best = max(0.0, best - 0.06)

    # Format hint & single-file movie/OVA tie-breaker
    cand_format = str(candidate.get("format") or "").upper()
    if best >= 0.55:
        if format_hint == "MOVIE" and cand_format == "MOVIE":
            best = min(1.0, best + 0.10)
        elif format_hint == "OVA" and cand_format in ("OVA", "SPECIAL", "ONA"):
            best = min(1.0, best + 0.08)
        elif (
            episode_count == 1
            and season == 1
            and not format_hint
            and cand_format == "MOVIE"
            and len(_content_tokens(str(query_info.get("query") or ""))) >= 4
        ):
            best = min(1.0, best + 0.06)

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


def resolve_local_cover_file(cover_hash: str) -> Path | str | None:
    """Resolve a ``/api/media/local-cover/{hash}`` target safely to a disk image or SAF content:// URI."""
    if not cover_hash or not _VALID_HASH_RE.match(cover_hash):
        return None

    from animelab.services.library.local_scanner import _active_watch_roots

    meta_map = read_all_local_metadata()
    roots = [root for _, root in _active_watch_roots()]
    for s_url, meta in meta_map.items():
        if series_cover_hash(s_url) != cover_hash:
            continue
        local_file = str(meta.get("localPosterPath") or "").strip()
        if local_file.startswith("content://"):
            return local_file
        if local_file and roots:
            candidate = Path(local_file)
            if is_safe_path(candidate, roots):
                try:
                    if candidate.is_file() and 0 < candidate.stat().st_size <= _MAX_LOCAL_POSTER_BYTES:
                        return candidate.resolve()
                except OSError:
                    pass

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


def _parse_retry_after(headers: Any, default: float = 1.5) -> float:
    try:
        raw = headers.get("retry-after") or headers.get("Retry-After") if headers else None
        if raw is None:
            return default
        val = float(str(raw).strip())
        return max(0.5, min(val, 4.0))
    except (TypeError, ValueError):
        return default


async def _search_anilist_with_status(
    query: str,
    client: Any,
    *,
    limit: int = 8,
) -> tuple[list[dict[str, Any]], bool, bool]:
    """Query AniList GraphQL with single 429 retry. Returns (candidates, reachable, rate_limited)."""
    q = (query or "").strip()
    if not q:
        return [], True, False
    for attempt in range(2):
        try:
            resp = await client.request(
                "POST",
                _ANILIST_URL,
                headers={"Content-Type": "application/json", "Accept": "application/json"},
                json={"query": _ANILIST_SEARCH_QUERY, "variables": {"search": q, "perPage": limit}},
                timeout=8.0,
            )
            if resp.status_code == 429:
                if attempt == 0:
                    await asyncio.sleep(_parse_retry_after(getattr(resp, "headers", None), 1.5))
                    continue
                return [], True, True
            if resp.status_code != 200:
                return [], True, False
            payload = resp.json()
            media_list = (
                payload.get("data", {}).get("Page", {}).get("media", [])
                if isinstance(payload, dict)
                else []
            )
            if not isinstance(media_list, list):
                return [], True, False
            results: list[dict[str, Any]] = []
            for item in media_list:
                if not isinstance(item, dict):
                    continue
                title_obj = item.get("title") if isinstance(item.get("title"), dict) else {}
                romaji = str(title_obj.get("romaji") or "").strip()
                english = str(title_obj.get("english") or "").strip()
                native = str(title_obj.get("native") or "").strip()
                synonyms = [
                    str(s).strip()
                    for s in (item.get("synonyms") or [])
                    if isinstance(s, str) and s.strip()
                ]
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
                    "format": str(item.get("format") or "").strip().upper(),
                    "title": canonical,
                    "romajiTitle": romaji,
                    "englishTitle": english,
                    "titles": [t for t in [english, romaji, native, *synonyms] if t],
                    "synopsis": _strip_html_synopsis(item.get("description")),
                    "coverUrl": cover_url,
                    "bannerUrl": str(item.get("bannerImage") or "").strip(),
                    "genres": [
                        str(g).strip()
                        for g in (item.get("genres") or [])
                        if isinstance(g, str) and g.strip()
                    ],
                    "year": int(item["seasonYear"]) if item.get("seasonYear") else None,
                    "score": (
                        round(float(avg_score) / 10.0, 1)
                        if isinstance(avg_score, (int, float)) and avg_score > 0
                        else None
                    ),
                    "status": str(item.get("status") or "").strip(),
                })
            return results, True, False
        except Exception as exc:
            logger.debug("AniList lookup unavailable for %r: %s", q, exc)
            return [], False, False
    return [], True, True


async def search_anilist_candidates(
    query: str,
    client: Any,
    *,
    limit: int = 8,
) -> tuple[list[dict[str, Any]], bool]:
    """Query AniList GraphQL. Returns (candidates, reachable)."""
    results, reachable, _rate_limited = await _search_anilist_with_status(query, client, limit=limit)
    return results, reachable


async def _search_jikan_with_status(
    query: str,
    client: Any,
    *,
    limit: int = 6,
) -> tuple[list[dict[str, Any]], bool, bool]:
    """Query Jikan v4 (MyAnimeList) with single 429 retry. Returns (candidates, reachable, rate_limited)."""
    q = (query or "").strip()
    if not q:
        return [], True, False
    for attempt in range(2):
        try:
            url = f"{_JIKAN_URL}?q={quote_plus(q)}&limit={limit}"
            resp = await client.get(url, timeout=7.5)
            if resp.status_code == 429:
                if attempt == 0:
                    await asyncio.sleep(_parse_retry_after(getattr(resp, "headers", None), 1.5))
                    continue
                return [], True, True
            if resp.status_code != 200:
                return [], True, False
            payload = resp.json()
            data_list = payload.get("data", []) if isinstance(payload, dict) else []
            if not isinstance(data_list, list):
                return [], True, False
            results: list[dict[str, Any]] = []
            for item in data_list:
                if not isinstance(item, dict):
                    continue
                title_default = str(item.get("title") or "").strip()
                title_en = str(item.get("title_english") or "").strip()
                title_jp = str(item.get("title_japanese") or "").strip()
                syns = [
                    str(s).strip()
                    for s in (item.get("title_synonyms") or [])
                    if isinstance(s, str) and s.strip()
                ]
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
                    "format": str(item.get("type") or "").strip().upper(),
                    "title": canonical,
                    "romajiTitle": title_default,
                    "englishTitle": title_en,
                    "titles": [t for t in [title_en, title_default, title_jp, *syns] if t],
                    "synopsis": str(item.get("synopsis") or "").strip(),
                    "coverUrl": cover_url,
                    "bannerUrl": "",
                    "genres": genres,
                    "year": int(year_val) if isinstance(year_val, int) else None,
                    "score": (
                        round(float(score_val), 1)
                        if isinstance(score_val, (int, float)) and score_val > 0
                        else None
                    ),
                    "status": str(item.get("status") or "").strip(),
                })
            return results, True, False
        except Exception as exc:
            logger.debug("Jikan lookup unavailable for %r: %s", q, exc)
            return [], False, False
    return [], True, True


async def search_jikan_candidates(
    query: str,
    client: Any,
    *,
    limit: int = 6,
) -> tuple[list[dict[str, Any]], bool]:
    """Query Jikan v4 (MyAnimeList) as fallback. Returns (candidates, reachable)."""
    results, reachable, _rate_limited = await _search_jikan_with_status(query, client, limit=limit)
    return results, reachable


def _clean_wiki_title(title: str) -> str:
    return _WIKI_TITLE_DISAMBIG_RE.sub("", (title or "").strip()).strip()


def _substitute_translated_prefix(
    query: str,
    fr_title: str,
    en_title: str,
) -> tuple[list[str], list[str]]:
    """Derive (search_queries, score_queries) from a French Wikipedia -> English langlink."""
    search_qs: list[str] = []
    score_qs: list[str] = []
    q_norm = _normalize_text(query)
    fr_norm = _normalize_text(fr_title)
    en_clean = _clean_wiki_title(en_title)
    if not q_norm or not fr_norm or not en_clean:
        return search_qs, score_qs

    q_tokens = _content_tokens(query)
    fr_tokens = _content_tokens(fr_title)
    if not q_tokens or not fr_tokens:
        return search_qs, score_qs

    overlap = sum(1 for tok in fr_tokens if tok in set(q_tokens))
    fr_coverage_of_q = overlap / max(1, len(q_tokens))
    q_coverage_of_fr = overlap / max(1, len(fr_tokens))

    # Reject unrelated wiki results that don't actually overlap the folder title
    if overlap == 0 or (q_coverage_of_fr < 0.5 and fr_norm not in q_norm):
        return search_qs, score_qs

    # Case 1: FR article title covers most of the folder title (e.g.
    # "Du mouvement de la Terre" for "Orb Du mouvement de la Terre", or
    # "Red Eyes Sword: Akame ga Kill!" for "Red Eyes Sword Akame ga Kill!")
    if fr_coverage_of_q >= 0.65:
        search_qs.append(en_clean)
        score_qs.append(en_clean)
        return search_qs, score_qs

    # Case 2: FR article title is a franchise prefix/substring inside a longer subtitle
    # (e.g. "L'Attaque des Titans" inside "L'Attaque des Titans Lost Girls", or
    # "Black Clover" inside "Black Clover L'épée de l'empereur-mage")
    leftover_tokens = [tok for tok in q_tokens if tok not in set(fr_tokens)]
    if leftover_tokens:
        leftover_raw = " ".join(leftover_tokens)
        combined = f"{en_clean} {leftover_raw}".strip()
        glossed_leftover = _gloss_french_title_words(leftover_raw)
        # Search with the full translated title AND the franchise title (so AniList returns OVAs/Movies)
        search_qs.append(combined)
        if glossed_leftover and glossed_leftover != leftover_raw:
            glossed_combined = f"{en_clean} {glossed_leftover}".strip()
            search_qs.append(glossed_combined)
            score_qs.append(glossed_combined)
        if en_clean not in search_qs:
            search_qs.append(en_clean)
        # Only score against the combined title (NOT bare en_clean) so the base TV series
        # does not hijack an OVA/Movie folder with an extra subtitle!
        score_qs.append(combined)

    return search_qs, score_qs


async def resolve_multilingual_queries_via_wikipedia(
    query: str,
    client: Any,
    *,
    wiki_lang: str = "fr",
) -> tuple[list[str], list[str], bool]:
    """Use free localized Wikipedia langlinks to translate localized titles into English.

    Returns ``(search_queries, score_queries, reachable)``.
    """
    q = (query or "").strip()
    if not q:
        return [], [], True
    langs_to_try = [wiki_lang] if wiki_lang and wiki_lang != "en" else []
    if "fr" not in langs_to_try:
        langs_to_try.append("fr")

    search_qs: list[str] = []
    score_qs: list[str] = []
    any_ok = False
    for lang_code in langs_to_try:
        api_base = f"https://{lang_code}.wikipedia.org/w/api.php"
        try:
            url = (
                f"{api_base}?action=query&generator=search"
                f"&gsrsearch={quote_plus(q)}&gsrlimit=3"
                f"&prop=langlinks|description&lllang=en&format=json"
            )
            resp = await client.get(url, timeout=8.5)
            any_ok = True
            if resp.status_code != 200:
                continue
            payload = resp.json()
            pages_dict = payload.get("query", {}).get("pages", {}) if isinstance(payload, dict) else {}
            if not isinstance(pages_dict, dict):
                continue

            pages = sorted(
                (p for p in pages_dict.values() if isinstance(p, dict)),
                key=lambda p: int(p.get("index") or 99),
            )
            for page in pages[:3]:
                loc_title = str(page.get("title") or "").strip()
                desc = str(page.get("description") or "").strip()
                if not loc_title:
                    continue
                if _WIKI_SKIP_DESC_RE.search(loc_title) or (desc and _WIKI_SKIP_DESC_RE.search(desc)):
                    continue
                langlinks = page.get("langlinks") or []
                if not isinstance(langlinks, list) or not langlinks:
                    continue
                en_title = str(langlinks[0].get("*") or "").strip()
                if not en_title:
                    continue
                s_qs, sc_qs = _substitute_translated_prefix(q, loc_title, en_title)
                for sq in s_qs:
                    if sq.lower() not in {x.lower() for x in search_qs}:
                        search_qs.append(sq)
                for scq in sc_qs:
                    if scq.lower() not in {x.lower() for x in score_qs}:
                        score_qs.append(scq)
            if search_qs:
                break
        except Exception as exc:
            logger.debug("Wikimedia %s->EN bridge unavailable for %r: %s", lang_code, q, exc)
    return search_qs[:4], score_qs[:4], any_ok


async def search_wikipedia_media_fallback(
    query_info: dict[str, Any],
    client: Any,
    *,
    wiki_lang: str = "en",
) -> tuple[list[dict[str, Any]], bool]:
    """Fallback for Western/non-Japanese animated films & series absent from AniList/MAL.

    Strictly gated to screen media articles (animated film/series, TV series, movie)
    with high title similarity so arbitrary folders never false-match.
    """
    q = str(query_info.get("query") or "").strip()
    if not q:
        return [], True
    target_lang = (wiki_lang or "en").strip().lower()
    ll_param = f"&lllang={quote_plus(target_lang)}" if target_lang and target_lang != "en" else ""
    try:
        url = (
            f"{_WIKIPEDIA_EN_URL}?action=query&generator=search"
            f"&gsrsearch={quote_plus(q)}&gsrlimit=3"
            f"&prop=pageimages|description|extracts{'|langlinks' if ll_param else ''}"
            f"&pilicense=any&pithumbsize=600&exintro=1&explaintext=1&exsentences=3"
            f"{ll_param}&format=json"
        )
        resp = await client.get(url, timeout=8.5)
        if resp.status_code != 200:
            return [], True
        payload = resp.json()
        pages_dict = payload.get("query", {}).get("pages", {}) if isinstance(payload, dict) else {}
        if not isinstance(pages_dict, dict):
            return [], True

        pages = sorted(
            (p for p in pages_dict.values() if isinstance(p, dict)),
            key=lambda p: int(p.get("index") or 99),
        )
        results: list[dict[str, Any]] = []
        for page in pages[:3]:
            raw_page_title = str(page.get("title") or "").strip()
            clean_title = _clean_wiki_title(raw_page_title)
            if not clean_title:
                continue
            desc = str(page.get("description") or "").strip()
            extract = str(page.get("extract") or "").strip()
            first_sentence = extract.split(". ", 1)[0] if extract else ""

            if _WIKI_SKIP_DESC_RE.search(raw_page_title) or (desc and _WIKI_SKIP_DESC_RE.search(desc)):
                continue
            media_text = f"{desc} {first_sentence}"
            if not _WIKI_MEDIA_DESC_RE.search(media_text):
                continue

            sim = max(
                compute_title_similarity(q, clean_title),
                compute_title_similarity(str(query_info.get("baseQuery") or q), clean_title),
            )
            if sim < _MIN_WIKI_MEDIA_SCORE:
                continue

            thumb = page.get("thumbnail") if isinstance(page.get("thumbnail"), dict) else {}
            cover_url = str(thumb.get("source") or "").strip()
            year_match = _WIKI_YEAR_RE.search(media_text)
            year = int(year_match.group(1)) if year_match else None

            synopsis = extract
            langlinks = page.get("langlinks") or []
            loc_title = (
                str(langlinks[0].get("*") or "").strip()
                if isinstance(langlinks, list) and langlinks and isinstance(langlinks[0], dict)
                else ""
            )
            if loc_title and target_lang and target_lang != "en":
                try:
                    loc_url = (
                        f"https://{target_lang}.wikipedia.org/w/api.php?action=query&titles={quote_plus(loc_title)}"
                        f"&prop=extracts&exintro=1&explaintext=1&exsentences=3&format=json"
                    )
                    loc_resp = await client.get(loc_url, timeout=6.0)
                    if loc_resp.status_code == 200:
                        loc_pages = (loc_resp.json().get("query", {}) or {}).get("pages", {}) or {}
                        for fp in loc_pages.values():
                            if isinstance(fp, dict) and str(fp.get("extract") or "").strip():
                                synopsis = str(fp["extract"]).strip()
                                break
                except Exception:
                    pass

            genres = ["Animation"] if re.search(r"(?i)animat|anime|cartoon", media_text) else []
            fmt = "MOVIE" if re.search(r"(?i)\b(?:film|movie)\b", media_text) else "TV"
            results.append({
                "provider": "wikipedia",
                "providerId": str(page.get("pageid") or ""),
                "malId": None,
                "format": fmt,
                "title": clean_title,
                "romajiTitle": clean_title,
                "englishTitle": clean_title,
                "titles": [t for t in [clean_title, loc_title] if t],
                "synopsis": synopsis,
                "coverUrl": cover_url,
                "bannerUrl": "",
                "genres": genres,
                "year": year,
                "score": None,
                "status": "FINISHED" if fmt == "MOVIE" else "",
            })
        return results, True
    except Exception as exc:
        logger.debug("Wikipedia media fallback unavailable for %r: %s", q, exc)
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


def _candidate_dedup_key(item: dict[str, Any]) -> str:
    if item.get("malId"):
        return f"mal:{item['malId']}"
    return f"{item.get('provider') or 'item'}:{item.get('providerId') or item.get('title')}"


async def _find_best_online_candidates(
    query_info: dict[str, Any],
    client: Any,
    *,
    include_wiki_media_fallback: bool = True,
    wiki_lang: str = "fr",
) -> tuple[list[dict[str, Any]], list[str], bool, bool]:
    """Run the full multi-stage online lookup cascade for one parsed local title.

    Returns ``(deduped_candidates, extra_score_queries, any_reachable, all_rate_limited)``.
    """
    candidates: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    searched_anilist: set[str] = set()
    searched_jikan: set[str] = set()
    extra_score_queries: list[str] = []
    any_reachable = False
    had_non_rate_limited_ok = False
    saw_rate_limit = False

    def _extend(items: list[dict[str, Any]]) -> None:
        for item in items:
            key = _candidate_dedup_key(item)
            if key not in seen_keys:
                seen_keys.add(key)
                candidates.append(item)

    def _current_best_score() -> float:
        best = 0.0
        for c in candidates:
            s = score_candidate_for_query(query_info, c, extra_queries=extra_score_queries)
            if s > best:
                best = s
        return best

    async def _query_anilist_once(q_str: str, limit: int = 8) -> tuple[bool, bool]:
        nonlocal any_reachable, had_non_rate_limited_ok, saw_rate_limit
        key = _normalize_text(q_str)
        if not key or key in searched_anilist:
            return True, False
        searched_anilist.add(key)
        ani_items, ani_ok, ani_rl = await _search_anilist_with_status(q_str, client, limit=limit)
        any_reachable = any_reachable or ani_ok
        if ani_ok and not ani_rl:
            had_non_rate_limited_ok = True
        if ani_rl:
            saw_rate_limit = True
        _extend(ani_items)
        return ani_ok, ani_rl

    async def _query_jikan_once(q_str: str, limit: int = 6) -> tuple[bool, bool]:
        nonlocal any_reachable, had_non_rate_limited_ok, saw_rate_limit
        key = _normalize_text(q_str)
        if not key or key in searched_jikan:
            return True, False
        searched_jikan.add(key)
        jikan_items, jikan_ok, jikan_rl = await _search_jikan_with_status(q_str, client, limit=limit)
        any_reachable = any_reachable or jikan_ok
        if jikan_ok and not jikan_rl:
            had_non_rate_limited_ok = True
        if jikan_rl:
            saw_rate_limit = True
        _extend(jikan_items)
        return jikan_ok, jikan_rl

    # Stage 1: AniList search across parsed variants (stop early on confident match)
    for variant in query_info.get("searchVariants") or [query_info["query"]]:
        ani_ok, ani_rl = await _query_anilist_once(variant, limit=8)
        if ani_rl or not ani_ok:
            break
        if _current_best_score() >= 0.85:
            break

    # Stage 2: Jikan fallback if AniList did not reach confident score
    if _current_best_score() < _MIN_CONFIDENT_SCORE:
        jikan_query = str(query_info.get("baseQuery") or query_info["query"])
        await _query_jikan_once(jikan_query, limit=6)

    # Stage 3: Free localized -> EN Wikipedia bridge for localized titles & dual-language folders
    if _current_best_score() < _MIN_CONFIDENT_SCORE:
        wiki_search_qs, wiki_score_qs, wiki_ok = await resolve_multilingual_queries_via_wikipedia(
            str(query_info.get("query") or ""), client, wiki_lang=wiki_lang
        )
        any_reachable = any_reachable or wiki_ok
        if wiki_ok:
            had_non_rate_limited_ok = True
        for scq in wiki_score_qs:
            if scq not in extra_score_queries:
                extra_score_queries.append(scq)

        for translated_q in wiki_search_qs:
            _ani_ok, ani_rl = await _query_anilist_once(translated_q, limit=8)
            if ani_rl:
                await _query_jikan_once(translated_q, limit=6)
                continue
            if _current_best_score() >= 0.85:
                break

        # If Wikipedia bridge translated the title but AniList missed, try Jikan on first translated query
        if _current_best_score() < _MIN_CONFIDENT_SCORE and wiki_search_qs:
            await _query_jikan_once(wiki_search_qs[0], limit=6)

    # Stage 4: Sub-clause fallback for long dual-language titles / franchise + French subtitle
    if _current_best_score() < _MIN_CONFIDENT_SCORE:
        for sub_q in query_info.get("fallbackSubQueries") or []:
            _ani_ok, ani_rl = await _query_anilist_once(sub_q, limit=8)
            if ani_rl:
                break
            if _current_best_score() >= _MIN_CONFIDENT_SCORE:
                break

    # Stage 5: Free Wikipedia animated film/series fallback (Western/non-Japanese animation)
    if include_wiki_media_fallback and _current_best_score() < _MIN_CONFIDENT_SCORE:
        wiki_media, wiki_ok = await search_wikipedia_media_fallback(
            query_info, client, wiki_lang=wiki_lang
        )
        any_reachable = any_reachable or wiki_ok
        if wiki_ok:
            had_non_rate_limited_ok = True
        _extend(wiki_media)

    all_rate_limited = saw_rate_limit and not had_non_rate_limited_ok and not candidates
    return candidates, extra_score_queries, any_reachable, all_rate_limited


async def search_metadata_candidates(query: str, *, season: int = 1) -> list[dict[str, Any]]:
    """Interactive multi-provider search for the manual Identify modal on local series."""
    from animelab.services.network.http import source_http
    from animelab.services.sources.tmdb import TMDB_IMAGE_BASE, tmdb_service

    q = (query or "").strip()
    if not q:
        return []
    query_info = parse_local_search_query(q)
    if not query_info.get("query"):
        query_info["query"] = q
        query_info["baseQuery"] = q
        query_info["searchVariants"] = [q]
    if season > 1:
        query_info["season"] = season

    results: list[dict[str, Any]] = []

    async with source_http.async_client(
        headers={"User-Agent": _HTTP_USER_AGENT},
        timeout=5.5,
    ) as client:
        candidates, extra_score_qs, _reachable, _rl = await _find_best_online_candidates(
            query_info, client, include_wiki_media_fallback=True
        )
        for item in candidates:
            item["matchScore"] = score_candidate_for_query(
                query_info, item, extra_queries=extra_score_qs
            )
            results.append(item)

        if tmdb_service.is_enabled:
            effective_query = query_info.get("query") or q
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
                    date_str = str(
                        tmdb_hit.get("first_air_date") or tmdb_hit.get("release_date") or ""
                    )
                    year = int(date_str[:4]) if len(date_str) >= 4 and date_str[:4].isdigit() else None
                    tmdb_cand = {
                        "provider": "tmdb",
                        "providerId": str(tmdb_hit.get("id") or ""),
                        "malId": None,
                        "format": "",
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
                    tmdb_cand["matchScore"] = score_candidate_for_query(
                        query_info, tmdb_cand, extra_queries=extra_score_qs
                    )
                    results.append(tmdb_cand)

    results.sort(key=lambda c: float(c.get("matchScore") or 0.0), reverse=True)
    return results[:10]


def _sync_metadata_into_library(series_url: str, meta: dict[str, Any]) -> None:
    """Persist metadata into local_series_metadata_v1, local_scan_index, and SQLite favorites."""
    from animelab.services.library.custom_covers import get_custom_cover_url
    from animelab.services.library.local_scanner import (
        SCAN_INDEX_PREF_KEY,
        _read_pref_json,
        _write_pref_json,
    )

    all_meta = read_all_local_metadata()
    all_meta[series_url] = meta
    write_all_local_metadata(all_meta)

    display_title = str(meta.get("canonicalTitle") or meta.get("rawTitle") or "").strip()
    custom_cover = get_custom_cover_url(series_url)
    display_cover = custom_cover or str(meta.get("coverUrl") or "").strip()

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
            "matcherVersion": MATCHER_VERSION,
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
    meta = {
        "rawTitle": raw_title,
        "canonicalTitle": str(candidate.get("title") or raw_title).strip(),
        "synopsis": str(candidate.get("synopsis") or "").strip(),
        "genres": [
            str(g).strip()
            for g in (candidate.get("genres") or [])
            if isinstance(g, str) and g.strip()
        ],
        "coverUrl": cover_url,
        "remoteCoverUrl": cover_url,
        "bannerUrl": str(candidate.get("bannerUrl") or "").strip(),
        "year": candidate.get("year"),
        "score": candidate.get("score"),
        "provider": str(candidate.get("provider") or "manual"),
        "providerId": str(candidate.get("providerId") or ""),
        "matchStatus": "manual",
        "manualOverride": True,
        "matcherVersion": MATCHER_VERSION,
        "updatedAt": now_iso,
        "retryAfter": None,
    }
    await asyncio.to_thread(_sync_metadata_into_library, series_url, meta)

    if cover_url.startswith(("http://", "https://")):
        async def _pin_bg() -> None:
            try:
                async with source_http.async_client(
                    headers={"User-Agent": _HTTP_USER_AGENT},
                    timeout=6.0,
                ) as client:
                    await pin_remote_cover_to_disk(cover_url, client)
            except Exception:
                pass

        try:
            asyncio.get_running_loop().create_task(_pin_bg())
        except RuntimeError:
            pass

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


def _needs_enrichment(cur: dict[str, Any] | None, now: datetime, *, force: bool = False) -> bool:
    if cur and cur.get("manualOverride") and not force:
        return False
    if force:
        return True
    if not cur:
        return True
    status = cur.get("matchStatus")
    if status in (None, "", "pending"):
        return True
    if status in ("matched", "manual", "disabled"):
        return False
    if status == "unmatched":
        # Automatically re-evaluate older unmatched records when matcher algorithm improves
        if int(cur.get("matcherVersion") or 1) < MATCHER_VERSION:
            return True
        retry_after = cur.get("retryAfter")
        if not retry_after:
            return True
        try:
            return datetime.fromisoformat(str(retry_after)) <= now
        except ValueError:
            return True
    return False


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
    episode_count = len(series.get("episodes") or []) or None
    existing = get_series_metadata(series_url) or {}
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()

    if not _needs_enrichment(existing, now, force=force):
        return existing

    # Step 1: Check for poster/cover image already inside the local folder (100% offline!)
    ep_file, allowed_root = await asyncio.to_thread(_first_episode_file_and_root, series_url)
    local_poster_path: Path | None = None
    if ep_file and allowed_root:
        local_poster_path = await asyncio.to_thread(discover_local_poster, ep_file, allowed_root)

    existing_saf_poster = str(existing.get("localPosterPath") or "").strip()
    if local_poster_path is not None:
        effective_local_poster = str(local_poster_path)
    elif existing_saf_poster.startswith("content://"):
        effective_local_poster = existing_saf_poster
    else:
        effective_local_poster = ""

    local_cover_url = (
        f"/api/media/local-cover/{series_cover_hash(series_url)}" if effective_local_poster else ""
    )

    query_info = parse_local_search_query(raw_title, episode_count=episode_count)
    if query_info.get("skipReason") == "non_title":
        thumb_url = local_cover_url
        if not thumb_url and ep_file:
            thumb_url = await asyncio.to_thread(extract_ffmpeg_thumbnail, ep_file, series_url)
        meta = {
            "rawTitle": raw_title,
            "canonicalTitle": "",
            "synopsis": "",
            "genres": [],
            "coverUrl": thumb_url,
            "localPosterPath": effective_local_poster,
            "remoteCoverUrl": "",
            "bannerUrl": "",
            "year": None,
            "score": None,
            "provider": "local_file" if effective_local_poster else ("ffmpeg" if thumb_url else "none"),
            "providerId": "",
            "matchStatus": "unmatched",
            "manualOverride": False,
            "matcherVersion": MATCHER_VERSION,
            "updatedAt": now_iso,
            "retryAfter": (now + timedelta(days=_UNMATCHED_RETRY_DAYS)).isoformat(),
        }
        await asyncio.to_thread(_sync_metadata_into_library, series_url, meta)
        return meta

    # Step 2: Online hybrid cascade (AniList -> Jikan -> FR/EN Wikimedia bridge -> Wikipedia media)
    own_client = client is None
    if own_client:
        http_ctx = source_http.async_client(
            headers={"User-Agent": _HTTP_USER_AGENT},
            timeout=5.5,
        )
        client = await http_ctx.__aenter__()
    else:
        http_ctx = None

    try:
        candidates, extra_score_qs, any_reachable, all_rate_limited = (
            await _find_best_online_candidates(query_info, client, include_wiki_media_fallback=True)
        )

        best_candidate: dict[str, Any] | None = None
        best_score = 0.0
        for cand in candidates:
            s = score_candidate_for_query(query_info, cand, extra_queries=extra_score_qs)
            if s > best_score:
                best_score = s
                best_candidate = cand

        # Offline or fully rate-limited: keep pending (do NOT falsely lock unmatched for 7 days)
        if not any_reachable or all_rate_limited:
            meta = {
                "rawTitle": raw_title,
                "canonicalTitle": existing.get("canonicalTitle") or "",
                "synopsis": existing.get("synopsis") or "",
                "genres": existing.get("genres") or [],
                "coverUrl": local_cover_url or existing.get("coverUrl") or "",
                "localPosterPath": effective_local_poster,
                "remoteCoverUrl": existing.get("remoteCoverUrl") or "",
                "bannerUrl": existing.get("bannerUrl") or "",
                "year": existing.get("year"),
                "score": existing.get("score"),
                "provider": (
                    "local_file" if effective_local_poster else (existing.get("provider") or "none")
                ),
                "providerId": existing.get("providerId") or "",
                "matchStatus": "pending",
                "rateLimited": bool(all_rate_limited),
                "manualOverride": False,
                "matcherVersion": MATCHER_VERSION,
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
                "localPosterPath": effective_local_poster,
                "remoteCoverUrl": remote_cover,
                "bannerUrl": str(enriched.get("bannerUrl") or "").strip(),
                "year": enriched.get("year"),
                "score": enriched.get("score"),
                "provider": str(enriched.get("provider") or "anilist"),
                "providerId": str(enriched.get("providerId") or ""),
                "matchStatus": "matched",
                "manualOverride": False,
                "matcherVersion": MATCHER_VERSION,
                "updatedAt": now_iso,
                "retryAfter": None,
            }
            await asyncio.to_thread(_sync_metadata_into_library, series_url, meta)
            return meta

        # Confirmed online but NO matching anime/animated media -> optional local FFmpeg thumbnail
        thumb_url = local_cover_url
        if not thumb_url and ep_file:
            thumb_url = await asyncio.to_thread(extract_ffmpeg_thumbnail, ep_file, series_url)

        meta = {
            "rawTitle": raw_title,
            "canonicalTitle": "",
            "synopsis": "",
            "genres": [],
            "coverUrl": thumb_url,
            "localPosterPath": effective_local_poster,
            "remoteCoverUrl": "",
            "bannerUrl": "",
            "year": None,
            "score": None,
            "provider": "local_file" if effective_local_poster else ("ffmpeg" if thumb_url else "none"),
            "providerId": "",
            "matchStatus": "unmatched",
            "manualOverride": False,
            "matcherVersion": MATCHER_VERSION,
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
    """Enrich all pending local series in the background with polite pacing."""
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

    pending = [
        url for url in targets if _needs_enrichment(existing_all.get(url), now, force=force)
    ]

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

    # Single polite worker avoids tripping AniList burst 429 limits on large local libraries
    sem = asyncio.Semaphore(1)
    consecutive_offline = 0

    async with source_http.async_client(
        headers={"User-Agent": _HTTP_USER_AGENT},
        timeout=5.5,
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
                    if res.get("rateLimited"):
                        # Polite backoff on 429 without tripping offline abort
                        await asyncio.sleep(1.5)
                    else:
                        consecutive_offline += 1
                        if consecutive_offline >= 3:
                            _enrichment_status["offline"] = True
                await asyncio.sleep(0.30)

        await asyncio.gather(*(_worker(u) for u in pending), return_exceptions=True)

    _enrichment_status["running"] = False
    _enrichment_status["updatedAt"] = datetime.now(timezone.utc).isoformat()
    return get_enrichment_status()


def schedule_local_enrichment(
    series_urls: list[str] | None = None,
    *,
    force: bool = False,
) -> bool:
    """Schedule background local metadata enrichment safely from async OR worker threads."""
    global _enrichment_task, _main_loop
    try:
        loop = asyncio.get_running_loop()
        _main_loop = loop
        on_loop = True
    except RuntimeError:
        loop = _main_loop
        on_loop = False

    if loop is None or loop.is_closed():
        return False

    if _enrichment_task is not None and not _enrichment_task.done():
        return False

    async def _runner() -> None:
        try:
            await enrich_local_library(series_urls=series_urls, force=force)
        except Exception as exc:
            logger.debug("Background local metadata enrichment stopped: %s", exc)
            _enrichment_status["running"] = False

    if on_loop:
        _enrichment_task = loop.create_task(_runner())
        return True

    def _spawn_on_main() -> None:
        global _enrichment_task
        if _enrichment_task is None or _enrichment_task.done():
            _enrichment_task = loop.create_task(_runner())

    try:
        loop.call_soon_threadsafe(_spawn_on_main)
        return True
    except RuntimeError:
        return False
