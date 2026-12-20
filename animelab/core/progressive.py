"""Progressive two-stage engine initialization and on-demand ASGI router mounting."""
from __future__ import annotations

import asyncio
from contextlib import suppress
import importlib
import logging
import re
import sys
import threading
import time
from typing import Any, Callable
import weakref

logger = logging.getLogger("animelab.progressive")

_SUBTITLE_PATH_RE = re.compile(r"^/api/download/[^/]+/subtitles(?:/|$)")
_SOURCE_FEED_RE = re.compile(r"^/api/sources/[^/]+/feed/?$")

STAGE0_EXACT_PATHS = frozenset({
    "/",
    "/favicon.ico",
    "/manifest.json",
    "/sw.js",
    "/offline.html",
    "/api/app",
    "/api/i18n",
    "/api/diagnostics",
    "/api/engine/readiness",
    "/downloads",
    "/settings",
    "/library",
    "/home",
    "/favorites",
    "/history",
    "/extensions",
    "/sources",
    "/search",
    "/anime",
    "/voiranime",
})

STAGE0_PREFIXES = (
    "/spa",
    "/app",
    "/assets/",
    "/static/",
    "/img/",
    "/api/app/",
    "/api/i18n/",
    "/api/diagnostics/",
)

OPENAPI_PATHS = frozenset({
    "/openapi.json",
    "/docs",
    "/docs/oauth2-redirect",
    "/redoc",
})

ROUTE_GROUP_SPECS: dict[str, tuple[str, str]] = {
    "library": ("animelab.routers.library", "router"),
    "anime": ("animelab.routers.anime", "router"),
    "downloads": ("animelab.routers.download", "router"),
    "media": ("animelab.routers.media", "router"),
    "playback": ("animelab.routers.playback", "router"),
    "network": ("animelab.routers.network", "router"),
    "sources": ("animelab.routers.sources", "router"),
    "extensions": ("animelab.routers.extensions", "router"),
    "subtitles": ("animelab.routers.subtitles", "router"),
}

STAGE1_GROUPS: tuple[str, ...] = (
    "library",
    "anime",
    "downloads",
    "media",
    "playback",
    "network",
)

STAGE2_GROUPS: tuple[str, ...] = (
    "sources",
    "extensions",
    "subtitles",
)

ALL_ROUTE_GROUPS: tuple[str, ...] = STAGE1_GROUPS + STAGE2_GROUPS


def resolve_groups_for_path(path: str) -> tuple[str, ...]:
    """Return ordered router group names needed to serve *path*."""
    clean = path or "/"
    if clean in STAGE0_EXACT_PATHS:
        return ()
    for prefix in STAGE0_PREFIXES:
        if prefix.endswith("/"):
            if clean.startswith(prefix):
                return ()
        elif clean == prefix or clean.startswith(prefix + "/"):
            return ()

    if clean in OPENAPI_PATHS:
        return ALL_ROUTE_GROUPS

    if (
        clean == "/api/download/subtitle-provider"
        or clean == "/api/download/subtitle-sync-capabilities"
        or _SUBTITLE_PATH_RE.match(clean)
    ):
        return ("subtitles",)

    if (
        clean == "/api/releases"
        or clean.startswith("/api/releases/")
        or clean == "/api/search"
        or clean.startswith("/api/search/")
        or clean == "/api/anime"
        or clean.startswith("/api/anime/")
        or clean == "/api/home"
        or clean.startswith("/api/home/")
        or _SOURCE_FEED_RE.match(clean)
    ):
        return ("anime",)

    if (
        clean == "/api/favorites"
        or clean.startswith("/api/favorites/")
        or clean == "/api/progress"
        or clean.startswith("/api/progress/")
        or clean == "/api/history"
        or clean.startswith("/api/history/")
        or clean == "/api/voiranime"
        or clean.startswith("/api/voiranime/")
        or clean == "/api/system"
        or clean.startswith("/api/system/")
        or clean == "/api/watchdog"
        or clean.startswith("/api/watchdog/")
    ):
        return ("library",)

    if (
        clean == "/api/download"
        or clean.startswith("/api/download/")
        or clean == "/api/proxy"
        or clean.startswith("/api/proxy/")
        or clean == "/api/episode"
        or clean.startswith("/api/episode/")
    ):
        return ("downloads",)

    if clean == "/api/media" or clean.startswith("/api/media/"):
        return ("media",)

    if clean == "/api/playback" or clean.startswith("/api/playback/"):
        return ("playback",)

    if clean == "/api/network" or clean.startswith("/api/network/"):
        return ("network",)

    if clean == "/api/sources" or clean.startswith("/api/sources/"):
        return ("sources",)

    if clean == "/api/extensions" or clean.startswith("/api/extensions/"):
        return ("extensions",)

    if clean.startswith("/api/"):
        return ALL_ROUTE_GROUPS

    return ()


def path_requires_core_services(path: str, method: str = "GET") -> bool:
    """Return True if *path* inside the library router requires initialized core services."""
    clean = path or "/"
    upper_method = (method or "GET").upper()
    if upper_method == "DELETE" and (clean == "/api/history" or clean.startswith("/api/history/")):
        return True
    return (
        clean == "/api/system"
        or clean.startswith("/api/system/")
        or clean == "/api/watchdog"
        or clean.startswith("/api/watchdog/")
        or clean == "/api/voiranime"
        or clean.startswith("/api/voiranime/")
    )


class ProgressiveAppLoader:
    """Coordinates staged service hydration and on-demand FastAPI router inclusion."""

    def __init__(self, app: Any, *, progressive: bool = True) -> None:
        self.app = app
        self.progressive = progressive
        self.started_at: float = time.perf_counter()
        self.stage0_ready_at: float | None = None
        self.stage1_ready_at: float | None = None
        self.full_ready_at: float | None = None
        self.loaded_groups: set[str] = set()
        self.group_timings_ms: dict[str, float] = {}
        self.core_initialized: bool = False
        self.fully_loaded: bool = False
        self._db_initialized: bool = False
        self._http_served: bool = False
        self._http_ready_events: weakref.WeakKeyDictionary[
            asyncio.AbstractEventLoop, asyncio.Event
        ] = weakref.WeakKeyDictionary()
        self._mount_lock = threading.RLock()
        self._loop_locks: weakref.WeakKeyDictionary[
            asyncio.AbstractEventLoop, dict[str, asyncio.Lock]
        ] = weakref.WeakKeyDictionary()
        self._hooks: dict[str, list[Callable[[], Any]]] = {}
        self._background_tasks: weakref.WeakKeyDictionary[
            asyncio.AbstractEventLoop, list[asyncio.Task[Any]]
        ] = weakref.WeakKeyDictionary()
        self._warmup_task: asyncio.Task[Any] | None = None
        self._installed_linux_webview: bool = False

    def _task_bucket(self) -> list[asyncio.Task[Any]]:
        loop = asyncio.get_running_loop()
        bucket = self._background_tasks.get(loop)
        if bucket is None:
            bucket = []
            self._background_tasks[loop] = bucket
        return bucket

    def register_hook(self, event: str, callback: Callable[[], Any]) -> None:
        if callback not in self._hooks.setdefault(event, []):
            self._hooks[event].append(callback)

    def _fire_hooks(self, event: str) -> None:
        for callback in list(self._hooks.get(event, ())):
            callback()

    def _get_lock(self, key: str) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        per_loop = self._loop_locks.get(loop)
        if per_loop is None:
            per_loop = {}
            self._loop_locks[loop] = per_loop
        lock = per_loop.get(key)
        if lock is None:
            lock = asyncio.Lock()
            per_loop[key] = lock
        return lock

    def mark_stage0_ready(self) -> None:
        if self.stage0_ready_at is None:
            self.stage0_ready_at = time.perf_counter()

    def mark_http_served(self) -> None:
        if self._http_served:
            return
        self._http_served = True
        for event in list(self._http_ready_events.values()):
            event.set()

    async def _wait_for_http_served(self, timeout: float = 0.8) -> None:
        if self._http_served:
            return
        loop = asyncio.get_running_loop()
        event = self._http_ready_events.get(loop)
        if event is None:
            event = asyncio.Event()
            self._http_ready_events[loop] = event
        if self._http_served:
            event.set()
            return
        with suppress(asyncio.TimeoutError):
            await asyncio.wait_for(event.wait(), timeout=timeout)

    async def ensure_db_ready(self) -> None:
        """Initialize only the SQLite schema without importing heavy transfer/source modules."""
        if self._db_initialized or self.core_initialized:
            return
        async with self._get_lock("__db__"):
            if self._db_initialized or self.core_initialized:
                return
            from animelab.db.database import init_db

            await asyncio.to_thread(init_db)
            self._db_initialized = True

    def mount_all_eager(self) -> None:
        """Mount every Stage 1 + Stage 2 router synchronously (non-progressive mode)."""
        with self._mount_lock:
            for group in ALL_ROUTE_GROUPS:
                if group not in self.loaded_groups:
                    t0 = time.perf_counter()
                    module_name, attr_name = ROUTE_GROUP_SPECS[group]
                    router = getattr(importlib.import_module(module_name), attr_name)
                    self.app.include_router(router)
                    self.loaded_groups.add(group)
                    self.group_timings_ms[group] = round((time.perf_counter() - t0) * 1000.0, 2)
            self.app.openapi_schema = None
            self.fully_loaded = True
            self.stage0_ready_at = self.stage0_ready_at or time.perf_counter()
            self.stage1_ready_at = self.stage1_ready_at or time.perf_counter()
            self.full_ready_at = self.full_ready_at or time.perf_counter()

    def initialize_core_services_eager(self) -> None:
        """Run full lifespan core startup synchronously inside async lifespan."""
        from animelab.core.config import IS_ANDROID
        from animelab.db.database import init_db
        from animelab.core.environment import getenv
        from animelab.services.app import preferences as app_preferences
        from animelab.services.network.verification.browser import browser_verification
        from animelab.services.downloads.manager import download_manager
        from animelab.services.network.http import source_http
        from animelab.services.library.watchdog import watchdog_service

        self._fire_hooks("core_services")
        source_http.start()
        browser_verification.verified_callback = download_manager.resume_verified_domain
        if not IS_ANDROID:
            from animelab.desktop.window import install_linux_webview_opener
            self._installed_linux_webview = install_linux_webview_opener(browser_verification)
        init_db()
        app_preferences.restore_download_directory()
        download_manager.init_from_db()
        loop = asyncio.get_running_loop()
        source_http.rotation_callback = lambda domain: loop.call_soon_threadsafe(
            download_manager.resume_verified_domain, domain
        )
        watchdog_service.start()
        bucket = self._task_bucket()
        bucket.append(asyncio.create_task(browser_verification.watch()))
        if getenv("ANIMAN_STARTUP_REFRESH", "true").lower() not in ("false", "0", "no"):
            bucket.append(asyncio.create_task(self._deferred_native_cache_warmup()))
        self.core_initialized = True

    async def _deferred_native_cache_warmup(self, delay_seconds: float = 2.5) -> None:
        """Warm enabled native source release caches after startup without blocking initial UI."""
        try:
            await asyncio.sleep(delay_seconds)
            from animelab.services.sources.registry import source_registry

            bucket = self._task_bucket()
            for provider in source_registry.all():
                if provider.imported:
                    continue
                service = getattr(provider, "service", None)
                if service is None or not hasattr(service, "_safe_refresh_cache"):
                    continue
                ensure_loaded = getattr(service, "_ensure_persistent_cache_loaded", None)
                if callable(ensure_loaded):
                    ensure_loaded()
                last_ts = float(getattr(service, "last_cache_time", 0.0) or 0.0)
                cached = getattr(service, "latest_cache", None)
                existing_task = getattr(service, "_refresh_task", None)
                if existing_task is not None and not existing_task.done():
                    continue
                if cached and (time.time() - last_ts) <= 15 * 60:
                    continue
                task = asyncio.create_task(service._safe_refresh_cache())
                service._refresh_task = task
                bucket.append(task)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.debug("Deferred native cache warmup skipped: %s", exc)

    async def ensure_core_services(self) -> None:
        """Lazily initialize database, transport, download queue and background watchers."""
        if self.core_initialized:
            return
        async with self._get_lock("__core__"):
            if self.core_initialized:
                return
            t0 = time.perf_counter()
            self._fire_hooks("core_services")

            def _blocking_core_setup() -> None:
                from animelab.db.database import init_db
                from animelab.services.app import preferences as app_preferences
                from animelab.services.network.http import source_http

                importlib.import_module("animelab.services.downloads.manager")
                importlib.import_module("animelab.services.network.verification.browser")
                importlib.import_module("animelab.services.library.watchdog")
                init_db()
                app_preferences.restore_download_directory()
                source_http.start()

            await asyncio.to_thread(_blocking_core_setup)

            from animelab.core.config import IS_ANDROID
            from animelab.services.network.verification.browser import browser_verification
            from animelab.services.downloads.manager import download_manager
            from animelab.services.network.http import source_http
            from animelab.services.library.watchdog import watchdog_service

            browser_verification.verified_callback = download_manager.resume_verified_domain
            if not IS_ANDROID:
                from animelab.desktop.window import install_linux_webview_opener
                self._installed_linux_webview = install_linux_webview_opener(browser_verification)
            download_manager.init_from_db()
            loop = asyncio.get_running_loop()
            source_http.rotation_callback = lambda domain: loop.call_soon_threadsafe(
                download_manager.resume_verified_domain, domain
            )
            watchdog_service.start()
            self._task_bucket().append(asyncio.create_task(browser_verification.watch()))
            self.core_initialized = True
            self.group_timings_ms["core_services"] = round((time.perf_counter() - t0) * 1000.0, 2)

    async def ensure_group(self, group: str) -> None:
        """Import and mount a single router group on demand."""
        if group in self.loaded_groups:
            return
        if group == "library":
            await self.ensure_db_ready()
        else:
            await self.ensure_core_services()
        if group in self.loaded_groups:
            return
        async with self._get_lock(group):
            if group in self.loaded_groups:
                return
            t0 = time.perf_counter()
            self._fire_hooks(group)
            module_name, attr_name = ROUTE_GROUP_SPECS[group]
            module = await asyncio.to_thread(importlib.import_module, module_name)
            router = getattr(module, attr_name)
            with self._mount_lock:
                if group not in self.loaded_groups:
                    self.app.include_router(router)
                    self.app.openapi_schema = None
                    self.loaded_groups.add(group)
                    self.group_timings_ms[group] = round((time.perf_counter() - t0) * 1000.0, 2)
                    if all(item in self.loaded_groups for item in STAGE1_GROUPS) and self.stage1_ready_at is None:
                        self.stage1_ready_at = time.perf_counter()
                    if len(self.loaded_groups) == len(ALL_ROUTE_GROUPS):
                        self.fully_loaded = True
                        if self.full_ready_at is None:
                            self.full_ready_at = time.perf_counter()
                            self._fire_hooks("full_ready")

    async def ensure_for_path(self, path: str, method: str = "GET") -> None:
        if self.fully_loaded and self.core_initialized:
            return
        groups = resolve_groups_for_path(path)
        for group in groups:
            await self.ensure_group(group)
        if not self.core_initialized and path_requires_core_services(path, method):
            await self.ensure_core_services()

    async def warmup_background(self) -> None:
        """Hydrate Stage 1 then Stage 2 in small yields without starving Stage 0 HTTP."""
        try:
            await self._wait_for_http_served(timeout=0.8)
            await asyncio.sleep(0.25)
            await self.ensure_group("library")
            await asyncio.sleep(0.05)
            await self.ensure_core_services()
            for group in STAGE1_GROUPS:
                await self.ensure_group(group)
                await asyncio.sleep(0.08)
            if self.stage1_ready_at is None:
                self.stage1_ready_at = time.perf_counter()

            await asyncio.sleep(0.35)
            for group in STAGE2_GROUPS:
                await self.ensure_group(group)
                await asyncio.sleep(0.08)

            from animelab.core.environment import getenv
            if getenv("ANIMAN_STARTUP_REFRESH", "true").lower() not in ("false", "0", "no"):
                self._task_bucket().append(asyncio.create_task(self._deferred_native_cache_warmup()))

            self.fully_loaded = True
            if self.full_ready_at is None:
                self.full_ready_at = time.perf_counter()
                self._fire_hooks("full_ready")
            logger.info(
                "Progressive warmup complete (groups=%s)",
                sorted(self.loaded_groups),
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Progressive background warmup stopped early: %s", exc, exc_info=True)

    def start_warmup(self) -> asyncio.Task[Any]:
        if self._warmup_task is None or self._warmup_task.done():
            self._warmup_task = asyncio.create_task(self.warmup_background(), name="progressive-warmup")
        return self._warmup_task

    async def shutdown(self) -> None:
        """Stop only subsystems that were actually initialized during this session."""
        loop = asyncio.get_running_loop()
        if self._warmup_task is not None and self._warmup_task.get_loop() is loop:
            if not self._warmup_task.done():
                self._warmup_task.cancel()
            with suppress(asyncio.CancelledError):
                await self._warmup_task
            self._warmup_task = None

        tasks = [task for task in self._background_tasks.pop(loop, []) if task.get_loop() is loop]
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

        if not self.core_initialized:
            return

        from animelab.services.network.verification.browser import browser_verification
        from animelab.services.downloads.manager import download_manager
        from animelab.services.network.http import source_http
        from animelab.services.library.watchdog import watchdog_service

        try:
            source_http.rotation_callback = None
            browser_verification.verified_callback = None
            if self._installed_linux_webview:
                browser_verification.webview_opener = None
            watchdog_service.stop()
            await download_manager.shutdown()
            await browser_verification.close()
            proxy_pool_mod = sys.modules.get("animelab.services.network.proxy_pool")
            if proxy_pool_mod is not None:
                await proxy_pool_mod.proxy_pool.close()
            await asyncio.to_thread(source_http.close)
        finally:
            self.core_initialized = False

    def readiness_snapshot(self) -> dict[str, Any]:
        loaded = sorted(self.loaded_groups)
        pending = [group for group in ALL_ROUTE_GROUPS if group not in self.loaded_groups]
        stage = "full" if self.fully_loaded else "stage1" if all(g in self.loaded_groups for g in STAGE1_GROUPS) else "stage0"
        timings = dict(self.group_timings_ms)
        if self.stage0_ready_at is not None:
            timings["stage0_ms"] = round((self.stage0_ready_at - self.started_at) * 1000.0, 2)
        if self.stage1_ready_at is not None:
            timings["stage1_ms"] = round((self.stage1_ready_at - self.started_at) * 1000.0, 2)
        if self.full_ready_at is not None:
            timings["full_ms"] = round((self.full_ready_at - self.started_at) * 1000.0, 2)
        return {
            "progressive": self.progressive,
            "stage": stage,
            "ready": self.stage0_ready_at is not None or not self.progressive,
            "coreInitialized": self.core_initialized,
            "fullyReady": self.fully_loaded,
            "loadedGroups": loaded,
            "pendingGroups": pending,
            "timingsMs": timings,
        }


class ProgressiveRouteMiddleware:
    """ASGI guard that loads required router groups on demand before routing."""

    def __init__(self, app: Any, *, loader: ProgressiveAppLoader) -> None:
        self.app = app
        self.loader = loader

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") in ("http", "websocket"):
            self.loader.mark_http_served()
            if not (self.loader.fully_loaded and self.loader.core_initialized):
                await self.loader.ensure_for_path(scope.get("path", "/"), method=scope.get("method", "GET"))
        await self.app(scope, receive, send)
