"""Verification mechanisms. A plain client tab never exposes cookies to Python."""
import asyncio
import hashlib
import inspect
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from typing import Protocol
from urllib.parse import urlparse
from email.utils import parsedate_to_datetime
import uuid

from animelab.core.config import settings
from animelab.services.network.verification.cookies import snapshot


_CLEARANCE_COOKIES = frozenset({
    'cf_clearance',
    'ddg_clearance',
    '__ddg2_',
    'sucuri_cloudproxy',
    'datadome',
    'reese84',
    '_abck',
})
_CHALLENGE_TITLES = (
    'just a moment',
    'attention required',
    'checking your browser',
    'ddos-guard',
    'un instant',
    'vérification',
    'cloudflare',
    'please wait',
    'access denied',
    'one more step',
    'verify you are human',
    'security check',
    'bot check',
    'human verification',
)
_LOGIN_OR_CONSENT_TITLES = (
    'sign in',
    'log in',
    'login',
    'connexion',
    'se connecter',
    'before you continue',
    'avant de continuer',
    'consent',
    'consentement',
    'authorize',
    'autoriser',
)
_CHALLENGE_URL_MARKERS = (
    '/cdn-cgi/',
    '__cf_chl',
    '/challenge',
    '/captcha',
    '/ddos',
    '/bot-check',
    '/security-check',
    '/verify',
    '/blocked',
)
_AUTH_URL_MARKERS = (
    '/login',
    '/log-in',
    '/signin',
    '/sign-in',
    '/servicelogin',
    '/auth/',
    '/oauth',
    '/sso',
    '/accounts/',
    '/account/login',
    '/consent',
    '/age-gate',
    '/agecheck',
)
_AUTH_SUBDOMAIN_PREFIXES = (
    'accounts.',
    'account.',
    'login.',
    'signin.',
    'sign-in.',
    'auth.',
    'oauth.',
    'sso.',
    'id.',
    'passport.',
    'consent.',
)
_NOISE_COOKIE_EXACT = frozenset({
    '_ga',
    '_gid',
    '_gat',
    '_fbp',
    '__cf_bm',
    '__ddg1_',
    'pref',
    'consent',
    'socs',
    'xsrf-token',
    'csrftoken',
    'csrf_token',
    'phpsessid',
})
_NOISE_COOKIE_PREFIXES = (
    '_ga_',
    '_gat_',
    '_ym_',
    'cf_chl_',
    'euconsent',
    'didomi',
    'optanon',
    'cookieconsent',
)


def _same_or_subdomain(base_domain: str, candidate_url: str) -> bool:
    base = (base_domain or '').strip().lower()
    host = (urlparse(candidate_url or '').hostname or '').lower()
    if not base or not host:
        return False
    apex = '.'.join(base.split('.')[-2:])
    return host == base or host == apex or host.endswith('.' + apex)


def _is_auth_subdomain(host: str) -> bool:
    clean = (host or '').strip().lower()
    return bool(clean) and any(clean.startswith(prefix) for prefix in _AUTH_SUBDOMAIN_PREFIXES)


def _is_blank_or_loading_title(title: str | None) -> bool:
    low = (title or '').strip().lower()
    return not low or low == 'about:blank' or low.startswith(('http://', 'https://'))


def _is_explicit_challenge_title(title: str | None) -> bool:
    low = (title or '').strip().lower()
    if _is_blank_or_loading_title(low):
        return False
    return any(marker in low for marker in _CHALLENGE_TITLES)


def _is_login_or_consent_title(title: str | None) -> bool:
    low = (title or '').strip().lower()
    if _is_blank_or_loading_title(low):
        return False
    return any(marker in low for marker in _LOGIN_OR_CONSENT_TITLES)


def _is_challenge_url(url: str | None) -> bool:
    parsed = urlparse(url or '')
    path_and_query = f'{parsed.path or ""}?{parsed.query or ""}'.lower()
    return any(marker in path_and_query for marker in _CHALLENGE_URL_MARKERS)


def _is_auth_or_consent_url(url: str | None) -> bool:
    parsed = urlparse(url or '')
    host = (parsed.hostname or '').lower()
    if _is_auth_subdomain(host):
        return True
    path = (parsed.path or '').lower()
    return any(marker in path for marker in _AUTH_URL_MARKERS)


def _is_challenge_title(title: str) -> bool:
    return _is_blank_or_loading_title(title) or _is_explicit_challenge_title(title)


def _cookie_value_map(cookies: list[dict] | dict) -> dict[tuple[str, str, str], str]:
    items = list(cookies.values()) if isinstance(cookies, dict) else list(cookies or [])
    result: dict[tuple[str, str, str], str] = {}
    for c in items:
        if not isinstance(c, dict):
            continue
        name = str(c.get('name') or '').strip()
        if not name:
            continue
        domain = str(c.get('domain') or '').strip().lower().lstrip('.')
        path = str(c.get('path') or '/')
        result[(domain, path, name)] = str(c.get('value') or '')
    return result


def _is_noise_cookie(name: str) -> bool:
    low = (name or '').strip().lower()
    if not low:
        return True
    return low in _NOISE_COOKIE_EXACT or any(low.startswith(prefix) for prefix in _NOISE_COOKIE_PREFIXES)


def _has_fresh_cookie_in_set(
    initial_values: dict[tuple[str, str, str], str],
    current_cookies: list[dict],
    allowed_names: frozenset[str],
) -> bool:
    initial_by_name: dict[str, set[str]] = {}
    for (_dom, _path, name), val in initial_values.items():
        if name in allowed_names and val.strip():
            initial_by_name.setdefault(name, set()).add(val)
    for c in current_cookies:
        name = str(c.get('name') or '').strip()
        value = str(c.get('value') or '').strip()
        if name not in allowed_names or not value:
            continue
        if value not in initial_by_name.get(name, set()):
            return True
    return False


def _has_meaningful_cookie_change(
    initial_values: dict[tuple[str, str, str], str],
    current_cookies: list[dict],
) -> bool:
    for key, val in _cookie_value_map(current_cookies).items():
        if _is_noise_cookie(key[2]) or not val.strip():
            continue
        if initial_values.get(key) != val:
            return True
    return False


def _is_edge_browser(selected: dict) -> bool:
    name = str(selected.get("name") or "").lower()
    path = str(selected.get("path") or "").lower()
    return "msedge" in name or "edge" in name or "msedge" in path or "microsoft edge" in path


def _is_blank_target_url(target_url: str) -> bool:
    low = (target_url or "").strip().lower()
    return low == "about:blank" or low.startswith((
        "edge://newtab",
        "edge://welcome",
        "chrome://newtab",
        "chrome://new-tab-page",
    ))


def _find_page_target(targets: list[dict]) -> dict | None:
    pages = [
        t for t in targets
        if t.get("type") == "page"
        and t.get("targetId")
        and not str(t.get("url") or "").lower().startswith(("chrome-extension://", "devtools://"))
    ]
    for candidate in pages:
        if _is_blank_target_url(str(candidate.get("url") or "")):
            return candidate
    return pages[0] if pages else None


def _cleanup_stale_profiles(root: Path, max_age_seconds: float = 3600.0) -> None:
    now = time.time()
    try:
        for entry in root.iterdir():
            if not entry.is_dir() or entry.name == "shared":
                continue
            try:
                if now - entry.stat().st_mtime > max_age_seconds:
                    shutil.rmtree(entry, ignore_errors=True)
            except OSError:
                continue
    except OSError:
        pass


def persistent_profile_dir() -> Path:
    return settings.CACHE_DIR / "verification_profiles" / "shared"


def clear_persistent_profile() -> bool:
    target = persistent_profile_dir()
    if not target.exists():
        return False
    shutil.rmtree(target, ignore_errors=True)
    return True


class VerificationMechanism(Protocol):
    async def open(self, service, job: dict, state, browser: str | None) -> None: ...
    async def cookies(self, service, job: dict) -> list[dict]: ...
    async def close(self, job: dict) -> None: ...


class ChromiumVerification:
    async def open(self, service, job, state, browser=None):
        domain, url = job['domain'], job['url']
        installed = service.installed_browsers()
        selected = next((b for b in installed if b["name"] == browser), None) if browser else next(iter(installed), None)
        if not selected:
            raise ValueError("Aucun Chrome, Chromium, Edge ou Brave installé n’a été trouvé")
        cfg = service.configuration.snapshot()
        headless = cfg['headless']
        persist_sessions = bool(cfg.get('persistSessions', True))
        if not headless and os.name != "nt" and not os.getenv("DISPLAY") and not os.getenv("WAYLAND_DISPLAY") and sys.platform != 'darwin':
            raise ValueError("Cette machine ne dispose pas d’une session graphique")
        profiles_root = settings.CACHE_DIR / "verification_profiles"
        profiles_root.mkdir(parents=True, exist_ok=True, mode=0o700)
        _cleanup_stale_profiles(profiles_root)
        shared_dir = profiles_root / "shared"
        shared_busy = any(
            existing.get('persistent_profile') and existing.get('profile_dir') == shared_dir
            for existing in getattr(service, 'jobs', {}).values()
        )
        use_persistent = persist_sessions and not shared_busy
        if use_persistent:
            profile = shared_dir
        else:
            domain_hash = hashlib.sha256((domain + str(state.proxy)).encode()).hexdigest()[:24]
            job_tag = (job.get('id') or uuid.uuid4().hex)[:12]
            profile = profiles_root / f"{domain_hash}_{job_tag}"
        profile.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            os.chmod(profile, 0o700)
        except OSError:
            pass
        port_file = profile / "DevToolsActivePort"
        port_file.unlink(missing_ok=True)
        args = [
            selected["path"],
            f"--user-data-dir={profile}",
            "--remote-debugging-address=127.0.0.1",
            "--remote-debugging-port=0",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-mode",
            "--disable-background-networking",
            "--no-service-autorun",
        ]
        if state.proxy:
            parsed = urlparse(state.proxy)
            if parsed.username or parsed.password:
                raise ValueError("La vérification intégrée nécessite un proxy sans authentification")
            args.append("--proxy-server=" + state.proxy)
        if headless:
            args.extend(["--headless=new", "--new-window", "about:blank"])
        elif _is_edge_browser(selected):
            # Microsoft Edge ignores --app=about:blank and opens edge://newtab/ instead;
            # --new-window about:blank with welcome/background features disabled yields a clean page target.
            args.extend([
                "--window-size=920,740",
                "--disable-extensions",
                "--disable-sync",
                "--disable-features=msEdgeWelcomePage,msEdgeSidebarV2,msImplicitSignIn,msEdgeFRE",
                "--new-window",
                "about:blank",
            ])
        else:
            args.extend(["--app=about:blank", "--window-size=920,740", "--disable-extensions", "--disable-sync"])
        job["process"] = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        job["headless"] = bool(headless)
        job["port_file"] = port_file
        job["profile_dir"] = profile
        job["persistent_profile"] = use_persistent
        job['cdpStartTimeout'] = 30
        identity = await service._cdp(job, 'Browser.getVersion')
        service.transport.adopt_browser_identity(url, identity['userAgent'],
            (job['routeProxy'], job['routeGeneration']))
        if not use_persistent:
            await service._cdp(job, 'Storage.clearCookies')
        initial = snapshot(service.transport, url)
        job['initialCookieKeys'] = set(initial.keys())
        initial_values = _cookie_value_map(initial)
        try:
            existing_browser_cookies = (await service._cdp(job, 'Storage.getCookies')).get('cookies', [])
            initial_values.update(_cookie_value_map(existing_browser_cookies))
        except Exception:
            pass
        job['initialCookieValues'] = initial_values
        await self.push(service, job, list(initial.values()))
        targets = (await service._cdp(job, 'Target.getTargets')).get('targetInfos', [])
        page_target = _find_page_target(targets)
        if not page_target and port_file.exists():
            for _ in range(15):
                if job["process"].poll() is not None:
                    break
                await asyncio.sleep(0.2)
                targets = (await service._cdp(job, 'Target.getTargets')).get('targetInfos', [])
                page_target = _find_page_target(targets)
                if page_target:
                    break
        navigated = False
        if page_target and hasattr(service, '_cdp_navigate'):
            navigated = await service._cdp_navigate(job, page_target['targetId'], url)
        if not navigated:
            await service._cdp(job, 'Target.createTarget', {'url': url})
            for target in targets:
                if _is_blank_target_url(str(target.get('url') or '')) and target.get('targetId'):
                    try:
                        await service._cdp(job, 'Target.closeTarget', {'targetId': target['targetId']})
                    except Exception:
                        pass
        job['cdpStartTimeout'] = 4

    @staticmethod
    async def ready_to_auto_close(service, job) -> bool:
        if not job.get('autoClose') or job.get('headless'):
            return False
        process = job.get('process')
        if not process or process.poll() is not None or not job.get('port_file'):
            return False
        if time.monotonic() - float(job.get('created') or 0.0) < 2.0:
            return False
        try:
            targets = (await service._cdp(job, 'Target.getTargets')).get('targetInfos', [])
        except Exception:
            job['clearTicks'] = 0
            return False
        page_targets = [t for t in targets if t.get('type') == 'page' and _same_or_subdomain(job['domain'], t.get('url', ''))]
        if not page_targets:
            job['clearTicks'] = 0
            return False
        if any(_is_explicit_challenge_title(t.get('title', '')) or _is_challenge_url(t.get('url', '')) for t in page_targets):
            job['sawChallenge'] = True
            job['clearTicks'] = 0
            return False
        if any(
            _is_blank_or_loading_title(t.get('title', ''))
            or _is_login_or_consent_title(t.get('title', ''))
            or _is_auth_or_consent_url(t.get('url', ''))
            for t in page_targets
        ):
            job['clearTicks'] = 0
            return False
        cookies = list(job.get('capturedCookies') or [])
        initial_values = job.get('initialCookieValues')
        if initial_values is None:
            initial_values = _cookie_value_map(job.get('browserCookies') or {})
        domain_low = str(job.get('domain') or '').strip().lower()
        auth_cookies = frozenset(str(c).strip() for c in (job.get('authCookies') or ()) if str(c).strip())
        requires_auth = bool(job.get('requiresAuth')) or _is_auth_subdomain(domain_low)
        if auth_cookies:
            if not _has_fresh_cookie_in_set(initial_values, cookies, auth_cookies):
                job['clearTicks'] = 0
                return False
            job['clearTicks'] = int(job.get('clearTicks') or 0) + 1
            return job['clearTicks'] >= 2
        if requires_auth:
            job['clearTicks'] = 0
            return False
        has_fresh_clearance = _has_fresh_cookie_in_set(initial_values, cookies, _CLEARANCE_COOKIES)
        saw_challenge_cleared = bool(job.get('sawChallenge')) and _has_meaningful_cookie_change(initial_values, cookies)
        if not has_fresh_clearance and not saw_challenge_cleared:
            job['clearTicks'] = 0
            return False
        job['clearTicks'] = int(job.get('clearTicks') or 0) + 1
        return job['clearTicks'] >= 2

    async def cookies(self, service, job):
        if job.get('process') and job['process'].poll() is not None:
            if 'capturedCookies' not in job:
                raise ValueError('Le navigateur a fermé avant le transfert de session ; rouvrez la vérification.')
            return job['capturedCookies']
        job['capturedCookies'] = (await service._cdp(job, "Storage.getCookies")).get("cookies", [])
        return job['capturedCookies']

    async def push(self, service, job, cookies):
        values = []
        for item in cookies:
            value = {key: item[key] for key in ('name', 'value', 'domain', 'path', 'secure', 'httpOnly') if key in item}
            if not item.get('domain', '').startswith('.'):
                value.pop('domain', None)
                scheme = 'https' if item.get('secure') else urlparse(job['url']).scheme
                value['url'] = scheme + '://' + item['domain'] + item.get('path', '/')
            if item.get('sameSite'): value['sameSite'] = item['sameSite']
            if item.get('expires'): value['expires'] = item['expires']
            values.append(value)
        if values:
            await service._cdp(job, 'Storage.setCookies', {'cookies': values})

    async def close(self, job):
        process = job.get('process')
        if process and process.poll() is None:
            pid = getattr(process, 'pid', None)
            if os.name == 'nt' and isinstance(pid, int) and pid > 0:
                try:
                    await asyncio.to_thread(
                        subprocess.run,
                        ['taskkill', '/F', '/T', '/PID', str(pid)],
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=5,
                        check=False,
                    )
                except Exception:
                    pass
            if process.poll() is None:
                process.terminate()
                try:
                    await asyncio.wait_for(asyncio.to_thread(process.wait), timeout=3)
                except asyncio.TimeoutError:
                    process.kill()
                    await asyncio.to_thread(process.wait)
            else:
                try:
                    await asyncio.wait_for(asyncio.to_thread(process.wait), timeout=2)
                except Exception:
                    pass
        profile_dir = job.get('profile_dir')
        if profile_dir and not job.get('persistent_profile'):
            if os.name == 'nt':
                await asyncio.sleep(0.25)
            await asyncio.to_thread(shutil.rmtree, profile_dir, True)


class WebViewVerification:
    @staticmethod
    def desktop_closed(job):
        win = job.get('window')
        event = getattr(getattr(win, 'events', None), 'closed', None)
        if event is not None and event.is_set():
            return True
        is_closed = getattr(win, 'is_closed', None)
        return bool(callable(is_closed) and is_closed())

    @staticmethod
    def _accepted_kwargs(opener, desired: dict) -> dict:
        try:
            sig = inspect.signature(opener)
        except (TypeError, ValueError):
            return {}
        has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
        if has_var_kw:
            return dict(desired)
        return {k: v for k, v in desired.items() if k in sig.parameters}

    async def open(self, service, job, state, browser=None):
        identity = getattr(service.webview_opener, 'user_agent', None)
        if identity:
            service.transport.adopt_browser_identity(job['url'], await asyncio.to_thread(identity),
                (job['routeProxy'], job['routeGeneration']))
        # Seed before navigation so the initial document receives the HTTP session.
        # On persistent native WebView cookie stores (Android CookieManager), never overwrite
        # live browser cookies with partial engine state before OAuth/SSO or when cookies already
        # exist in the WebView store.
        seed = getattr(service.webview_opener, 'seed_cookies', None)
        skip_seed = bool(getattr(service.webview_opener, 'persistent_cookie_store', False))
        if seed and not skip_seed:
            await asyncio.to_thread(seed, job['url'], list(snapshot(service.transport, job['url'], visible_only=True).values()))
        opener = service.webview_opener
        kwargs = self._accepted_kwargs(
            opener,
            {
                'auto_close': job.get('autoClose', True),
                'requires_auth': bool(job.get('requiresAuth', False)),
                'auth_cookies': list(job.get('authCookies') or ()),
            },
        )
        if kwargs:
            job['window'] = await asyncio.to_thread(lambda: opener(job['url'], **kwargs))
        else:
            job['window'] = await asyncio.to_thread(opener, job['url'])

    async def cookies(self, service, job):
        if self.desktop_closed(job):
            win = job.get('window')
            records = getattr(win, 'get_cookie_records', None)
            if records:
                final_records = await asyncio.to_thread(records)
                if final_records or getattr(win, 'persistent_cookie_store', False):
                    job['capturedCookies'] = final_records
                    return final_records
            if 'capturedCookies' not in job:
                raise ValueError('La fenêtre a fermé avant le transfert de session ; rouvrez la vérification.')
            return job['capturedCookies']
        records = getattr(job['window'], 'get_cookie_records', None)
        if records:
            result = await asyncio.to_thread(records)
            job['capturedCookies'] = result
            return result
        cookies = []
        for jar in await asyncio.to_thread(job['window'].get_cookies):
            for name, morsel in jar.items():
                expiry = morsel['expires']
                cookies.append({'name': name, 'value': morsel.value,
                    'domain': morsel['domain'] or job['domain'], 'path': morsel['path'] or '/',
                    'secure': bool(morsel['secure']),
                    'httpOnly': bool(morsel['httponly']),
                    'expires': parsedate_to_datetime(expiry).timestamp() if expiry else None})
        job['capturedCookies'] = cookies
        return cookies

    async def push(self, service, job, cookies):
        if self.desktop_closed(job):
            return
        setter = getattr(job['window'], 'set_cookies', None)
        if setter:
            await asyncio.to_thread(setter, cookies)

    async def close(self, job):
        if job.get('window') and not self.desktop_closed(job):
            await asyncio.to_thread(job['window'].destroy)
