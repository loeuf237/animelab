"""Android bootstrap. Configure storage and JNI before importing the engine."""
import asyncio
from contextlib import asynccontextmanager, suppress
from email.utils import formatdate
from http.cookies import SimpleCookie
import json
import os
from animelab.core.environment import update_environment
from pathlib import Path
import time
from urllib.parse import urlparse

_loop = None
_configured_bridges = set()


def _ensure_source_http_configured():
    if "source_http" in _configured_bridges:
        return
    try:
        from java import jclass
    except ImportError:
        return
    from animelab.services.network.http import source_http
    verification = jclass("com.animan.app.VerificationBridge")
    source_http.default_user_agent = source_http.valid_user_agent(str(verification.userAgent()))
    _configured_bridges.add("source_http")


def _ensure_android_extensions_configured():
    if "android_extensions" in _configured_bridges:
        return
    try:
        from java import jclass
    except ImportError:
        return
    from animelab.services.extensions import android as android_extensions
    if jclass("com.animan.app.BuildConfig").EXTENSION_RUNTIME_ENABLED:
        android_extensions.configure(jclass("com.animan.app.ExtensionBridge"))
    _configured_bridges.add("android_extensions")


def _ensure_seanime_configured():
    if "seanime" in _configured_bridges:
        return
    try:
        from java import jclass
    except ImportError:
        return
    from animelab.services.extensions.seanime.runtime import seanime_runtime
    seanime_runtime.configure_android(jclass("com.animan.app.SeanimeJsBridge"))
    _configured_bridges.add("seanime")


def _ensure_browser_verification_configured():
    if "browser_verification" in _configured_bridges:
        return
    try:
        from java import jclass
    except ImportError:
        return
    from animelab.services.network.verification.browser import browser_verification
    verification = jclass("com.animan.app.VerificationBridge")
    browser_verification.platform = "android"
    opener = lambda url, auto_close=True, requires_auth=False, auth_cookies=None: VerificationWindow(
        url,
        verification,
        auto_close=auto_close,
        requires_auth=requires_auth,
        auth_cookies=auth_cookies,
    )
    opener.seed_cookies = lambda url, cookies: VerificationWindow.seed_cookies(url, cookies, verification)
    opener.user_agent = lambda: str(verification.userAgent())
    opener.persistent_cookie_store = True
    browser_verification.webview_opener = opener
    _configured_bridges.add("browser_verification")


def build_download_notification_snapshot(tasks, max_items: int = 6) -> dict:
    """Build a compact 1DM-style notification snapshot for Android."""
    from animelab.models.download_task import DownloadStatus, ExportStatus

    active_statuses = {
        DownloadStatus.DOWNLOADING,
        DownloadStatus.MUXING,
        DownloadStatus.RETRYING,
        DownloadStatus.PENDING,
    }
    visible = []
    active_count = 0
    paused_count = 0
    active_progress_sum = 0
    paused_progress_sum = 0
    aggregate_speed = 0
    active_etas = []

    for t in tasks:
        if getattr(t, "cancelled", False) or t.status == DownloadStatus.CANCELLED:
            continue
        is_exporting = (
            getattr(t, "exportStatus", None) == ExportStatus.EXPORTING
            and not getattr(t, "paused", False)
        )
        if is_exporting:
            state = "EXPORTING"
            is_active = True
        elif getattr(t, "paused", False) or t.status == DownloadStatus.PAUSED:
            state = "PAUSED"
            is_active = False
        elif t.status in active_statuses:
            state = t.status.value
            is_active = True
        else:
            continue

        pct = int(round(max(0.0, min(100.0, float(getattr(t, "progress", 0.0) or 0.0)))))
        downloaded = int(getattr(t, "downloadedBytes", 0) or 0)
        total = int(getattr(t, "totalBytes", 0) or 0)
        speed = int(getattr(t, "speed", 0) or 0) if state == "DOWNLOADING" else 0

        eta_seconds = -1
        if state == "DOWNLOADING" and speed > 0:
            if total > downloaded >= 0:
                eta_seconds = max(1, min(86400 * 7, int(round((total - downloaded) / speed))))
            elif 0 < pct < 100 and downloaded > 0:
                est_total = downloaded / (pct / 100.0)
                if est_total > downloaded:
                    eta_seconds = max(1, min(86400 * 7, int(round((est_total - downloaded) / speed))))

        anime_name = str(getattr(t, "animeName", "") or "").strip()
        ep_num = int(getattr(t, "episodeNumber", 0) or 0)
        file_name = str(getattr(t, "fileName", "") or "").strip()
        if anime_name and ep_num > 0:
            title = f"{anime_name} · Ep. {ep_num}"
        else:
            title = anime_name or file_name or str(t.id)

        if is_active:
            active_count += 1
            active_progress_sum += pct
            aggregate_speed += speed
            if eta_seconds > 0:
                active_etas.append(eta_seconds)
        else:
            paused_count += 1
            paused_progress_sum += pct

        sort_rank = (
            0 if state in ("DOWNLOADING", "MUXING", "EXPORTING")
            else 1 if state in ("RETRYING", "PENDING")
            else 2
        )
        visible.append((
            sort_rank,
            {
                "id": str(t.id),
                "title": title,
                "fileName": file_name,
                "status": state,
                "progress": pct,
                "speedBytes": speed,
                "etaSeconds": eta_seconds,
                "downloadedBytes": downloaded,
                "totalBytes": total,
            },
        ))

    visible.sort(key=lambda pair: pair[0])
    items = [entry for _rank, entry in visible[:max_items]]
    hidden_count = max(0, len(visible) - len(items))
    if active_count > 0:
        agg_progress = int(round(active_progress_sum / active_count))
    elif paused_count > 0:
        agg_progress = int(round(paused_progress_sum / paused_count))
    else:
        agg_progress = 0
    agg_eta = max(active_etas) if active_etas else -1

    return {
        "activeCount": active_count,
        "pausedCount": paused_count,
        "aggregateProgress": agg_progress,
        "aggregateSpeedBytes": aggregate_speed,
        "aggregateEtaSeconds": agg_eta,
        "hiddenCount": hidden_count,
        "items": items,
    }


def _ensure_download_hooks_configured():
    if "download_hooks" in _configured_bridges:
        return
    from java import jclass
    from animelab.core import platform_events
    from animelab.models.download_task import ExportStatus
    from animelab.services.downloads.manager import download_manager

    hooks = jclass("com.animan.app.NativeHooks")
    storage = jclass("com.animan.app.StorageAccess")

    def notify(task):
        snapshot = build_download_notification_snapshot(download_manager.get_all_tasks())
        native_status = (
            "CANCELLED" if task.cancelled
            else "PAUSED" if task.paused
            else "EXPORTING" if task.exportStatus == ExportStatus.EXPORTING
            else task.status.value
        )
        try:
            allowed = bool(hooks.updateDownloads(json.dumps(snapshot, ensure_ascii=False), task.id, native_status))
        except (AttributeError, TypeError):
            allowed = bool(hooks.progress(
                int(snapshot["activeCount"]),
                int(task.progress),
                task.fileName,
                task.id,
                native_status,
            ))
        if not allowed and snapshot["activeCount"] > 0 and _loop:
            _loop.call_soon_threadsafe(download_manager.pause_all_downloads)

    def export_completed(task):
        if not task.savePath or not Path(task.savePath).is_file():
            raise FileNotFoundError("The private download is missing")
        paths = [path for path in dict.fromkeys(platform_events.export_paths(task)) if path and Path(path).is_file()]
        if not paths:
            raise FileNotFoundError("The private download is missing")
        uris = [str(hooks.exportFile(path, task.id)) for path in paths]
        destination = json.loads(str(storage.status()))["destination"]
        # Release private staging copies once every file is verified & published in shared storage.
        download_manager._release_private_paths(paths)
        return {"uris": uris, "destination": destination}

    platform_events.progress_handler = notify
    platform_events.completed_handler = export_completed
    _configured_bridges.add("download_hooks")


def seanime_fetch(payload, extension_id=""):
    """Execute one Seanime fetch() call through Python's SSRF-protected transport."""
    _ensure_source_http_configured()
    _ensure_seanime_configured()
    from animelab.services.extensions.seanime.runtime import (
        AndroidSeanimeRuntime,
        host_fetch_json_sync,
        seanime_runtime,
    )

    backend = seanime_runtime.backend
    if isinstance(backend, AndroidSeanimeRuntime):
        return backend.fetch_sync(str(payload or "{}"), extension_id=str(extension_id or ""))
    return host_fetch_json_sync(str(payload or "{}"))


def extension_http(payload):
    """Native default OkHttp gateway: keep the shared URL/cookie/proxy policy."""
    import base64
    _ensure_source_http_configured()
    from animelab.services.network.http import source_http, VerificationRequired, RateLimited, SourceNetworkError
    if json.loads(payload).get('action') == 'user_agent':
        return json.dumps({'userAgent':source_http.default_user_agent})
    async def request():
        data = json.loads(payload)
        body = base64.b64decode(data.get('body', ''), validate=True)
        if len(body) > 2_000_000:
            raise ValueError('Request exceeds budget')
        method = data['method'].upper()
        if method not in ('GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS'):
            raise ValueError('Unsupported HTTP method')
        milliseconds = int(data.get('readTimeoutMillis',30000))
        timeout = 30 if milliseconds <= 0 else min(30, max(.1, milliseconds / 1000))
        req_headers = dict(data.get('headers') or [])
        state = source_http.state(data['url'])
        with state.condition:
            managed_clearance = {
                c.name for c in state.cookies
                if c.name in ('cf_clearance', '__cf_bm', '__ddg2_', 'ddg_clearance') and not c.is_expired()
            }
        if managed_clearance:
            for h_key in [k for k in req_headers if str(k).lower() == 'cookie']:
                kept = []
                for part in str(req_headers[h_key]).split(';'):
                    name = part.split('=', 1)[0].strip()
                    if name and name not in managed_clearance:
                        kept.append(part.strip())
                if kept:
                    req_headers[h_key] = '; '.join(kept)
                else:
                    del req_headers[h_key]
        async with source_http.async_client(timeout=timeout, follow_redirects=data.get('followRedirects',True) is True) as client:
            response = await client.request(method, data['url'], headers=req_headers,
                                            content=body or None, max_response_bytes=16_000_000,
                                            _follow_ssl_redirects=data.get('followSslRedirects',True) is True)
            return {'status':response.status_code, 'url':str(response.url),
                    'headers':list(response.headers.multi_items()), 'contentType':response.headers.get('content-type',''),
                    'body':base64.b64encode(response.content).decode()}
    try:
        return json.dumps(asyncio.run(request()))
    except VerificationRequired as error:
        return json.dumps({'error':'verification_required','url':error.url})
    except RateLimited:
        return json.dumps({'error':'rate_limited'})
    except SourceNetworkError as error:
        return json.dumps({'error':{'dns':'network_dns','tls':'network_tls','timeout':'network_timeout'}.get(error.kind,'network_error')})
    except Exception as exc:
        import logging
        logging.getLogger("animelab.android.extension_http").warning("extension_http failed (%s): %s", type(exc).__name__, exc)
        return json.dumps({'error':'source_network_error'})


class VerificationWindow:
    _seeds = {}
    persistent_cookie_store = True

    @classmethod
    def seed_cookies(cls, url, cookies, bridge):
        cls._seeds[url] = cookies
        cls._write_cookies(url, cookies, bridge)

    @staticmethod
    def _cookie_domain_for_new(host: str, name: str) -> str:
        clean = (host or "").strip().lower().lstrip(".")
        if not clean:
            return clean
        if name.startswith("__Host-"):
            return clean
        parts = [p for p in clean.split(".") if p]
        is_ip = all(ch.isdigit() or ch == "." for ch in clean) or ":" in clean
        if len(parts) >= 2 and not is_ip and clean != "localhost":
            apex = ".".join(parts[-2:])
            return f".{apex}"
        return clean

    @staticmethod
    def _write_cookies(url, cookies, bridge):
        headers = []
        for item in cookies:
            name = str(item.get("name") or "").strip()
            if not name:
                continue
            jar = SimpleCookie()
            jar[name] = item["value"]
            cookie = jar[name]
            is_host_prefix = name.startswith("__Host-")
            is_secure_prefix = name.startswith("__Secure-") or is_host_prefix
            cookie["path"] = "/" if is_host_prefix else (item.get("path") or "/")
            if not is_host_prefix and item.get("domain", "").startswith("."):
                cookie["domain"] = item["domain"]
            cookie["secure"] = True if is_secure_prefix else bool(item.get("secure"))
            cookie["httponly"] = bool(item.get("httpOnly"))
            if item.get('sameSite'): cookie['samesite'] = item['sameSite']
            if item.get("expires"): cookie["expires"] = formatdate(item["expires"], usegmt=True)
            headers.append(cookie.OutputString())
        bridge.setCookies(url, json.dumps(headers))

    def __init__(self, url, bridge, auto_close=True, requires_auth=False, auth_cookies=None):
        self.url, self.bridge = url, bridge
        self.metadata = {(item["domain"], item["path"], item["name"]): item for item in self._seeds.pop(url, [])}
        ua = str(self.bridge.userAgent())
        cookies_csv = ",".join(str(c).strip() for c in (auth_cookies or ()) if str(c).strip())
        try:
            self.bridge.open(url, ua, bool(auto_close), bool(requires_auth), cookies_csv)
        except (TypeError, AttributeError):
            try:
                self.bridge.open(url, ua, bool(auto_close))
            except (TypeError, AttributeError):
                self.bridge.open(url, ua)

    def set_cookies(self, cookies):
        self._write_cookies(self.url, cookies, self.bridge)
        for item in cookies:
            key = (item['domain'], item['path'], item['name'])
            if item.get('expires') and item['expires'] <= time.time():
                self.metadata.pop(key, None)
            else:
                self.metadata[key] = item

    def get_cookie_records(self):
        jar = SimpleCookie()
        jar.load(str(self.bridge.cookies(self.url)))
        result = []
        parsed_url = urlparse(self.url)
        host = (parsed_url.hostname or '').lower()
        is_https = parsed_url.scheme == 'https'
        for name, cookie in jar.items():
            matches = [item for item in self.metadata.values() if item['name'] == name]
            if len(matches) > 1:
                # CookieManager omits domain/path: do not guess which duplicate
                # was modified, or collapse distinct HTTP sessions into one.
                result.extend(dict(item) for item in matches)
                continue
            previous = matches[0] if matches else None
            is_clearance = name in (
                'cf_clearance',
                '__cf_bm',
                'ddg_clearance',
                '__ddg2_',
                'sucuri_cloudproxy',
                'datadome',
                'reese84',
                '_abck',
            )
            default_ttl = 3600 if is_clearance else 86400 * 7
            item = dict(previous) if previous else {
                'domain': self._cookie_domain_for_new(host, name),
                'path': '/',
                'secure': is_https or name.startswith(('__Secure-', '__Host-')),
                'httpOnly': is_clearance,
                'expires': int(time.time()) + default_ttl,
            }
            if previous and previous.get('expires') and previous['expires'] <= time.time():
                item['expires'] = int(time.time()) + default_ttl
            item.update(name=name, value=cookie.value)
            self.metadata[(item['domain'], item['path'], name)] = item
            result.append(item)
        return result

    def get_cookies(self):
        jar = SimpleCookie()
        jar.load(str(self.bridge.cookies(self.url)))
        for cookie in jar.values():
            cookie["domain"] = urlparse(self.url).hostname
            cookie["path"] = "/"
            cookie["secure"] = urlparse(self.url).scheme == "https"
            # CookieManager does not expose expiry. Revalidate within an hour
            # instead of turning a browser session cookie into permanent access.
            cookie["expires"] = formatdate(time.time() + 3600, usegmt=True)
        return [jar]

    def destroy(self):
        self.bridge.close(self.url)

    def is_closed(self):
        return not bool(self.bridge.isOpen(self.url))


def start(data_dir, cache_dir, port, token, test_mode=False):
    global _loop
    update_environment({
        # Shared engine cache also contains installed extensions and user proxy
        # lists. Android may evict cacheDir, so preserve this state in filesDir.
        "ANIMAN_DATA_DIR": data_dir, "ANIMAN_CACHE_DIR": str(Path(data_dir) / "engine-state"),
        "ANIMAN_DB_PATH": str(Path(data_dir) / "db/animan.sqlite3"),
        "ANIMAN_DOWNLOAD_DIR": str(Path(data_dir) / "downloads"),
        "ANIMAN_HOST": "127.0.0.1", "ANIMAN_PORT": str(port),
        "ANIMELAB_PROGRESSIVE_BOOT": os.environ.get("ANIMELAB_PROGRESSIVE_BOOT", "1"),
    })
    if test_mode:
        update_environment(ANIMAN_STARTUP_REFRESH="false", ANIMELAB_UPDATE_CHECK_DISABLED="true")
    import tempfile
    tempfile.tempdir = cache_dir
    from java import jclass
    from animelab.media import tools as media_tools
    from animelab.core import platform_events
    media_tools.configure_android(jclass("com.animan.app.MediaBridge"), jclass("com.animan.app.CryptoBridge"))
    hooks = jclass("com.animan.app.NativeHooks")
    storage = jclass("com.animan.app.StorageAccess")
    engine_host = jclass("com.animan.app.EngineHost")
    build_config = jclass("com.animan.app.BuildConfig")
    update_environment(
        ANIMELAB_RELEASE_VERSION=str(build_config.RELEASE_VERSION),
        ANIMELAB_ANDROID_FLAVOR=str(getattr(build_config, "DISTRIBUTION_FLAVOR", "full")),
        ANIMELAB_CORE_EDITION="1" if bool(getattr(build_config, "CORE_EDITION", False)) else "0",
    )
    platform_events.storage_status_handler = lambda: json.loads(str(storage.status()))
    platform_events.storage_action_handler = lambda action: json.loads(str(storage.request(action)))
    platform_events.exported_copy_exists_handler = lambda uri: bool(hooks.exportedCopyExists(uri))
    import base64
    platform_events.exported_copy_size_handler = lambda uri: int(hooks.exportedCopySize(uri))
    platform_events.read_exported_copy_handler = lambda uri, offset, length: base64.b64decode(
        str(hooks.readExportedCopyBase64(uri, int(offset), int(length)))
    )
    platform_events.delete_exported_copy_handler = lambda uri: bool(hooks.deleteExportedCopy(uri))
    platform_events.exported_copy_metadata_handler = lambda uri: json.loads(
        str(hooks.exportedCopyMetadata(str(uri)))
    )
    platform_events.export_update_apk_handler = lambda path: str(hooks.exportUpdateApk(path))
    platform_events.delete_update_apk_handler = lambda uri: bool(hooks.deleteUpdateApk(uri))
    platform_events.scan_saf_folder_handler = lambda uri, max_depth=4, max_files=10000: json.loads(
        str(storage.scanSafTree(str(uri), int(max_depth), int(max_files)))
    )
    platform_events.saf_folder_fingerprint_handler = lambda uri: str(storage.safTreeFingerprint(str(uri)))
    platform_events.release_saf_folder_handler = lambda uri: storage.releaseSafWatchFolder(str(uri))
    if bool(build_config.EXTENSION_RUNTIME_ENABLED):
        extension_bridge = jclass("com.animan.app.ExtensionBridge")
        platform_events.app_update_install_handler = lambda path: json.loads(str(extension_bridge.installAppUpdate(path)))
        platform_events.app_update_status_handler = lambda op_id: json.loads(str(extension_bridge.appUpdateStatus(op_id or "")))
        platform_events.app_update_confirm_handler = lambda op_id, path: json.loads(str(extension_bridge.confirmAppUpdate(op_id or "", path or "")))

    import run
    from animelab.security.android import AndroidSessionMiddleware
    run.app.add_middleware(AndroidSessionMiddleware, token=token)

    _CORE_BRIDGE_NAMES = frozenset({
        "browser_verification",
        "source_http",
        "download_hooks",
        "android_extensions",
        "seanime",
    })

    def _configure_core_bridges():
        if _CORE_BRIDGE_NAMES.issubset(_configured_bridges):
            return
        import logging
        _log = logging.getLogger("animelab.android_runtime")
        for _step_name, _fn in (
            ("browser_verification", _ensure_browser_verification_configured),
            ("source_http", _ensure_source_http_configured),
            ("download_hooks", _ensure_download_hooks_configured),
            ("android_extensions", _ensure_android_extensions_configured),
            ("seanime", _ensure_seanime_configured),
        ):
            try:
                _fn()
            except Exception as _exc:
                _log.warning("Android bridge setup step '%s' failed: %s", _step_name, _exc, exc_info=True)

    # Register Android WebView verification & extension bridges lazily on the
    # progressive route hooks instead of eagerly importing httpx/websockets/curl_cffi
    # before Stage 0 HTTP binds. The hooks execute before any matched router handles
    # a request (/api/network/sessions, /api/sources, etc.).
    for _hook_group in (
        "core_services",
        "network",
        "extensions",
        "sources",
        "anime",
        "downloads",
        "media",
        "playback",
        "subtitles",
    ):
        run.progressive_loader.register_hook(_hook_group, _configure_core_bridges)

    original_lifespan = run.app.router.lifespan_context

    async def startup_cleanup():
        try:
            from animelab.services.downloads.manager import download_manager
            await asyncio.to_thread(
                download_manager.startup_android_storage_cleanup,
                lambda uri: bool(hooks.exportedCopyExists(uri)),
            )
        except asyncio.CancelledError:
            raise
        except Exception as failure:
            import logging
            logging.getLogger('animelab.download_manager').warning('Nettoyage stockage ignoré (%s)', type(failure).__name__)
        try:
            from animelab.services.app.updates import app_updates
            await asyncio.to_thread(app_updates.cleanup_applied_updates)
        except asyncio.CancelledError:
            raise
        except Exception as failure:
            import logging
            logging.getLogger('animelab.app_updates').warning('Nettoyage APK mise à jour ignoré (%s)', type(failure).__name__)

    @asynccontextmanager
    async def lifespan(app):
        global _loop
        _loop = asyncio.get_running_loop()
        post_warmup_tasks = []

        def _on_full_ready():
            engine_host.markFullReady()
            from animelab.services.extensions.service import extension_service

            async def discover_apks():
                try:
                    await asyncio.to_thread(extension_service.sync_android_extensions)
                except Exception as failure:
                    import logging
                    logging.getLogger('animelab.extensions').warning('Découverte APK indisponible (%s)', type(failure).__name__)

            if _loop is not None:
                post_warmup_tasks.append(_loop.create_task(discover_apks()))
                post_warmup_tasks.append(_loop.create_task(startup_cleanup()))

        run.progressive_loader.register_hook("full_ready", _on_full_ready)

        async with original_lifespan(app):
            hooks.ready()
            if not run.PROGRESSIVE_BOOT:
                _configure_core_bridges()
                _on_full_ready()
            try:
                yield
            finally:
                for task in post_warmup_tasks:
                    task.cancel()
                for task in post_warmup_tasks:
                    with suppress(asyncio.CancelledError):
                        await task
        _loop = None

    run.app.router.lifespan_context = lifespan
    run.start_embedded_server("127.0.0.1", port, data_dir)


def command(action, task_id=""):
    if _loop is None:
        return False
    from animelab.services.downloads.manager import download_manager
    clean_action = str(action or "").strip().lower()
    clean_task_id = str(task_id or "").strip()
    if clean_action in ("pause", "pause_all"):
        _loop.call_soon_threadsafe(download_manager.pause_all_downloads)
        return True
    if clean_action in ("resume", "resume_all"):
        _loop.call_soon_threadsafe(download_manager.resume_all_downloads)
        return True
    if clean_action == "pause_task" and clean_task_id:
        _loop.call_soon_threadsafe(download_manager.pause_download, clean_task_id)
        return True
    if clean_action == "resume_task" and clean_task_id:
        _loop.call_soon_threadsafe(download_manager.resume_download, clean_task_id)
        return True
    if clean_action == "cancel_task" and clean_task_id:
        _loop.call_soon_threadsafe(download_manager.cancel_download, clean_task_id)
        return True
    raise ValueError("Unknown Android download action")


def native_probe(include_media=True):
    """Called by instrumentation, not by a public API or untrusted WebView."""
    import cffi, curl_cffi, pydantic, sqlalchemy, websockets, yt_dlp
    from bs4 import BeautifulSoup
    from animelab.media import tools as media_tools
    from animelab.db.database import engine
    from animelab.services.network.http import source_http
    from animelab.models.anime import AnimeResult
    assert AnimeResult(id="probe", title="Offline", url="https://example.com").model_dump()["id"] == "probe"
    with engine.connect() as connection:
        assert connection.exec_driver_sql("SELECT 1").scalar() == 1
    assert media_tools.which("ffmpeg") and media_tools.which("ffprobe")
    # Exercise the exact publication step implicated in Errno 13 without
    # relying on ARM-translated FFmpeg command execution in the emulator.
    from animelab.core.config import settings
    from animelab.services.downloads.manager import download_manager
    publish_root = Path(settings.DOWNLOAD_DIR) / "native-publish-probe"
    publish_root.mkdir(parents=True, exist_ok=True)
    original = publish_root / "episode.mkv"
    staging = publish_root / "staging.tmp"
    original.write_bytes(b"existing episode")
    staging.write_bytes(b"verified mux output")
    published = download_manager._publish_mux_file(staging, publish_root / "episode.mp4", original, "native-publish")
    assert published != original and original.read_bytes() == b"existing episode"
    assert published.read_bytes() == b"verified mux output"
    published.unlink(); original.unlink(); staging.unlink(missing_ok=True)
    assert media_tools.run(["ffmpeg", "-version"], check=True).stdout
    # TLS + Chrome impersonation, outside source security/cache policy.
    response = curl_cffi.requests.get("https://example.com", impersonate="chrome", timeout=20)
    assert response.status_code == 200
    # Exercise the parser used by built-in and imported source adapters.
    soup = BeautifulSoup('<article class="anime"><a href="/episode">Probe</a></article>', "html.parser")
    assert soup.select_one(".anime a")["href"] == "/episode"
    # This exercises the actual Python-to-Java AES boundary even when the
    # emulator's ARM binary translation cannot execute FFmpeg CLI commands.
    key = bytes.fromhex("2b7e151628aed2a6abf7158809cf4f3c")
    iv = bytes.fromhex("000102030405060708090a0b0c0d0e0f")
    assert media_tools.decrypt_aes_cbc(bytes.fromhex("7649abac8119b246cee98e9b12e9197d"), key, iv) == bytes.fromhex("6bc1bee22e409f96e93d7e117393172a")
    import subprocess
    try:
        media = media_pipeline_probe() if include_media else {}
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"Native media validation failed: {exc}; diagnostics: {str(exc.stderr)[-2048:]}") from exc
    return json.dumps({"python_engine": True, "curl_cffi": curl_cffi.__version__,
                       "pydantic": pydantic.__version__, "ffmpeg_jni": True, "tls": True,
                       "java_aes": True, "atomic_media_publish": True, "media_commands_tested": bool(include_media), **media})


def media_pipeline_probe():
    """Real JNI media operations and the shared direct/HLS/subtitle pipeline."""
    import httpx
    from java import jclass
    from animelab.media import tools as media_tools
    from animelab.core import platform_events
    from animelab.core.config import settings
    from animelab.models.download_task import DownloadTask, DownloadStatus
    import importlib
    media_module = importlib.import_module("animelab.services.downloads.stages.media")
    from animelab.services.downloads.manager import download_manager as manager
    from animelab.services.downloads.resume import write_metadata
    from animelab.services.media.integrity import verification_service
    root = Path(settings.DOWNLOAD_DIR) / "native-probe"
    root.mkdir(parents=True, exist_ok=True)
    source = root / "fixture.mp4"
    media_tools.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=160x90:r=10",
                     "-f", "lavfi", "-i", "sine=frequency=440", "-t", "40", "-c:v", "mpeg4", "-c:a", "aac",
                     str(source)], check=True)
    payload = source.read_bytes()
    segment = root / "fixture.ts"
    media_tools.run(["ffmpeg", "-v", "error", "-y", "-i", str(source), "-t", "2", "-c:v", "mpeg2video",
                     "-c:a", "aac", "-f", "mpegts", str(segment)], check=True)
    key, iv = b"0123456789abcdef", bytes(16)
    cipher = jclass("javax.crypto.Cipher").getInstance("AES/CBC/PKCS5Padding")
    cipher.init(1, jclass("javax.crypto.spec.SecretKeySpec")(key, "AES"), jclass("javax.crypto.spec.IvParameterSpec")(iv))
    encrypted = bytes(value & 255 for value in cipher.doFinal(segment.read_bytes()))
    requested_ranges = []

    def handler(request):
        if request.url.path.endswith(".m3u8"):
            return httpx.Response(200, text='#EXTM3U\n#EXT-X-TARGETDURATION:2\n#EXT-X-KEY:METHOD=AES-128,URI="key",IV=0x00000000000000000000000000000000\n#EXTINF:2,\nsegment.ts\n#EXT-X-ENDLIST\n')
        if request.url.path.endswith("/key"): return httpx.Response(200, content=key)
        if request.url.path.endswith(".ts"): return httpx.Response(200, content=encrypted)
        if request.url.path.endswith(".srt"):
            return httpx.Response(200, text="1\n00:00:00,000 --> 00:00:01,000\nNative subtitle probe\n")
        start = 0
        headers = {"content-type": "video/mp4", "etag": '"native-fixture-v1"', "accept-ranges": "bytes"}
        if "range" in request.headers:
            requested_ranges.append(request.headers["range"])
            start = int(request.headers["range"].split("=")[1].split("-")[0])
            headers["content-range"] = f"bytes {start}-{len(payload)-1}/{len(payload)}"
        headers["content-length"] = str(len(payload) - start)
        return httpx.Response(206 if "range" in request.headers else 200, headers=headers, content=payload[start:])

    async def transfer():
        original_client, original_safe, original_completed = (
            manager._create_async_client,
            media_module.is_safe_url,
            platform_events.completed_handler,
        )
        manager._create_async_client = lambda **kwargs: httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False)
        media_module.is_safe_url = lambda url, *a, **kw: urlparse(str(url)).hostname == "fixtures.animan.invalid"
        platform_events.completed_handler = None
        tasks = []
        try:
            url = "https://fixtures.animan.invalid/video.mp4"
            direct = DownloadTask(animeName="Native probe", episodeNumber=1, version="VO", fileName="direct.mp4",
                savePath=str(root / "direct.mp4"), fileUrl=url, status=DownloadStatus.DOWNLOADING,
                downloadSubtitles=True, subtitlesJson=json.dumps([{"url": "https://fixtures.animan.invalid/sub.srt", "lang": "en", "label": "English"}]))
            tasks.append(direct); manager.tasks[direct.id] = direct; manager.task_order.append(direct.id)
            Path(direct.savePath + ".part").write_bytes(payload[:len(payload)//2])
            write_metadata(Path(direct.savePath + ".part.resume.json"), {"validator": '"native-fixture-v1"', "total": len(payload)})
            await manager._download_single_file(direct, url)
            assert direct.status == DownloadStatus.COMPLETED, direct.error
            assert not direct.error, direct.error
            assert requested_ranges and direct.savePath.endswith(".mkv")
            streams = json.loads(media_tools.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", direct.savePath], check=True).stdout)["streams"]
            assert any(s["codec_type"] == "subtitle" and s["tags"].get("language") == "eng" for s in streams)
            hls = DownloadTask(animeName="Native probe", episodeNumber=2, version="VO", fileName="hls.mp4",
                              savePath=str(root / "hls.mp4"), status=DownloadStatus.DOWNLOADING)
            tasks.append(hls); manager.tasks[hls.id] = hls; manager.task_order.append(hls.id)
            await manager._download_hls_segments_native(hls, "https://fixtures.animan.invalid/playlist.m3u8")
            assert hls.status == DownloadStatus.COMPLETED, hls.error
            assert not hls.error, hls.error
            verification = verification_service.verify_file(hls.savePath)
            assert verification.valid and "mp4" in verification.formatName, verification.error
            # Instrumentation also opens the shared copies and compares hashes.
            return {"direct_resume": True, "aes128_hls": True, "subtitle_mux": True,
                    "media_paths": [direct.savePath, hls.savePath], "decode_verification": True}
        finally:
            manager._create_async_client, media_module.is_safe_url, platform_events.completed_handler = (
                original_client,
                original_safe,
                original_completed,
            )
            for task in tasks:
                manager.tasks.pop(task.id, None)
                if task.id in manager.task_order: manager.task_order.remove(task.id)

    assert _loop is not None
    return asyncio.run_coroutine_threadsafe(transfer(), _loop).result(timeout=180)
