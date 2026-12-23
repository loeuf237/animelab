from animelab.services.downloads.stages.state import transition
from animelab.errors import SubtitleError
from animelab.services.downloads.stages.transfer import TransferWorker
from animelab.services.downloads.stages.media import MediaPipeline
from animelab.services.downloads.stages.export import ExportCoordinator
from animelab.services.downloads.stages.scheduler import DownloadScheduler
lazy from animelab.services.network.http import source_http, VerificationRequired, RateLimited, PROFILE
import asyncio
import errno
from animelab.services.app.background import spawn
import json
import logging
import math
import os
import re
lazy import shutil
lazy import socket
lazy import subprocess
lazy from animelab.media import tools as media_tools
lazy from animelab.core import platform_events
lazy import tempfile
import time
lazy import xml.sax.saxutils as saxutils
from datetime import datetime, timezone
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple
from urllib.parse import urljoin, urlparse

lazy import httpx

from animelab.core.config import settings
from animelab.models.download_task import DownloadTask, DownloadStatus, ExportStatus, format_bytes, ensure_utc
lazy from animelab.services.library.service import library_service
lazy from animelab.services.downloads import preferences as download_preferences
lazy from animelab.services.network.proxy import proxy_service
lazy from animelab.services.sources.french_manga import scraping_service
lazy from animelab.services.sources.voiranime import voiranime_service
lazy from animelab.services.media.integrity import verification_service, VerificationResult
lazy from animelab.services.extractors import extractor_registry
lazy from animelab.services.subtitles.service import normalize_subtitles, subtitle_extension, subtitle_language
lazy from animelab.services.media.contracts import merge_stream_metadata
lazy from animelab.services.media.output_profiles import snapshot, require_available
from animelab.services.downloads.resume import (RESUME_OVERLAP, ResumeMismatch, read_metadata,
    valid_cached_segment, commit_segment, publish_file, media_resource,
                                            write_metadata, representation, response_range, prepare_hls_cache)
lazy from animelab.security.policy import is_safe_path, is_safe_url
lazy from animelab.services.downloads import resolver as _resolver, storage as _storage
from animelab.services.downloads.events import DownloadEventBus
from animelab.services.downloads.resolver import ResolvedVideoInfo

logger = logging.getLogger("animelab.download_manager")

class DownloadManagerService:
    def __init__(self):
        self.download_dir: str = settings.DOWNLOAD_DIR
        self.max_concurrent_downloads: int = settings.MAX_CONCURRENT_DOWNLOADS
        self.global_speed_limit: int = 0
        self.plex_organization: bool = False
        self.voiranime_default_server: str = settings.VOIRANIME_DEFAULT_SERVER

        self.tasks: Dict[str, DownloadTask] = {}
        self.task_order: List[str] = []
        self.transfer_worker = TransferWorker(self)
        self.media_pipeline = MediaPipeline(self)
        self.export_coordinator = ExportCoordinator(self)
        self.scheduler = DownloadScheduler(self)
        # Compatibility aliases for integrations; each stage owns its state.
        self._finalization_locks = self.media_pipeline.locks
        self._media_jobs = self.media_pipeline.jobs
        self._export_locks = self.export_coordinator.locks
        self._native_exports = self.export_coordinator.jobs
        self._event_bus = DownloadEventBus()
        self.sse_subscribers: List[asyncio.Queue] = self._event_bus.subscribers
        self.resolved_info_cache: Dict[str, ResolvedVideoInfo] = {}

        self._active_workers: int = 0
        self._lock = self.scheduler.lock
        self._info_semaphore = asyncio.Semaphore(4)

    def _create_async_client(
        self,
        headers: Optional[Dict[str, str]] = None,
        proxy: Optional[str] = None,
        timeout: Any = 10.0,
        follow_redirects: bool = True,
    ) -> httpx.AsyncClient:
        return source_http.async_client(headers=headers, timeout=timeout, follow_redirects=follow_redirects)

    def _trigger_process_queue(self):
        if self.scheduler.closing:
            return
        try:
            loop = asyncio.get_running_loop()
            spawn(self.process_queue(), name="process-queue")
        except RuntimeError:
            pass

    async def is_client_online(self) -> bool:
        """
        Vérifie si la machine locale dispose d'un accès actif au réseau Internet.
        Permet de distinguer formellement une coupure locale (perte Wi-Fi / 4G / câble débranché)
        d'une indisponibilité spécifique du serveur d'hébergement distant.
        """
        loop = asyncio.get_running_loop()

        def _socket_probe() -> bool:
            for host, port in [("1.1.1.1", 53), ("8.8.8.8", 53), ("9.9.9.9", 53)]:
                try:
                    s = socket.create_connection((host, port), timeout=2.0)
                    s.close()
                    return True
                except Exception:
                    continue
            return False

        try:
            if await loop.run_in_executor(None, _socket_probe):
                return True
        except Exception:
            pass

        # Fallback HTTP au cas où les ports DNS UDP/TCP 53 soient bloqués
        try:
            async with httpx.AsyncClient(timeout=3.0, trust_env=False) as client:
                r = await client.head("http://connectivitycheck.gstatic.com/generate_204")
                if r.status_code in (200, 204):
                    return True
        except Exception:
            pass

        return False

    def init_from_db(self):
        self.scheduler.closing = False
        self._load_preferences()
        try:
            library_service.recover_interrupted_exports()
            unfinished = library_service.get_unfinished_tasks()
            restored = [entity.to_task() for entity in unfinished]
            for task in restored:
                if task.status == DownloadStatus.VERIFICATION_REQUIRED:
                    if not task.verificationUrl:
                        fallback_url = task.downloadPageUrl or task.fileUrl or task.animeUrl
                        if fallback_url:
                            task.verificationUrl = fallback_url
                            library_service.save_task(task)
                    if task.verificationUrl:
                        source_http.state(task.verificationUrl).blocked_url = task.verificationUrl
            destinations = {}
            for task in restored:
                if task.savePath:
                    destinations.setdefault(task.savePath, set()).add(task.downloadPageUrl or task.fileUrl)
            conflicts = {path for path, urls in destinations.items() if len(urls) > 1}
            for task in restored:
                if task.status == DownloadStatus.COMPLETED:
                    # A pending export does not invalidate verified media or
                    # require another full video scan during startup.
                    self.tasks[task.id] = task
                    self.task_order.append(task.id)
                    continue
                if task.savePath in conflicts:
                    self._pause_destination_conflict(task)
                    self.tasks[task.id] = task
                    self.task_order.append(task.id)
                    continue
                # Vérifier si le fichier final est en réalité déjà complet et valide sur disque
                if task.savePath:
                    out_path = Path(task.savePath)
                    part_path = Path(task.savePath + ".part")
                    if out_path.exists() and out_path.stat().st_size > 1024 * 1024:
                        verif = verification_service.verify_file(str(out_path), task.animeName, task.fileName)
                        if verif.valid and not self._has_pending_subtitles(task):
                            transition(task, DownloadStatus.COMPLETED)
                            task.progress = 100.0
                            task.downloadedBytes = out_path.stat().st_size
                            task.totalBytes = max(task.totalBytes, out_path.stat().st_size)
                            task.verificationStatus = verif.status
                            task.videoDuration = verif.duration
                            task.error = None
                            if platform_events.completed_handler is not None and task.exportStatus == ExportStatus.NOT_REQUESTED:
                                task.exportStatus = ExportStatus.PENDING
                            library_service.save_task(task)
                            library_service.mark_as_downloaded(task.animeUrl or task.downloadPageUrl or "", task.animeName, task.episodeNumber, task.version)
                            self.tasks[task.id] = task
                            self.task_order.append(task.id)
                            continue
                    elif part_path.exists() and part_path.stat().st_size > 0:
                        task.downloadedBytes = part_path.stat().st_size
                        if task.totalBytes > 0:
                            task.progress = min(99.9, (task.downloadedBytes / task.totalBytes) * 100.0)

                if task.status in [DownloadStatus.DOWNLOADING, DownloadStatus.RETRYING, DownloadStatus.MUXING]:
                    transition(task, DownloadStatus.PAUSED)
                    task.speed = 0
                    library_service.save_task(task)
                self.tasks[task.id] = task
                self.task_order.append(task.id)
            # Completed downloads must remain available in the local player
            # after restarting, including media with no Android export work.
            for entity in library_service.get_completed_tasks():
                if entity.id not in self.tasks:
                    self.tasks[entity.id] = entity.to_task()
                    self.task_order.append(entity.id)
            logger.info("Loaded %d task(s) from database at startup", len(self.tasks))
        except Exception as e:
            logger.error("Error loading unfinished tasks: %s", e)

    # -------------------------------------------------------------------------
    # Paramètres et Configuration
    # -------------------------------------------------------------------------

    async def shutdown(self):
        await self.scheduler.close()

    def _preferences(self):
        return dict(max_concurrent=self.max_concurrent_downloads, global_limit=self.global_speed_limit,
                    plex_org=self.plex_organization, user_agent=proxy_service.get_selected_user_agent(),
                    default_server=self.voiranime_default_server)

    def _load_preferences(self):
        saved = download_preferences.load()
        if saved is not None:
            self.max_concurrent_downloads = saved['max_concurrent']
            self.global_speed_limit = saved['global_limit']
            self.plex_organization = bool(saved['plex_org'])
            self.voiranime_default_server = saved['default_server']
            voiranime_service.default_server = self.voiranime_default_server
            proxy_service.set_selected_user_agent(saved['user_agent'])

    def get_settings(self) -> Dict[str, Any]:
        return {
            "maxConcurrentDownloads": self.max_concurrent_downloads,
            "mediaWorkers": self.media_pipeline.budget.limit,
            "exportWorkers": self.export_coordinator.budget.limit,
            "globalSpeedLimit": self.global_speed_limit,
            "plexOrganization": self.plex_organization,
            "selectedUserAgent": proxy_service.get_selected_user_agent(),
            "networkProfile": PROFILE,
            "voiranimeDefaultServer": self.voiranime_default_server,
            "ffmpegAvailable": self.is_ffmpeg_available(),
            "proxy": proxy_service.get_proxy_settings(),
        }

    def update_settings(
        self,
        max_concurrent: int,
        global_limit: int,
        plex_org: bool,
        user_agent: Optional[str] = None,
        voiranime_default_server: Optional[str] = None,
    ):
        # Commit first: a failed write must not appear as a successful setting
        # change, and a single transaction preserves all preferences together.
        values = self._preferences()
        values.update(max_concurrent=max(1, max_concurrent), global_limit=max(0, global_limit), plex_org=plex_org)
        if user_agent:
            values['user_agent'] = user_agent.strip() or 'Random (Rotator)'
        if voiranime_default_server:
            values['default_server'] = voiranime_default_server
        download_preferences.save(values)
        self.max_concurrent_downloads = values['max_concurrent']
        self.set_global_speed_limit(values['global_limit'], persist=False)
        self.plex_organization = plex_org
        if user_agent:
            proxy_service.set_selected_user_agent(user_agent)
        if voiranime_default_server:
            self.voiranime_default_server = voiranime_default_server
            voiranime_service.default_server = voiranime_default_server
        self._trigger_process_queue()

    def set_global_speed_limit(self, limit_bytes_per_sec: int, *, persist=True):
        limit_bytes_per_sec = max(0, limit_bytes_per_sec)
        if persist:
            values = self._preferences()
            values['global_limit'] = limit_bytes_per_sec
            download_preferences.save(values)
        self.global_speed_limit = limit_bytes_per_sec
        for t in self.tasks.values():
            if t.status in [DownloadStatus.DOWNLOADING, DownloadStatus.PENDING]:
                t.maxSpeedLimit = self.global_speed_limit

    def set_task_speed_limit(self, task_id: str, limit: int) -> bool:
        task = self.tasks.get(task_id)
        if task:
            task.maxSpeedLimit = max(0, limit)
            self.broadcast_update(task)
            return True
        return False

    # -------------------------------------------------------------------------
    # Vérification Doublon & Taille distante
    # -------------------------------------------------------------------------

    def _pause_destination_conflict(self, task):
        _storage.pause_destination_conflict(self, task)

    def _has_destination_conflict(self, task):
        return _storage.has_destination_conflict(self, task)

    def _path_claimed_by_other(
        self,
        path_str: str,
        url: str,
        reserved_paths: Optional[Dict[str, str]] = None,
    ) -> bool:
        return _storage.path_claimed_by_other(self, path_str, url, reserved_paths)

    def _active_episode_task(self, url: str, source: str, version: str):
        return _storage.active_episode_task(self, url, source, version)

    def _cancel_conflicted_paused_tasks(self, url: str, source: str) -> None:
        _storage.cancel_conflicted_paused_tasks(self, url, source)

    _VIDEO_EXTENSIONS = _storage.VIDEO_EXTENSIONS

    def _split_media_filename(self, name: str) -> Tuple[str, str]:
        return _storage.split_media_filename(name)

    def _extract_season_number(self, text: str, url: str = "") -> Optional[int]:
        return _storage.extract_season_number(text, url)

    def _version_suffix(self, version: str) -> str:
        return _storage.version_suffix(version)

    def _versioned_filename(self, name: str, version: str) -> str:
        return _storage.versioned_filename(name, version)

    def _ensure_unique_save_path(
        self,
        anime_dir: Path,
        final_file_name: str,
        url: str,
        reserved_paths: Optional[Dict[str, str]] = None,
        season: Optional[int] = None,
    ) -> Tuple[str, str]:
        return _storage.ensure_unique_save_path(self, anime_dir, final_file_name, url, reserved_paths, season)

    def check_existing_file(self, anime_name: str, file_name: str, episode_number: int, version: str = "") -> Optional[Path]:
        return _storage.check_existing_file(self, anime_name, file_name, episode_number, version)

    def get_headers_for_url(self, url: str, server_type: Optional[str] = None) -> Dict[str, str]:
        return extractor_registry.get_headers_for_url(url, server_type)

    async def get_remote_file_size(
        self,
        url: str,
        headers: Optional[Dict[str, str]] = None,
        server_type: Optional[str] = None,
    ) -> int:
        return await _resolver.get_remote_file_size(self, url, headers=headers, server_type=server_type)

    async def estimate_hls_size(
        self,
        m3u8_url: str,
        headers: Optional[Dict[str, str]] = None,
        bandwidth: Optional[int] = None,
        server_type: Optional[str] = None,
        preferred_quality: Optional[str] = None,
    ) -> int:
        return await _resolver.estimate_hls_size(
            self,
            m3u8_url,
            headers=headers,
            bandwidth=bandwidth,
            server_type=server_type,
            preferred_quality=preferred_quality,
        )

    async def resolve_imported_video_stream(
        self,
        url: str,
        referer: Optional[str] = None,
        preferred_quality: Optional[str] = None,
        source_info: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        return await _resolver.resolve_imported_video_stream(
            self,
            url,
            referer=referer,
            preferred_quality=preferred_quality,
            source_info=source_info,
        )

    async def get_or_resolve_episode_info(
        self,
        download_page_url: str,
        preferred_server: Optional[str] = None,
        preferred_quality: Optional[str] = None,
        source: Optional[str] = None,
    ) -> Optional[ResolvedVideoInfo]:
        return await _resolver.get_or_resolve_episode_info(
            self,
            download_page_url,
            preferred_server=preferred_server,
            preferred_quality=preferred_quality,
            source=source,
        )

    # -------------------------------------------------------------------------
    # Démarrage des téléchargements
    # -------------------------------------------------------------------------

    def start_download(
        self,
        anime_name: str,
        episode_number: int,
        download_page_url: str,
        file_name: str,
        subtitle_url: Optional[str] = None,
        scheduled_start_time: Optional[datetime] = None,
        speed_limit: int = 0,
        download_subtitles: bool = False,
        selected_server: Optional[str] = None,
        selected_quality: Optional[str] = None,
        source: str = "french-manga",
        version: str = "",
        anime_url: str = "",
        output_profile: Optional[dict] = None,
    ) -> DownloadTask:
        profile_json = snapshot(output_profile, legacy_subtitles=download_subtitles)
        profile = require_available(profile_json)
        download_subtitles = profile.mode != "ORIGINAL"
        existing_task = self._active_episode_task(download_page_url, source, version)
        if existing_task:
            return existing_task
        self._cancel_conflicted_paused_tasks(download_page_url, source)
        file_name = self._versioned_filename(file_name, version)
        cache_key = f"{download_page_url}::{source}::{selected_server or self.voiranime_default_server}::{selected_quality or ''}"
        cached = self.resolved_info_cache.get(cache_key)
        if not cached and not (selected_server or selected_quality):
            cached = self.resolved_info_cache.get(download_page_url)
        initial_total_bytes = cached.size if cached and cached.size > 0 else 0
        resolved_subs = cached.subtitles_json if cached else "[]"

        scheduled_start_time = ensure_utc(scheduled_start_time)
        now = datetime.now(timezone.utc)
        is_scheduled = scheduled_start_time is not None and scheduled_start_time > now
        status = DownloadStatus.SCHEDULED if is_scheduled else DownloadStatus.PENDING

        clean_anime = self.sanitize_file_name(anime_name)
        extracted_season = self._extract_season_number(file_name, download_page_url)
        if self.plex_organization:
            plex_season = extracted_season or 1
            anime_dir = Path(self.download_dir) / clean_anime / f"Season {plex_season:02d}"
            _, ext = self._split_media_filename(file_name)
            final_file_name = f"{clean_anime} - S{plex_season:02d}E{episode_number:02d}{self._version_suffix(version)}{ext}"
        else:
            anime_dir = Path(self.download_dir) / clean_anime
            final_file_name = self.sanitize_file_name(file_name)

        if not is_safe_path(anime_dir, [self.download_dir]):
            anime_dir = Path(self.download_dir) / "Downloads"

        anime_dir.mkdir(parents=True, exist_ok=True)
        final_file_name, save_path = self._ensure_unique_save_path(
            anime_dir,
            final_file_name,
            download_page_url,
            season=extracted_season,
        )

        task = DownloadTask(
            animeName=anime_name,
            episodeNumber=episode_number,
            fileName=final_file_name,
            fileUrl=download_page_url,
            savePath=save_path,
            downloadPageUrl=download_page_url,
            subtitleUrl=subtitle_url,
            subtitlesJson=resolved_subs,
            mediaJson=cached.media_json if cached else "{}",
            outputProfileJson=profile_json,
            downloadSubtitles=download_subtitles,
            status=status,
            scheduledStartTime=scheduled_start_time,
            maxSpeedLimit=speed_limit if speed_limit > 0 else self.global_speed_limit,
            totalBytes=initial_total_bytes,
            selectedServer=selected_server,
            selectedQuality=selected_quality,
            source=source,
            version=version,
            animeUrl=anime_url,
            exportStatus=ExportStatus.PENDING if platform_events.completed_handler is not None else ExportStatus.NOT_REQUESTED,
        )

        task.requestHeaders = dict(cached.headers) if cached else {}
        library_service.save_task(task)
        self.tasks[task.id] = task
        self.task_order.append(task.id)

        if task.status == DownloadStatus.PENDING:
            self._trigger_process_queue()

        self.broadcast_update(task)
        return task

    def start_batch_download(self, anime_name: str, episodes: List[Dict[str, Any]], source: str = "french-manga") -> List[DownloadTask]:
        # Validate the whole batch before allocating paths or queue entries.
        profiles = [snapshot(ep.get("outputProfile"), legacy_subtitles=str(ep.get("downloadSubtitles", "false")).lower() == "true") for ep in episodes]
        for profile in profiles:
            require_available(profile)
        started = []
        new_tasks = []
        reserved_paths: Dict[str, str] = {}

        clean_anime = self.sanitize_file_name(anime_name)

        for ep, profile_json in zip(episodes, profiles):
            ep_num = int(ep.get("number", 0))
            url = ep.get("url", "")
            if not url:
                continue
            ep_source = ep.get("source") or source
            version = ep.get("version") or ""
            if self._active_episode_task(url, ep_source, version):
                continue
            self._cancel_conflicted_paused_tasks(url, ep_source)
            name = self._versioned_filename(ep.get("fileName", f"{anime_name} - Episode {ep_num}.mp4"), version)
            extracted_season = self._extract_season_number(name, url)
            if self.plex_organization:
                plex_season = extracted_season or 1
                anime_dir = Path(self.download_dir) / clean_anime / f"Season {plex_season:02d}"
            else:
                anime_dir = Path(self.download_dir) / clean_anime
            if not is_safe_path(anime_dir, [self.download_dir]):
                anime_dir = Path(self.download_dir) / "Downloads"
            anime_dir.mkdir(parents=True, exist_ok=True)

            sub_url = ep.get("subtitleUrl")
            dl_subs = require_available(profile_json).mode != "ORIGINAL"
            sel_server = ep.get("selectedServer")
            sel_quality = ep.get("selectedQuality")

            # Check duplicate only when the existing path is not owned by another episode/season URL
            existing = self.check_existing_file(anime_name, name, ep_num, version)
            if existing and not self._path_claimed_by_other(str(existing), url, reserved_paths):
                if existing.exists() and existing.stat().st_size > 1024 * 1024:
                    verif = verification_service.verify_file(str(existing), anime_name, name)
                    if verif.valid:
                        logger.info("Batch: %s Ep%d already exists and is valid (%s), skipping",
                                    anime_name, ep_num, format_bytes(existing.stat().st_size))
                        library_service.mark_as_downloaded(ep.get("animeUrl") or url, anime_name, ep_num, version)
                        continue

                cache_key = f"{url}::{ep_source}::{sel_server or self.voiranime_default_server}::{sel_quality or ''}"
                cached = self.resolved_info_cache.get(cache_key)
                if not cached and not (sel_server or sel_quality):
                    cached = self.resolved_info_cache.get(url)
                if cached and cached.size > 0 and existing.stat().st_size == cached.size:
                    logger.info("Batch: %s Ep%d already exists with the same size, skipping", anime_name, ep_num)
                    continue

            sched_time = None
            if ep.get("scheduledTime"):
                try:
                    sched_time = datetime.fromisoformat(ep["scheduledTime"])
                except Exception:
                    pass

            speed_limit = 0
            if ep.get("speedLimit"):
                try:
                    speed_limit = int(ep["speedLimit"])
                except Exception:
                    pass

            cache_key = f"{url}::{ep_source}::{sel_server or self.voiranime_default_server}::{sel_quality or ''}"
            cached = self.resolved_info_cache.get(cache_key)
            if not cached and not (sel_server or sel_quality):
                cached = self.resolved_info_cache.get(url)
            initial_total_bytes = cached.size if cached and cached.size > 0 else 0
            resolved_subs = cached.subtitles_json if cached else "[]"

            sched_time = ensure_utc(sched_time)
            now = datetime.now(timezone.utc)
            is_scheduled = sched_time is not None and sched_time > now
            status = DownloadStatus.SCHEDULED if is_scheduled else DownloadStatus.PENDING

            if self.plex_organization:
                plex_season = extracted_season or 1
                _, ext = self._split_media_filename(name)
                final_file_name = f"{clean_anime} - S{plex_season:02d}E{ep_num:02d}{self._version_suffix(version)}{ext}"
            else:
                final_file_name = self.sanitize_file_name(name)

            final_file_name, save_path = self._ensure_unique_save_path(
                anime_dir,
                final_file_name,
                url,
                reserved_paths=reserved_paths,
                season=extracted_season,
            )
            reserved_paths[save_path] = url

            task = DownloadTask(
                animeName=anime_name,
                episodeNumber=ep_num,
                fileName=final_file_name,
                fileUrl=url,
                savePath=save_path,
                downloadPageUrl=url,
                subtitleUrl=sub_url,
                subtitlesJson=resolved_subs,
                mediaJson=cached.media_json if cached else "{}",
                outputProfileJson=profile_json,
                downloadSubtitles=dl_subs,
                status=status,
                scheduledStartTime=sched_time,
                maxSpeedLimit=speed_limit if speed_limit > 0 else self.global_speed_limit,
                totalBytes=initial_total_bytes,
                selectedServer=sel_server,
                selectedQuality=sel_quality,
                source=ep_source,
                version=version,
                animeUrl=ep.get("animeUrl") or "",
                exportStatus=ExportStatus.PENDING if platform_events.completed_handler is not None else ExportStatus.NOT_REQUESTED,
            )

            task.requestHeaders = dict(cached.headers) if cached else {}
            self.tasks[task.id] = task
            self.task_order.append(task.id)
            new_tasks.append(task)
            started.append(task)

        if new_tasks:
            library_service.save_tasks_batch(new_tasks)
            for task in new_tasks:
                self.broadcast_update(task)
            self._trigger_process_queue()

        return started

    # -------------------------------------------------------------------------
    # Contrôle de la file et des tâches
    # -------------------------------------------------------------------------

    def get_all_tasks(self) -> List[DownloadTask]:
        ordered = []
        for tid in self.task_order:
            t = self.tasks.get(tid)
            if t:
                ordered.append(t)
        return ordered

    def get_task(self, task_id: str) -> Optional[DownloadTask]:
        if task_id in self.tasks:
            return self.tasks[task_id]
        entity = library_service.get_task_entity(task_id)
        return entity.to_task() if entity else None

    async def output_inventory(self, task_id: str):
        task = self.get_task(task_id)
        if task is None:
            raise KeyError(task_id)
        if self._export_in_progress(task_id) or task.status in (DownloadStatus.DOWNLOADING, DownloadStatus.MUXING, DownloadStatus.RETRYING, DownloadStatus.PENDING):
            raise ValueError('Attendez la fin ou mettez le téléchargement en pause avant de choisir les pistes')
        async with self.media_pipeline.inventory_budget:
            tracks, data = await asyncio.to_thread(self.media_pipeline.output_processor.inventory, task)
            from animelab.services.media.output_profiles import available_profiles
            profiles = await asyncio.to_thread(available_profiles)
        return dict(tracks=[track.public() for track in tracks], outputProfile=json.loads(task.outputProfileJson),
                    profiles=profiles, duration=data.get('format', {}).get('duration'),
                    warnings=self.media_pipeline.output_processor.state(task).get('warnings', []))

    async def reprocess_output(self, task_id: str, value):
        import copy
        if task_id in getattr(self, '_subtitle_mutations', set()):
            raise ValueError('Attendez la fin de l’import de sous-titres')
        task = self.get_task(task_id)
        if task is None:
            raise KeyError(task_id)
        profile_json = snapshot(value)
        profile = require_available(profile_json)
        if profile.mode == 'ORIGINAL':
            raise ValueError('Choisissez un format de traitement pour modifier les pistes')
        await self.output_inventory(task_id)
        async with self.media_pipeline.inventory_budget:
            inventory, _ = await asyncio.to_thread(self.media_pipeline.output_processor.inventory, task)
        proposed = copy.copy(task)
        proposed.outputProfileJson = profile_json
        self.media_pipeline.output_processor.select(proposed, inventory)
        if task_id in getattr(self, '_subtitle_mutations', set()):
            raise ValueError('Attendez la fin de l’import de sous-titres')
        task = self.tasks.get(task_id) or task
        if self._export_in_progress(task_id) or task.status in (DownloadStatus.DOWNLOADING, DownloadStatus.MUXING, DownloadStatus.RETRYING, DownloadStatus.PENDING):
            raise ValueError('Un traitement est déjà en cours pour cette tâche')
        state = self.media_pipeline.output_processor.state(task)
        master = state.get('master') or task.savePath
        if not master or not is_safe_path(master, [self.download_dir]) or not Path(master).is_file():
            raise ValueError('Master local introuvable')
        task.outputProfileJson = profile_json
        task.savePath = master
        task.fileName = Path(state.get('source') or master).name
        task.totalBytes = task.downloadedBytes = Path(master).stat().st_size
        task.downloadSubtitles = True
        task.paused = task.cancelled = False
        task.error = None
        task.progress = 100
        task.exportStatus = ExportStatus.PENDING if platform_events.completed_handler else ExportStatus.NOT_REQUESTED
        task.exportUrisJson = '[]'
        task.exportError = None
        task.exportedAt = None
        task.completedAt = None
        task.verificationStatus = 'UNVERIFIED'
        task.verifiedAt = None
        transition(task, DownloadStatus.PENDING)
        library_service.save_task(task)
        self.tasks[task.id] = task
        if task.id not in self.task_order:
            self.task_order.append(task.id)
        self.broadcast_update(task)
        self._trigger_process_queue()
        return task

    def pause_download(self, task_id: str) -> bool:
        t = self.tasks.get(task_id)
        if t and t.status in [DownloadStatus.DOWNLOADING, DownloadStatus.PENDING, DownloadStatus.RETRYING, DownloadStatus.SCHEDULED, DownloadStatus.MUXING]:
            t.paused = True
            transition(t, DownloadStatus.PAUSED)
            t.speed = 0
            self.broadcast_update(t)
            library_service.save_task(t)
            self._trigger_process_queue()
            return True
        return False

    def resume_verified_domain(self, domain: str) -> int:
        if os.getenv('ANIMELAB_SHARED_WORKER') == '1' and os.getenv('ANIMELAB_SHARED_DOWNLOAD') != '1':
            return 0
        clean = (domain or "").strip().lower()
        if not clean:
            return 0
        ids = []
        for task in self.tasks.values():
            if task.status != DownloadStatus.VERIFICATION_REQUIRED:
                continue
            host = (urlparse(task.verificationUrl or task.downloadPageUrl or task.fileUrl or task.animeUrl or "").hostname or "").lower()
            if host == clean or host.endswith("." + clean):
                ids.append(task.id)
        return sum(self.resume_download(task_id) for task_id in ids)

    def resume_download(self, task_id: str) -> bool:
        if task_id in getattr(self, '_subtitle_mutations', set()):
            return False
        if self._export_in_progress(task_id):
            return False
        t = self.tasks.get(task_id)
        if not t:
            entity = library_service.get_task_entity(task_id)
            if entity:
                t = entity.to_task()
                self.tasks[t.id] = t
                if t.id not in self.task_order:
                    self.task_order.append(t.id)

        if t and t.status == DownloadStatus.VERIFICATION_REQUIRED:
            effective_url = t.verificationUrl or t.downloadPageUrl or t.fileUrl or t.animeUrl
            if not effective_url or source_http.state(effective_url).blocked_url:
                return False
            t.verificationUrl = None
            transition(t, DownloadStatus.PAUSED)
        if t and self._has_destination_conflict(t):
            self._pause_destination_conflict(t)
            return False
        if t and t.status in [DownloadStatus.PAUSED, DownloadStatus.FAILED, DownloadStatus.CANCELLED, DownloadStatus.COMPLETED]:
            t.paused = False
            t.cancelled = False
            t.error = None
            t.retryCount = 0
            t.directDownloadUrl = None  # Forcer la re-résolution pour obtenir un token CDN frais

            # Détecter le fichier partiel existant (.part ou savePath) pour reprise
            if t.savePath:
                part_path = Path(t.savePath + ".part")
                out_path = Path(t.savePath)
                if out_path.exists() and out_path.stat().st_size > 1024 * 1024:
                    verif = verification_service.verify_file(str(out_path), t.animeName, t.fileName)
                    if verif.valid and not self._has_pending_subtitles(t):
                        transition(t, DownloadStatus.COMPLETED)
                        t.progress = 100.0
                        t.downloadedBytes = out_path.stat().st_size
                        t.totalBytes = max(t.totalBytes, out_path.stat().st_size)
                        t.verificationStatus = verif.status
                        t.videoDuration = verif.duration
                        self.broadcast_update(t)
                        library_service.save_task(t)
                        library_service.mark_as_downloaded(t.animeUrl or t.downloadPageUrl or "", t.animeName, t.episodeNumber, t.version)
                        return True

                if part_path.exists() and part_path.stat().st_size > 0:
                    if t.totalBytes > 0 and part_path.stat().st_size > t.totalBytes:
                        logger.warning(".part file (%d bytes) larger than totalBytes (%d) for %s, deleting",
                                       part_path.stat().st_size, t.totalBytes, t.fileName)
                        part_path.unlink(missing_ok=True)
                        t.downloadedBytes = 0
                    else:
                        t.downloadedBytes = part_path.stat().st_size
                elif out_path.exists() and out_path.stat().st_size > 0:
                    try:
                        with open(out_path, "rb") as f_chk:
                            head = f_chk.read(100).lower()
                            if b"<html" not in head and b"<!doctype" not in head:
                                t.downloadedBytes = out_path.stat().st_size
                    except Exception:
                        pass

                if t.totalBytes > 0 and t.downloadedBytes > 0:
                    t.progress = min(99.9, (t.downloadedBytes / t.totalBytes) * 100.0)
                elif t.downloadedBytes == 0:
                    t.progress = 0.0
                logger.info("Resume detected for %s: %s already downloaded",
                            t.fileName, format_bytes(t.downloadedBytes))

            transition(t, DownloadStatus.PENDING)
            self.broadcast_update(t)
            library_service.save_task(t)
            self._trigger_process_queue()
            return True
        return False

    def _clear_orphaned_verification_block(self, url: Optional[str]) -> None:
        if not url:
            return
        try:
            state = source_http.state(url)
        except Exception:
            return
        target_host = (urlparse(url).hostname or "").lower()
        target_clean = url.split("#", 1)[0]
        is_domain_scope = getattr(state, "blocked_scope", "domain") == "domain"
        for task in self.tasks.values():
            if task.status != DownloadStatus.VERIFICATION_REQUIRED:
                continue
            task_url = task.verificationUrl or task.downloadPageUrl or task.fileUrl or task.animeUrl or ""
            if not task_url:
                continue
            if is_domain_scope:
                if (urlparse(task_url).hostname or "").lower() == target_host:
                    return
            elif task_url.split("#", 1)[0] == target_clean:
                return
        with state.condition:
            if state.blocked_url and (
                is_domain_scope or state.blocked_url.split("#", 1)[0] == target_clean
            ):
                state.blocked_url = None
                state.last_error = None

    def cancel_download(self, task_id: str) -> bool:
        t = self.tasks.get(task_id)
        cancellable_statuses = [
            DownloadStatus.DOWNLOADING,
            DownloadStatus.PENDING,
            DownloadStatus.RETRYING,
            DownloadStatus.SCHEDULED,
            DownloadStatus.PAUSED,
            DownloadStatus.VERIFICATION_REQUIRED,
            DownloadStatus.MUXING,
        ]
        if t and t.status in cancellable_statuses:
            was_verification = t.status == DownloadStatus.VERIFICATION_REQUIRED
            verif_url = t.verificationUrl or t.downloadPageUrl or t.fileUrl or t.animeUrl
            t.cancelled = True
            t.paused = False
            transition(t, DownloadStatus.CANCELLED)
            t.speed = 0
            proc = getattr(t, "activeProcess", None)
            if proc:
                try:
                    proc.terminate()
                except Exception:
                    pass
            if was_verification:
                self._clear_orphaned_verification_block(verif_url)
            self.broadcast_update(t)
            library_service.save_task(t)
            self._trigger_process_queue()
            return True
        elif not t:
            entity = library_service.get_task_entity(task_id)
            if entity and entity.status in [s.value for s in cancellable_statuses]:
                task = entity.to_task()
                was_verification = task.status == DownloadStatus.VERIFICATION_REQUIRED
                verif_url = task.verificationUrl or task.downloadPageUrl or task.fileUrl or task.animeUrl
                task.cancelled = True
                task.paused = False
                transition(task, DownloadStatus.CANCELLED)
                task.speed = 0
                if was_verification:
                    self._clear_orphaned_verification_block(verif_url)
                library_service.save_task(task)
                return True
        return False

    def cancel_all_downloads(self) -> int:
        count = 0
        active_statuses = [
            DownloadStatus.DOWNLOADING,
            DownloadStatus.PENDING,
            DownloadStatus.RETRYING,
            DownloadStatus.SCHEDULED,
            DownloadStatus.PAUSED,
            DownloadStatus.VERIFICATION_REQUIRED,
            DownloadStatus.MUXING
        ]
        cancelled_tasks = []
        for t in self.tasks.values():
            if t.status in active_statuses:
                t.cancelled = True
                t.paused = False
                transition(t, DownloadStatus.CANCELLED)
                t.speed = 0
                proc = getattr(t, "activeProcess", None)
                if proc:
                    try:
                        proc.terminate()
                    except Exception:
                        pass
                self.broadcast_update(t)
                cancelled_tasks.append(t)
                count += 1
        if cancelled_tasks:
            library_service.save_tasks_batch(cancelled_tasks)
            self._trigger_process_queue()
        logger.info("Global cancellation: %d download(s) cancelled", count)
        return count

    def _export_in_progress(self, task_id: str) -> bool:
        task = self.tasks.get(task_id)
        lock = self._finalization_locks.get(task_id)
        if lock is not None and lock.locked():
            return True
        media = self._media_jobs.get(task_id)
        if media is not None and not media.done():
            return True
        native = self._native_exports.get(task_id)
        return bool((task and task.exportStatus == ExportStatus.EXPORTING)
                    or (native is not None and not native.done()))

    def remove_task(self, task_id: str) -> bool:
        if task_id in getattr(self, '_subtitle_mutations', set()):
            raise ValueError('Attendez la fin de l’import de sous-titres')
        if self._export_in_progress(task_id):
            raise ValueError("Wait for the current export before removing this download")
        t = self.tasks.pop(task_id, None) or self.get_task(task_id)
        if task_id in self.task_order:
            self.task_order.remove(task_id)
        if t:
            was_verification = t.status == DownloadStatus.VERIFICATION_REQUIRED
            verif_url = t.verificationUrl or t.downloadPageUrl or t.fileUrl or t.animeUrl
            t._removed = True
            t.cancelled = True
            if was_verification:
                self._clear_orphaned_verification_block(verif_url)
            proc = getattr(t, "activeProcess", None)
            if proc:
                try:
                    proc.terminate()
                except Exception:
                    pass
            if t.savePath:
                out_p = Path(t.savePath)
                Path(t.savePath + ".part").unlink(missing_ok=True)
                Path(t.savePath + ".part.resume.json").unlink(missing_ok=True)
                out_p.with_suffix(".tmp.mp4").unlink(missing_ok=True)
                seg_d = out_p.parent / f".{out_p.stem}_segments"
                if seg_d.exists():
                    shutil.rmtree(seg_d, ignore_errors=True)
        deleted_from_db = library_service.delete_task_entity(task_id)
        if t:
            worker = self.scheduler.workers.get(task_id)
            def cleanup_media(_=None):
                media_job = self.media_pipeline.jobs.get(task_id)
                if media_job and not media_job.done():
                    media_job.add_done_callback(cleanup_media)
                    return
                try:
                    self.media_pipeline.output_processor.cleanup(t)
                except OSError:
                    logger.warning('Unable to clean private media workspace for %s', task_id)
                self.purge_private_task_artifacts(t)
            if worker and not worker.done():
                worker.add_done_callback(cleanup_media)
            else:
                cleanup_media()
        self._trigger_process_queue()
        return (t is not None) or deleted_from_db

    def _prune_empty_download_parents(self, file_path: Path) -> None:
        _storage.prune_empty_download_parents(self.download_dir, file_path)

    def _release_private_paths(self, raw_paths) -> tuple[int, int]:
        return _storage.release_private_paths(self, raw_paths)

    def _task_private_media_paths(self, task: DownloadTask) -> List[Path]:
        return _storage.task_private_media_paths(self.download_dir, task)

    def purge_private_task_artifacts(self, task: DownloadTask) -> tuple[int, int]:
        if platform_events.completed_handler is None:
            return (0, 0)
        return self._release_private_paths(self._task_private_media_paths(task))

    def _task_workspace_dirs(self, task: DownloadTask) -> List[Path]:
        return _storage.task_workspace_dirs(self, task)

    def _classify_android_private_storage(self):
        return _storage.classify_android_private_storage(self)

    def android_private_storage_summary(self) -> Dict[str, int]:
        return _storage.android_private_storage_summary(self)

    def cleanup_android_private_storage(
        self,
        *,
        exported_only_if_missing_uri_fn=None,
        min_orphan_age_seconds: float = 0.0,
    ) -> Dict[str, int]:
        return _storage.cleanup_android_private_storage(
            self,
            exported_only_if_missing_uri_fn=exported_only_if_missing_uri_fn,
            min_orphan_age_seconds=min_orphan_age_seconds,
        )

    def startup_android_storage_cleanup(self, uri_exists_fn=None) -> Dict[str, int]:
        return self.cleanup_android_private_storage(
            exported_only_if_missing_uri_fn=uri_exists_fn,
            min_orphan_age_seconds=300.0,
        )

    def pause_all_downloads(self):
        for exporting in list(self.tasks.values()):
            if exporting.exportStatus == ExportStatus.EXPORTING:
                exporting.paused = True
                self.broadcast_update(exporting)
        for t in self.tasks.values():
            if t.status in [DownloadStatus.DOWNLOADING, DownloadStatus.PENDING, DownloadStatus.RETRYING, DownloadStatus.SCHEDULED, DownloadStatus.MUXING]:
                t.paused = True
                transition(t, DownloadStatus.PAUSED)
                t.speed = 0
                self.broadcast_update(t)
                library_service.save_task(t)
        self._trigger_process_queue()

    def resume_all_downloads(self):
        try:
            for entity in library_service.get_unfinished_tasks():
                if entity.id not in self.tasks:
                    task = entity.to_task()
                    self.tasks[task.id] = task
                    if task.id not in self.task_order:
                        self.task_order.append(task.id)
        except Exception as e:
            logger.warning("Error reloading DB tasks for resume: %s", e)

        for t in list(self.tasks.values()):
            if self._has_destination_conflict(t):
                self._pause_destination_conflict(t)
                continue
            if t.status in [DownloadStatus.PAUSED, DownloadStatus.FAILED]:
                t.paused = False
                t.cancelled = False
                t.retryCount = 0
                t.error = None
                t.directDownloadUrl = None

                if t.savePath:
                    out_path = Path(t.savePath)
                    part_path = Path(t.savePath + ".part")
                    if out_path.exists() and out_path.stat().st_size > 1024 * 1024:
                        verif = verification_service.verify_file(str(out_path), t.animeName, t.fileName)
                        if verif.valid and not self._has_pending_subtitles(t):
                            transition(t, DownloadStatus.COMPLETED)
                            t.progress = 100.0
                            t.downloadedBytes = out_path.stat().st_size
                            t.totalBytes = max(t.totalBytes, out_path.stat().st_size)
                            t.verificationStatus = verif.status
                            t.videoDuration = verif.duration
                            self.broadcast_update(t)
                            library_service.save_task(t)
                            library_service.mark_as_downloaded(t.animeUrl or t.downloadPageUrl or "", t.animeName, t.episodeNumber, t.version)
                            continue
                    elif part_path.exists() and part_path.stat().st_size > 0:
                        if t.totalBytes > 0 and part_path.stat().st_size > t.totalBytes:
                            part_path.unlink(missing_ok=True)
                            t.downloadedBytes = 0
                        else:
                            t.downloadedBytes = part_path.stat().st_size
                        if t.totalBytes > 0 and t.downloadedBytes > 0:
                            t.progress = min(99.9, (t.downloadedBytes / t.totalBytes) * 100.0)

                transition(t, DownloadStatus.PENDING)
                self.broadcast_update(t)
                library_service.save_task(t)
        self._trigger_process_queue()

    def clear_inactive_tasks(self):
        inactive = [DownloadStatus.COMPLETED, DownloadStatus.FAILED, DownloadStatus.CANCELLED]
        for tid in list(self.tasks.keys()):
            task = self.tasks[tid]
            protected = self._export_in_progress(tid) or (task.status == DownloadStatus.COMPLETED
                and task.exportStatus in (ExportStatus.PENDING, ExportStatus.EXPORT_FAILED))
            if task.status in inactive and not protected:
                self.remove_task(tid)

    def clear_history_tasks(self, status: Optional[str] = None, anime_name: Optional[str] = None):
        target_statuses = None
        if status:
            target_statuses = [s.strip().upper() for s in status.split(",") if s.strip()]
        for tid in list(self.tasks.keys()):
            t = self.tasks.get(tid)
            if not t:
                continue
            if self._export_in_progress(tid) or (t.status == DownloadStatus.COMPLETED
                    and t.exportStatus in (ExportStatus.PENDING, ExportStatus.EXPORT_FAILED)):
                continue
            if anime_name and t.animeName.lower() != anime_name.lower():
                continue
            if target_statuses:
                if t.status.value.upper() in target_statuses or t.status.name.upper() in target_statuses:
                    self.remove_task(tid)
            else:
                if t.status in [DownloadStatus.COMPLETED, DownloadStatus.FAILED, DownloadStatus.CANCELLED]:
                    self.remove_task(tid)

    def move_task_to_top(self, task_id: str):
        return self.scheduler.move_task_to_top(task_id)

    def move_task_to_bottom(self, task_id: str):
        return self.scheduler.move_task_to_bottom(task_id)

    def move_series_to_top(self, anime_name: str, source: Optional[str] = None):
        return self.scheduler.move_series_to_top(anime_name, source=source)

    def move_series_to_bottom(self, anime_name: str, source: Optional[str] = None):
        return self.scheduler.move_series_to_bottom(anime_name, source=source)

    def move_source_group(self, source: str, direction: str):
        return self.scheduler.move_source_group(source, direction)

    def cancel_series(self, anime_name: str, source: Optional[str] = None) -> int:
        return self.scheduler.cancel_series(anime_name, source=source)

    def reorder_tasks(self, ordered_ids: List[str]):
        return self.scheduler.reorder_tasks(ordered_ids)

    # -------------------------------------------------------------------------
    # Vérification d'intégrité & Re-téléchargement
    # -------------------------------------------------------------------------

    def _apply_verification(self, task: DownloadTask, verif: VerificationResult) -> None:
        if verif.relocatedPath and verif.relocatedPath != task.savePath:
            task.savePath = verif.relocatedPath

        task.verificationStatus = verif.status
        task.verifiedAt = datetime.now(timezone.utc)
        task.videoDuration = verif.duration
        task.verificationError = verif.error

        library_service.save_task(task)
        if task.id in self.tasks:
            self.tasks[task.id] = task
            self.broadcast_update(task)

    def verify_task(self, task_id: str) -> Optional[VerificationResult]:
        task = self.get_task(task_id)
        if not task:
            return None

        verif = verification_service.verify_file(
            file_path_str=task.savePath,
            anime_name=task.animeName,
            file_name=task.fileName,
            expected_size=task.totalBytes
        )
        self._apply_verification(task, verif)
        return verif

    async def verify_task_async(self, task_id: str) -> Optional[VerificationResult]:
        """Variante non bloquante : ffprobe/ffmpeg tournent dans un thread."""
        task = self.get_task(task_id)
        if not task:
            return None

        verif = await asyncio.to_thread(
            verification_service.verify_file,
            file_path_str=task.savePath,
            anime_name=task.animeName,
            file_name=task.fileName,
            expected_size=task.totalBytes,
        )
        # Mutations d'état et broadcast SSE (asyncio.Queue) : uniquement dans la boucle
        self._apply_verification(task, verif)
        return verif

    def _collect_completed_tasks(self) -> Dict[str, DownloadTask]:
        completed_tasks: Dict[str, DownloadTask] = {}

        # 1. Tâches en mémoire
        for t in self.tasks.values():
            if t.status in [DownloadStatus.COMPLETED, DownloadStatus.FAILED]:
                completed_tasks[t.id] = t

        # 2. Tâches dans l'historique
        for entity in library_service.get_history():
            if entity.id not in completed_tasks and entity.status in [DownloadStatus.COMPLETED.value, DownloadStatus.FAILED.value]:
                completed_tasks[entity.id] = entity.to_task()
        return completed_tasks

    @staticmethod
    def _summarize_verifications(pairs: List[Tuple[DownloadTask, VerificationResult]]) -> Dict[str, Any]:
        valid_count = missing_count = empty_count = incomplete_count = corrupted_count = 0
        results_list = []

        for task, verif in pairs:
            if verif.valid:
                valid_count += 1
            elif verif.status == "MISSING":
                missing_count += 1
            elif verif.status == "EMPTY":
                empty_count += 1
            elif verif.status == "INCOMPLETE":
                incomplete_count += 1
            else:
                corrupted_count += 1

            results_list.append({
                "taskId": task.id,
                "animeName": task.animeName,
                "episodeNumber": task.episodeNumber,
                "fileName": task.fileName,
                "status": verif.status,
                "valid": verif.valid,
                "duration": verif.duration,
                "formattedDuration": verif.formattedDuration,
                "formattedSize": verif.formattedSize,
                "expectedSize": verif.expectedSize,
                "sizeRatio": verif.sizeRatio,
                "error": verif.error,
            })

        return {
            "total": len(pairs),
            "valid": valid_count,
            "missing": missing_count,
            "empty": empty_count,
            "incomplete": incomplete_count,
            "corrupted": corrupted_count,
            "results": results_list,
        }

    def verify_all_completed(self) -> Dict[str, Any]:
        """Vérifie l'intégrité de l'ensemble des téléchargements terminés."""
        pairs: List[Tuple[DownloadTask, VerificationResult]] = []
        for task in self._collect_completed_tasks().values():
            verif = verification_service.verify_file(
                file_path_str=task.savePath,
                anime_name=task.animeName,
                file_name=task.fileName,
                expected_size=task.totalBytes
            )
            self._apply_verification(task, verif)
            pairs.append((task, verif))
        return self._summarize_verifications(pairs)

    async def verify_all_completed_async(self) -> Dict[str, Any]:
        """Variante non bloquante de verify_all_completed (ffprobe/ffmpeg dans des threads)."""
        tasks = await asyncio.to_thread(self._collect_completed_tasks)
        pairs: List[Tuple[DownloadTask, VerificationResult]] = []
        for task in tasks.values():
            verif = await asyncio.to_thread(
                verification_service.verify_file,
                file_path_str=task.savePath,
                anime_name=task.animeName,
                file_name=task.fileName,
                expected_size=task.totalBytes,
            )
            self._apply_verification(task, verif)
            pairs.append((task, verif))
        return self._summarize_verifications(pairs)

    def redownload_task(self, task_id: str, force: bool = False) -> Optional[DownloadTask]:
        """Relance un téléchargement en reprenant si possible ou en nettoyant si corrompu."""
        if task_id in getattr(self, '_subtitle_mutations', set()):
            raise ValueError('Attendez la fin de l’import de sous-titres')
        task = self.get_task(task_id)
        if not task:
            return None
        if self._export_in_progress(task_id):
            raise ValueError("Wait for the current export before downloading the file again")

        # Vérifier si un fichier partiel sain existe sur le disque
        has_healthy_part = False
        if not force and task.savePath:
            part_p = Path(task.savePath + ".part")
            out_p = Path(task.savePath)

            # Si le statut de vérification est explicitement corrompu, ne pas reprendre
            if task.verificationStatus in ["CORRUPTED", "INVALID"]:
                logger.warning("File marked as %s for %s, mandatory purge for fresh start",
                               task.verificationStatus, task.fileName)
                has_healthy_part = False
            else:
                target = part_p if part_p.exists() else (out_p if out_p.exists() else None)
                if target and target.stat().st_size > 1024:
                    if task.totalBytes > 0 and target.stat().st_size > task.totalBytes:
                        logger.warning("Partial file %s (%s) larger than totalBytes (%s), purge required",
                                       target.name, format_bytes(target.stat().st_size), format_bytes(task.totalBytes))
                        has_healthy_part = False
                    else:
                        try:
                            with open(target, "rb") as f_chk:
                                head = f_chk.read(100).lower()
                                if b"<html" not in head and b"<!doctype" not in head:
                                    has_healthy_part = True
                        except Exception:
                            pass

        # Si un fichier partiel sain existe et qu'on ne force pas le reset complet : reprise !
        if has_healthy_part:
            logger.info("Healthy partial file detected for %s, switching to resume_download", task.fileName)
            self.resume_download(task_id)
            return self.get_task(task_id)

        # Sinon, purger tout fichier corrompu ou vide sur le disque
        output_state = self.media_pipeline.output_processor.state(task)
        if output_state:
            # Fresh video transfer must never recover a receipt/master belonging
            # to the previous representation. Keep already published outputs.
            self.media_pipeline.output_processor.cleanup(task, keep_imports=True)
            task.savePath = output_state.get('source') or task.savePath
            task.fileName = Path(task.savePath).name if task.savePath else task.fileName
            media = json.loads(task.mediaJson)
            media.pop('outputState', None)
            task.mediaJson = json.dumps(media)
            task.savePathSubtitle = None
        if task.savePath:
            try:
                p = Path(task.savePath)
                if p.exists() and p.is_file():
                    p.unlink()
                part_p = Path(task.savePath + ".part")
                if part_p.exists() and part_p.is_file():
                    part_p.unlink()
                Path(task.savePath + ".part.resume.json").unlink(missing_ok=True)
            except Exception as e:
                logger.warning("Unable to delete corrupted file %s: %s", task.savePath, e)

        # Réinitialiser la tâche pour un nouveau téléchargement complet
        task.progress = 0.0
        task.downloadedBytes = 0
        task.totalBytes = 0
        task.speed = 0
        task.error = None
        task.cancelled = False
        task.paused = False
        task.directDownloadUrl = None  # Forcer la re-résolution de l'URL
        transition(task, DownloadStatus.PENDING)
        task.verificationStatus = "UNVERIFIED"
        task.verificationError = None
        task.completedAt = None
        task.exportStatus = ExportStatus.PENDING if platform_events.completed_handler is not None else ExportStatus.NOT_REQUESTED
        task.exportError = task.exportDestination = task.exportedAt = None
        task.exportUrisJson = "[]"

        self.tasks[task.id] = task
        if task.id not in self.task_order:
            self.task_order.append(task.id)

        library_service.save_task(task)
        self.broadcast_update(task)
        self._trigger_process_queue()
        logger.info("Task restarted for full redownload: %s", task.fileName)
        return task

    # -------------------------------------------------------------------------
    # Traitement de la file d'attente (process_queue)
    # -------------------------------------------------------------------------

    async def process_queue(self):
        return await self.scheduler.process_queue()

    # -------------------------------------------------------------------------
    # Exécution du téléchargement
    # -------------------------------------------------------------------------

    async def _execute_download(self, task: DownloadTask):
        return await self.transfer_worker._execute_download(task)

    async def _download_single_file(self, task: DownloadTask, direct_url: str):
        return await self.transfer_worker._download_single_file(task, direct_url)

    async def _download_mytv_chunks(self, task: DownloadTask, chunks: List[str]):
        return await self.transfer_worker._download_mytv_chunks(task, chunks)

    async def _download_hls_stream(self, task: DownloadTask, m3u8_url: str):
        return await self.transfer_worker._download_hls_stream(task, m3u8_url)

    async def _download_hls_segments_native(self, task: DownloadTask, m3u8_url: str):
        return await self.transfer_worker._download_hls_segments_native(task, m3u8_url)

    async def _apply_throttle(self, task: DownloadTask, bytes_read: int):
        return await self.transfer_worker._apply_throttle(task, bytes_read)

    async def export_task(self, task: DownloadTask, *, manual=False):
        return await self.export_coordinator.export_task(task, manual=manual)

    async def _finalize_task(self, task: DownloadTask, verification=None):
        return await self.media_pipeline._finalize_task(task, verification)

    async def _finalize_task_locked(self, task: DownloadTask, verification=None):
        return await self.media_pipeline._finalize_task_locked(task, verification)

    # -------------------------------------------------------------------------
    # Sous-titres & FFmpeg
    # -------------------------------------------------------------------------

    def _update_resolved_subtitles(self, task: DownloadTask, value, base_url: str):
        return self.media_pipeline._update_resolved_subtitles(task, value, base_url)

    def _recover_muxed_file(self, task: DownloadTask) -> bool:
        return self.media_pipeline._recover_muxed_file(task)

    def _has_pending_subtitles(self, task: DownloadTask) -> bool:
        return self.media_pipeline._has_pending_subtitles(task)

    async def _download_subtitles(self, task: DownloadTask, *, background: bool = False):
        return await self.media_pipeline._download_subtitles(task, background=background)

    def is_ffmpeg_available(self) -> bool:
        return self.media_pipeline.is_ffmpeg_available()

    def _mux_subtitles_with_ffmpeg(self, task: DownloadTask):
        return self.media_pipeline._mux_subtitles_with_ffmpeg(task)

    def _publish_mux_file(self, staging: Path, video_path: Path, output_path: Path, task_id: str) -> Path:
        return self.media_pipeline._publish_mux_file(staging, video_path, output_path, task_id)

    # -------------------------------------------------------------------------
    # Plex / Jellyfin NFO
    # -------------------------------------------------------------------------

    def _generate_nfo_files(self, task: DownloadTask):
        return self.media_pipeline._generate_nfo_files(task)

    # -------------------------------------------------------------------------
    # SSE Broadcast
    # -------------------------------------------------------------------------

    def subscribe_sse(self) -> asyncio.Queue:
        return self._event_bus.subscribe(self.get_all_tasks())

    def unsubscribe_sse(self, q: asyncio.Queue):
        self._event_bus.unsubscribe(q)

    def broadcast_update(self, task: DownloadTask):
        self._event_bus.broadcast(task)

    # -------------------------------------------------------------------------
    # Ticker / Scheduled Downloads
    # -------------------------------------------------------------------------

    async def check_scheduled_tasks(self):
        return await self.scheduler.check_scheduled_tasks()

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------

    def sanitize_file_name(self, name: str) -> str:
        return _storage.sanitize_file_name(name)

    def _needs_scraping_resolution(self, url: str) -> bool:
        return _resolver.needs_scraping_resolution(url)

download_manager = DownloadManagerService()
