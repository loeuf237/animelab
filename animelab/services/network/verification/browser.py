"""User-assisted verification in an installed browser; no browser downloads."""
import asyncio
import json
import os
from pathlib import Path
import shutil
import sys
import time
import threading
import uuid
from urllib.parse import urlparse

lazy import httpx
lazy import websockets

from animelab.services.network.verification.platform import ChromiumVerification, WebViewVerification
from animelab.security.policy import is_safe_url
from animelab.services.network.http import source_http, VerificationRequired
from animelab.core.browser_settings import verification_settings, executable
from animelab.services.network.verification.cookies import snapshot, merge


class BrowserVerificationService:
    def __init__(self, transport=source_http, configuration=None):
        self.transport = transport
        self.configuration = configuration or verification_settings
        self.completed = {}
        self.verified_callback = None
        self.jobs = {}
        self.webview_opener = None
        self.platform = "desktop"
        self.mechanisms = {"browser": ChromiumVerification(), "webview": WebViewVerification()}
        self._lock = asyncio.Lock()

    def installed_browsers(self):
        candidates = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                      "microsoft-edge", "microsoft-edge-stable", "brave-browser", "chrome", "msedge"]
        if os.name == "nt":
            for root in [os.getenv("PROGRAMFILES"), os.getenv("PROGRAMFILES(X86)"), os.getenv("LOCALAPPDATA")]:
                if root:
                    candidates += [str(Path(root) / p) for p in ["Google/Chrome/Application/chrome.exe",
                                    "Microsoft/Edge/Application/msedge.exe", "Chromium/Application/chrome.exe"]]
        candidates += ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                       "/Applications/Chromium.app/Contents/MacOS/Chromium",
                       "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"]
        configured = self.configuration.snapshot()['chromiumPath']
        if configured:
            try: candidates = [executable(configured)]
            except ValueError: candidates = []
        found = []
        for candidate in candidates:
            path = shutil.which(candidate)
            if path and path not in [b["path"] for b in found]:
                found.append({"name": Path(candidate).name, "path": path})
        return found

    def remote_headless(self):
        return (os.getenv('ANIMELAB_SHARED_WORKER') == '1' and self.platform == 'desktop'
                and self.configuration.snapshot()['headless'])

    def modes(self, state=None, *, client_local=True):
        proxy = state.proxy if state else None
        authenticated = bool(proxy and (urlparse(proxy).username or urlparse(proxy).password))
        graphical = os.name == "nt" or sys.platform == "darwin" or bool(os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")) or self.configuration.snapshot()["headless"]
        browser_reason = ("client_remote" if not client_local and not self.remote_headless() else "android_webview" if self.platform == "android"
                          else "no_display" if not graphical else "no_browser" if not self.installed_browsers()
                          else "authenticated_proxy" if authenticated else None)
        webview_reason = ("client_remote" if not client_local else "no_webview" if self.webview_opener is None
                          else "webview_proxy" if proxy else None)
        return [{"id": "manual", "available": True, "capturesCookies": False, "reason": None},
                {"id": "browser", "available": browser_reason is None, "capturesCookies": True, "reason": browser_reason,
                 "headless": self.configuration.snapshot()["headless"]},
                {"id": "webview", "available": webview_reason is None, "capturesCookies": True, "reason": webview_reason}]

    def _preferred_mode(self, modes: list[dict]) -> str | None:
        available = {item["id"] for item in modes if item["available"]}
        order = (
            ("browser", "webview")
            if getattr(self.webview_opener, "prefers_chromium_browser", False)
            else ("webview", "browser")
        )
        for candidate in order:
            if candidate in available:
                return candidate
        return None

    def options(self, *, client_local=True):
        sessions = self.transport.diagnostics()
        for session in sessions:
            session_modes = self.modes(self.transport.state("https://" + session["domain"]), client_local=client_local)
            session["modes"] = session_modes
            session["preferredMode"] = self._preferred_mode(session_modes)
        top_modes = self.modes(client_local=client_local)
        return {"browsers": [{"name": b["name"]} for b in self.installed_browsers()] if client_local or self.remote_headless() else [],
                "webviewAvailable": client_local and self.webview_opener is not None,
                "platform": self.platform, "clientLocal": client_local,
                "preferredMode": self._preferred_mode(top_modes),
                "modes": top_modes, "sessions": sessions}

    def _known_source_domains(self) -> set[str]:
        with self.transport._lock:
            known = {d.lower() for d in self.transport._domains.keys()}
        try:
            from animelab.services.sources.registry import source_registry

            for entry in source_registry.all():
                host = (urlparse(entry.base_url or '').hostname or '').lower()
                if host:
                    known.add(host)
                for extra in getattr(entry.service, "domains", ()) or ():
                    extra_clean = str(extra or "").strip().lower()
                    if extra_clean:
                        known.add(extra_clean)
                allowed_fn = getattr(entry.service, "get_allowed_domains", None)
                if callable(allowed_fn):
                    for d in allowed_fn() or ():
                        d_clean = str(d or "").strip().lower()
                        if d_clean:
                            known.add(d_clean)
        except Exception:
            pass
        try:
            from animelab.services.sources.plugins import native_plugin_manager

            listing = native_plugin_manager.list_plugins()
            for plugin in listing.get("plugins", []):
                host = (urlparse(plugin.get("baseUrl") or "").hostname or "").lower()
                if host:
                    known.add(host)
                for dom in plugin.get("domains") or ():
                    dom_clean = str(dom or "").strip().lower()
                    if dom_clean:
                        known.add(dom_clean)
        except Exception:
            pass
        return known

    def _is_known_domain(self, host: str) -> bool:
        clean = (host or '').strip().lower()
        if not clean:
            return False
        known = self._known_source_domains()
        if clean in known:
            return True
        clean_apex = '.'.join(clean.split('.')[-2:])
        for item in known:
            item_apex = '.'.join(item.split('.')[-2:])
            if clean_apex == item_apex and bool(item_apex):
                return True
        return False

    def _resolve_mode(self, state, mode: str | None) -> str:
        clean = (mode or "auto").strip().lower()
        if clean != "auto":
            return clean
        fallback = "browser" if getattr(self.webview_opener, "prefers_chromium_browser", False) else "webview"
        return self._preferred_mode(self.modes(state)) or fallback

    async def open_url(self, url: str, *, browser=None, mode: str = "auto"):
        clean_url = (url or "").strip()
        if not clean_url.startswith(("http://", "https://")) or not await asyncio.to_thread(is_safe_url, clean_url):
            raise ValueError("URL de WebView non autorisée")
        host = (urlparse(clean_url).hostname or "").lower()
        if not self._is_known_domain(host):
            raise ValueError("Domaine non reconnu par une source installée")
        return await self.start(
            host,
            browser=browser,
            mode=mode,
            auto_close=False,
            url=clean_url,
            allow_unblocked=True,
        )

    async def start(
        self,
        domain,
        browser=None,
        mode="auto",
        *,
        auto_close: bool = True,
        url: str | None = None,
        allow_unblocked: bool = False,
    ):
        domain = domain.strip().lower()
        state = self.transport.state(url or ("https://" + domain))
        if not state.blocked_url and not allow_unblocked:
            raise ValueError("Aucune vérification en attente pour ce domaine")
        target_url = url or state.blocked_url
        if not target_url or not await asyncio.to_thread(is_safe_url, target_url):
            raise ValueError("URL de vérification non autorisée")
        mode = self._resolve_mode(state, mode)
        supported = next((item for item in self.modes(state) if item["id"] == mode and item["available"]), None)
        if not supported or mode == "manual":
            from animelab.errors import APIProblem
            raise APIProblem("verification_mode_unavailable", status=409, category="protection", action="open_site")
        async with self._lock:
            await self.expire()
            for job in list(self.jobs.values()):
                if job["domain"] == domain:
                    process = job.get('process')
                    if process and process.poll() is not None:
                        await self.cancel(job['id'])
                        continue
                    return {"id": job["id"], "domain": domain, "mode": job["mode"]}
            if len(self.jobs) >= 3:
                raise ValueError("Fermez une vérification avant d’en ouvrir une autre")
            if mode=='webview' and any(job['mode']=='webview' for job in self.jobs.values()):
                raise ValueError('Fermez la WebView actuelle avant d’en ouvrir une autre.')
            requires_auth = False
            auth_cookies: tuple[str, ...] = ()
            try:
                from animelab.services.sources.plugins import native_plugin_manager

                requires_auth, auth_cookies = native_plugin_manager.get_verification_auth_hints(domain)
            except Exception:
                pass
            job = {"id": uuid.uuid4().hex, "domain": domain, "url": target_url, "created": time.monotonic(),
                   "mode": mode, "autoClose": bool(auto_close), "requiresAuth": bool(requires_auth),
                   "authCookies": list(auth_cookies), "process": None, "window": None}
            url = target_url
            mechanism = self.mechanisms[mode]
            job["routeProxy"] = state.proxy
            job["routeGeneration"] = state.generation
            initial = snapshot(self.transport, url, visible_only=mode == "webview")
            job['engineCookies'], job['browserCookies'] = initial, initial
            opening_cancelled=threading.Event()
            try:
                await asyncio.to_thread(self.transport.pause_for_webview,url,job['id'],cancelled=opening_cancelled)
                await mechanism.open(self, job, state, browser)
            except BaseException:
                opening_cancelled.set()
                await self._abort_open(job)
                raise
            if (job["routeProxy"], job["routeGeneration"]) != (state.proxy, state.generation):
                await self._abort_open(job)
                from animelab.errors import APIProblem
                raise APIProblem("verification_route_changed", status=409, category="protection", action="verify")
            # Browser identity adoption can invalidate old clearance cookies.
            initial = snapshot(self.transport, url, visible_only=mode == 'webview')
            job['engineCookies'], job['browserCookies'] = initial, initial
            self.jobs[job["id"]] = job
            return {"id": job["id"], "domain": domain, "mode": mode}

    async def _abort_open(self, job):
        try:
            await self.mechanisms[job['mode']].close(job)
        except BaseException:
            # Keep ownership until native shutdown actually succeeds; the next
            # watcher tick or an explicit cancel can retry the cleanup.
            job['openingFailed']=True
            self.jobs[job['id']]=job
            raise
        self.transport.release_webview(job['url'],job['id'])

    async def _cdp_endpoint(self, job):
        process = job["process"]
        if process.poll() is not None:
            raise ValueError("Le navigateur de vérification a été fermé")
        lines = []
        for _ in range(int(job.get("cdpStartTimeout", 4) * 10)):
            try:
                lines = job["port_file"].read_text().splitlines()
                if len(lines) >= 2:
                    break
            except OSError:
                pass
            await asyncio.sleep(0.1)
        if len(lines) < 2:
            raise ValueError("Le navigateur n’a pas encore démarré ; réessayez")
        port = int(lines[0])
        if not 0 < port < 65536 or not lines[1].startswith("/devtools/browser/"):
            raise ValueError("Point de connexion navigateur invalide")
        return port, lines[1]

    async def _cdp_navigate(self, job, target_id, url):
        port, path = await self._cdp_endpoint(job)
        async with websockets.connect(f"ws://127.0.0.1:{port}{path}", proxy=None, open_timeout=5) as ws:
            await ws.send(json.dumps({
                "id": 1,
                "method": "Target.attachToTarget",
                "params": {"targetId": target_id, "flatten": True},
            }))
            session_id = None
            async with asyncio.timeout(8):
                while True:
                    msg = json.loads(await ws.recv())
                    if msg.get("id") == 1:
                        session_id = (msg.get("result") or {}).get("sessionId")
                        break
            if not session_id:
                return False
            await ws.send(json.dumps({
                "id": 2,
                "sessionId": session_id,
                "method": "Page.navigate",
                "params": {"url": url},
            }))
            async with asyncio.timeout(8):
                while True:
                    msg = json.loads(await ws.recv())
                    if msg.get("id") == 2:
                        return "error" not in msg

    async def _cdp(self, job, command, params=None):
        port, path = await self._cdp_endpoint(job)
        async with websockets.connect(f"ws://127.0.0.1:{port}{path}", proxy=None, open_timeout=5) as ws:
            await ws.send(json.dumps({"id": 1, "method": command, "params": params or {}}))
            async with asyncio.timeout(8):
                while True:
                    message = json.loads(await ws.recv())
                    if message.get("id") == 1:
                        if "error" in message:
                            raise ValueError("Impossible de lire les cookies du navigateur")
                        return message.get("result", {})

    def status(self, job_id):
        if job_id in self.completed:
            return {'status': 'completed', **self.completed[job_id]['result']}
        job = self.jobs.get(job_id)
        if not job:
            raise ValueError('Vérification expirée ou introuvable')
        return {'status': 'pending', 'id': job_id, 'domain': job['domain'],
                'error': job.get('error', '')}

    async def synchronize(self, job):
        state = self.transport.state(job['url'])
        route = (job.get('routeProxy', state.proxy), job.get('routeGeneration', state.generation))
        mechanism = self.mechanisms[job['mode']]
        current = snapshot(self.transport, job['url'], visible_only=job['mode'] == 'webview')
        remote = await mechanism.cookies(self, job)
        browser, engine, changed = await asyncio.to_thread(merge, self.transport, job['url'], remote,
            job.get('browserCookies', {}), job.get('engineCookies', current), route, job['mode'] == 'webview')
        updates = [value for key, value in engine.items() if browser.get(key) != value]
        updates += [{**value, 'value': '', 'expires': 1} for key, value in browser.items() if key not in engine]
        # Persistent native WebView cookie jars (Android CookieManager) do not expose per-cookie
        # domain/path/SameSite metadata; pushing synthesized overwrites or deletions back while the
        # user is mid-login/challenge corrupts live OAuth/SSO sessions.
        is_persistent_webview = (
            job.get('mode') == 'webview'
            and bool(getattr(job.get('window'), 'persistent_cookie_store', False))
        )
        if updates and not is_persistent_webview:
            await mechanism.push(self, job, updates)
        # A route change during CDP/Android I/O invalidates this entire exchange.
        if route != (state.proxy, state.generation):
            from animelab.errors import APIProblem
            raise APIProblem('verification_route_changed', status=409, category='protection', action='verify')
        job['browserCookies'], job['engineCookies'] = engine, engine
        return changed

    async def complete(self, job_id):
        async with self._lock:
            if job_id in self.completed:
                return self.completed[job_id]['result']
            return await self._complete(job_id)

    async def _complete(self, job_id):
        await self.expire()
        job = self.jobs.get(job_id)
        if not job:
            raise ValueError("Vérification expirée ou introuvable")
        state = self.transport.state(job["url"])
        def check_route():
            if self.jobs.get(job_id) is not job:
                from animelab.errors import APIProblem
                raise APIProblem("verification_cancelled", status=409, category="protection", action="verify")
            if "routeProxy" in job and (job["routeProxy"] != state.proxy or job["routeGeneration"] != state.generation):
                from animelab.errors import APIProblem
                raise APIProblem("verification_route_changed", status=409, category="protection", action="verify")
        check_route()
        await self.synchronize(job)
        check_route()
        # Stop real-browser networking before resuming an actual source
        # operation. Cookie transfer alone is never an access verdict.
        await self.mechanisms[job['mode']].close(job)
        job['windowClosed']=True
        check_route()
        with state.condition:
            check_route()
            state.blocked_url = None
            state.last_error = None
            state.generation += 1
            self.transport.release_webview(job['url'],job['id'])
        sub_domains = []
        job_domain = job['domain']
        is_ip_domain = all(ch.isdigit() or ch == '.' for ch in job_domain) or ':' in job_domain
        job_labels = [p for p in job_domain.split('.') if p]
        job_apex = '.'.join(job_labels[-2:]) if (not is_ip_domain and len(job_labels) >= 2) else job_domain
        # Mirror dot-domain cookies captured on a subdomain (e.g. www.example.com) to the apex
        # session so sibling subdomains and extractors immediately reuse the authenticated jar.
        if job_apex and job_apex != job['domain']:
            try:
                with state.condition:
                    mirror_records = [
                        {
                            'name': c.name,
                            'value': c.value,
                            'domain': c.domain,
                            'path': c.path,
                            'secure': c.secure,
                            'expires': c.expires,
                            'httpOnly': c.has_nonstandard_attr('HttpOnly'),
                            'sameSite': c.get_nonstandard_attr('SameSite'),
                        }
                        for c in state.cookies
                        if not c.is_expired() and (c.domain or '').lstrip('.').lower().endswith(job_apex)
                    ]
                if mirror_records:
                    self.transport.import_cookies(f'https://{job_apex}/', mirror_records)
            except Exception:
                pass
        with self.transport._lock:
            candidates = list(self.transport._domains.values())
        for sub_state in candidates:
            if sub_state is state:
                continue
            same_family = (
                sub_state.domain == job_apex
                or sub_state.domain.endswith('.' + job_apex)
                or sub_state.domain.endswith('.' + job['domain'])
            )
            if not same_family:
                continue
            with sub_state.condition:
                if sub_state.proxy == state.proxy:
                    sub_state.blocked_url = None
                    sub_state.last_error = None
                    sub_state.generation += 1
                    sub_domains.append(sub_state.domain)
        result = {"success": True, "domain": job["domain"], "sessionImported": True, "accessVerified": False}
        if self.verified_callback:
            resumed_total = int(self.verified_callback(job['domain']) or 0)
            if job_apex and job_apex != job['domain']:
                resumed_total += int(self.verified_callback(job_apex) or 0)
            result['resumed'] = resumed_total
        try:
            from animelab.services.extensions import android as android_extensions
            await android_extensions.clear_cookies(job['domain'])
            for sub_domain in sub_domains:
                await android_extensions.clear_cookies(sub_domain)
        except Exception:
            pass
        self.completed[job_id] = {'created': time.monotonic(), 'result': result}
        await self.cancel(job_id)
        return result

    async def cancel(self, job_id):
        job = self.jobs.get(job_id)
        if job:
            if not job.get('windowClosed'):
                await self.mechanisms[job["mode"]].close(job)
            if self.jobs.get(job_id) is job:
                self.jobs.pop(job_id)
                self.transport.release_webview(job['url'],job['id'])

    async def expire(self):
        for job_id, value in list(self.completed.items()):
            if time.monotonic() - value['created'] > 600:
                self.completed.pop(job_id, None)
        for job_id, job in list(self.jobs.items()):
            if time.monotonic() - job["created"] > 600:
                await self.cancel(job_id)

    async def watch(self):
        while True:
            await asyncio.sleep(1)
            async with self._lock:
                await self.expire()
                for job_id, job in list(self.jobs.items()):
                    try:
                        if job.get('openingFailed'):
                            await self.cancel(job_id)
                            continue
                        await self.synchronize(job)
                        window=job.get('window')
                        closed=getattr(window,'is_closed',None)
                        process=job.get('process')
                        if ((closed is not None and await asyncio.to_thread(closed)) or
                                (job['mode'] == 'webview' and WebViewVerification.desktop_closed(job)) or
                                (process is not None and process.poll() is not None) or
                                (job['mode'] == 'browser' and await ChromiumVerification.ready_to_auto_close(self, job))):
                            await self._complete(job_id)
                        job['error'] = ''
                    except VerificationRequired:
                        pass  # The page still needs a user's verification.
                    except (ValueError, httpx.HTTPError, OSError) as exc:
                        from animelab.core.diagnostics import redact_text
                        job['error'] = redact_text(str(exc))
                    except Exception as exc:
                        from animelab.errors import APIProblem
                        from animelab.core.diagnostics import redact_text
                        job['error'] = exc.problem.code if isinstance(exc, APIProblem) else redact_text(str(exc))
                        process = job.get('process')
                        if process and process.poll() is not None:
                            await self.cancel(job_id)
            await asyncio.to_thread(self.transport.close_idle)

    async def close(self):
        for job_id in list(self.jobs):
            await self.cancel(job_id)


browser_verification = BrowserVerificationService()
