lazy from animelab.services.sources.registry import source_registry, source_identity
from animelab.api.contracts import ContractRoute
from animelab.errors import APIProblem
lazy from animelab.services.network.http import VerificationRequired
import asyncio
import json
import logging
from typing import Optional, Dict, Any
from urllib.parse import urlparse
from fastapi import APIRouter, Query, HTTPException
from pydantic import BaseModel, Field
from animelab.models.anime import AnimeDetail
lazy from animelab.security.policy import is_safe_url
lazy from animelab.services.library.service import equivalent_url_variants, library_service
lazy from animelab.services.media.local import local_media
lazy from animelab.services.sources.tmdb import tmdb_service

logger = logging.getLogger("animelab.router.anime")
router = APIRouter(route_class=ContractRoute)

def detect_source_from_url(url: str, fallback: str = "") -> str:
    return source_registry.detect(url, fallback)


@router.get("/api/releases/latest")
async def api_latest_releases(source: Optional[str] = None):
    """Retourne les dernières sorties en JSON pour hydratation dynamique instantanée."""
    norm_source = (source or "all").lower().strip()
    if norm_source != "all":
        provider = source_registry.get(norm_source)
        return {"source": provider.id, "releases": await provider.get_latest_releases()}
    providers = [source_registry.get(sid) for sid in source_registry.natives()]
    responses = await asyncio.gather(*(provider.get_latest_releases() for provider in providers))
    return {provider.id: releases for provider, releases in zip(providers, responses)}


@router.get("/api/search")
async def search_api(
    q: str = Query(..., max_length=250),
    source: str = Query("all"),
    include_challenges: bool = Query(False),
):
    """Keep partial results and identify every source awaiting verification."""
    norm_source = (source or "all").lower().strip()
    selected = source_registry.all() if norm_source == "all" else [source_registry.get(norm_source)]
    providers = [(provider.id, provider) for provider in selected if provider.capabilities.search]
    if norm_source != "all" and not providers:
        selected[0].require('search')

    async def run(service):
        provider = getattr(service, 'service', service)
        recipe = getattr(provider, 'recipe', None)
        expands = bool(recipe and recipe.runtime.get('listing_expansion'))
        source_id = getattr(service, 'id', getattr(service, 'pkg', ''))
        # APK searches can expand seasons and films using several HTTP calls.
        # Let their bounded search worker (90 s) and parent (105 s) finish;
        # cancelling them after 12 s turns a healthy source into an error.
        runtime_name = getattr(provider, 'runtime', '')
        timeout = 120 if runtime_name == 'android-apk' else (
            45 if expands else (
                35 if runtime_name == 'seanime' else (
                    12 if runtime_name == 'recipe' else 25
                )
            )
        )
        return await asyncio.wait_for(service.search_anime(q.strip()), timeout=timeout)

    responses = await asyncio.gather(*(run(service) for _, service in providers), return_exceptions=True)
    results, challenges, errors, seen = [], [], [], set()
    first_challenge = None
    for (sid, service), response in zip(providers, responses):
        if isinstance(response, VerificationRequired):
            first_challenge = first_challenge or response
            challenges.append({**response.to_dict(), "source": sid})
        elif isinstance(response, BaseException):
            logger.debug("Search source %s failed: %s", sid, response)
            warning = {"source": sid, "url": service.base_url, "domain": urlparse(service.base_url).hostname or '',
                       "message": "La source est momentanément inaccessible"}
            if isinstance(response, APIProblem):
                warning.update(code=response.problem.code, message=response.problem.messageKey)
            errors.append(warning)
        else:
            for item in response or []:
                item.source = sid
                key = (sid, item.url)
                if key not in seen:
                    seen.add(key)
                    results.append(item)
    if include_challenges is True:
        return {"results": results, "challenges": challenges, "errors": errors}
    if first_challenge:
        raise first_challenge
    return results

def _is_seanime_reference(url: str, source: str) -> bool:
    if not source.lower().startswith("seanime:") or not url.startswith(("http://", "https://")):
        return False
    try:
        seanime_svc = source_registry.seanime()
        src = seanime_svc.get_source_by_id(source) if seanime_svc is not None else None
        return bool(src and src.has_reference(url))
    except Exception:
        return False


def _resolve_detail_context(url: str, source: str):
    """Resolve normalized fetch URL, equivalent lookup URLs, favorite row, and cached snapshot."""
    is_seanime = source.lower().startswith("seanime:")
    fetch_url = (
        (url or "").strip()
        if is_seanime
        else source_registry.normalize_url(url)
    )
    lookup_urls = list(dict.fromkeys([
        *equivalent_url_variants(url),
        *equivalent_url_variants(fetch_url),
    ]))
    fav = None
    for candidate_url in lookup_urls:
        candidate_fav = library_service.get_favorite(candidate_url)
        if candidate_fav is not None:
            fav = candidate_fav
            break
    try:
        snapshot = library_service.get_anime_detail_snapshot(lookup_urls)
    except Exception as exc:
        logger.debug("Snapshot lookup unavailable for '%s': %s", fetch_url, exc)
        snapshot = None
    return is_seanime, fetch_url, lookup_urls, fav, snapshot


def _build_enriched_detail_payload(
    *,
    detail: AnimeDetail,
    source: str,
    source_name: str,
    lookup_urls: list[str],
    fetch_url: str,
    fav: Any,
    from_cache: bool,
    cached_at: Optional[str],
) -> Dict[str, Any]:
    """Attach live watched, downloaded, favorite, and local disk/task playback flags."""
    downloaded_set = set()
    watched_set = set()
    progress_by_episode = {}
    for candidate_url in lookup_urls:
        downloaded_set.update(library_service.get_downloaded_episodes_set(candidate_url))
        watched_set.update(library_service.get_watched_episodes_set(candidate_url))
        for p in library_service.get_progress_for_anime(candidate_url):
            progress_by_episode[(p.episodeNumber, p.version or "")] = p
        if fav is None:
            fav = library_service.get_favorite(candidate_url)

    is_favorite = fav is not None
    auto_download = fav.autoDownload if fav else False

    episodes_data = []
    for ep in detail.episodes:
        num = ep.number
        version = ep.version or detail.version or ""
        progress = progress_by_episode.get((num, version))
        if progress is None:
            progress = progress_by_episode.get((num, ""))
        is_dl = bool(progress and progress.downloaded)
        is_watched = bool(progress and progress.watched)
        raw_season = ep.nativeMetadata.get("season") if isinstance(getattr(ep, "nativeMetadata", None), dict) else None
        try:
            ep_season = int(raw_season) if raw_season is not None else None
        except (TypeError, ValueError):
            ep_season = None
        if ep_season is not None and ep_season <= 0:
            ep_season = None
        local_task = library_service.find_downloaded_episode(
            anime_name=detail.title,
            episode_number=num,
            version=version,
            episode_url=ep.downloadPageUrl or ep.playerUrl or "",
            anime_url=fetch_url,
            source=source,
        )
        if local_task is None:
            local_task = local_media.find_and_register(
                anime_name=detail.title,
                episode_number=num,
                version=version,
                season=ep_season,
                anime_url=fetch_url,
                source=source,
            )
        task_id = local_task.id if local_task else None
        ep_dict = ep.model_dump()
        ep_dict["version"] = version
        ep_dict["isDownloaded"] = is_dl or local_task is not None
        ep_dict["isWatched"] = is_watched
        ep_dict["downloadTaskId"] = task_id
        episodes_data.append(ep_dict)

    from animelab.services.metadata.episodes import classify_remote_episodes

    classify_remote_episodes(detail.title, episodes_data)
    anime_dump = detail.model_dump()
    anime_dump["episodes"] = episodes_data

    return {
        "detail_obj": detail,
        "anime": anime_dump,
        "source": source,
        "sourceName": source_name,
        "isFavorite": is_favorite,
        "autoDownload": auto_download,
        "downloadedEpisodes": list(downloaded_set),
        "watchedEpisodes": list(watched_set),
        "totalEpisodes": len(episodes_data),
        "downloadedCount": sum(1 for e in episodes_data if e["isDownloaded"]),
        "watchedCount": sum(1 for e in episodes_data if e["isWatched"]),
        "fromCache": from_cache,
        "cachedAt": cached_at,
    }


async def fetch_enriched_anime_detail(
    url: str,
    source: str = "",
    *,
    refresh: bool = False,
) -> Optional[Dict[str, Any]]:
    """Récupère et enrichit la fiche complète d'un animé (cache bibliothèque hors-ligne + TMDB + progression)."""
    is_seanime, fetch_url, lookup_urls, fav, snapshot = _resolve_detail_context(url, source)
    if not fetch_url or not fetch_url.startswith(("http://", "https://")):
        return None

    def _serve_snapshot() -> Optional[Dict[str, Any]]:
        if snapshot is None:
            return None
        resolved_source = snapshot.source or (fav.source if fav else None) or source
        syntactic_ok = (
            _is_seanime_reference(fetch_url, resolved_source)
            or resolved_source.lower().startswith("seanime:")
            or is_safe_url(fetch_url, require_dns=False)
        )
        if not syntactic_ok:
            return None
        try:
            cached_detail = AnimeDetail.model_validate(json.loads(snapshot.detailJson))
            cached_detail.source = resolved_source
            try:
                source_name = source_registry.get(resolved_source).name
            except Exception:
                source_name = snapshot.sourceName or resolved_source
            cached_at = snapshot.updatedAt.isoformat() if snapshot.updatedAt else None
            return _build_enriched_detail_payload(
                detail=cached_detail,
                source=resolved_source,
                source_name=source_name,
                lookup_urls=lookup_urls,
                fetch_url=fetch_url,
                fav=fav,
                from_cache=True,
                cached_at=cached_at,
            )
        except Exception as exc:
            logger.debug("Corrupt or unreadable cached snapshot for '%s': %s", fetch_url, exc)
            return None

    # 1. Offline-first fast path for library entries with a saved snapshot
    if not refresh and fav is not None and snapshot is not None:
        cached_payload = _serve_snapshot()
        if cached_payload is not None:
            return cached_payload

    # 2. Live online path (explicit refresh, non-favorite, or first-time load)
    if is_seanime:
        url_safe = _is_seanime_reference(fetch_url, source) or is_safe_url(fetch_url)
        syntactic_safe = _is_seanime_reference(fetch_url, source) or is_safe_url(fetch_url, require_dns=False)
    else:
        url_safe = is_safe_url(fetch_url)
        syntactic_safe = is_safe_url(fetch_url, require_dns=False)

    if not url_safe:
        if not refresh and snapshot is not None and syntactic_safe:
            cached_payload = _serve_snapshot()
            if cached_payload is not None:
                return cached_payload
        if refresh and snapshot is not None and syntactic_safe:
            raise HTTPException(
                status_code=503,
                detail="Connexion Internet indisponible pour actualiser la fiche.",
            )
        return None

    if not is_seanime:
        detected_source = detect_source_from_url(fetch_url, fallback=source)
        if detected_source != source:
            source = detected_source

    provider = source_registry.get(source)
    try:
        detail = await provider.get_anime_detail(fetch_url)
    except VerificationRequired:
        raise
    except Exception as exc:
        if not refresh and snapshot is not None:
            logger.debug("Live detail fetch failed for '%s', serving offline snapshot: %s", fetch_url, exc)
            cached_payload = _serve_snapshot()
            if cached_payload is not None:
                return cached_payload
        raise

    if not detail:
        return None

    detail.source = source

    cached_at: Optional[str] = None
    try:
        saved = library_service.save_anime_detail_snapshot(
            fetch_url,
            source,
            provider.name,
            detail.model_dump(),
            pinned=(fav is not None),
        )
        if saved is not None and saved.updatedAt is not None:
            cached_at = saved.updatedAt.isoformat()
    except Exception as exc:
        logger.debug("Unable to persist anime detail snapshot for '%s': %s", fetch_url, exc)

    return _build_enriched_detail_payload(
        detail=detail,
        source=source,
        source_name=provider.name,
        lookup_urls=lookup_urls,
        fetch_url=fetch_url,
        fav=fav,
        from_cache=False,
        cached_at=cached_at,
    )


@router.get("/api/anime/detail")
@router.get("/api/anime")
async def api_anime_detail(
    url: str = Query(..., alias="url"),
    source: str = Query("", alias="source"),
    refresh: bool = Query(False, alias="refresh"),
    lang: str = Query("", alias="lang"),
):
    """Retourne la fiche anime complète avec épisodes et métadonnées en JSON pur."""
    from animelab.services.metadata.service import hydrate_detail_payload_from_cache

    if url.startswith("local://") or source == "local":
        from animelab.services.library.local_metadata import (
            enrich_single_local_series,
            schedule_local_enrichment,
        )
        from animelab.services.library.local_scanner import (
            ensure_watch_folders_fresh,
            get_local_series_detail,
        )

        try:
            await asyncio.to_thread(ensure_watch_folders_fresh, force=refresh)
        except Exception as exc:
            logger.debug("Auto local watch refresh on detail skipped: %s", exc)
        if refresh:
            await enrich_single_local_series(url, force=True)
        local_detail = await asyncio.to_thread(get_local_series_detail, url)
        if not local_detail:
            raise HTTPException(status_code=404, detail="Série locale introuvable")
        if not refresh:
            status = (local_detail.get("anime") or {}).get("metadataStatus")
            if status in ("", None, "pending"):
                schedule_local_enrichment([url])
        hydrated = await asyncio.to_thread(
            hydrate_detail_payload_from_cache,
            local_detail,
            series_url=url,
            source="local",
            requested_lang=lang,
        )
        from animelab.services.library.custom_covers import get_custom_cover_url
        custom_cover = get_custom_cover_url(url)
        if custom_cover and isinstance(hydrated.get("anime"), dict):
            hydrated["anime"]["imageUrl"] = custom_cover
            hydrated["anime"]["hasCustomCover"] = True
        resolved_cover = str((hydrated.get("anime") or {}).get("imageUrl") or "").strip()
        if resolved_cover and hydrated.get("isFavorite") and not custom_cover:
            library_service.update_favorite_image(url, resolved_cover, overwrite=True)
        return {"success": True, **hydrated}

    is_seanime, fetch_url, _, fav, snapshot = _resolve_detail_context(url, source)
    if not fetch_url or not fetch_url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="URL d'animé invalide ou non sécurisée")

    has_any_snapshot = snapshot is not None
    if not _is_seanime_reference(url, source):
        if is_seanime and has_any_snapshot and not refresh:
            pass
        elif not is_safe_url(fetch_url, require_dns=False):
            raise HTTPException(status_code=400, detail="URL d'animé invalide ou non sécurisée")
        elif not refresh and not has_any_snapshot and not is_safe_url(fetch_url):
            raise HTTPException(status_code=400, detail="URL d'animé invalide ou non sécurisée")

    res = await fetch_enriched_anime_detail(url, source, refresh=refresh)
    if not res:
        raise HTTPException(status_code=404, detail="Anime introuvable ou URL invalide")

    output = dict(res)
    output.pop("detail_obj", None)
    hydrated = await asyncio.to_thread(
        hydrate_detail_payload_from_cache,
        output,
        series_url=fetch_url,
        source=str(output.get("source") or source),
        requested_lang=lang,
    )
    from animelab.services.library.custom_covers import get_custom_cover_url

    custom_cover = get_custom_cover_url(fetch_url) or get_custom_cover_url(url)
    if custom_cover and isinstance(hydrated.get("anime"), dict):
        hydrated["anime"]["imageUrl"] = custom_cover
        hydrated["anime"]["hasCustomCover"] = True
    resolved_cover = str((hydrated.get("anime") or {}).get("imageUrl") or "").strip()
    if resolved_cover and hydrated.get("isFavorite") and not custom_cover:
        library_service.update_favorite_image(fetch_url, resolved_cover, overwrite=False)
    return {"success": True, **hydrated}


class UniversalMetadataOverrideRequest(BaseModel):
    seriesUrl: str = Field(min_length=4, max_length=1024)
    source: str = Field(default="", max_length=120)
    rawTitle: str = Field(default="", max_length=300)
    action: str = Field(default="apply", max_length=24)
    candidate: Optional[dict[str, Any]] = None
    lang: str = Field(default="", max_length=24)


@router.get("/api/anime/metadata/enrich")
async def api_enrich_anime_metadata(
    url: str = Query(..., alias="url", min_length=4, max_length=1024),
    source: str = Query("", alias="source", max_length=120),
    title: str = Query("", alias="title", max_length=300),
    lang: str = Query("", alias="lang", max_length=24),
    episode_count: Optional[int] = Query(None, alias="episodeCount", ge=1, le=5000),
    force: bool = Query(False, alias="force"),
):
    """Enrichit de façon non-bloquante les métadonnées série + épisodes pour toute source."""
    from animelab.services.metadata.service import enrich_series_and_episodes
    from animelab.services.metadata.store import read_metadata_settings

    raw_title = title.strip()
    if not raw_title and (url.startswith("local://") or source == "local"):
        from animelab.services.library.local_scanner import get_local_series_detail

        ld = await asyncio.to_thread(get_local_series_detail, url)
        if isinstance(ld, dict) and isinstance(ld.get("anime"), dict):
            raw_title = str(ld["anime"].get("originalTitle") or ld["anime"].get("title") or "")
            if episode_count is None:
                episode_count = len(ld["anime"].get("episodes") or []) or None

    res = await enrich_series_and_episodes(
        url,
        source=source,
        raw_title=raw_title,
        episode_count=episode_count,
        requested_lang=lang,
        force=force,
    )
    cfg = read_metadata_settings(include_secret=False)
    return {
        "success": True,
        "antiSpoiler": bool(cfg.get("antiSpoiler", False)),
        **res,
    }


@router.get("/api/anime/metadata/search")
async def api_search_universal_metadata(
    q: str = Query(..., min_length=1, max_length=200),
    season: int = Query(1, ge=1, le=50),
    lang: str = Query("", max_length=24),
):
    """Recherche multi-fournisseurs (AniList, MAL/Jikan, Wikipedia, TMDB, TVMaze) pour toute source."""
    from animelab.services.metadata.service import search_universal_candidates

    results = await search_universal_candidates(q, season=season, requested_lang=lang)
    return {"success": True, "results": results}


@router.put("/api/anime/metadata/override")
async def api_override_universal_metadata(body: UniversalMetadataOverrideRequest):
    """Applique une sélection manuelle, relance l'auto-détection ou désactive l'enrichissement."""
    from animelab.services.metadata.service import (
        apply_universal_metadata_override,
        hydrate_detail_payload_from_cache,
    )

    if body.action not in {"apply", "reset", "auto"}:
        raise HTTPException(status_code=400, detail="Unsupported metadata action.")

    try:
        res = await apply_universal_metadata_override(
            body.seriesUrl,
            source=body.source,
            raw_title=body.rawTitle,
            action=body.action,
            candidate=body.candidate,
            requested_lang=body.lang,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    detail_payload = None
    if body.seriesUrl.startswith("local://") or body.source == "local":
        from animelab.services.library.local_scanner import get_local_series_detail

        ld = await asyncio.to_thread(get_local_series_detail, body.seriesUrl)
        if ld:
            detail_payload = await asyncio.to_thread(
                hydrate_detail_payload_from_cache,
                ld,
                series_url=body.seriesUrl,
                source="local",
                requested_lang=body.lang,
            )

    return {"success": True, **res, "detail": detail_payload}

def _build_home_local_snapshot() -> Dict[str, Any]:
    """Assemble local SQLite & in-memory home state without any remote network I/O."""
    try:
        from animelab.services.library.local_scanner import ensure_watch_folders_fresh

        ensure_watch_folders_fresh(min_interval_sec=5.0)
    except Exception:
        pass
    registered = source_registry.all()
    favorites = [f.to_dict() for f in library_service.get_all_favorites()]
    history_items = library_service.get_enriched_history(limit=15)
    enabled_native_sources = [
        {
            "id": provider.id,
            "name": provider.name,
            "lang": provider.language,
            "baseUrl": provider.base_url,
            "supportsLatest": provider.capabilities.latest,
        }
        for provider in registered
        if not provider.imported
    ]
    enabled_extensions = [
        {
            "id": source_identity(provider.service, provider.service.pkg),
            "pkg": provider.service.pkg,
            "name": provider.service.name,
            "lang": getattr(provider.service, "lang", "fr"),
            "baseUrl": getattr(provider.service, "base_url", ""),
            "supportsLatest": provider.capabilities.latest,
        }
        for provider in registered
        if provider.imported
    ]
    cached_releases: Dict[str, list] = {}
    for provider in registered:
        if not provider.capabilities.latest:
            continue
        ensure_loaded = getattr(provider.service, "_ensure_persistent_cache_loaded", None)
        if callable(ensure_loaded):
            try:
                ensure_loaded()
            except Exception:
                pass
        raw_cache = getattr(provider.service, "latest_cache", None)
        if isinstance(raw_cache, list) and raw_cache:
            cached_releases[provider.id] = [r.model_dump() for r in provider._identify(raw_cache)]
    return {
        "favorites": favorites,
        "recentHistory": history_items,
        "enabledNativeSources": enabled_native_sources,
        "enabledExtensions": enabled_extensions,
        "cachedReleases": cached_releases,
    }


@router.get("/api/home/summary")
async def api_home_summary():
    """Retourne instantanément les sections locales de l'accueil sans scraping distant."""
    snapshot = await asyncio.to_thread(_build_home_local_snapshot)
    return {"success": True, **snapshot}


@router.get("/api/home/feed")
async def api_home_feed(source: Optional[str] = Query(None)):
    """
    Flux d'accueil consolidé pour le frontend SPA :
    - Dernières sorties des sources natives et extensions (ou d'une seule source si *source* est précisé)
    - Favoris de l'utilisateur
    - Historique récent
    - Extensions actives
    """
    registered = source_registry.all()
    enabled_extensions = [provider.service for provider in registered if provider.imported]
    requested_source = source.strip().lower() if isinstance(source, str) else ""

    async def fetch(provider):
        runtime_name = getattr(provider.service, "runtime", "")
        if runtime_name == "android-apk":
            timeout = 90
        elif requested_source:
            timeout = 35
        else:
            timeout = 30
        return await asyncio.wait_for(provider.get_latest_releases(), timeout=timeout)

    target_providers = [
        (provider.id, provider)
        for provider in registered
        if not requested_source or provider.id == requested_source
    ]

    async def fetch_supported(provider):
        if not provider.capabilities.latest:
            return []
        return await fetch(provider)

    all_res = await asyncio.gather(
        *(fetch_supported(service) for _, service in target_providers),
        return_exceptions=True,
    )
    results_by_id = {sid: res for (sid, _), res in zip(target_providers, all_res)}

    def _safe_items(source_id: str) -> list:
        if source_id in results_by_id:
            res = results_by_id[source_id]
            return [] if res is None or isinstance(res, BaseException) else list(res)
        if requested_source:
            match = next((p for p in registered if p.id == source_id), None)
            if match is not None:
                ensure_loaded = getattr(match.service, "_ensure_persistent_cache_loaded", None)
                if callable(ensure_loaded):
                    try:
                        ensure_loaded()
                    except Exception:
                        pass
                raw_cache = getattr(match.service, "latest_cache", None)
                if isinstance(raw_cache, list) and raw_cache:
                    return match._identify(raw_cache)
        return []

    ext_releases = {}
    for sid, provider in [(p.id, p) for p in registered]:
        if not provider.imported:
            continue
        items = _safe_items(sid)
        if items:
            ext_releases[sid] = {
                "name": provider.service.name,
                "releases": [r.model_dump() for r in items[:24]],
            }

    challenges, errors = [], []
    for (sid, service), response in zip(target_providers, all_res):
        if isinstance(response, VerificationRequired):
            challenges.append({**response.to_dict(), "source": sid})
        elif isinstance(response, BaseException):
            errors.append({"source": sid, "message": "La source est momentanément inaccessible",
                           "url": service.base_url, "domain": urlparse(service.base_url).hostname or ""})

    favorites = [f.to_dict() for f in library_service.get_all_favorites()]
    history_items = library_service.get_enriched_history(limit=15)

    releases_map = {
        provider.id: [r.model_dump() for r in _safe_items(provider.id)]
        for provider in registered
        if not provider.imported
    }
    for pkg, ext_info in ext_releases.items():
        releases_map[pkg] = ext_info["releases"]

    return {
        "success": True,
        "challenges": challenges, "errors": errors,
        "latestReleases": releases_map,
        "extensionsReleases": ext_releases,
        "favorites": favorites,
        "recentHistory": history_items,
        "enabledNativeSources": [
            {
                "id": provider.id,
                "name": provider.name,
                "lang": provider.language,
                "baseUrl": provider.base_url,
                "iconUrl": getattr(provider.service, "icon_url", "") or "",
                "proxyImages": bool(getattr(provider.service, "proxy_images", False)),
                "domains": list(getattr(provider.service, "domains", ()) or ()),
                "supportsLatest": provider.capabilities.latest,
            }
            for provider in registered
            if not provider.imported
        ],
        "enabledExtensions": [
            {
                "id": source_identity(ext,ext.pkg),
                "pkg": ext.pkg,
                "name": ext.name,
                "lang": getattr(ext, "lang", "fr"),
                "baseUrl": getattr(ext, "base_url", ""),
                "supportsLatest": source_registry.describe(source_identity(ext,ext.pkg), ext).capabilities.latest,
            }
            for ext in enabled_extensions
        ],
    }

@router.get("/api/sources/{source_id}/feed")
async def api_source_feed(source_id: str):
    """Retourne les dernières sorties / le catalogue d'une source spécifique."""
    provider = source_registry.get(source_id)
    releases = await provider.get_latest_releases()
    return {"success": True, "source": provider.id, "releases": releases}
