import json
import os
import re
from datetime import datetime, timezone
from typing import Any, List, Optional, Set
from urllib.parse import urlparse, urlunparse

from animelab.core import platform_events
from animelab.core.config import settings
from animelab.db.database import SessionLocal, transaction
from animelab.models.favorite import FavoriteAnime
from animelab.models.anime_detail_cache import AnimeDetailSnapshot
from animelab.models.watch_progress import WatchProgress
from animelab.models.auto_download import AutoDownloadEpisode, episode_version
from animelab.models.download_task import DownloadTask, DownloadTaskEntity, DownloadStatus, ExportStatus
from sqlalchemy import or_, and_, func

def equivalent_url_variants(url: str) -> list[str]:
    """Return deduplicated URL variants handling trailing slashes and active plugin mirrors."""
    if not url or not isinstance(url, str):
        return []
    stripped = url.strip()
    if not stripped:
        return []

    variants: list[str] = []

    def _add_slash_variants(candidate: str) -> None:
        if candidate not in variants:
            variants.append(candidate)
        if "?" not in candidate and "#" not in candidate:
            no_slash = candidate.rstrip("/")
            with_slash = f"{no_slash}/"
            if no_slash and no_slash not in variants:
                variants.append(no_slash)
            if with_slash not in variants:
                variants.append(with_slash)

    _add_slash_variants(stripped)
    try:
        parsed = urlparse(stripped)
    except Exception:
        return variants

    host = (parsed.hostname or "").lower()
    if parsed.scheme in ("http", "https") and host:
        try:
            from animelab.services.sources.registry import source_registry

            normalized = source_registry.normalize_url(stripped)
            if normalized and normalized != stripped:
                _add_slash_variants(normalized)
            for provider in source_registry.all():
                svc = provider.service
                domains = list(getattr(svc, "domains", ()) or ())
                base_host = (urlparse(provider.base_url or "").hostname or "").lower()
                all_hosts = [h.lower() for h in [base_host, *domains] if h]
                if host in all_hosts:
                    for mirror_host in all_hosts:
                        rewritten = urlunparse(parsed._replace(scheme=parsed.scheme, netloc=mirror_host))
                        _add_slash_variants(rewritten)
                    break
        except Exception:
            pass

    return variants


def _exported_uris_from_task(task) -> list[str]:
    try:
        raw = json.loads(getattr(task, "exportUrisJson", "[]") or "[]")
        if isinstance(raw, list):
            return [u for u in raw if isinstance(u, str) and u.startswith("content://")]
    except (TypeError, ValueError):
        pass
    return []


def _task_is_playable_locally(task) -> bool:
    """Return True if a task has a non-empty local file or a verified Android exported copy."""
    save_path = getattr(task, "savePath", None)
    if save_path:
        try:
            if os.path.isfile(save_path) and os.path.getsize(save_path) > 0:
                return True
        except OSError:
            pass
    for uri in _exported_uris_from_task(task):
        if platform_events.exported_copy_exists(uri) is True:
            return True
    return False

class LibraryService:
    MAX_UNPINNED_DETAIL_SNAPSHOTS = 25

    # -------------------------------------------------------------------------
    # FAVORIS
    # -------------------------------------------------------------------------

    def _pin_snapshots_in_tx(self, db, url: str, pinned: bool) -> None:
        variants = equivalent_url_variants(url)
        if variants:
            values: dict[str, Any] = {"pinned": bool(pinned)}
            if not pinned:
                values["updatedAt"] = datetime.now(timezone.utc)
            db.query(AnimeDetailSnapshot).filter(
                AnimeDetailSnapshot.animeUrl.in_(variants)
            ).update(values, synchronize_session=False)

    def _prune_unpinned_snapshots(self, db) -> None:
        unpinned_ids = [
            row[0]
            for row in db.query(AnimeDetailSnapshot.id)
            .filter(AnimeDetailSnapshot.pinned.is_(False))
            .order_by(AnimeDetailSnapshot.updatedAt.desc(), AnimeDetailSnapshot.id.desc())
            .all()
        ]
        stale_ids = unpinned_ids[self.MAX_UNPINNED_DETAIL_SNAPSHOTS :]
        if stale_ids:
            db.query(AnimeDetailSnapshot).filter(
                AnimeDetailSnapshot.id.in_(stale_ids)
            ).delete(synchronize_session=False)

    def add_favorite(self, url: str, title: str, image_url: str = "", source: str = "",
                     auto_download_version: str = "") -> FavoriteAnime:
        with transaction(SessionLocal) as db:
            fav = db.query(FavoriteAnime).filter(FavoriteAnime.url == url).first()
            self._pin_snapshots_in_tx(db, url, True)
            if fav:
                return fav
            fav = FavoriteAnime(
                url=url,
                title=title,
                imageUrl=image_url,
                source=source,
                autoDownloadVersion=episode_version(auto_download_version),
                addedAt=datetime.now(timezone.utc),
            )
            db.add(fav)
            db.flush()
            db.refresh(fav)
            return fav

    def remove_favorite(self, url: str):
        with transaction(SessionLocal) as db:
            fav = db.query(FavoriteAnime).filter(FavoriteAnime.url == url).first()
            if fav:
                db.query(AutoDownloadEpisode).filter_by(animeUrl=fav.url, source=fav.source).delete()
                db.delete(fav)
            self._pin_snapshots_in_tx(db, url, False)
            self._prune_unpinned_snapshots(db)
            db.flush()

    def remove_favorites_bulk(self, urls: list[str]) -> list[str]:
        """Remove multiple favorites safely from library tables only (never touches disk files)."""
        cleaned = list(dict.fromkeys(str(u).strip() for u in (urls or []) if isinstance(u, str) and str(u).strip()))
        if not cleaned:
            return []
        removed: list[str] = []
        with transaction(SessionLocal) as db:
            rows = db.query(FavoriteAnime).filter(FavoriteAnime.url.in_(cleaned)).all()
            for fav in rows:
                removed.append(fav.url)
                db.query(AutoDownloadEpisode).filter_by(animeUrl=fav.url, source=fav.source).delete()
                db.delete(fav)
            for u in cleaned:
                self._pin_snapshots_in_tx(db, u, False)
            self._prune_unpinned_snapshots(db)
            db.flush()
        return removed

    def update_favorite_image(self, url: str, image_url: str, *, overwrite: bool = False) -> bool:
        """Keep favorites.imageUrl synchronized with freshly resolved detail covers."""
        clean_img = (image_url or "").strip()
        if not url or not clean_img:
            return False
        variants = equivalent_url_variants(url) or [url]
        with transaction(SessionLocal) as db:
            favs = db.query(FavoriteAnime).filter(FavoriteAnime.url.in_(variants)).all()
            changed = False
            for fav in favs:
                current = (fav.imageUrl or "").strip()
                if not current or (overwrite and current != clean_img):
                    fav.imageUrl = clean_img
                    changed = True
            if changed:
                db.flush()
            return changed

    def mark_series_watched_bulk(self, urls: list[str], watched: bool = True) -> dict[str, int]:
        """Mark all known episodes across selected library series as watched or unwatched."""
        cleaned = list(dict.fromkeys(str(u).strip() for u in (urls or []) if isinstance(u, str) and str(u).strip()))
        if not cleaned:
            return {"updatedSeries": 0, "updatedEpisodes": 0}
        now = datetime.now(timezone.utc)
        updated_series = 0
        updated_episodes = 0

        local_series_map: dict[str, Any] = {}
        if any(u.startswith("local://") for u in cleaned):
            try:
                from animelab.services.library.local_scanner import SCAN_INDEX_PREF_KEY, _read_pref_json

                scan_idx = _read_pref_json(SCAN_INDEX_PREF_KEY, {})
                if isinstance(scan_idx, dict) and isinstance(scan_idx.get("series"), dict):
                    local_series_map = scan_idx["series"]
            except Exception:
                local_series_map = {}

        with transaction(SessionLocal) as db:
            for url in cleaned:
                fav = db.query(FavoriteAnime).filter(FavoriteAnime.url == url).first()
                anime_name = (fav.title if fav else "") or url
                ep_keys: set[tuple[int, str]] = set()

                if url.startswith("local://"):
                    series = local_series_map.get(url)
                    if isinstance(series, dict):
                        for ep in series.get("episodes") or []:
                            if isinstance(ep, dict):
                                num = int(ep.get("number") or 0)
                                if num > 0:
                                    ep_keys.add((num, str(ep.get("version") or "")))
                else:
                    variants = equivalent_url_variants(url) or [url]
                    snap = (
                        db.query(AnimeDetailSnapshot)
                        .filter(AnimeDetailSnapshot.animeUrl.in_(variants))
                        .order_by(AnimeDetailSnapshot.updatedAt.desc(), AnimeDetailSnapshot.id.desc())
                        .first()
                    )
                    if snap and snap.detailJson:
                        try:
                            payload = json.loads(snap.detailJson)
                            for ep in (payload.get("episodes") or []):
                                if isinstance(ep, dict):
                                    num = int(ep.get("number") or 0)
                                    if num > 0:
                                        ep_keys.add((num, str(ep.get("version") or payload.get("version") or "")))
                        except (TypeError, ValueError):
                            pass
                    for task_row in (
                        db.query(DownloadTaskEntity)
                        .filter(DownloadTaskEntity.animeUrl.in_(variants))
                        .all()
                    ):
                        if task_row.episodeNumber and task_row.episodeNumber > 0:
                            ep_keys.add((int(task_row.episodeNumber), str(task_row.version or "")))

                # Always include existing WatchProgress entries for this anime
                existing_rows = db.query(WatchProgress).filter(WatchProgress.animeUrl == url).all()
                by_key = {(int(r.episodeNumber), str(r.version or "")): r for r in existing_rows}
                for key in by_key:
                    ep_keys.add(key)

                # Fallback when a remote favorite has no cached snapshot yet: use lastKnownEpisode range
                if not ep_keys and fav and (fav.lastKnownEpisode or 0) > 0:
                    for n in range(1, min(int(fav.lastKnownEpisode), 500) + 1):
                        ep_keys.add((n, ""))

                if not ep_keys:
                    continue

                series_changed = False
                for ep_num, ver in sorted(ep_keys):
                    prog = by_key.get((ep_num, ver))
                    if prog is None:
                        prog = WatchProgress(
                            animeUrl=url,
                            animeName=anime_name,
                            episodeNumber=ep_num,
                            version=ver,
                        )
                        db.add(prog)
                    prog.watched = bool(watched)
                    prog.watchedAt = now if watched else None
                    updated_episodes += 1
                    series_changed = True
                if series_changed:
                    updated_series += 1
            db.flush()
        return {"updatedSeries": updated_series, "updatedEpisodes": updated_episodes}

    def find_downloaded_tasks_for_anime(self, anime_url: str) -> list[DownloadTaskEntity]:
        """Return completed download tasks associated with a remote anime URL."""
        if not anime_url or anime_url.startswith("local://"):
            return []
        variants = equivalent_url_variants(anime_url) or [anime_url]
        with transaction(SessionLocal) as db:
            return (
                db.query(DownloadTaskEntity)
                .filter(
                    DownloadTaskEntity.animeUrl.in_(variants),
                    DownloadTaskEntity.status == DownloadStatus.COMPLETED.value,
                )
                .all()
            )

    def remove_all_favorites(self):
        with transaction(SessionLocal) as db:
            db.query(AutoDownloadEpisode).delete()
            db.query(FavoriteAnime).delete()
            db.query(AnimeDetailSnapshot).update({"pinned": False}, synchronize_session=False)
            self._prune_unpinned_snapshots(db)
            db.flush()

    def is_favorite(self, url: str) -> bool:
        with transaction(SessionLocal) as db:
            return db.query(FavoriteAnime).filter(FavoriteAnime.url == url).first() is not None

    def get_favorite(self, url: str) -> Optional[FavoriteAnime]:
        with transaction(SessionLocal) as db:
            return db.query(FavoriteAnime).filter(FavoriteAnime.url == url).first()

    def get_all_favorites(self) -> List[FavoriteAnime]:
        with transaction(SessionLocal) as db:
            return db.query(FavoriteAnime).order_by(FavoriteAnime.addedAt.desc()).all()

    def update_auto_download(self, url: str, auto_download: bool, **options) -> Optional[FavoriteAnime]:
        with transaction(SessionLocal) as db:
            fav = db.query(FavoriteAnime).filter(FavoriteAnime.url == url).first()
            if fav:
                fav.autoDownload = auto_download
                for key in ("autoDownloadVersion", "autoDownloadSubtitles", "autoDownloadServer", "autoDownloadQuality"):
                    if key in options:
                        setattr(fav, key, episode_version(options[key]) if key == "autoDownloadVersion" else options[key])
                fav.autoDownloadError = None
                db.flush()
                db.refresh(fav)
                return fav
            return None

    def set_auto_download_error(self, url, error):
        with transaction(SessionLocal) as db:
            db.query(FavoriteAnime).filter_by(url=url).update({"autoDownloadError": error})
            db.flush()

    # -------------------------------------------------------------------------
    # SNAPSHOTS HORS-LIGNE DES FICHES ANIMÉS
    # -------------------------------------------------------------------------

    def get_anime_detail_snapshot(self, urls: list[str] | str) -> Optional[AnimeDetailSnapshot]:
        raw_urls = [urls] if isinstance(urls, str) else list(urls)
        candidates: list[str] = []
        for raw in raw_urls:
            for variant in equivalent_url_variants(raw):
                if variant not in candidates:
                    candidates.append(variant)
        if not candidates:
            return None
        with transaction(SessionLocal) as db:
            return (
                db.query(AnimeDetailSnapshot)
                .filter(AnimeDetailSnapshot.animeUrl.in_(candidates))
                .order_by(AnimeDetailSnapshot.updatedAt.desc(), AnimeDetailSnapshot.id.desc())
                .first()
            )

    def save_anime_detail_snapshot(
        self,
        anime_url: str,
        source: str,
        source_name: str,
        detail_payload: dict,
        *,
        pinned: bool = False,
    ) -> Optional[AnimeDetailSnapshot]:
        canonical = (anime_url or "").strip()
        if not canonical:
            return None
        variants = equivalent_url_variants(canonical)
        serialized = json.dumps(detail_payload, ensure_ascii=False)
        now = datetime.now(timezone.utc)
        title = str(detail_payload.get("title") or "")
        with transaction(SessionLocal) as db:
            row = (
                db.query(AnimeDetailSnapshot)
                .filter(AnimeDetailSnapshot.animeUrl.in_(variants or [canonical]))
                .order_by(AnimeDetailSnapshot.updatedAt.desc(), AnimeDetailSnapshot.id.desc())
                .first()
            )
            if row is None:
                row = AnimeDetailSnapshot(
                    animeUrl=canonical,
                    source=source or "",
                    sourceName=source_name or "",
                    title=title,
                    detailJson=serialized,
                    pinned=bool(pinned),
                    updatedAt=now,
                )
                db.add(row)
            else:
                if row.animeUrl != canonical:
                    conflict = (
                        db.query(AnimeDetailSnapshot)
                        .filter(
                            AnimeDetailSnapshot.animeUrl == canonical,
                            AnimeDetailSnapshot.id != row.id,
                        )
                        .first()
                    )
                    if conflict is None:
                        row.animeUrl = canonical
                row.source = source or ""
                row.sourceName = source_name or ""
                row.title = title
                row.detailJson = serialized
                row.pinned = bool(pinned)
                row.updatedAt = now
            db.flush()
            self._prune_unpinned_snapshots(db)
            db.flush()
            db.refresh(row)
            return row

    def set_anime_detail_snapshot_pinned(self, url: str, pinned: bool) -> None:
        with transaction(SessionLocal) as db:
            self._pin_snapshots_in_tx(db, url, pinned)
            if not pinned:
                self._prune_unpinned_snapshots(db)
            db.flush()

    def discover_auto_episodes(self, favorite, episodes, selected_versions):
        """Snapshot every variant, with separate discovery and task outcomes.

        A legacy numeric cursor is used only for the initial baseline. Once the
        snapshot exists, a new version of an old number is still a new identity.
        Ignored variants are baselined so changing a preference doesn't silently
        backfill an entire alternate-language catalogue.
        """
        with transaction(SessionLocal) as db:
            fav = db.query(FavoriteAnime).filter_by(id=favorite.id).first()
            if not fav or not fav.autoDownload:
                return []
            existing = {(e.episodeNumber, e.version): e for e in db.query(AutoDownloadEpisode).filter_by(
                source=fav.source, animeUrl=fav.url).all()}
            for episode, version, url in episodes:
                key = (episode.number, version)
                if key in existing:
                    # Signed player URLs may renew without changing the episode identity.
                    existing[key].episodeUrl = url
                    continue
                baseline = (version not in selected_versions or
                            (not fav.autoDownloadInitialized and episode.number <= (fav.lastKnownEpisode or 0)))
                entry = AutoDownloadEpisode(source=fav.source, animeUrl=fav.url,
                    episodeNumber=episode.number, version=version, episodeUrl=url,
                    state="BASELINE" if baseline else "DISCOVERED")
                db.add(entry)
                existing[key] = entry
            fav.autoDownloadInitialized = True
            fav.lastKnownEpisode = max([fav.lastKnownEpisode or 0] + [ep.number for ep, _, _ in episodes])
            fav.lastCheckedAt = datetime.now(timezone.utc)
            fav.autoDownloadError = None
            db.flush()
            return db.query(AutoDownloadEpisode).filter_by(source=fav.source, animeUrl=fav.url).filter(
                AutoDownloadEpisode.state == "DISCOVERED",
                AutoDownloadEpisode.version.in_(selected_versions)).all()

    def attach_auto_download_task(self, entry_id, task):
        with transaction(SessionLocal) as db:
            entry = db.get(AutoDownloadEpisode, entry_id)
            if entry:
                entry.taskId = task.id
                entry.state = task.status.value if task.status in (
                    DownloadStatus.COMPLETED, DownloadStatus.CANCELLED, DownloadStatus.FAILED) else "PLANNED"
                db.flush()

    def find_episode_task(self, source, anime_url, number, version):
        with transaction(SessionLocal) as db:
            return db.query(DownloadTaskEntity).filter(
                DownloadTaskEntity.source == source, DownloadTaskEntity.animeUrl == anime_url,
                DownloadTaskEntity.episodeNumber == number,
                func.upper(func.trim(DownloadTaskEntity.version)) == episode_version(version)
            ).order_by(DownloadTaskEntity.createdAt.desc()).first()

    def recover_interrupted_exports(self):
        with transaction(SessionLocal) as db:
            db.query(DownloadTaskEntity).filter_by(exportStatus=ExportStatus.EXPORTING.value).update({
                "exportStatus": ExportStatus.PENDING.value,
                "exportError": "Export interrupted; retry from the private library copy.",
            })
            db.flush()

    def update_last_known_episode(self, url: str, episode_count: int):
        with transaction(SessionLocal) as db:
            fav = db.query(FavoriteAnime).filter(FavoriteAnime.url == url).first()
            if fav:
                fav.lastKnownEpisode = episode_count
                fav.lastCheckedAt = datetime.now(timezone.utc)
                db.flush()

    # -------------------------------------------------------------------------
    # PROGRESSION
    # -------------------------------------------------------------------------

    def _mark_as_downloaded(self, db, anime_url, anime_name, episode_number, version):
        prog = db.query(WatchProgress).filter(
            WatchProgress.animeUrl == anime_url,
            WatchProgress.episodeNumber == episode_number,
            WatchProgress.version == version
        ).first()
        if not prog:
            prog = WatchProgress(
                animeUrl=anime_url,
                animeName=anime_name,
                episodeNumber=episode_number,
                version=version
            )
            db.add(prog)
        prog.downloaded = True
        prog.downloadedAt = datetime.now(timezone.utc)
        db.flush()
        return prog

    def mark_as_downloaded(self, anime_url: str, anime_name: str, episode_number: int, version: str = "") -> WatchProgress:
        with transaction(SessionLocal) as db:
            return self._mark_as_downloaded(db, anime_url, anime_name, episode_number, version)

    def clear_downloaded(
        self,
        anime_url: str,
        episode_number: int,
        version: str = "",
        anime_name: str = "",
    ) -> int:
        """Reset WatchProgress.downloaded flag for an episode without altering watched state."""
        req_ver = episode_version(version)
        variants = equivalent_url_variants(anime_url) if anime_url else []
        clean_name = (anime_name or "").strip()
        if not variants and not clean_name:
            return 0
        with transaction(SessionLocal) as db:
            filters = [WatchProgress.episodeNumber == episode_number]
            if variants and clean_name:
                filters.append(or_(WatchProgress.animeUrl.in_(variants), WatchProgress.animeName.ilike(clean_name)))
            elif variants:
                filters.append(WatchProgress.animeUrl.in_(variants))
            else:
                filters.append(WatchProgress.animeName.ilike(clean_name))

            rows = db.query(WatchProgress).filter(*filters).all()
            updated = 0
            for prog in rows:
                if episode_version(prog.version) != req_ver:
                    continue
                if prog.downloaded:
                    prog.downloaded = False
                    prog.downloadedAt = None
                    updated += 1
            if updated:
                db.flush()
            return updated

    def mark_as_watched(self, anime_url: str, anime_name: str, episode_number: int, version: str = "", watched: bool = True) -> WatchProgress:
        with transaction(SessionLocal) as db:
            prog = db.query(WatchProgress).filter(
                WatchProgress.animeUrl == anime_url,
                WatchProgress.episodeNumber == episode_number,
                WatchProgress.version == version
            ).first()
            if not prog:
                prog = WatchProgress(
                    animeUrl=anime_url,
                    animeName=anime_name,
                    episodeNumber=episode_number,
                    version=version
                )
                db.add(prog)
            prog.watched = watched
            prog.watchedAt = datetime.now(timezone.utc) if watched else None
            db.flush()
            db.refresh(prog)
            return prog

    def get_progress_for_anime(self, anime_url: str) -> List[WatchProgress]:
        with transaction(SessionLocal) as db:
            return db.query(WatchProgress).filter(WatchProgress.animeUrl == anime_url).all()

    def get_downloaded_episodes_set(self, anime_url: str) -> Set[str]:
        with transaction(SessionLocal) as db:
            progs = db.query(WatchProgress).filter(
                WatchProgress.animeUrl == anime_url,
                WatchProgress.downloaded == True
            ).all()
            return {f"{p.episodeNumber}-{p.version}" for p in progs}

    def get_watched_episodes_set(self, anime_url: str) -> Set[str]:
        with transaction(SessionLocal) as db:
            progs = db.query(WatchProgress).filter(
                WatchProgress.animeUrl == anime_url,
                WatchProgress.watched == True
            ).all()
            return {f"{p.episodeNumber}-{p.version}" for p in progs}

    # -------------------------------------------------------------------------
    # HISTORIQUE & PERSISTANCE DES TÂCHES
    # -------------------------------------------------------------------------

    def _populate_entity(self, entity: DownloadTaskEntity, task: DownloadTask):
        entity.animeName = task.animeName
        entity.episodeNumber = task.episodeNumber
        entity.version = task.version
        entity.animeUrl = task.animeUrl
        entity.fileName = task.fileName
        entity.fileUrl = task.fileUrl
        entity.savePath = task.savePath
        entity.savePathSubtitle = task.savePathSubtitle
        entity.downloadPageUrl = task.downloadPageUrl
        entity.directDownloadUrl = task.directDownloadUrl
        entity.subtitleUrl = task.subtitleUrl
        from animelab.services.media.output_profiles import private_snapshot
        import json
        entity.subtitlesJson = json.dumps(private_snapshot(json.loads(task.subtitlesJson)))
        entity.mediaJson = json.dumps(private_snapshot(json.loads(task.mediaJson)))
        entity.outputProfileJson = task.outputProfileJson
        entity.error = task.error
        entity.status = task.status.value
        entity.progress = task.progress
        entity.downloadedBytes = task.downloadedBytes
        entity.totalBytes = task.totalBytes
        entity.maxSpeedLimit = task.maxSpeedLimit
        entity.retryCount = task.retryCount
        entity.downloadSubtitles = task.downloadSubtitles
        entity.scheduledStartTime = task.scheduledStartTime
        entity.completedAt = task.completedAt
        entity.source = task.source
        entity.verificationUrl = task.verificationUrl
        entity.verificationStatus = task.verificationStatus
        entity.videoDuration = task.videoDuration
        entity.verifiedAt = task.verifiedAt
        entity.verificationError = task.verificationError
        entity.selectedServer = task.selectedServer
        entity.selectedQuality = task.selectedQuality
        entity.exportStatus = task.exportStatus.value
        entity.exportUrisJson = task.exportUrisJson
        entity.exportDestination = task.exportDestination
        entity.exportError = task.exportError
        entity.exportAttempts = task.exportAttempts
        entity.exportedAt = task.exportedAt

    def _update_auto_download_outcome(self, db, task):
        state = task.status.value if task.status in (
            DownloadStatus.COMPLETED, DownloadStatus.FAILED, DownloadStatus.CANCELLED) else "PLANNED"
        db.query(AutoDownloadEpisode).filter_by(taskId=task.id).update({"state": state})
        if task.status == DownloadStatus.COMPLETED:
            self._mark_as_downloaded(db, task.animeUrl or task.downloadPageUrl or "",
                                     task.animeName, task.episodeNumber, task.version)

    def save_task(self, task: DownloadTask):
        if getattr(task, '_removed', False):
            return
        with transaction(SessionLocal) as db:
            entity = db.query(DownloadTaskEntity).filter(DownloadTaskEntity.id == task.id).first()
            if entity:
                self._populate_entity(entity, task)
            else:
                db.add(task.to_entity())
            self._update_auto_download_outcome(db, task)
            db.flush()
            from animelab.models.media_state import sync_media_state
            sync_media_state(db, task)

    def save_tasks_batch(self, tasks: List[DownloadTask]):
        tasks = [task for task in tasks if not getattr(task, '_removed', False)]
        if not tasks:
            return
        with transaction(SessionLocal) as db:
            task_ids = [t.id for t in tasks]
            existing_entities = {
                e.id: e for e in db.query(DownloadTaskEntity).filter(DownloadTaskEntity.id.in_(task_ids)).all()
            }
            for task in tasks:
                entity = existing_entities.get(task.id)
                if entity:
                    self._populate_entity(entity, task)
                else:
                    db.add(task.to_entity())
                self._update_auto_download_outcome(db, task)
            db.flush()

            from animelab.models.media_state import sync_media_state
            for task in tasks:
                sync_media_state(db, task)

    def get_history(self, anime_name: Optional[str] = None) -> List[DownloadTaskEntity]:
        with transaction(SessionLocal) as db:
            q = db.query(DownloadTaskEntity)
            if anime_name:
                q = q.filter(DownloadTaskEntity.animeName == anime_name)
            return q.order_by(DownloadTaskEntity.createdAt.desc()).all()

    def get_enriched_history(
        self,
        anime_name: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[dict[str, Any]]:
        """Retourne l'historique enrichi (miniatures d'épisode, jaquette, progression lecture)."""
        from animelab.models.playback import PlaybackProgress

        with transaction(SessionLocal) as db:
            q = db.query(DownloadTaskEntity)
            if anime_name:
                q = q.filter(DownloadTaskEntity.animeName == anime_name)
            task_rows = q.order_by(DownloadTaskEntity.createdAt.desc()).all()

            fav_rows = db.query(FavoriteAnime).all()
            snap_rows = db.query(AnimeDetailSnapshot).all()
            playback_rows = (
                db.query(PlaybackProgress)
                .order_by(PlaybackProgress.updatedAt.desc())
                .limit(200)
                .all()
            )

            fav_by_url: dict[str, FavoriteAnime] = {}
            fav_by_title: dict[str, FavoriteAnime] = {}
            for fav in fav_rows:
                for variant in equivalent_url_variants(fav.url):
                    fav_by_url[variant] = fav
                if fav.title:
                    fav_by_title[fav.title.strip().lower()] = fav

            poster_by_url: dict[str, str] = {}
            title_by_url: dict[str, str] = {}
            ep_meta_by_url: dict[str, dict[str, dict[str, str]]] = {}
            for snap in snap_rows:
                poster = ""
                ep_map: dict[str, dict[str, str]] = {}
                try:
                    payload = json.loads(snap.detailJson or "{}")
                    if isinstance(payload, dict):
                        poster = str(payload.get("imageUrl") or payload.get("image_url") or "").strip()
                        for ep in payload.get("episodes") or []:
                            if not isinstance(ep, dict):
                                continue
                            num_key = str(ep.get("number") or "").strip()
                            if not num_key:
                                continue
                            ep_map[num_key] = {
                                "thumbnailUrl": str(
                                    ep.get("thumbnailUrl") or ep.get("thumbnail_url") or ""
                                ).strip(),
                                "title": str(ep.get("title") or "").strip(),
                            }
                except Exception:
                    pass
                for variant in equivalent_url_variants(snap.animeUrl):
                    if poster and variant not in poster_by_url:
                        poster_by_url[variant] = poster
                    if snap.title and variant not in title_by_url:
                        title_by_url[variant] = snap.title
                    if ep_map and variant not in ep_meta_by_url:
                        ep_meta_by_url[variant] = ep_map

            playback_by_key: dict[tuple[str, str], PlaybackProgress] = {}
            for pb in playback_rows:
                ep_key = str(pb.episodeNumber)
                for variant in equivalent_url_variants(pb.animeUrl):
                    playback_by_key.setdefault((variant, ep_key), pb)

            def _lookup_media(url: str, title: str, ep_num: Any) -> tuple[str, str, str]:
                variants = equivalent_url_variants(url)
                ep_key = str(ep_num or "").strip()
                ep_thumb = ""
                ep_title = ""
                poster = ""
                for v in variants:
                    if not ep_thumb and v in ep_meta_by_url and ep_key in ep_meta_by_url[v]:
                        ep_thumb = ep_meta_by_url[v][ep_key].get("thumbnailUrl", "")
                        ep_title = ep_meta_by_url[v][ep_key].get("title", "")
                    if not poster and v in poster_by_url:
                        poster = poster_by_url[v]
                    if not poster and v in fav_by_url and fav_by_url[v].imageUrl:
                        poster = fav_by_url[v].imageUrl
                if not poster and title:
                    matched_fav = fav_by_title.get(title.strip().lower())
                    if matched_fav and matched_fav.imageUrl:
                        poster = matched_fav.imageUrl
                return (ep_thumb or poster, poster, ep_title)

            completed_task_id_by_key: dict[tuple[str, str, str], str] = {}
            completed_task_id_by_ep: dict[tuple[str, str], str] = {}
            items: list[dict[str, Any]] = []
            seen_watch_keys: set[tuple[str, str]] = set()
            for row in task_rows:
                data = row.to_task().to_dict()
                anime_url = str(data.get("animeUrl") or "")
                anime_title = str(data.get("animeName") or data.get("animeTitle") or "")
                ep_num = data.get("episodeNumber")
                ep_ver = str(data.get("version") or "").strip().upper()
                task_status = str(data.get("rawStatus") or data.get("status") or "").strip().upper()
                if task_status in {"COMPLETED", "TERMINÉ", "TERMINE", "DONE"} and data.get("id"):
                    tid_str = str(data["id"])
                    data["downloadTaskId"] = tid_str
                    for v in equivalent_url_variants(anime_url):
                        completed_task_id_by_key.setdefault((v, str(ep_num or "").strip(), ep_ver), tid_str)
                        completed_task_id_by_ep.setdefault((v, str(ep_num or "").strip()), tid_str)
                thumb, poster, ep_title = _lookup_media(anime_url, anime_title, ep_num)
                if thumb:
                    data["thumbnailUrl"] = thumb
                if poster:
                    data["animeImageUrl"] = poster
                if ep_title:
                    data["episodeTitle"] = ep_title
                data["entryKind"] = "download"
                ep_key = str(ep_num or "").strip()
                for v in equivalent_url_variants(anime_url):
                    seen_watch_keys.add((v, ep_key))
                    pb = playback_by_key.get((v, ep_key))
                    if pb:
                        data["lastPosition"] = float(pb.positionSeconds or 0)
                        data["duration"] = float(pb.durationSeconds or 0)
                        break
                items.append(data)

            # Build quick local-series episode -> local-<hash> taskId lookup for watch:* items
            local_task_by_ep: dict[tuple[str, str], str] = {}
            try:
                from animelab.services.library.local_scanner import SCAN_INDEX_PREF_KEY, _read_pref_json

                scan_idx = _read_pref_json(SCAN_INDEX_PREF_KEY, {})
                series_map = scan_idx.get("series") if isinstance(scan_idx, dict) else None
                if isinstance(series_map, dict):
                    for s_url, s_data in series_map.items():
                        if not isinstance(s_data, dict):
                            continue
                        for ep_rec in s_data.get("episodes") or []:
                            if not isinstance(ep_rec, dict):
                                continue
                            tid = str(ep_rec.get("downloadTaskId") or "").strip()
                            num_s = str(ep_rec.get("number") or "").strip()
                            if tid and num_s:
                                local_task_by_ep.setdefault((str(s_url), num_s), tid)
            except Exception:
                pass

            # Inclure aussi les épisodes visionnés en streaming (PlaybackProgress) non présents dans les tâches
            for pb in playback_rows:
                ep_key = str(pb.episodeNumber)
                pb_ver = str(getattr(pb, "version", "") or "").strip()
                pb_ver_up = pb_ver.upper()
                variants = equivalent_url_variants(pb.animeUrl)
                if any((v, ep_key) in seen_watch_keys for v in variants):
                    continue
                resolved_title = ""
                for v in variants:
                    if v in title_by_url:
                        resolved_title = title_by_url[v]
                        break
                    if v in fav_by_url and fav_by_url[v].title:
                        resolved_title = fav_by_url[v].title
                        break
                if not resolved_title:
                    resolved_title = pb.animeUrl.rstrip("/").split("/")[-1].replace("-", " ").title()
                if anime_name and resolved_title.lower() != anime_name.strip().lower():
                    continue
                thumb, poster, ep_title = _lookup_media(pb.animeUrl, resolved_title, pb.episodeNumber)
                updated_iso = pb.updatedAt.isoformat() if pb.updatedAt else ""
                pos_sec = float(pb.positionSeconds or 0)
                dur_sec = float(pb.durationSeconds or 0)
                pct = round((pos_sec / dur_sec) * 100.0, 1) if dur_sec > 0 else 0.0
                matched_task_id: str | None = local_task_by_ep.get((pb.animeUrl, ep_key))
                if not matched_task_id:
                    for v in variants:
                        matched_task_id = completed_task_id_by_key.get(
                            (v, ep_key, pb_ver_up)
                        ) or completed_task_id_by_ep.get((v, ep_key))
                        if matched_task_id:
                            break
                items.append(
                    {
                        "id": f"watch:{pb.id}",
                        "animeUrl": pb.animeUrl,
                        "animeName": resolved_title,
                        "animeTitle": resolved_title,
                        "animeImageUrl": poster,
                        "thumbnailUrl": thumb,
                        "episodeTitle": ep_title,
                        "source": pb.source,
                        "version": pb_ver,
                        "downloadTaskId": matched_task_id,
                        "episodeNumber": int(pb.episodeNumber or 0),
                        "fileName": "",
                        "progress": pct,
                        "downloadedBytes": 0,
                        "totalBytes": 0,
                        "lastPosition": pos_sec,
                        "duration": dur_sec,
                        "createdAt": updated_iso,
                        "updatedAt": updated_iso,
                        "status": "watched",
                        "entryKind": "watched",
                    }
                )

            items.sort(
                key=lambda entry: str(entry.get("updatedAt") or entry.get("createdAt") or ""),
                reverse=True,
            )
            if limit is not None and limit > 0:
                return items[:limit]
            return items

    def delete_playback_history_entry(self, entry_id: int) -> bool:
        from animelab.models.playback import PlaybackProgress

        with transaction(SessionLocal) as db:
            row = db.query(PlaybackProgress).filter(PlaybackProgress.id == entry_id).first()
            if not row:
                return False
            db.delete(row)
            db.flush()
            return True

    def get_task_entity(self, task_id: str) -> Optional[DownloadTaskEntity]:
        with transaction(SessionLocal) as db:
            return db.query(DownloadTaskEntity).filter(DownloadTaskEntity.id == task_id).first()

    def delete_task_entity(self, task_id: str) -> bool:
        with transaction(SessionLocal) as db:
            entity = db.query(DownloadTaskEntity).filter(DownloadTaskEntity.id == task_id).first()
            if entity:
                db.delete(entity)
                db.flush()
                return True
            return False

    @staticmethod
    def _clear_history_query(db, status: Optional[str] = None, anime_name: Optional[str] = None):
        q = db.query(DownloadTaskEntity).filter(
            DownloadTaskEntity.exportStatus != ExportStatus.EXPORTING.value,
            ~and_(DownloadTaskEntity.status == DownloadStatus.COMPLETED.value,
                DownloadTaskEntity.exportStatus.in_([ExportStatus.PENDING.value, ExportStatus.EXPORT_FAILED.value])))
        if anime_name:
            q = q.filter(DownloadTaskEntity.animeName == anime_name)
        if status:
            statuses = [s.strip().upper() for s in status.split(",") if s.strip()]
            q = q.filter(DownloadTaskEntity.status.in_(statuses))
        return q

    def get_clearable_history(self, status: Optional[str] = None, anime_name: Optional[str] = None) -> List[DownloadTaskEntity]:
        with transaction(SessionLocal) as db:
            return self._clear_history_query(db, status=status, anime_name=anime_name).all()

    def get_all_tasks_snapshot(self) -> List[DownloadTaskEntity]:
        with transaction(SessionLocal) as db:
            return db.query(DownloadTaskEntity).all()

    def clear_history(self, status: Optional[str] = None, anime_name: Optional[str] = None):
        with transaction(SessionLocal) as db:
            self._clear_history_query(db, status=status, anime_name=anime_name).delete(synchronize_session=False)
            db.flush()

    def get_completed_tasks(self) -> List[DownloadTaskEntity]:
        with transaction(SessionLocal) as db:
            return db.query(DownloadTaskEntity).filter(
                DownloadTaskEntity.status == DownloadStatus.COMPLETED.value
            ).order_by(DownloadTaskEntity.createdAt.desc()).all()

    def get_unfinished_tasks(self) -> List[DownloadTaskEntity]:
        with transaction(SessionLocal) as db:
            return db.query(DownloadTaskEntity).filter(
                or_(DownloadTaskEntity.status.in_([
                    DownloadStatus.PENDING.value,
                    DownloadStatus.SCHEDULED.value,
                    DownloadStatus.DOWNLOADING.value,
                    DownloadStatus.RETRYING.value,
                    DownloadStatus.PAUSED.value,
                    DownloadStatus.VERIFICATION_REQUIRED.value,
                    DownloadStatus.FAILED.value,
                    DownloadStatus.MUXING.value,
                ]), and_(DownloadTaskEntity.status == DownloadStatus.COMPLETED.value,
                    DownloadTaskEntity.exportStatus.in_([ExportStatus.PENDING.value,
                        ExportStatus.EXPORTING.value, ExportStatus.EXPORT_FAILED.value])))
            ).all()

    def _matching_downloaded_tasks_in_tx(
        self,
        db,
        anime_name: str,
        episode_number: int,
        version: str = "",
        episode_url: str = "",
        anime_url: str = "",
        source: str = "",
        *,
        require_playable: bool = True,
    ) -> list[DownloadTaskEntity]:
        req_ver = episode_version(version)
        ep_variants = equivalent_url_variants(episode_url) if episode_url else []
        anime_variants = equivalent_url_variants(anime_url) if anime_url else []

        base_q = db.query(DownloadTaskEntity).filter(
            DownloadTaskEntity.status == DownloadStatus.COMPLETED.value,
            DownloadTaskEntity.episodeNumber == episode_number,
        ).order_by(DownloadTaskEntity.completedAt.desc(), DownloadTaskEntity.createdAt.desc())

        matches: list[DownloadTaskEntity] = []
        seen_ids: set[str] = set()

        def _collect(candidates: list[DownloadTaskEntity]) -> None:
            filtered = [t for t in candidates if not require_playable or _task_is_playable_locally(t)]
            if source:
                filtered.sort(key=lambda t: (t.source or "") != source)
            for t in filtered:
                if t.id not in seen_ids:
                    seen_ids.add(t.id)
                    matches.append(t)

        # Tier 1: exact or mirror-equivalent episode URL match.
        if ep_variants:
            url_candidates = base_q.filter(or_(
                DownloadTaskEntity.downloadPageUrl.in_(ep_variants),
                DownloadTaskEntity.fileUrl.in_(ep_variants),
            )).all()
            url_filtered = [
                t for t in url_candidates
                if not (req_ver and episode_version(t.version) and episode_version(t.version) != req_ver)
            ]
            _collect(url_filtered)

        # Tier 2: matching anime URL (incl. mirrors) + strict version.
        if anime_variants and req_ver:
            anime_candidates = base_q.filter(
                DownloadTaskEntity.animeUrl.in_(anime_variants),
                func.upper(func.trim(DownloadTaskEntity.version)) == req_ver,
            ).all()
            _collect(anime_candidates)

        # Tier 3: anime name + strict version (never match legacy version="" for a tagged request).
        if anime_name:
            if req_ver:
                name_candidates = base_q.filter(
                    DownloadTaskEntity.animeName.ilike(anime_name.strip()),
                    func.upper(func.trim(DownloadTaskEntity.version)) == req_ver,
                ).all()
            elif not ep_variants:
                name_candidates = base_q.filter(
                    DownloadTaskEntity.animeName.ilike(anime_name.strip()),
                ).all()
            else:
                name_candidates = []
            _collect(name_candidates)

        return matches

    def find_downloaded_episode(
        self,
        anime_name: str,
        episode_number: int,
        version: str = "",
        episode_url: str = "",
        anime_url: str = "",
        source: str = "",
    ) -> Optional[DownloadTaskEntity]:
        """
        Recherche une tâche de téléchargement terminée correspondant à l'épisode,
        ET valide que le fichier existe physiquement sur le disque dur (ou via URI Android exportée).
        """
        with transaction(SessionLocal) as db:
            matches = self._matching_downloaded_tasks_in_tx(
                db,
                anime_name=anime_name,
                episode_number=episode_number,
                version=version,
                episode_url=episode_url,
                anime_url=anime_url,
                source=source,
                require_playable=True,
            )
            return matches[0] if matches else None

    def find_all_downloaded_episode_tasks(
        self,
        anime_name: str,
        episode_number: int,
        version: str = "",
        episode_url: str = "",
        anime_url: str = "",
        source: str = "",
    ) -> list[DownloadTaskEntity]:
        """Return every completed DB task matching the episode (even if already removed from disk)."""
        with transaction(SessionLocal) as db:
            return self._matching_downloaded_tasks_in_tx(
                db,
                anime_name=anime_name,
                episode_number=episode_number,
                version=version,
                episode_url=episode_url,
                anime_url=anime_url,
                source=source,
                require_playable=False,
            )

library_service = LibraryService()
