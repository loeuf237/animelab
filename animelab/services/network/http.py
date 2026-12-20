"""Shared source transport: domain sessions, bounded retries and explicit challenges.

The synchronous transport is also used from async callers through worker threads.
Each curl handle is leased exclusively; no curl handle crosses concurrent requests.
"""
import asyncio
import copy
import hashlib
import ipaddress
import json
import os
import re
from animelab.core.environment import getenv
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from functools import partial
from contextlib import contextmanager
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
from http.cookiejar import Cookie, CookieJar, MozillaCookieJar
from urllib.parse import urljoin, urlparse

import httpx
from curl_cffi.requests import Session
from curl_cffi.requests.exceptions import RequestException as CurlRequestError
from curl_cffi.requests.impersonate import DEFAULT_CHROME

from animelab.core.config import settings
from animelab.core.diagnostics import remember_secret
from animelab.errors import RateLimited, SourceNetworkError, VerificationRequired
from animelab.security.policy import is_safe_url, resolve_safe_url, resolve_safe_url_detailed

_DEFAULT_IS_SAFE_URL = is_safe_url
from curl_cffi.const import CurlOpt
from animelab.services.network.challenges import (
    _looks_like_html_bytes,
    classify_response,
    network_error_kind,
    response_headers,
    retry_delay,
)
from animelab.services.network.clients import (
    AsyncSourceClient,
    SourceClient,
    SourceStream,
    SourceStreamResponse,
)

PROFILE = DEFAULT_CHROME
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              f"(KHTML, like Gecko) Chrome/{PROFILE.removeprefix('chrome')}.0.0.0 Safari/537.36")


@dataclass
class DomainSession:
    domain: str
    proxy: str | None
    cookies: MozillaCookieJar
    public_proxy: bool = False
    condition: threading.Condition = field(default_factory=lambda: threading.Condition(threading.RLock()))
    clients: list = field(default_factory=list)
    leased: int = 0
    next_request: float = 0.0
    cooldown: float = 0.0
    blocked_url: str | None = None
    blocked_scope: str = 'domain'
    last_error: str | None = None
    generation: int = 0
    pending_reset: bool = False
    verification_owner: str | None = None
    user_agent: str | None = None
    last_used: float = field(default_factory=time.monotonic)


class SourceHTTPService:
    def __init__(self, storage=None, min_interval=0.15, max_connections=3, cache_ttl=20.0,
                 session_factory=Session):
        self.storage = storage or settings.CACHE_DIR / "http_sessions"
        self.min_interval = min_interval
        self.max_connections = max_connections
        self.cache_ttl = cache_ttl
        self.session_factory = session_factory
        self._lock = threading.RLock()
        self._domains = {}
        self._cache = {}
        self._inflight = {}
        # Metadata waiting for a domain lease must not occupy the workers needed
        # to read/close active media streams and release those leases.
        self.executor = ThreadPoolExecutor(max_workers=16, thread_name_prefix="source-http")
        self.closed = False
        self.rotation_callback = None
        self.default_user_agent = USER_AGENT

    def start(self):
        if self.closed:
            self.executor = ThreadPoolExecutor(max_workers=16, thread_name_prefix="source-http")
            self.closed = False

    def state(self, url):
        domain = (urlparse(str(url)).hostname or "").lower()
        if not domain:
            raise ValueError("URL source invalide")
        with self._lock:
            if domain not in self._domains:
                from animelab.services.network.proxy import proxy_service
                path = self.storage / (hashlib.sha256(domain.encode()).hexdigest() + ".cookies")
                jar = MozillaCookieJar(str(path))
                proxy = proxy_service.get_random_proxy()
                route = None
                fingerprint = hashlib.sha256((proxy or "direct").encode()).hexdigest()
                try:
                    jar.load(ignore_discard=False, ignore_expires=False)
                    fingerprint = hashlib.sha256((proxy or "direct").encode()).hexdigest()
                    route = next((line.removeprefix("# Animan route: ").strip()
                                  for line in path.read_text().splitlines() if line.startswith("# Animan route: ")), None)
                    legacy = path.with_suffix(".route")
                    if route is None and legacy.exists():
                        route = legacy.read_text()
                    if route is not None and route != fingerprint:
                        jar.clear()
                except (OSError, ValueError):
                    pass
                for cookie in jar: remember_secret(cookie.value)
                self._domains[domain] = DomainSession(domain, proxy, jar)
                try:
                    identity = next((line.removeprefix('# AnimeLab user agent: ') for line in path.read_text().splitlines()
                                     if line.startswith('# AnimeLab user agent: ')), None)
                    if identity and route == fingerprint:
                        self._domains[domain].user_agent = self.valid_user_agent(json.loads(identity))
                except (OSError, ValueError):
                    pass
            return self._domains[domain]

    def _save(self, state):
        for cookie in state.cookies: remember_secret(cookie.value)
        try:
            self.storage.mkdir(parents=True, exist_ok=True, mode=0o700)
            state.cookies.clear_expired_cookies()
            # Session cookies stay in memory; only cookies with an expiry survive restart.
            path = str(state.cookies.filename)
            temp = path + ".tmp"
            fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            os.close(fd)
            state.cookies.save(temp, ignore_discard=False, ignore_expires=False)
            # A comment in the cookie file makes route identity and cookies one atomic snapshot.
            with open(temp, "a") as handle:
                handle.write("# Animan route: " + hashlib.sha256((state.proxy or "direct").encode()).hexdigest() + "\n")
                if state.user_agent:
                    handle.write('# AnimeLab user agent: ' + json.dumps(state.user_agent) + '\n')
            os.replace(temp, path)
            os.chmod(path, 0o600)
        except OSError:
            # Read-only deployments retain their cookie jar in memory.
            pass

    @staticmethod
    def _parent_domains(domain: str) -> list[str]:
        parts = [p for p in (domain or "").strip().lower().split(".") if p]
        parents = []
        for idx in range(1, len(parts) - 1):
            candidate = ".".join(parts[idx:])
            if "." in candidate:
                parents.append(candidate)
        return parents

    def _parent_states(self, state: DomainSession) -> list[DomainSession]:
        candidates: list[str] = []
        for parent_domain in self._parent_domains(state.domain):
            with self._lock:
                exists = parent_domain in self._domains
            if not exists:
                cookie_file = self.storage / (hashlib.sha256(parent_domain.encode()).hexdigest() + ".cookies")
                exists = cookie_file.exists()
            if exists:
                candidates.append(parent_domain)
        result: list[DomainSession] = []
        for parent_domain in candidates:
            parent = self.state("https://" + parent_domain)
            if parent is not state and parent.proxy == state.proxy:
                result.append(parent)
        return result

    @staticmethod
    def _matches_dot_cookie(domain: str, cookie_domain: str | None) -> bool:
        clean = (cookie_domain or "").strip().lower()
        return bool(clean.startswith(".") and (domain == clean[1:] or domain.endswith(clean)))

    def _inherited_cookies_and_ua(self, state: DomainSession) -> tuple[list, str | None]:
        with state.condition:
            state.cookies.clear_expired_cookies()
            seen = {(c.name, c.path) for c in state.cookies}
            ua = state.user_agent
            proxy = state.proxy
            domain = state.domain
        inherited: list = []
        for parent in self._parent_states(state):
            if parent.proxy != proxy:
                continue
            with parent.condition:
                parent.cookies.clear_expired_cookies()
                matched_parent = False
                for cookie in parent.cookies:
                    if cookie.is_expired() or not self._matches_dot_cookie(domain, cookie.domain):
                        continue
                    matched_parent = True
                    key = (cookie.name, cookie.path)
                    if key not in seen:
                        seen.add(key)
                        inherited.append(copy.copy(cookie))
                if matched_parent and ua is None and parent.user_agent:
                    ua = parent.user_agent
        return inherited, ua

    def _inherited_cookies(self, state: DomainSession) -> list:
        cookies, _ = self._inherited_cookies_and_ua(state)
        return cookies

    def _effective_user_agent(self, state: DomainSession) -> str | None:
        _, ua = self._inherited_cookies_and_ua(state)
        return ua

    @contextmanager
    def lease(self, state):
        with state.condition:
            if state.verification_owner:
                raise VerificationRequired(state.blocked_url or 'https://'+state.domain+'/')
            while state.leased >= self.max_connections:
                if self.closed:
                    raise RuntimeError("Transport source arrêté")
                state.condition.wait()
                if state.verification_owner:
                    raise VerificationRequired(state.blocked_url or 'https://'+state.domain+'/')
            if self.closed:
                raise RuntimeError("Transport source arrêté")
            state.leased += 1
            state.last_used = time.monotonic()
            client = state.clients.pop() if state.clients else None
        initial = {}
        inherited = {}
        generation = None
        try:
            parent_cookies = self._inherited_cookies(state)
            if client is None:
                client = self.session_factory(impersonate=PROFILE, default_headers=False, use_thread_local_curl=False,
                                              trust_env=False, verify=True if state.public_proxy else settings.SSL_VERIFY,
                                              proxy=state.proxy)
            with state.condition:
                state.cookies.clear_expired_cookies()
                generation = state.generation
                initial = {(c.domain, c.path, c.name): copy.deepcopy(c) for c in state.cookies}
                jar = CookieJar()
                for cookie in parent_cookies:
                    jar.set_cookie(copy.copy(cookie))
                    inherited[(cookie.domain, cookie.path, cookie.name)] = copy.deepcopy(cookie)
                for cookie in state.cookies:
                    jar.set_cookie(copy.copy(cookie))
                client.cookies.clear()
                client.cookies.update(jar)
            yield client
        finally:
            with state.condition:
                if client is not None:
                    if generation is not None and state.generation == generation:
                        current = {(c.domain, c.path, c.name): c for c in client.cookies.jar}
                        for cookie in list(state.cookies):
                            key = (cookie.domain, cookie.path, cookie.name)
                            if key in initial and key not in current and vars(cookie) == vars(initial[key]):
                                state.cookies.clear(*key)
                        for cookie in current.values():
                            key = (cookie.domain, cookie.path, cookie.name)
                            if key in inherited and vars(cookie) == vars(inherited[key]):
                                continue
                            changed = key not in initial or vars(cookie) != vars(initial[key])
                            if changed and not cookie.is_expired():
                                state.cookies.set_cookie(copy.copy(cookie))
                        self._save(state)
                    if self.closed or (generation is not None and state.generation != generation):
                        client.close()
                    else:
                        state.clients.append(client)
                state.leased -= 1
                if not state.leased and state.pending_reset:
                    from animelab.services.network.proxy import proxy_service
                    self._change_proxy(state, proxy_service.get_random_proxy())
                    state.pending_reset = False
                state.last_used = time.monotonic()
                state.condition.notify_all()

    def pause_for_webview(self, url, owner, timeout=30, cancelled=None):
        """Drain existing handles before opening; forbid new HTTP/stream leases."""
        state=self.state(url)
        with state.condition:
            if cancelled is not None and cancelled.is_set():
                raise ValueError('La vérification WebView a été annulée.')
            if state.verification_owner not in (None,owner):
                raise ValueError('Une WebView utilise déjà cette session.')
            state.verification_owner=owner
            deadline=time.monotonic()+timeout
            while state.leased:
                if state.verification_owner!=owner or (cancelled is not None and cancelled.is_set()):
                    raise ValueError('La vérification WebView a été annulée.')
                remaining=deadline-time.monotonic()
                if remaining<=0:
                    state.verification_owner=None
                    state.condition.notify_all()
                    raise ValueError('Les requêtes en cours ne sont pas terminées ; réessayez la WebView.')
                state.condition.wait(remaining)

    def release_webview(self, url, owner):
        state=self.state(url)
        with state.condition:
            if state.verification_owner==owner:
                state.verification_owner=None
                state.condition.notify_all()

    def _change_proxy(self, state, proxy, *, public=False):
        """Caller holds the domain lock and there are no active handles."""
        for client in state.clients:
            client.close()
        state.clients.clear()
        state.proxy = proxy
        state.public_proxy = public
        state.cookies.clear()
        state.user_agent = None
        state.blocked_url = None
        state.last_error = None
        state.generation += 1
        state.cooldown = state.next_request = 0
        self._save(state)

    def apply_proxy_settings(self):
        with self._lock:
            states = list(self._domains.values())
        from animelab.services.network.proxy import proxy_service
        for state in states:
            with state.condition:
                if state.leased:
                    state.pending_reset = True
                else:
                    self._change_proxy(state, proxy_service.get_random_proxy())

    def rotate_proxy(self, domain, *, automatic=False):
        from animelab.services.network.proxy_pool import proxy_pool
        with self._lock:
            state = self._domains.get(domain.lower())
        if state is None:
            if automatic: return False
            raise ValueError("Aucune session connue pour cette source")
        with state.condition:
            if state.verification_owner:
                if automatic: return False
                raise ValueError('Fermez la vérification WebView avant de changer le proxy de ce domaine.')
            # Never switch the address underneath an active media stream or request.
            if state.leased or state.pending_reset:
                if automatic: return False
                raise ValueError("Une requête ou un téléchargement est en cours pour ce domaine ; réessayez à sa fin")
            if state.last_error != 'geo_blocked':
                if automatic: return False
                raise ValueError('Le changement de proxy est réservé aux blocages géographiques identifiés.')
            proxy = proxy_pool.choose(state.domain, state.proxy, automatic=automatic)
            if not proxy:
                if automatic: return False
                raise ValueError("Aucun autre proxy HTTPS testé disponible ; actualisez et testez la liste dans les paramètres")
            self._change_proxy(state, proxy, public=True)
            callback = self.rotation_callback
            if automatic and callback:
                try:
                    callback(state.domain)
                except RuntimeError:
                    pass  # The application event loop may be shutting down.
            return True

    def _request_with_rotation(self, method, url, headers, timeout, follow, verifying, kwargs, retry_safe=False):
        retry_allowed = method in ("GET", "HEAD") or retry_safe
        for attempt in range(2):
            response = self._request(method, url, headers, timeout, follow, verifying, dict(kwargs))
            if not response.extensions.get('animelab_geo_blocked') or attempt or not retry_allowed:
                return response
            domain = urlparse(str(response.url)).hostname or ''
            if not self.rotate_proxy(domain, automatic=True):
                return response
            # Retry only before a response body is exposed to callers.
            kwargs = dict(kwargs)

    def pace(self, state):
        while True:
            with state.condition:
                now = time.monotonic()
                delay = max(state.next_request, state.cooldown) - now
                if state.cooldown - now > 8:
                    response = httpx.Response(429, request=httpx.Request("GET", "https://" + state.domain))
                    raise RateLimited(response, state.cooldown - now)
                if delay <= 0:
                    state.next_request = now + self.min_interval
                    return
            time.sleep(min(delay, 0.5))

    def classify(self, state, response, url, streaming=False):
        classify_response(state, response, url, streaming=streaming)

    @staticmethod
    def _is_safe_url(url: str) -> bool:
        return bool(is_safe_url(url))

    @staticmethod
    def _is_ip_literal(hostname: str) -> bool:
        try:
            ipaddress.ip_address(hostname)
            return True
        except ValueError:
            return False

    @staticmethod
    def _ensure_syntactic_safe_url(url: str) -> None:
        if is_safe_url is not _DEFAULT_IS_SAFE_URL:
            if not is_safe_url(url):
                raise ValueError("URL source non autorisée")
            return
        ok, _reason, _host, _port, _ips = resolve_safe_url_detailed(url, require_dns=False)
        if not ok:
            raise ValueError("URL source non autorisée")

    @contextmanager
    def _pin_dns(self, client, state, url: str):
        default_validator = (
            self._is_safe_url is SourceHTTPService._is_safe_url
            and is_safe_url is _DEFAULT_IS_SAFE_URL
        )
        if not default_validator:
            valid = (
                self._is_safe_url(url)
                if self._is_safe_url is not SourceHTTPService._is_safe_url
                else is_safe_url(url)
            )
            if not valid:
                raise ValueError("URL source non autorisée")
        pinned_target: str | None = None
        if default_validator:  # pragma: no branch
            ok, reason, hostname, port, ips = resolve_safe_url_detailed(url)
            if not ok:
                if reason == "dns_failed":
                    raise SourceNetworkError(
                        f"Erreur réseau (dns) pour {hostname or state.domain}",
                        "dns",
                        url,
                    )
                raise ValueError("URL source non autorisée")
            if (
                not state.proxy
                and ips
                and hostname
                and not self._is_ip_literal(hostname)
                and hasattr(client, "curl")
                and callable(getattr(client.curl, "setopt", None))
            ):
                ip_tokens = [f"[{ip}]" if ":" in ip else ip for ip in ips]
                pinned_target = f"{hostname}:{port}"
                client.curl.setopt(CurlOpt.RESOLVE, [f"{pinned_target}:{','.join(ip_tokens)}"])
        else:
            parsed = urlparse(str(url))
            hostname = (parsed.hostname or "").lower().strip()
            port = parsed.port or (443 if parsed.scheme == "https" else 80)
            if (
                not state.proxy
                and hostname
                and not self._is_ip_literal(hostname)
                and hasattr(client, "curl")
                and callable(getattr(client.curl, "setopt", None))
            ):
                ok, _h, _p, ips = resolve_safe_url(url)
                if ok and ips:
                    ip_tokens = [f"[{ip}]" if ":" in ip else ip for ip in ips]
                    pinned_target = f"{hostname}:{port}"
                    client.curl.setopt(CurlOpt.RESOLVE, [f"{pinned_target}:{','.join(ip_tokens)}"])
        try:
            yield
        finally:
            if pinned_target is not None:
                try:
                    client.curl.setopt(CurlOpt.RESOLVE, [f"-{pinned_target}"])
                except Exception:
                    pass

    @staticmethod
    def _stream_class():
        return SourceStream

    @staticmethod
    def verification_required(state, url, verifying=False):
        return bool(state.verification_owner or (state.blocked_url and not verifying and (
            state.blocked_scope == 'domain'
            or state.blocked_url.split('#', 1)[0] == str(url).split('#', 1)[0])))

    @staticmethod
    def valid_user_agent(value):
        if not isinstance(value, str) or not value.strip() or len(value) > 2048 or any(ord(c) < 32 or ord(c) > 126 for c in value):
            raise ValueError('Agent utilisateur du navigateur invalide')
        return value

    def adopt_browser_identity(self, url, user_agent, expected_route=None):
        state = self.state(url)
        user_agent = self.valid_user_agent(user_agent)
        with state.condition:
            if expected_route is not None and (state.proxy, state.generation) != expected_route:
                from animelab.errors import APIProblem
                raise APIProblem('verification_route_changed', status=409, category='protection', action='verify')
            if state.user_agent != user_agent:
                # Clearance belongs to its browser identity; keep unrelated login cookies.
                for cookie in list(state.cookies):
                    if cookie.name in ('cf_clearance', '__cf_bm'):
                        state.cookies.clear(cookie.domain, cookie.path, cookie.name)
                state.user_agent = user_agent
                self._save(state)

    def identity_headers(self, state, headers):
        result = dict(httpx.Headers(headers))
        ua = self._effective_user_agent(state)
        if ua:
            result['user-agent'] = ua
            for key in list(result):
                if key.startswith('sec-ch-ua'):
                    result.pop(key)
        else:
            result.setdefault('user-agent', self.default_user_agent)
        return result

    def _key(self, state, method, url, headers, kwargs):
        inherited, ua = self._inherited_cookies_and_ua(state)
        all_cookies = [(c.domain, c.path, c.name, c.value) for c in state.cookies if not c.is_expired()]
        all_cookies.extend((c.domain, c.path, c.name, c.value) for c in inherited if not c.is_expired())
        payload = json.dumps([state.domain, state.generation, ua, method, str(url), sorted(headers.items()),
                              kwargs.get("params"), sorted(all_cookies)], sort_keys=True, default=str)
        return hashlib.sha256(payload.encode()).hexdigest()

    def request(self, method, url, *, headers=None, timeout=30.0, follow_redirects=True,
                bypass_cache=False, verify_challenge=False, retry_safe=False, **kwargs):
        method = method.upper()
        validator = kwargs.get('_url_validator')
        if validator:
            validator(str(url))
            # A response cached via a less restrictive client must not bypass
            # this client's redirect policy, even when it shares source state.
            bypass_cache = True
        state = self.state(url)
        if state.verification_owner:
            raise VerificationRequired(state.blocked_url or str(url))
        headers = dict(httpx.Headers(headers or {}))
        kwargs.pop("impersonate", None)
        kwargs.pop("verify", None)
        kwargs.pop("proxy", None)
        kwargs.pop("proxies", None)
        cookies = kwargs.pop("cookies", None)
        if cookies:
            with state.condition:
                for name, value in dict(cookies).items():
                    # Legacy configured cookies must never overwrite refreshed clearance.
                    if not any(c.name == name and not c.is_expired() for c in state.cookies):
                        state.cookies.set_cookie(self.cookie(state.domain, name, value))
        cacheable = method == "GET" and not state.blocked_url and not bypass_cache and not verify_challenge and not any(
            k in headers for k in ("range", "authorization", "cookie")) and not any(
            x in urlparse(str(url)).path.lower() for x in (".m3u8", ".mpd", ".ts", ".mp4", ".m4s", ".key"))
        key = self._key(state, method, url, headers, kwargs)
        leader = True
        with self._lock:
            if cacheable:
                cached = self._cache.get(key)
                if cached and cached[0] > time.monotonic() and not state.blocked_url:
                    return copy.deepcopy(cached[1])
                future = self._inflight.get(key)
                if future:
                    leader = False
                else:
                    future = self._inflight[key] = Future()
        if not leader:
            return copy.deepcopy(future.result())
        try:
            response = self._request_with_rotation(method, str(url), headers, timeout, follow_redirects,
                                                   verify_challenge, kwargs, retry_safe=retry_safe)
            if cacheable and response.status_code == 200 and len(response.content) <= 1024 * 1024:
                control = response.headers.get("cache-control", "").lower()
                if not any(x in control for x in ("no-store", "no-cache", "private")) and not response.headers.get("set-cookie"):
                    with self._lock:
                        # Bounded cache, including stale entries.
                        if len(self._cache) >= 256:
                            self._cache.pop(next(iter(self._cache)))
                        self._cache[key] = (time.monotonic() + self.cache_ttl, copy.deepcopy(response))
            if cacheable:
                future.set_result(response)
            return response
        except BaseException as exc:
            if cacheable:
                future.set_exception(exc)
            raise
        finally:
            if cacheable:
                with self._lock:
                    self._inflight.pop(key, None)

    def _request(self, method, url, headers, timeout, follow, verifying, kwargs):
        validator = kwargs.pop('_url_validator', None)
        follow_ssl = kwargs.pop('_follow_ssl_redirects', True)
        for redirect in range(7):
            if validator:
                validator(url)
            if self._is_safe_url is SourceHTTPService._is_safe_url:
                self._ensure_syntactic_safe_url(url)
            elif not self._is_safe_url(url):
                raise ValueError("URL source non autorisée")
            state = self.state(url)
            if self.verification_required(state, url, verifying):
                raise VerificationRequired(state.blocked_url)
            for attempt in range(3):
                self.pace(state)
                try:
                    with self.lease(state) as client, self._pin_dns(client, state, url):
                        raw = client.request(method, url, headers=self.identity_headers(state, headers), timeout=self.timeout(timeout),
                                             allow_redirects=False, **kwargs)
                        response = httpx.Response(raw.status_code, headers=response_headers(raw),
                                                  content=raw.content, request=httpx.Request(method, raw.url))
                        self.classify(state, response, url)
                except Exception as exc:
                    if isinstance(exc, (VerificationRequired, ValueError)):
                        raise
                    kind = exc.kind if isinstance(exc, SourceNetworkError) else network_error_kind(exc)
                    state.last_error = kind
                    if kind == "tls" or attempt == 2 or method not in ("GET", "HEAD"):
                        raise SourceNetworkError(f"Erreur réseau ({kind}) pour {state.domain}", kind, url) from exc
                    time.sleep(retry_delay(None, attempt))
                    continue
                state.last_error = ('geo_blocked' if response.extensions.get('animelab_geo_blocked') else
                                    None if response.status_code < 400 else f"http_{response.status_code}")
                if response.status_code == 429 or response.status_code in (502, 503, 504):
                    delay = retry_delay(response.headers.get("retry-after"), attempt)
                    with state.condition:
                        state.cooldown = max(state.cooldown, time.monotonic() + delay)
                    if delay <= 8 and attempt < 2 and method in ("GET", "HEAD"):
                        continue
                    if response.status_code == 429:
                        state.last_error = "rate_limit"
                        raise RateLimited(response, delay)
                break
            if not follow or response.status_code not in (301, 302, 303, 307, 308) or not response.headers.get("location"):
                return response
            target = urljoin(url, response.headers["location"])
            if not follow_ssl and urlparse(target).scheme != urlparse(url).scheme:
                return response
            if (urlparse(target).scheme,urlparse(target).netloc) != (urlparse(url).scheme,urlparse(url).netloc):
                headers = {k: v for k, v in headers.items() if k not in ("authorization", "cookie", "origin")}
            if response.status_code == 303 or (method == "POST" and response.status_code in (301, 302)):
                method = "GET"
                kwargs = {k: v for k, v in kwargs.items() if k not in ("data", "json", "content")}
            kwargs.pop("params", None)
            url = target
        raise ValueError("Trop de redirections")

    @staticmethod
    def timeout(value):
        if isinstance(value, httpx.Timeout):
            return (value.connect or 15.0, value.read or 300.0)
        if getenv('ANIMAN_DESKTOP_PREFERENCES') and isinstance(value, (int, float)):
            from animelab.core.config import settings
            return (settings.CONNECTION_TIMEOUT, value)
        return value

    @staticmethod
    def cookie(domain, name, value, path="/", secure=True, expires=None):
        return Cookie(0, name, value, None, False, domain, domain.startswith("."), domain.startswith("."),
                      path, True, secure, expires, expires is None, None, None, {}, False)

    def import_cookies(self, url, cookies, *, expected_route=None):
        state = self.state(url)
        with state.condition:
            if expected_route is not None and (state.proxy, state.generation) != expected_route:
                from animelab.errors import APIProblem
                raise APIProblem('verification_route_changed', status=409, category='protection', action='verify')
            for item in cookies:
                domain = str(item.get("domain", state.domain)).lower()
                if state.domain != domain.lstrip(".") and not (domain.startswith(".") and state.domain.endswith(domain)):
                    continue
                expires = item.get("expires")
                if expires and expires > 0 and expires <= time.time():
                    continue
                cookie = self.cookie(domain, item["name"], item["value"],
                                     item.get("path", "/"), item.get("secure", True),
                                     int(expires) if expires and expires > 0 else None)
                if item.get('httpOnly'): cookie.set_nonstandard_attr('HttpOnly', None)
                if item.get('sameSite') in ('Strict', 'Lax', 'None'):
                    cookie.set_nonstandard_attr('SameSite', item['sameSite'])
                state.cookies.set_cookie(cookie)
            state.generation += 1
            self._save(state)
            return state.generation

    def diagnostics(self):
        with self._lock:
            states = list(self._domains.values())
        result = []
        for state in states:
            with state.condition:
                state.cookies.clear_expired_cookies()
                result.append({"domain": state.domain, "profile": PROFILE, "usesProxy": bool(state.proxy),
                               "cookieCount": len(state.cookies), "verificationRequired": bool(state.blocked_url),
                               "lastError": state.last_error})
        return result

    def close(self):
        with self._lock:
            self.closed = True
            for state in self._domains.values():
                with state.condition:
                    for client in state.clients:
                        client.close()
                    state.clients.clear()
                    state.condition.notify_all()
            self._cache.clear()
        self.executor.shutdown(wait=False, cancel_futures=True)

    def close_idle(self, max_idle=300):
        with self._lock:
            states = list(self._domains.values())
        for state in states:
            with state.condition:
                if not state.leased and time.monotonic() - state.last_used > max_idle:
                    for client in state.clients:
                        client.close()
                    state.clients.clear()

    def client(self, **options):
        return SourceClient(self, **options)

    def async_client(self, **options):
        return AsyncSourceClient(self, **options)


source_http = SourceHTTPService()
