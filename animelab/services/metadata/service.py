"""Unified non-blocking metadata & episode enrichment service across all 4 AnimeLab sources.

Covers native AnimeLab plugins, Seanime plugins, Anikku/Aniyomi extensions, and local://
watch folders through a single persistent SQLite cache and 10-language provider cascade:
  1. Series identification (AniList -> Jikan -> localized Wikipedia bridge -> TMDB / Wikipedia / TVMaze)
  2. Bulk per-episode enrichment (1-2 requests/season):
     - TMDB localized season API (when TMDB API key configured in Settings or env, using exact AniZip tmdbId)
     - AniZip (0 API key: multilingual titles, full summaries, 16:9 TVDB stills, air dates, duration, ID mappings)
     - Localized Wikipedia episode list (0 API key: localized titles & non-stub summaries in user's language)
     - Kitsu fallback (0 API key: anime overviews/stills if AniZip lacked summaries)
     - TVMaze fallback (0 API key: Western animated TV series episodes & stills)
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any
from urllib.parse import quote_plus

from animelab.services.metadata.episodes import (
    _merge_episode_entry,
    fetch_anizip_episodes,
    fetch_kitsu_episodes,
    fetch_tmdb_season_episodes,
    fetch_tvmaze_show_and_episodes,
    fetch_wikipedia_localized_episodes,
    is_generic_episode_title,
    is_non_narrative_playlist,
    merge_episode_metadata_into_list,
    serialize_episode_maps,
)
from animelab.services.metadata.locales import (
    normalize_metadata_locale,
    tmdb_locale_for,
    wikipedia_lang_for,
)
from animelab.services.metadata.store import (
    delete_series_link,
    get_canonical_cache,
    get_effective_tmdb_api_key,
    get_series_link,
    normalize_series_link_url,
    read_metadata_settings,
    resolve_effective_locale,
    upsert_canonical_cache,
    upsert_series_link,
)

logger = logging.getLogger("animelab.metadata.service")

_HTTP_USER_AGENT = "AnimeLab/2.0 (https://github.com/loeuf237/animelab)"
_INFLIGHT_LOCKS: dict[tuple[int, str, str], asyncio.Lock] = {}


def _get_inflight_lock(series_url: str, locale: str) -> asyncio.Lock:
    loop_id = id(asyncio.get_running_loop())
    key = (loop_id, normalize_series_link_url(series_url), locale)
    lock = _INFLIGHT_LOCKS.get(key)
    if lock is None:
        if len(_INFLIGHT_LOCKS) > 512:
            _INFLIGHT_LOCKS.clear()
        lock = asyncio.Lock()
        _INFLIGHT_LOCKS[key] = lock
    return lock


def _canonical_key_for_candidate(cand: dict[str, Any]) -> str:
    provider = str(cand.get("provider") or "").strip().lower()
    if provider == "anilist" and cand.get("providerId"):
        return f"anilist:{cand['providerId']}"
    if cand.get("anilistId"):
        return f"anilist:{cand['anilistId']}"
    if cand.get("malId"):
        return f"mal:{cand['malId']}"
    if provider == "tmdb" and cand.get("providerId"):
        fmt = "movie" if str(cand.get("format") or "").upper() == "MOVIE" else "tv"
        return f"tmdb:{fmt}:{cand['providerId']}"
    if cand.get("tmdbId"):
        fmt = "movie" if str(cand.get("format") or "").upper() == "MOVIE" else "tv"
        return f"tmdb:{fmt}:{cand['tmdbId']}"
    if provider == "tvmaze" and cand.get("providerId"):
        return f"tvmaze:{cand['providerId']}"
    if provider == "wikipedia" and cand.get("providerId"):
        return f"wikipedia:{cand['providerId']}"
    pid = str(cand.get("providerId") or cand.get("title") or "").strip()
    return f"{provider or 'custom'}:{pid}" if pid else ""


def _series_needs_episode_enrichment(anime_dict: dict[str, Any]) -> bool:
    episodes = anime_dict.get("episodes")
    if not isinstance(episodes, list) or not episodes:
        return not bool(str(anime_dict.get("synopsis") or "").strip())
    # If any of the first 12 episodes lacks a synopsis or has a generic title, enrich!
    sample = episodes[:12]
    for ep in sample:
        if not isinstance(ep, dict):
            continue
        if len(str(ep.get("synopsis") or "").strip()) < 20:
            return True
        if is_generic_episode_title(ep.get("title")):
            return True
    return False


def _merge_series_fields(
    anime_dict: dict[str, Any],
    series_meta: dict[str, Any],
    *,
    is_local: bool,
) -> bool:
    """Non-destructively enrich series-level metadata fields in-place."""
    if not isinstance(anime_dict, dict) or not isinstance(series_meta, dict):
        return False
    changed = False

    synopsis = str(series_meta.get("synopsis") or "").strip()
    cur_syn = str(anime_dict.get("synopsis") or "").strip()
    if synopsis and (len(cur_syn) < 40 or (is_local and not cur_syn)):
        anime_dict["synopsis"] = synopsis
        changed = True

    banner = str(series_meta.get("bannerUrl") or "").strip()
    if banner and not str(anime_dict.get("bannerUrl") or "").strip():
        anime_dict["bannerUrl"] = banner
        anime_dict["backdropUrl"] = banner
        changed = True

    cover = str(series_meta.get("coverUrl") or "").strip()
    if cover and not str(anime_dict.get("imageUrl") or "").strip():
        anime_dict["imageUrl"] = cover
        changed = True

    genres = series_meta.get("genres")
    if isinstance(genres, list) and genres and not anime_dict.get("genres"):
        anime_dict["genres"] = [str(g) for g in genres if isinstance(g, str) and g.strip()]
        changed = True

    studio = str(series_meta.get("studio") or "").strip()
    if studio and not str(anime_dict.get("studio") or "").strip():
        anime_dict["studio"] = studio
        changed = True

    release_date = str(series_meta.get("releaseDate") or series_meta.get("year") or "").strip()
    if release_date and not str(anime_dict.get("releaseDate") or "").strip():
        anime_dict["releaseDate"] = release_date
        changed = True

    tmdb_id = series_meta.get("tmdbId")
    if tmdb_id and not anime_dict.get("tmdbId"):
        try:
            anime_dict["tmdbId"] = int(tmdb_id)
            changed = True
        except (TypeError, ValueError):
            pass

    if series_meta.get("score") and not anime_dict.get("score"):
        anime_dict["score"] = series_meta["score"]
        changed = True

    if series_meta.get("provider"):
        anime_dict["metadataProvider"] = str(series_meta["provider"])

    return changed


def hydrate_detail_payload_from_cache(
    payload: dict[str, Any],
    *,
    series_url: str,
    source: str,
    requested_lang: str | None = None,
) -> dict[str, Any]:
    """Synchronously hydrate a detail API payload from SQLite cache (<2ms, 0 network calls).

    Sets ``metadataEnrichmentStatus`` to ``"ready"``, ``"pending"``, or ``"disabled"``.
    """
    if not isinstance(payload, dict) or not isinstance(payload.get("anime"), dict):
        return payload

    cfg = read_metadata_settings(include_secret=False)
    anime_dict = payload["anime"]
    is_local = (source == "local") or str(series_url).startswith("local://")

    if not cfg.get("enabled", True):
        payload["metadataEnrichmentStatus"] = "disabled"
        payload["metadataAntiSpoiler"] = bool(cfg.get("antiSpoiler", False))
        return payload

    locale = resolve_effective_locale(requested_lang)
    payload["metadataLocale"] = locale
    payload["metadataAntiSpoiler"] = bool(cfg.get("antiSpoiler", False))

    link = get_series_link(series_url)
    if link and link.get("disabled"):
        payload["metadataEnrichmentStatus"] = "disabled"
        return payload

    is_manual_override = bool(link and link.get("manualOverride"))
    episodes_list = anime_dict.get("episodes") if isinstance(anime_dict.get("episodes"), list) else None
    if not is_manual_override and is_non_narrative_playlist(anime_dict.get("title"), episodes_list):
        payload["metadataEnrichmentStatus"] = "disabled"
        return payload

    canonical_key = link.get("canonicalKey") if link else ""
    if not canonical_key and is_local:
        # Seamless bridge from PR #152/153 local_series_metadata_v1 records!
        from animelab.services.library.local_metadata import get_series_metadata

        local_meta = get_series_metadata(series_url) or {}
        if local_meta.get("matchStatus") == "disabled":
            payload["metadataEnrichmentStatus"] = "disabled"
            return payload
        if local_meta.get("matchStatus") in ("matched", "manual") and local_meta.get("providerId"):
            prov = str(local_meta.get("provider") or "anilist").lower()
            if prov in ("anilist", "mal", "wikipedia", "tvmaze"):
                canonical_key = f"{prov}:{local_meta['providerId']}"
            elif prov == "jikan":
                canonical_key = f"mal:{local_meta['providerId']}"

    cached = get_canonical_cache(canonical_key, locale, allow_expired=True) if canonical_key else None
    if cached:
        series_meta = cached.get("series") or {}
        ep_cache = cached.get("episodes") or {}
        _merge_series_fields(anime_dict, series_meta, is_local=is_local)
        episodes = anime_dict.get("episodes")
        if isinstance(episodes, list):
            merge_episode_metadata_into_list(
                episodes,
                ep_cache,
                series_cover_url=str(anime_dict.get("imageUrl") or ""),
            )
        if cached.get("expired"):
            payload["metadataEnrichmentStatus"] = "pending"
        else:
            payload["metadataEnrichmentStatus"] = "ready"
        return payload

    payload["metadataEnrichmentStatus"] = (
        "pending" if _series_needs_episode_enrichment(anime_dict) else "ready"
    )
    return payload


async def _fetch_localized_wiki_series_summary(
    series_title: str,
    *,
    locale: str,
    client: Any,
) -> str:
    """Fetch a short localized series synopsis from {lang}.wikipedia.org when TMDB key is absent."""
    wiki_lang = wikipedia_lang_for(locale)
    if wiki_lang == "en" or not series_title:
        return ""
    try:
        # Step 1: look up localized langlink from English Wikipedia (clean exact match)
        en_url = (
            f"https://en.wikipedia.org/w/api.php?action=query&generator=search"
            f"&gsrsearch={quote_plus(series_title)}&gsrlimit=2"
            f"&prop=langlinks|description&lllang={quote_plus(wiki_lang)}&format=json"
        )
        r = await client.get(en_url, timeout=5.5)
        if r.status_code != 200:
            return ""
        pages = sorted(
            (p for p in ((r.json().get("query") or {}).get("pages") or {}).values() if isinstance(p, dict)),
            key=lambda p: int(p.get("index") or 99),
        )
        target_title = ""
        for p in pages:
            desc = str(p.get("description") or "").lower()
            if any(kw in desc for kw in ("anime", "manga", "animated", "television", "film", "series", "novel")):
                ll = p.get("langlinks") or []
                if ll and isinstance(ll[0], dict) and ll[0].get("*"):
                    target_title = str(ll[0]["*"]).strip()
                    break
        if not target_title:
            return ""
        loc_url = (
            f"https://{wiki_lang}.wikipedia.org/w/api.php?action=query"
            f"&titles={quote_plus(target_title)}&prop=extracts"
            f"&exintro=1&explaintext=1&exsentences=3&format=json"
        )
        r2 = await client.get(loc_url, timeout=5.5)
        if r2.status_code != 200:
            return ""
        for fp in ((r2.json().get("query") or {}).get("pages") or {}).values():
            if isinstance(fp, dict):
                ext = str(fp.get("extract") or "").strip()
                if len(ext) >= 50:
                    return ext
    except Exception as exc:
        logger.debug("Localized Wikipedia series summary skipped (%s/%s): %s", wiki_lang, series_title, exc)
    return ""


async def _fetch_tmdb_series_info(
    tmdb_id: int | str,
    *,
    media_type: str,
    api_key: str,
    locale: str,
    client: Any,
) -> dict[str, Any]:
    if not api_key or not tmdb_id:
        return {}
    tmdb_lang = tmdb_locale_for(locale)
    kind = "movie" if media_type == "movie" else "tv"
    url = (
        f"https://api.themoviedb.org/3/{kind}/{quote_plus(str(tmdb_id))}"
        f"?api_key={quote_plus(api_key)}&language={quote_plus(tmdb_lang)}"
    )
    try:
        resp = await client.get(url, timeout=5.5)
        if resp.status_code != 200:
            return {}
        data = resp.json()
        return data if isinstance(data, dict) else {}
    except Exception as exc:
        logger.debug("TMDB series info skipped (%s/%s): %s", kind, tmdb_id, exc)
        return {}


async def _resolve_episodes_for_candidate(
    candidate: dict[str, Any],
    *,
    season_number: int,
    locale: str,
    client: Any,
    episode_count_hint: int | None = None,
) -> tuple[dict[str, Any], dict[int, dict[str, Any]], dict[int, dict[str, Any]]]:
    """Run the 1-2 request bulk episode enrichment cascade for an identified series.

    Returns ``(enriched_series_meta, by_relative_ep, by_absolute_ep)``.
    """
    norm_locale = normalize_metadata_locale(locale)
    tmdb_key = get_effective_tmdb_api_key()
    series_meta = dict(candidate)
    by_rel: dict[int, dict[str, Any]] = {}
    by_abs: dict[int, dict[str, Any]] = {}

    anilist_id = (
        candidate.get("anilistId")
        or (candidate.get("providerId") if candidate.get("provider") == "anilist" else None)
    )
    mal_id = candidate.get("malId") or (
        candidate.get("providerId") if candidate.get("provider") == "jikan" else None
    )
    tmdb_id = candidate.get("tmdbId") or (
        candidate.get("providerId") if candidate.get("provider") == "tmdb" else None
    )
    kitsu_id = candidate.get("kitsuId")
    resolved_season = max(1, int(season_number or 1))
    is_movie = str(candidate.get("format") or "").upper() == "MOVIE"

    # Tier 1 (0 API key): AniZip gives BOTH exact cross-provider IDs (tmdb, tvdb, kitsu) AND full episode list!
    if anilist_id or mal_id:
        mappings, az_rel, az_abs = await fetch_anizip_episodes(
            anilist_id=anilist_id,
            mal_id=mal_id,
            locale=norm_locale,
            client=client,
        )
        if mappings:
            if mappings.get("themoviedb_id") and not tmdb_id:
                tmdb_id = mappings["themoviedb_id"]
                series_meta["tmdbId"] = int(tmdb_id) if str(tmdb_id).isdigit() else tmdb_id
            if mappings.get("thetvdb_id"):
                series_meta["tvdbId"] = mappings["thetvdb_id"]
            if mappings.get("kitsu_id"):
                kitsu_id = mappings["kitsu_id"]
                series_meta["kitsuId"] = kitsu_id
            if mappings.get("mal_id") and not series_meta.get("malId"):
                series_meta["malId"] = mappings["mal_id"]
            if mappings.get("anilist_id") and not series_meta.get("anilistId"):
                series_meta["anilistId"] = mappings["anilist_id"]

        for num, ep in az_rel.items():
            by_rel[num] = _merge_episode_entry(by_rel.get(num), ep, target_locale=norm_locale)
            if ep.get("seasonNumber") and ep["seasonNumber"] > 1 and resolved_season == 1:
                # AniZip tells us the exact TMDB/TVDB season for multi-season AniList entries (e.g. S2)!
                resolved_season = int(ep["seasonNumber"])
        for num, ep in az_abs.items():
            by_abs[num] = _merge_episode_entry(by_abs.get(num), ep, target_locale=norm_locale)

    # Tier 2 (Optional TMDB key): native localized series synopsis + native localized episode titles & summaries!
    if tmdb_key:
        if not tmdb_id:
            from animelab.services.sources.tmdb import tmdb_service

            tmdb_hit = await tmdb_service.search_anime(
                str(candidate.get("title") or ""),
                client,
                language=tmdb_locale_for(norm_locale),
            )
            if isinstance(tmdb_hit, dict) and tmdb_hit.get("id"):
                tmdb_id = tmdb_hit["id"]
                series_meta["tmdbId"] = tmdb_id
                if tmdb_hit.get("media_type") == "movie":
                    is_movie = True

        if tmdb_id:
            tmdb_series = await _fetch_tmdb_series_info(
                tmdb_id,
                media_type="movie" if is_movie else "tv",
                api_key=tmdb_key,
                locale=norm_locale,
                client=client,
            )
            if tmdb_series:
                ov = str(tmdb_series.get("overview") or "").strip()
                if ov:
                    series_meta["synopsis"] = ov
                backdrop = tmdb_series.get("backdrop_path")
                if backdrop and not series_meta.get("bannerUrl"):
                    series_meta["bannerUrl"] = f"https://image.tmdb.org/t/p/original{backdrop}"
                poster = tmdb_series.get("poster_path")
                if poster and not series_meta.get("coverUrl"):
                    series_meta["coverUrl"] = f"https://image.tmdb.org/t/p/w500{poster}"
                date_val = tmdb_series.get("first_air_date") or tmdb_series.get("release_date")
                if date_val and not series_meta.get("releaseDate"):
                    series_meta["releaseDate"] = str(date_val)

            if not is_movie:
                tmdb_eps = await fetch_tmdb_season_episodes(
                    tmdb_id,
                    resolved_season,
                    api_key=tmdb_key,
                    locale=norm_locale,
                    client=client,
                )
                for num, ep in tmdb_eps.items():
                    by_rel[num] = _merge_episode_entry(
                        by_rel.get(num),
                        ep,
                        target_locale=norm_locale,
                        prefer_incoming_text=True,
                    )

    # Tier 3 (0 API key): Localized Wikipedia episode list overlay when user language != en
    # and episodes still miss localized titles or localized summaries (e.g. without TMDB key).
    if not is_movie and norm_locale != "en":
        missing_localized = (
            not by_rel
            or any(
                ep.get("titleLocale") != norm_locale or ep.get("synopsisLocale") != norm_locale
                for ep in list(by_rel.values())[:6]
            )
        )
        if missing_localized:
            wiki_title = str(candidate.get("englishTitle") or candidate.get("title") or "").strip()
            wiki_eps = await fetch_wikipedia_localized_episodes(
                wiki_title, locale=norm_locale, client=client
            )
            for num, ep in wiki_eps.items():
                by_rel[num] = _merge_episode_entry(
                    by_rel.get(num),
                    ep,
                    target_locale=norm_locale,
                    prefer_incoming_text=True,
                )
        # Also localize series synopsis via Wikipedia if TMDB key is absent
        if not tmdb_key and series_meta.get("provider") in ("anilist", "jikan", "tvmaze"):
            loc_syn = await _fetch_localized_wiki_series_summary(
                str(candidate.get("englishTitle") or candidate.get("title") or ""),
                locale=norm_locale,
                client=client,
            )
            if loc_syn:
                series_meta["synopsis"] = loc_syn

    # Tier 4 (0 API key): Kitsu fallback if AniZip/TMDB yielded no episode summaries for an anime
    has_any_summary = any(bool(ep.get("synopsis")) for ep in by_rel.values())
    if not is_movie and not has_any_summary and kitsu_id:
        kitsu_eps = await fetch_kitsu_episodes(kitsu_id, client=client)
        for num, ep in kitsu_eps.items():
            by_rel[num] = _merge_episode_entry(by_rel.get(num), ep, target_locale=norm_locale)

    # Tier 5 (0 API key): TVMaze fallback for Western animated TV series without episode summaries
    has_any_summary = any(bool(ep.get("synopsis")) for ep in by_rel.values())
    if not is_movie and not has_any_summary and not anilist_id and not mal_id:
        tv_cand, tv_rel, tv_abs = await fetch_tvmaze_show_and_episodes(
            str(candidate.get("title") or ""),
            season_number=resolved_season,
            client=client,
        )
        if tv_cand:
            if not series_meta.get("synopsis") and tv_cand.get("synopsis"):
                series_meta["synopsis"] = tv_cand["synopsis"]
            if not series_meta.get("coverUrl") and tv_cand.get("coverUrl"):
                series_meta["coverUrl"] = tv_cand["coverUrl"]
            for num, ep in tv_rel.items():
                by_rel[num] = _merge_episode_entry(by_rel.get(num), ep, target_locale=norm_locale)
            for num, ep in tv_abs.items():
                by_abs[num] = _merge_episode_entry(by_abs.get(num), ep, target_locale=norm_locale)

    return series_meta, by_rel, by_abs


async def _identify_series_candidate(
    raw_title: str,
    *,
    locale: str,
    episode_count: int | None,
    client: Any,
) -> tuple[dict[str, Any] | None, int, bool]:
    """Identify the canonical series using our v2 matcher + TVMaze/TMDB fallback.

    Returns ``(best_candidate, season_number, any_reachable)``.
    """
    from animelab.services.library import local_metadata as lm

    qi = lm.parse_local_search_query(raw_title, episode_count=episode_count)
    season = int(qi.get("season") or 1)
    if qi.get("skipReason"):
        return None, season, True

    candidates, extra_qs, any_reachable, _all_rl = await lm._find_best_online_candidates(
        qi,
        client,
        include_wiki_media_fallback=True,
        wiki_lang=wikipedia_lang_for(locale),
    )

    best_cand: dict[str, Any] | None = None
    best_score = 0.0
    for cand in candidates:
        s = lm.score_candidate_for_query(qi, cand, extra_queries=extra_qs)
        if s > best_score:
            best_score = s
            best_cand = cand

    # If AniList/Jikan/Wiki didn't match, try TVMaze for Western animated TV series (e.g. Arcane, Avatar)
    if best_score < lm._MIN_CONFIDENT_SCORE:
        tv_cand, _tv_rel, _tv_abs = await fetch_tvmaze_show_and_episodes(
            qi["query"], season_number=season, client=client
        )
        if tv_cand:
            any_reachable = True
            tv_score = lm.score_candidate_for_query(qi, tv_cand, extra_queries=extra_qs)
            if tv_score >= 0.78 and tv_score > best_score:
                best_score = tv_score
                best_cand = tv_cand

    # If still unmatched and TMDB API key is configured, query TMDB directly
    tmdb_key = get_effective_tmdb_api_key()
    if best_score < lm._MIN_CONFIDENT_SCORE and tmdb_key:
        from animelab.services.sources.tmdb import TMDB_IMAGE_BASE, tmdb_service

        tmdb_hit = await tmdb_service.search_anime(
            qi["query"], client, language=tmdb_locale_for(locale)
        )
        if isinstance(tmdb_hit, dict) and tmdb_hit.get("id"):
            any_reachable = True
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
                    "providerId": str(tmdb_hit["id"]),
                    "tmdbId": int(tmdb_hit["id"]),
                    "malId": None,
                    "format": "MOVIE" if tmdb_hit.get("media_type") == "movie" else "TV",
                    "title": t_title,
                    "romajiTitle": str(tmdb_hit.get("original_name") or t_title),
                    "englishTitle": t_title,
                    "titles": [t_title, str(tmdb_hit.get("original_name") or "")],
                    "synopsis": str(tmdb_hit.get("overview") or "").strip(),
                    "coverUrl": f"{TMDB_IMAGE_BASE}/w500{poster}" if poster else "",
                    "bannerUrl": f"{TMDB_IMAGE_BASE}/original{backdrop}" if backdrop else "",
                    "genres": [],
                    "year": year,
                    "releaseDate": date_str,
                    "score": round(float(tmdb_hit.get("vote_average") or 0), 1) or None,
                    "status": "",
                }
                s = lm.score_candidate_for_query(qi, tmdb_cand, extra_queries=extra_qs)
                if s >= lm._MIN_CONFIDENT_SCORE and s > best_score:
                    best_score = s
                    best_cand = tmdb_cand

    if best_cand is not None and best_score >= lm._MIN_CONFIDENT_SCORE:
        return best_cand, season, any_reachable
    return None, season, any_reachable


async def enrich_series_and_episodes(
    series_url: str,
    *,
    source: str = "",
    raw_title: str = "",
    episode_count: int | None = None,
    requested_lang: str | None = None,
    force: bool = False,
    candidate_override: dict[str, Any] | None = None,
    client: Any | None = None,
) -> dict[str, Any]:
    """Asynchronously resolve & cache series + bulk episode metadata for ANY source."""
    from animelab.services.network.http import source_http

    cfg = read_metadata_settings(include_secret=False)
    if not cfg.get("enabled", True) and not candidate_override:
        return {"status": "disabled", "series": {}, "episodes": {}}

    locale = resolve_effective_locale(requested_lang)
    lock = _get_inflight_lock(series_url, locale)

    async with lock:
        link = get_series_link(series_url)
        if link and link.get("disabled") and not force and not candidate_override:
            return {"status": "disabled", "series": {}, "episodes": {}}
        if (
            not candidate_override
            and not (link and link.get("manualOverride"))
            and is_non_narrative_playlist(raw_title or (link.get("rawTitle") if link else ""))
        ):
            return {"status": "disabled", "locale": locale, "series": {}, "episodes": {}}

        canonical_key = link.get("canonicalKey") if link else ""
        season_num = int(link.get("seasonNumber") or 1) if link else 1

        if not force and not candidate_override and canonical_key:
            cached = get_canonical_cache(canonical_key, locale, allow_expired=False)
            if cached:
                return {
                    "status": "ready",
                    "locale": locale,
                    "provider": cached.get("provider") or "",
                    "canonicalKey": canonical_key,
                    "series": cached.get("series") or {},
                    "episodes": cached.get("episodes") or {},
                }

        own_client = client is None
        if own_client:
            http_ctx = source_http.async_client(
                headers={"User-Agent": _HTTP_USER_AGENT},
                timeout=8.5,
            )
            client = await http_ctx.__aenter__()
        else:
            http_ctx = None

        try:
            candidate: dict[str, Any] | None = candidate_override
            any_reachable = True

            # Reuse already-known local_metadata match (e.g. AniList ID) before searching again!
            if candidate is None and str(series_url).startswith("local://") and not force:
                from animelab.services.library.local_metadata import (
                    get_series_metadata,
                    parse_local_search_query,
                )

                local_meta = get_series_metadata(series_url) or {}
                if local_meta.get("matchStatus") in ("matched", "manual") and local_meta.get("providerId"):
                    prov = str(local_meta.get("provider") or "anilist").lower()
                    qi = parse_local_search_query(raw_title or str(local_meta.get("rawTitle") or ""))
                    season_num = int(qi.get("season") or 1)
                    candidate = {
                        "provider": prov,
                        "providerId": str(local_meta.get("providerId") or ""),
                        "anilistId": str(local_meta["providerId"]) if prov == "anilist" else None,
                        "malId": int(local_meta["providerId"]) if prov in ("jikan", "mal") and str(local_meta["providerId"]).isdigit() else None,
                        "title": str(local_meta.get("canonicalTitle") or raw_title or ""),
                        "englishTitle": str(local_meta.get("canonicalTitle") or raw_title or ""),
                        "synopsis": str(local_meta.get("synopsis") or ""),
                        "coverUrl": str(local_meta.get("coverUrl") or ""),
                        "bannerUrl": str(local_meta.get("bannerUrl") or ""),
                        "genres": local_meta.get("genres") or [],
                        "year": local_meta.get("year"),
                        "score": local_meta.get("score"),
                    }

            if candidate is None:
                # Re-use canonical_key from link if it's an explicit manual override
                if link and link.get("manualOverride") and canonical_key:
                    any_cached = (
                        get_canonical_cache(canonical_key, locale, allow_expired=True)
                        or get_canonical_cache(canonical_key, "en", allow_expired=True)
                    )
                    if any_cached and any_cached.get("series"):
                        candidate = dict(any_cached["series"])

            if candidate is None:
                title_to_search = raw_title or (link.get("rawTitle") if link else "") or ""
                if not title_to_search:
                    return {"status": "unmatched", "locale": locale, "series": {}, "episodes": {}}
                candidate, season_num, any_reachable = await _identify_series_candidate(
                    title_to_search,
                    locale=locale,
                    episode_count=episode_count,
                    client=client,
                )

            if not candidate:
                if not any_reachable:
                    return {"status": "offline", "locale": locale, "series": {}, "episodes": {}}
                unmatched_key = f"unmatched:{normalize_series_link_url(series_url)}"
                upsert_series_link(
                    series_url,
                    source=source,
                    raw_title=raw_title,
                    canonical_key=unmatched_key,
                    season_number=season_num,
                    manual_override=False,
                    disabled=False,
                )
                upsert_canonical_cache(
                    unmatched_key,
                    locale,
                    provider="none",
                    series={},
                    episodes={},
                    unmatched=True,
                )
                return {"status": "unmatched", "locale": locale, "series": {}, "episodes": {}}

            canonical_key = _canonical_key_for_candidate(candidate)
            enriched_series, by_rel, by_abs = await _resolve_episodes_for_candidate(
                candidate,
                season_number=season_num,
                locale=locale,
                client=client,
                episode_count_hint=episode_count,
            )
            serialized_eps = serialize_episode_maps(by_rel, by_abs)

            upsert_series_link(
                series_url,
                source=source,
                raw_title=raw_title or str(candidate.get("title") or ""),
                canonical_key=canonical_key,
                season_number=season_num,
                manual_override=bool(candidate_override) or bool(link and link.get("manualOverride")),
                disabled=False,
            )
            upsert_canonical_cache(
                canonical_key,
                locale,
                provider=str(enriched_series.get("provider") or "anilist"),
                series=enriched_series,
                episodes=serialized_eps,
                status=str(enriched_series.get("status") or ""),
                unmatched=False,
            )

            return {
                "status": "ready",
                "locale": locale,
                "provider": str(enriched_series.get("provider") or "anilist"),
                "canonicalKey": canonical_key,
                "series": enriched_series,
                "episodes": serialized_eps,
            }
        finally:
            if http_ctx is not None:
                await http_ctx.__aexit__(None, None, None)


async def search_universal_candidates(
    query: str,
    *,
    season: int = 1,
    requested_lang: str | None = None,
) -> list[dict[str, Any]]:
    """Multi-provider search (AniList, Jikan, Wikipedia, TMDB, TVMaze) for manual Identify modal."""
    from animelab.services.library.local_metadata import (
        parse_local_search_query,
        score_candidate_for_query,
        search_metadata_candidates,
    )
    from animelab.services.network.http import source_http

    locale = resolve_effective_locale(requested_lang)
    results = await search_metadata_candidates(query, season=season)

    # Also include TVMaze hit for Western animated series if not already well covered
    if len(results) < 6 and (query or "").strip():
        qi = parse_local_search_query(query)
        if not qi.get("query"):
            qi["query"] = query.strip()
        try:
            async with source_http.async_client(
                headers={"User-Agent": _HTTP_USER_AGENT}, timeout=5.5
            ) as client:
                tv_cand, _, _ = await fetch_tvmaze_show_and_episodes(
                    qi["query"], season_number=season, client=client
                )
                if tv_cand:
                    tv_cand["matchScore"] = score_candidate_for_query(qi, tv_cand)
                    if not any(
                        str(r.get("title") or "").lower() == tv_cand["title"].lower()
                        for r in results
                    ):
                        results.append(tv_cand)
        except Exception:
            pass

    results.sort(key=lambda c: float(c.get("matchScore") or 0.0), reverse=True)
    for item in results:
        item["locale"] = locale
    return results[:10]


async def apply_universal_metadata_override(
    series_url: str,
    *,
    source: str = "",
    raw_title: str = "",
    action: str = "apply",
    candidate: dict[str, Any] | None = None,
    requested_lang: str | None = None,
) -> dict[str, Any]:
    """Apply manual metadata selection, reset/disable, or re-trigger auto match on ANY source."""
    is_local = (source == "local") or str(series_url).startswith("local://")
    locale = resolve_effective_locale(requested_lang)

    if action == "reset":
        if is_local:
            from animelab.services.library.local_metadata import apply_manual_local_metadata

            await apply_manual_local_metadata(series_url, action="reset")
        upsert_series_link(
            series_url,
            source=source,
            raw_title=raw_title,
            canonical_key="",
            season_number=1,
            manual_override=True,
            disabled=True,
        )
        return {"status": "disabled", "locale": locale, "series": {}, "episodes": {}}

    if action == "auto":
        delete_series_link(series_url)
        if is_local:
            from animelab.services.library.local_metadata import apply_manual_local_metadata

            await apply_manual_local_metadata(series_url, action="auto")
        return await enrich_series_and_episodes(
            series_url,
            source=source,
            raw_title=raw_title,
            requested_lang=locale,
            force=True,
        )

    if not isinstance(candidate, dict):
        raise ValueError("Missing metadata candidate.")

    if is_local:
        from animelab.services.library.local_metadata import apply_manual_local_metadata

        await apply_manual_local_metadata(series_url, action="apply", candidate=candidate)

    return await enrich_series_and_episodes(
        series_url,
        source=source,
        raw_title=raw_title,
        requested_lang=locale,
        force=True,
        candidate_override=candidate,
    )
