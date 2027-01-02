"""Multi-provider per-episode metadata fetcher (TMDB, AniZip, Wikipedia, Kitsu, TVMaze).

Designed for 1-2 bulk network requests per season across all 10 supported AnimeLab
languages, with smart relative-vs-absolute episode matching and zero API key required
by default.
"""

from __future__ import annotations

import html
import logging
import re
from typing import Any
from urllib.parse import quote_plus

from animelab.services.metadata.locales import (
    anizip_title_keys_for,
    normalize_metadata_locale,
    tmdb_locale_for,
    wikipedia_episode_list_query,
    wikipedia_lang_for,
)

logger = logging.getLogger("animelab.metadata.episodes")

_ANIZIP_URL = "https://api.ani.zip/mappings"
_KITSU_BASE_URL = "https://kitsu.io/api/edge"
_TVMAZE_SEARCH_URL = "https://api.tvmaze.com/singlesearch/shows"
_TMDB_BASE_URL = "https://api.themoviedb.org/3"
_TMDB_IMAGE_BASE = "https://image.tmdb.org/t/p"

_GENERIC_EP_TITLE_RE = re.compile(
    r"(?i)^(?:episode|[eé]pisode|ep\.?|episodio|folge|puntata|epis[oó]dio|серия)\s*0*\d+(?:\s*[-–—:.]?\s*0*\d+)?$"
    r"|^第\s*\d+\s*[話回集]$"
    r"|^\d+$"
    r"|^s\d{1,2}e\d{1,3}$"
)
_WIKI_CHAPTER_STUB_RE = re.compile(
    r"(?i)^\[?\s*(?:chapitres?|chapters?|tomes?|volumes?|arc|manga|tome)\s*[\d\-–—,\s]+\s*\]?\.?$"
)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WIKI_REF_RE = re.compile(r"<ref[^>]*>.*?</ref>|<ref[^/>]*/?>", re.IGNORECASE | re.DOTALL)
_WIKI_TEMPLATE_DATE_RE = re.compile(r"\{\{\s*date\s*\|([^|}]+)(?:\|[^}]*)?\}\}", re.IGNORECASE)
_WIKI_LINK_RE = re.compile(r"\[\[(?:[^|\]]+\|)?([^\]]+)\]\]")
_WIKI_TEMPLATE_RE = re.compile(r"\{\{[^{}]*\}\}")
_NON_NARRATIVE_SERIES_RE = re.compile(
    r"(?i)\b(?:all\s+)?(?:openings|endings|op\s*[/&+]\s*ed|ops?\s*[/&+]\s*eds?|"
    r"ost|original\s+soundtracks?|soundtracks?|amvs?|music\s+videos?|theme\s+songs?|"
    r"trailers|teasers|promos)\b"
)
_NON_NARRATIVE_ITEM_RE = re.compile(
    r"(?i)\b(?:opening(?:\s*#?\d+)?|ending(?:\s*#?\d+)?|op\s*#?\d+|ed\s*#?\d+|"
    r"ost|soundtrack|amv|music\s+video|theme\s+song|trailer|teaser|pv\s*\d+)\b"
)


def is_non_narrative_playlist(
    series_title: str | None,
    episodes: list[dict[str, Any]] | None = None,
) -> bool:
    """Return True for opening/ending/OST/AMV/trailer compilations that must not receive TV episode synopses."""
    title = (series_title or "").strip()
    if title and _NON_NARRATIVE_SERIES_RE.search(title):
        return True
    if not isinstance(episodes, list) or len(episodes) < 2:
        return False
    titled = [str(ep.get("title") or "").strip() for ep in episodes[:24] if isinstance(ep, dict)]
    non_empty = [t for t in titled if t]
    if len(non_empty) < 2:
        return False
    hits = sum(1 for t in non_empty if _NON_NARRATIVE_ITEM_RE.search(t))
    return (hits / len(non_empty)) >= 0.5


def classify_remote_episodes(
    series_title: str | None,
    episodes: list[dict[str, Any]] | None,
) -> None:
    """Mark non-narrative clips or poorly numbered remote entries so their source titles are preserved."""
    if not isinstance(episodes, list) or not episodes:
        return
    if is_non_narrative_playlist(series_title, episodes):
        for ep in episodes:
            if isinstance(ep, dict):
                title = str(ep.get("title") or "").strip()
                if title and not is_generic_episode_title(title):
                    ep["isStandalone"] = True
                    ep["preserveTitle"] = True
        return

    # Check mediocre/duplicate numbering on multi-item remote lists with real distinct source titles
    if len(episodes) >= 2:
        keys = [
            (int(ep.get("number") or 0), str(ep.get("version") or "").strip().upper())
            for ep in episodes
            if isinstance(ep, dict)
        ]
        bad_nums = sum(1 for num, _ in keys if num <= 0)
        dup_ratio = 1.0 - (len(set(keys)) / max(1, len(keys)))
        non_generic_titles = sum(
            1
            for ep in episodes
            if isinstance(ep, dict) and not is_generic_episode_title(str(ep.get("title") or ""))
        )
        if (dup_ratio >= 0.40 or (bad_nums / max(1, len(keys))) >= 0.40) and (
            non_generic_titles / max(1, len(episodes))
        ) >= 0.50:
            for ep in episodes:
                if isinstance(ep, dict) and not is_generic_episode_title(str(ep.get("title") or "")):
                    ep["isStandalone"] = True
                    ep["preserveTitle"] = True
            return

    # Individual standalone clips (openings/endings/OST/AMV/trailers/PVs) inside any remote list
    for ep in episodes:
        if not isinstance(ep, dict):
            continue
        title = str(ep.get("title") or "").strip()
        if title and _NON_NARRATIVE_ITEM_RE.search(title):
            ep["isStandalone"] = True
            ep["preserveTitle"] = True


def is_generic_episode_title(title: str | None) -> bool:
    clean = (title or "").strip()
    if not clean:
        return True
    return bool(_GENERIC_EP_TITLE_RE.match(clean))


def _clean_html_text(raw: str | None) -> str:
    if not raw:
        return ""
    text = _HTML_TAG_RE.sub(" ", str(raw))
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _clean_wikitext(raw: str | None) -> str:
    if not raw:
        return ""
    text = _WIKI_REF_RE.sub("", str(raw))
    text = _WIKI_TEMPLATE_DATE_RE.sub(r"\1", text)
    text = _WIKI_LINK_RE.sub(r"\1", text)
    # Strip remaining simple inline templates cleanly (max 3 passes for nested templates)
    for _ in range(3):
        next_text = _WIKI_TEMPLATE_RE.sub("", text)
        if next_text == text:
            break
        text = next_text
    text = _HTML_TAG_RE.sub(" ", text)
    text = text.replace("'''", "").replace("''", "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip(" -–—|")


def _clean_episode_entry(
    *,
    number: int,
    title: str = "",
    synopsis: str = "",
    thumbnail_url: str = "",
    release_date: str = "",
    duration: int | None = None,
    season_number: int = 1,
    absolute_number: int | None = None,
    provider: str = "",
    synopsis_locale: str = "",
    title_locale: str = "",
) -> dict[str, Any]:
    clean_title = (title or "").strip()
    if is_generic_episode_title(clean_title):
        clean_title = ""
    clean_syn = (synopsis or "").strip()
    if clean_syn and _WIKI_CHAPTER_STUB_RE.match(clean_syn):
        clean_syn = ""
    clean_dur = int(duration) if isinstance(duration, (int, float)) and duration > 0 else None
    return {
        "episodeNumber": int(number),
        "seasonNumber": max(1, int(season_number or 1)),
        "absoluteEpisodeNumber": int(absolute_number) if absolute_number else None,
        "title": clean_title,
        "synopsis": clean_syn,
        "thumbnailUrl": (thumbnail_url or "").strip(),
        "releaseDate": (release_date or "").strip(),
        "duration": clean_dur,
        "provider": provider,
        "titleLocale": title_locale if clean_title else "",
        "synopsisLocale": synopsis_locale if clean_syn else "",
    }


def _merge_episode_entry(
    existing: dict[str, Any] | None,
    incoming: dict[str, Any],
    *,
    target_locale: str,
    prefer_incoming_text: bool = False,
) -> dict[str, Any]:
    if not existing:
        return dict(incoming)
    merged = dict(existing)

    # Prefer target_locale text over fallback English text
    inc_title = incoming.get("title") or ""
    if inc_title:
        cur_title = merged.get("title") or ""
        cur_tloc = merged.get("titleLocale") or ""
        inc_tloc = incoming.get("titleLocale") or ""
        if (
            not cur_title
            or (inc_tloc == target_locale and cur_tloc != target_locale)
            or (prefer_incoming_text and (inc_tloc == target_locale or not cur_tloc))
        ):
            merged["title"] = inc_title
            merged["titleLocale"] = inc_tloc

    inc_syn = incoming.get("synopsis") or ""
    if inc_syn:
        cur_syn = merged.get("synopsis") or ""
        cur_sloc = merged.get("synopsisLocale") or ""
        inc_sloc = incoming.get("synopsisLocale") or ""
        if (
            not cur_syn
            or len(cur_syn) < 25
            or (inc_sloc == target_locale and cur_sloc != target_locale and len(inc_syn) >= 30)
            or (prefer_incoming_text and inc_sloc == target_locale and len(inc_syn) >= 25)
        ):
            merged["synopsis"] = inc_syn
            merged["synopsisLocale"] = inc_sloc

    if not merged.get("thumbnailUrl") and incoming.get("thumbnailUrl"):
        merged["thumbnailUrl"] = incoming["thumbnailUrl"]
    if not merged.get("releaseDate") and incoming.get("releaseDate"):
        merged["releaseDate"] = incoming["releaseDate"]
    if not merged.get("duration") and incoming.get("duration"):
        merged["duration"] = incoming["duration"]
    if not merged.get("absoluteEpisodeNumber") and incoming.get("absoluteEpisodeNumber"):
        merged["absoluteEpisodeNumber"] = incoming["absoluteEpisodeNumber"]
    if incoming.get("provider") and not merged.get("provider"):
        merged["provider"] = incoming["provider"]
    return merged


async def fetch_anizip_episodes(
    *,
    anilist_id: int | str | None = None,
    mal_id: int | str | None = None,
    locale: str = "en",
    client: Any,
) -> tuple[dict[str, Any], dict[int, dict[str, Any]], dict[int, dict[str, Any]]]:
    """Fetch cross-provider mappings and bulk episode metadata from api.ani.zip (0 API key).

    Returns ``(mappings, by_relative_ep, by_absolute_ep)``.
    """
    if anilist_id:
        url = f"{_ANIZIP_URL}?anilist_id={quote_plus(str(anilist_id))}"
    elif mal_id:
        url = f"{_ANIZIP_URL}?mal_id={quote_plus(str(mal_id))}"
    else:
        return {}, {}, {}

    norm_locale = normalize_metadata_locale(locale)
    title_keys = anizip_title_keys_for(norm_locale)

    try:
        resp = await client.get(url, timeout=7.5)
        if resp.status_code != 200:
            return {}, {}, {}
        payload = resp.json()
        if not isinstance(payload, dict):
            return {}, {}, {}

        mappings = payload.get("mappings") if isinstance(payload.get("mappings"), dict) else {}
        episodes_raw = payload.get("episodes") if isinstance(payload.get("episodes"), dict) else {}
        by_rel: dict[int, dict[str, Any]] = {}
        by_abs: dict[int, dict[str, Any]] = {}

        for key, ep in episodes_raw.items():
            if not isinstance(ep, dict):
                continue
            # Only regular numeric episode keys ("1", "2", ...), skip "S1", "C1", "T1"
            key_str = str(key).strip()
            if not key_str.isdigit():
                continue
            rel_key_num = int(key_str)
            ep_num = int(ep.get("episodeNumber") or rel_key_num)
            abs_num = int(ep.get("absoluteEpisodeNumber") or 0) or None
            season_num = int(ep.get("seasonNumber") or 1)

            titles_obj = ep.get("title") if isinstance(ep.get("title"), dict) else {}
            picked_title = ""
            picked_tloc = ""
            for tk in title_keys:
                val = str(titles_obj.get(tk) or "").strip()
                if val and not is_generic_episode_title(val):
                    picked_title = val
                    picked_tloc = norm_locale if tk in (norm_locale, norm_locale.split("-")[0]) else "en"
                    break

            overview = str(ep.get("overview") or "").strip()
            summary = str(ep.get("summary") or "").strip()
            synopsis = overview or summary
            image = str(ep.get("image") or "").strip()
            air_date = str(ep.get("airDate") or ep.get("airdate") or "").strip()
            runtime_raw = ep.get("runtime") or ep.get("length")
            duration = int(runtime_raw) if isinstance(runtime_raw, (int, float)) and runtime_raw > 0 else None

            entry = _clean_episode_entry(
                number=rel_key_num,
                title=picked_title,
                synopsis=synopsis,
                thumbnail_url=image,
                release_date=air_date,
                duration=duration,
                season_number=season_num,
                absolute_number=abs_num,
                provider="anizip",
                title_locale=picked_tloc,
                synopsis_locale="en" if synopsis else "",
            )
            by_rel[rel_key_num] = entry
            if ep_num != rel_key_num and ep_num not in by_rel:
                by_rel[ep_num] = entry
            if abs_num:
                by_abs[abs_num] = entry

        return mappings, by_rel, by_abs
    except Exception as exc:
        logger.debug("AniZip lookup skipped (%s): %s", url, exc)
        return {}, {}, {}


async def fetch_tmdb_season_episodes(
    tmdb_id: int | str,
    season_number: int,
    *,
    api_key: str,
    locale: str = "en",
    client: Any,
) -> dict[int, dict[str, Any]]:
    """Fetch localized episode metadata for a TMDB TV season with automatic en-US fallback."""
    if not api_key or not tmdb_id:
        return {}
    norm_locale = normalize_metadata_locale(locale)
    tmdb_lang = tmdb_locale_for(norm_locale)
    season = max(1, int(season_number or 1))
    ep_map: dict[int, dict[str, Any]] = {}

    async def _fetch_lang(lang_code: str, loc_tag: str) -> None:
        url = (
            f"{_TMDB_BASE_URL}/tv/{quote_plus(str(tmdb_id))}/season/{season}"
            f"?api_key={quote_plus(api_key)}&language={quote_plus(lang_code)}"
        )
        try:
            resp = await client.get(url, timeout=6.0)
            if resp.status_code != 200:
                return
            data = resp.json()
            for ep in data.get("episodes") or []:
                if not isinstance(ep, dict):
                    continue
                num = ep.get("episode_number")
                if not isinstance(num, int) or num <= 0:
                    continue
                still = ep.get("still_path")
                still_url = f"{_TMDB_IMAGE_BASE}/w500{still}" if still else ""
                entry = _clean_episode_entry(
                    number=num,
                    title=str(ep.get("name") or ""),
                    synopsis=str(ep.get("overview") or ""),
                    thumbnail_url=still_url,
                    release_date=str(ep.get("air_date") or ""),
                    duration=ep.get("runtime"),
                    season_number=season,
                    provider="tmdb",
                    title_locale=loc_tag,
                    synopsis_locale=loc_tag,
                )
                ep_map[num] = _merge_episode_entry(
                    ep_map.get(num), entry, target_locale=norm_locale
                )
        except Exception as exc:
            logger.debug("TMDB season %s/%s (%s) skipped: %s", tmdb_id, season, lang_code, exc)

    await _fetch_lang(tmdb_lang, norm_locale)
    needs_en = (
        tmdb_lang != "en-US"
        and (
            not ep_map
            or any(not info.get("title") or not info.get("synopsis") for info in ep_map.values())
        )
    )
    if needs_en:
        await _fetch_lang("en-US", "en")

    return ep_map


def parse_wikipedia_episode_wikitext(
    wikitext: str,
    *,
    locale: str,
) -> dict[int, dict[str, Any]]:
    """Parse structured Wikipedia episode templates across FR/EN/ES/DE/IT/PT wikis."""
    if not wikitext:
        return {}
    norm_locale = normalize_metadata_locale(locale)
    results: dict[int, dict[str, Any]] = {}

    # Match common episode template invocations:
    # FR: {{Épisode anime ...}}, {{Liste d'épisodes/Ligne ...}}, {{Épisode ...}}
    # EN/Intl: {{Episode list ...}}
    template_starts = list(
        re.finditer(
            r"\{\{\s*(?:[ÉéEe]pisode(?:\s+anime|\s+list)?|Liste\s+d'[ée]pisodes/Ligne|Lista\s+de\s+episodios|Episodenliste/Zeile)\b",
            wikitext,
            re.IGNORECASE,
        )
    )
    if not template_starts:
        return {}

    for match in template_starts:
        start_idx = match.start()
        depth = 0
        end_idx = start_idx
        limit = min(len(wikitext), start_idx + 4500)
        i = start_idx
        while i < limit - 1:
            two = wikitext[i : i + 2]
            if two == "{{":
                depth += 1
                i += 2
                continue
            if two == "}}":
                depth -= 1
                i += 2
                if depth <= 0:
                    end_idx = i
                    break
                continue
            i += 1
        if end_idx <= start_idx:
            continue

        block = wikitext[match.end() : end_idx - 2]
        # Extract top-level | key = value fields (ignoring nested {{...}} / [[...]])
        fields: dict[str, str] = {}
        cur_chunk: list[str] = []
        t_depth = 0
        l_depth = 0
        chunks: list[str] = []
        j = 0
        while j < len(block):
            two = block[j : j + 2]
            if two == "{{":
                t_depth += 1
                cur_chunk.append(two)
                j += 2
                continue
            if two == "}}" and t_depth > 0:
                t_depth -= 1
                cur_chunk.append(two)
                j += 2
                continue
            if two == "[[":
                l_depth += 1
                cur_chunk.append(two)
                j += 2
                continue
            if two == "]]" and l_depth > 0:
                l_depth -= 1
                cur_chunk.append(two)
                j += 2
                continue
            if block[j] == "|" and t_depth == 0 and l_depth == 0:
                chunks.append("".join(cur_chunk))
                cur_chunk = []
            else:
                cur_chunk.append(block[j])
            j += 1
        if cur_chunk:
            chunks.append("".join(cur_chunk))

        for chunk in chunks:
            if "=" not in chunk:
                continue
            k, v = chunk.split("=", 1)
            k_norm = re.sub(r"[^a-z0-9]", "", k.strip().lower())
            if k_norm:
                fields[k_norm] = v.strip()

        num_raw = (
            fields.get("episodenumber2")
            or fields.get("numeroepisode")
            or fields.get("episodenumber")
            or fields.get("num")
            or fields.get("numero")
            or ""
        )
        num_m = re.search(r"\d+", num_raw)
        if not num_m:
            continue
        ep_num = int(num_m.group(0))
        if ep_num <= 0 or ep_num > 3000:
            continue

        title_raw = (
            fields.get("titrefranais")
            or fields.get("titrefrancais")
            or fields.get("title")
            or fields.get("titre")
            or fields.get("titolo")
            or fields.get("ttulo")
            or fields.get("deutschertitel")
            or ""
        )
        summary_raw = (
            fields.get("rsum")
            or fields.get("resume")
            or fields.get("courtresume")
            or fields.get("courtrsum")
            or fields.get("shortsummary")
            or fields.get("summary")
            or fields.get("trama")
            or fields.get("inhalt")
            or ""
        )
        date_raw = (
            fields.get("datesortie")
            or fields.get("originalairdate")
            or fields.get("datediffusion")
            or fields.get("date")
            or ""
        )

        clean_title = _clean_wikitext(title_raw)
        clean_summary = _clean_wikitext(summary_raw)
        # Filter out short chapter annotations like "[Chapitre 1]"
        if len(clean_summary) < 40 or _WIKI_CHAPTER_STUB_RE.match(clean_summary):
            clean_summary = ""
        clean_date = _clean_wikitext(date_raw)
        if len(clean_date) > 32:
            clean_date = ""

        if not clean_title and not clean_summary:
            continue

        results[ep_num] = _clean_episode_entry(
            number=ep_num,
            title=clean_title,
            synopsis=clean_summary,
            release_date=clean_date,
            provider="wikipedia",
            title_locale=norm_locale if clean_title else "",
            synopsis_locale=norm_locale if clean_summary else "",
        )

    return results


async def fetch_wikipedia_localized_episodes(
    series_title: str,
    *,
    locale: str,
    client: Any,
) -> dict[int, dict[str, Any]]:
    """Fetch localized episode titles/summaries from {lang}.wikipedia.org (0 API key)."""
    if not series_title:
        return {}
    wiki_lang = wikipedia_lang_for(locale)
    base_api = f"https://{wiki_lang}.wikipedia.org/w/api.php"
    query = wikipedia_episode_list_query(locale, series_title)

    try:
        search_url = (
            f"{base_api}?action=query&list=search&srsearch={quote_plus(query)}"
            f"&srlimit=3&format=json"
        )
        resp = await client.get(search_url, timeout=6.5)
        if resp.status_code != 200:
            return {}
        hits = (resp.json().get("query", {}) or {}).get("search") or []
        if not isinstance(hits, list) or not hits:
            return {}

        # Prefer an actual episode list article matching the series title
        target_page = ""
        title_tokens = {
            tok for tok in re.findall(r"[a-z0-9]{3,}", series_title.lower()) if tok not in {"the", "les", "des"}
        }
        for hit in hits:
            page_title = str(hit.get("title") or "").strip()
            low = page_title.lower()
            is_ep_list = any(
                kw in low
                for kw in (
                    "épisode",
                    "episode",
                    "episodio",
                    "episodi",
                    "episoden",
                    "серий",
                    "エピソード",
                    "حلقات",
                    "集数",
                )
            )
            if not is_ep_list:
                continue
            if not title_tokens or any(tok in low for tok in title_tokens):
                target_page = page_title
                break

        if not target_page:
            return {}

        parse_url = (
            f"{base_api}?action=parse&page={quote_plus(target_page)}"
            f"&prop=wikitext&format=json"
        )
        p_resp = await client.get(parse_url, timeout=7.5)
        if p_resp.status_code != 200:
            return {}
        wikitext = str(((p_resp.json().get("parse") or {}).get("wikitext") or {}).get("*") or "")
        return parse_wikipedia_episode_wikitext(wikitext, locale=locale)
    except Exception as exc:
        logger.debug("Wikipedia episode list lookup skipped (%s/%s): %s", wiki_lang, series_title, exc)
        return {}


async def fetch_kitsu_episodes(
    kitsu_id: int | str,
    *,
    client: Any,
    max_pages: int = 2,
) -> dict[int, dict[str, Any]]:
    """Fallback episode fetcher from Kitsu API (0 API key) when AniZip lacks overviews."""
    if not kitsu_id:
        return {}
    results: dict[int, dict[str, Any]] = {}
    offset = 0
    page_size = 20
    try:
        for _ in range(max_pages):
            url = (
                f"{_KITSU_BASE_URL}/anime/{quote_plus(str(kitsu_id))}/episodes"
                f"?page[limit]={page_size}&page[offset]={offset}"
            )
            resp = await client.get(url, timeout=6.5)
            if resp.status_code != 200:
                break
            data = resp.json().get("data") or []
            if not isinstance(data, list) or not data:
                break
            for item in data:
                attrs = item.get("attributes") if isinstance(item, dict) else None
                if not isinstance(attrs, dict):
                    continue
                num = attrs.get("number")
                if not isinstance(num, int) or num <= 0:
                    continue
                thumb_obj = attrs.get("thumbnail") if isinstance(attrs.get("thumbnail"), dict) else {}
                thumb_url = str(thumb_obj.get("original") or "").strip()
                synopsis = str(attrs.get("synopsis") or attrs.get("description") or "").strip()
                results[num] = _clean_episode_entry(
                    number=num,
                    title=str(attrs.get("canonicalTitle") or ""),
                    synopsis=synopsis,
                    thumbnail_url=thumb_url,
                    release_date=str(attrs.get("airdate") or ""),
                    duration=attrs.get("length"),
                    provider="kitsu",
                    title_locale="en",
                    synopsis_locale="en",
                )
            if len(data) < page_size:
                break
            offset += page_size
    except Exception as exc:
        logger.debug("Kitsu episodes fallback skipped (%s): %s", kitsu_id, exc)
    return results


async def fetch_tvmaze_show_and_episodes(
    query: str,
    *,
    season_number: int = 1,
    client: Any,
) -> tuple[dict[str, Any] | None, dict[int, dict[str, Any]], dict[int, dict[str, Any]]]:
    """Free Western TV/animation fallback via TVMaze (0 API key, 1 GET request)."""
    q = (query or "").strip()
    if not q:
        return None, {}, {}
    try:
        url = f"{_TVMAZE_SEARCH_URL}?q={quote_plus(q)}&embed=episodes"
        resp = await client.get(url, timeout=6.5)
        if resp.status_code != 200:
            return None, {}, {}
        show = resp.json()
        if not isinstance(show, dict) or not show.get("name"):
            return None, {}, {}

        # Require screen-series confirmation and reasonable title match
        show_name = str(show.get("name") or "").strip()
        image_obj = show.get("image") if isinstance(show.get("image"), dict) else {}
        cover_url = str(image_obj.get("original") or image_obj.get("medium") or "").strip()
        premiered = str(show.get("premiered") or "")
        year = int(premiered[:4]) if len(premiered) >= 4 and premiered[:4].isdigit() else None
        rating_obj = show.get("rating") if isinstance(show.get("rating"), dict) else {}
        score_val = rating_obj.get("average")

        series_cand = {
            "provider": "tvmaze",
            "providerId": str(show.get("id") or ""),
            "tvmazeId": int(show.get("id") or 0) or None,
            "malId": None,
            "format": "TV",
            "title": show_name,
            "romajiTitle": show_name,
            "englishTitle": show_name,
            "titles": [show_name],
            "synopsis": _clean_html_text(show.get("summary")),
            "coverUrl": cover_url,
            "bannerUrl": "",
            "genres": [str(g) for g in (show.get("genres") or []) if isinstance(g, str) and g],
            "year": year,
            "score": round(float(score_val), 1) if isinstance(score_val, (int, float)) and score_val > 0 else None,
            "status": str(show.get("status") or "").strip().upper(),
        }

        raw_eps = ((show.get("_embedded") or {}).get("episodes") or [])
        by_rel: dict[int, dict[str, Any]] = {}
        by_abs: dict[int, dict[str, Any]] = {}
        target_season = max(1, int(season_number or 1))
        abs_counter = 0

        for ep in raw_eps:
            if not isinstance(ep, dict):
                continue
            s_num = int(ep.get("season") or 1)
            e_num = int(ep.get("number") or 0)
            if e_num <= 0:
                continue
            abs_counter += 1
            ep_img = ep.get("image") if isinstance(ep.get("image"), dict) else {}
            thumb = str(ep_img.get("original") or ep_img.get("medium") or "").strip()
            entry = _clean_episode_entry(
                number=e_num,
                title=str(ep.get("name") or ""),
                synopsis=_clean_html_text(ep.get("summary")),
                thumbnail_url=thumb,
                release_date=str(ep.get("airdate") or ""),
                duration=ep.get("runtime"),
                season_number=s_num,
                absolute_number=abs_counter,
                provider="tvmaze",
                title_locale="en",
                synopsis_locale="en",
            )
            by_abs[abs_counter] = entry
            if s_num == target_season:
                by_rel[e_num] = entry

        return series_cand, by_rel, by_abs
    except Exception as exc:
        logger.debug("TVMaze lookup skipped for %r: %s", q, exc)
        return None, {}, {}


def serialize_episode_maps(
    by_rel: dict[int, dict[str, Any]],
    by_abs: dict[int, dict[str, Any]],
) -> dict[str, Any]:
    """Pack relative + absolute episode maps into compact JSON-ready structure."""
    return {
        "relative": {str(k): v for k, v in by_rel.items()},
        "absolute": {str(k): v for k, v in by_abs.items()},
    }


def merge_episode_metadata_into_list(
    episodes: list[dict[str, Any]],
    cached_episodes: dict[str, Any],
    *,
    series_cover_url: str = "",
) -> bool:
    """Non-destructively hydrate a list of episode dicts in-place. Returns True if any field changed."""
    if not episodes or not isinstance(cached_episodes, dict):
        return False

    rel_map = cached_episodes.get("relative") if isinstance(cached_episodes.get("relative"), dict) else {}
    abs_map = cached_episodes.get("absolute") if isinstance(cached_episodes.get("absolute"), dict) else {}
    if not rel_map and not abs_map:
        return False

    # Decide whether this source uses relative (1..N) or absolute (e.g. 26..37) numbering
    ep_nums = [int(ep.get("number") or 0) for ep in episodes if isinstance(ep, dict) and ep.get("number")]
    rel_hits = sum(1 for n in ep_nums if str(n) in rel_map)
    abs_hits = sum(1 for n in ep_nums if str(n) in abs_map)
    prefer_abs = abs_hits > rel_hits

    norm_cover = (series_cover_url or "").strip()
    changed = False

    for ep in episodes:
        if not isinstance(ep, dict):
            continue
        if ep.get("isStandalone") or ep.get("preserveTitle"):
            continue
        num = ep.get("number")
        if not isinstance(num, int) or num <= 0:
            continue
        key = str(num)
        meta = (abs_map.get(key) or rel_map.get(key)) if prefer_abs else (rel_map.get(key) or abs_map.get(key))
        if not isinstance(meta, dict):
            continue

        # 1. Episode title (only replace empty or generic "Episode N" titles)
        meta_title = str(meta.get("title") or "").strip()
        cur_title = str(ep.get("title") or "").strip()
        if meta_title and is_generic_episode_title(cur_title):
            ep["title"] = meta_title
            changed = True

        # 2. Episode summary (fill if missing or tiny)
        meta_syn = str(meta.get("synopsis") or "").strip()
        cur_syn = str(ep.get("synopsis") or "").strip()
        if meta_syn and len(cur_syn) < 20:
            ep["synopsis"] = meta_syn
            changed = True

        # 3. Episode thumbnail (fill if missing or identical to the repeated series poster)
        meta_thumb = str(meta.get("thumbnailUrl") or "").strip()
        cur_thumb = str(ep.get("thumbnailUrl") or "").strip()
        if meta_thumb and (not cur_thumb or (norm_cover and cur_thumb == norm_cover)):
            ep["thumbnailUrl"] = meta_thumb
            changed = True

        # 4. Air date & duration
        meta_date = str(meta.get("releaseDate") or "").strip()
        if meta_date and not str(ep.get("releaseDate") or "").strip():
            ep["releaseDate"] = meta_date
            changed = True

        meta_dur = meta.get("duration")
        if isinstance(meta_dur, int) and meta_dur > 0 and not ep.get("duration"):
            ep["duration"] = meta_dur
            changed = True

    return changed
