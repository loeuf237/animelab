"""Shared source transport: domain sessions, bounded retries and explicit challenges.

The synchronous transport is also used from async callers through worker threads.
Each curl handle is leased exclusively; no curl handle crosses concurrent requests.
"""
import asyncio
import copy
import hashlib
import json
import os
import re
from animelab.environment import getenv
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

from animelab.config import settings
from animelab.diagnostics import remember_secret
from animelab.security import is_safe_url

PROFILE = DEFAULT_CHROME
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              f"(KHTML, like Gecko) Chrome/{PROFILE.removeprefix('chrome')}.0.0.0 Safari/537.36")


def _looks_like_html_bytes(data: bytes) -> bool:
    """Return True only when payload bytes look like HTML/XML text rather than binary media."""
    if not data:
        return False
    sample = data[:512]
    if b"\x00" in sample:
        return False
    control_count = sum(1 for b in sample if b < 9 or (13 < b < 32) or b == 127)
    if len(sample) > 0 and control_count / len(sample) > 0.10:
        return False
    stripped = data[:2048].lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    if stripped.startswith((
        b"<!doctype",
        b"<html",
        b"<head",
        b"<body",
        b"<title",
        b"<meta",
        b"<script",
        b"<!--",
        b"<?xml",
    )):
        return True
    head = data[:2048].lower()
    return any(marker in head for marker in (
        b"<!doctype html",
        b"<html",
        b"<head>",
        b"<body>",
        b"<title>",
        b"/cdn-cgi/challenge-platform/",
        b"ddos-guard",
    ))


class VerificationRequired(RuntimeError):
    def __init__(self, url):
        self.url = str(url)
        self.domain = urlparse(self.url).hostname or ""
        super().__init__(f"Vérification nécessaire pour {self.domain}")

    def to_dict(self):
        return {"error": str(self), "code": "verification_required", "domain": self.domain, "url": self.url}


class SourceNetworkError(httpx.ConnectError):
    """A network failure with a machine-readable DNS/TLS/timeout category."""
    def __init__(self, message, kind, url):
        self.kind = kind
        super().__init__(message, request=httpx.Request("GET", url))


def network_error_kind(error):
    message = str(error).lower()
    return ('tls' if any(word in message for word in ('certificate', 'ssl', 'tls')) else
            'dns' if 'resolve' in message else
            'timeout' if 'timed out' in message or 'timeout' in message else 'network')


class RateLimited(httpx.HTTPStatusError):
    def __init__(self, response, delay):
        self.retry_after = delay
        super().__init__("Limitation de débit du serveur", request=response.request, response=response)


def retry_delay(value, attempt=0):
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        try:
            return max(0.0, parsedate_to_datetime(value).timestamp() - time.time())
        except (TypeError, ValueError, OverflowError):
            return min(8.0, 0.5 * 2 ** attempt)


def response_headers(raw):
    headers = httpx.Headers(raw.headers.multi_items())
    # curl has already decompressed the body. Leaving Content-Encoding here
    # would make httpx (and downstream clients) decompress it a second time.
    if headers.get("content-encoding", "identity").lower() != "identity":
        headers.pop("content-encoding", None)
        headers.pop("content-length", None)
    return headers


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
                from animelab.services.proxy_service import proxy_service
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
                    from animelab.services.proxy_service import proxy_service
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
        from animelab.services.proxy_service import proxy_service
        for state in states:
            with state.condition:
                if state.leased:
                    state.pending_reset = True
                else:
                    self._change_proxy(state, proxy_service.get_random_proxy())

    def rotate_proxy(self, domain, *, automatic=False):
        from animelab.services.proxy_pool import proxy_pool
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
        html = "text/html" in response.headers.get("content-type", "").lower()
        body = response.text[:65536].lower() if html and not streaming else ""
        challenge = response.headers.get("cf-mitigated", "").lower() == "challenge"
        # A hard WAF refusal may affect only one file. Keep offering a browser,
        # but do not let a failed optional episodes.js poison the whole source.
        access_refusal = not streaming and html and (
            (response.status_code in (403, 503) and response.headers.get('server', '').lower() == 'cloudflare')
            or ('cf-error-details' in body and 'you have been blocked' in body))
        # Do not treat every 403/503 or every Cloudflare-served response as a challenge.
        challenge = challenge or (html and ("/cdn-cgi/challenge-platform/" in body)
                                  and ("cf-chl-" in body or "just a moment" in body))
        # Interstitials and explicit access blocks, including non-Cloudflare providers.
        # A CAPTCHA widget on a normal catalogue is not a verification page.
        challenge = challenge or (html and (
            "/.well-known/ddos-guard/js-challenge/" in body
            or ("checking your browser" in body and "ddos-guard" in body)
            or (any(marker in body for marker in ("g-recaptcha", "h-captcha", "captcha-delivery.com"))
                and (response.status_code in (403, 503)
                     or any(title in body for title in ("<title>verify", "<title>security check", "<title>are you human"))))))
        if not streaming and not response.headers.get('cf-mitigated') and response.status_code in (403, 451):
            text = ' '.join(re.sub(r'<[^>]+>', ' ', response.text[:65536].lower()).split())
            if any(marker in text for marker in ('not available in your country', 'not available in your region',
                    'not available in your location', 'geographic restriction', 'geographical restriction',
                    'geo-blocked', 'geoblocked', 'indisponible dans votre pays', 'indisponible dans votre région',
                    'banned your country', 'banned the country or region')) or re.search(r'\berror\s*(?:code\s*)?:?\s*1009\b', text):
                response.extensions['animelab_geo_blocked'] = True
                with state.condition:
                    state.last_error = 'geo_blocked'
                return
        if challenge or access_refusal:
            with state.condition:
                # A response already in flight must not downgrade a challenge
                # recorded by another request to a file-only refusal.
                if challenge or not state.blocked_url or state.blocked_scope != 'domain':
                    state.blocked_url = str(url)
                    state.blocked_scope = 'domain' if challenge else 'url'
                state.last_error = "challenge"
            raise VerificationRequired(url)
        if not streaming:
            with state.condition:
                state.last_error = None if response.status_code < 400 else f'http_{response.status_code}'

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
                from animelab.api_errors import APIProblem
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
            if not is_safe_url(url):
                raise ValueError("URL source non autorisée")
            state = self.state(url)
            if self.verification_required(state, url, verifying):
                raise VerificationRequired(state.blocked_url)
            for attempt in range(3):
                self.pace(state)
                try:
                    with self.lease(state) as client:
                        raw = client.request(method, url, headers=self.identity_headers(state, headers), timeout=self.timeout(timeout),
                                             allow_redirects=False, **kwargs)
                        response = httpx.Response(raw.status_code, headers=response_headers(raw),
                                                  content=raw.content, request=httpx.Request(method, raw.url))
                        self.classify(state, response, url)
                except Exception as exc:
                    if isinstance(exc, (VerificationRequired, ValueError)):
                        raise
                    kind = network_error_kind(exc)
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
            from animelab.config import settings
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
                from animelab.api_errors import APIProblem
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


class SourceClient:
    def __init__(self, service, headers=None, timeout=30.0, follow_redirects=True, cookies=None, **options):
        self.service = service
        self.headers = dict(headers or {})
        self.cookies = cookies or {}
        self.timeout = timeout
        self.follow_redirects = follow_redirects
        self.event_hooks = options.get("event_hooks") or {}
        self.url_validator = options.get('url_validator')

    def request(self, method, url, **kwargs):
        headers = {**self.headers, **dict(kwargs.pop("headers", {}) or {})}
        follow = kwargs.pop("follow_redirects", kwargs.pop("allow_redirects", self.follow_redirects))
        return self.service.request(method, url, headers=headers, cookies=kwargs.pop("cookies", self.cookies),
                                    timeout=kwargs.pop("timeout", self.timeout),
                                    follow_redirects=follow, _url_validator=self.url_validator, **kwargs)

    def get(self, url, **kwargs):
        return self.request("GET", url, **kwargs)

    def post(self, url, **kwargs):
        return self.request("POST", url, **kwargs)

    def head(self, url, **kwargs):
        return self.request("HEAD", url, **kwargs)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass  # The service, rather than the short-lived facade, owns connections.


class AsyncSourceClient(SourceClient):
    async def request(self, method, url, **kwargs):
        # Hooks remain supported for callers with additional URL checks.
        for hook in self.event_hooks.get("request", []):
            await hook(httpx.Request(method, url))
        maximum = kwargs.pop('max_response_bytes', None)
        if maximum is not None:
            if type(maximum) is not int or maximum < 1:
                raise ValueError('Invalid response byte budget')
            headers = kwargs.pop('headers', {})
            retry_safe = kwargs.pop('retry_safe', False)
            for attempt in range(2):
                chunks, total = [], 0
                async with self.stream(method, url, headers=headers, _allow_html=True, **kwargs) as response:
                    async for chunk in response.aiter_bytes():
                        total += len(chunk)
                        if total > maximum:
                            raise ValueError('La réponse dépasse la taille autorisée.')
                        chunks.append(chunk)
                    # curl has already decoded HTTP content encodings. Do not ask
                    # HTTPX to decompress the resulting bytes a second time.
                    pairs = response.headers.multi_items() if hasattr(response.headers,'multi_items') else response.headers.items()
                    safe_headers = [(key,value) for key,value in pairs if key.lower() not in ('content-encoding','content-length')]
                    buffered = httpx.Response(response.status_code,headers=safe_headers,
                                              content=b''.join(chunks),request=response.request)
                    self.service.classify(self.service.state(str(buffered.url)),buffered,str(buffered.url))
                if (not buffered.extensions.get('animelab_geo_blocked') or attempt or
                        not (method.upper() in ('GET', 'HEAD') or retry_safe) or
                        not await asyncio.to_thread(self.service.rotate_proxy, buffered.url.host, automatic=True)):
                    return buffered
        call = partial(super().request, method, url, **kwargs)
        return await asyncio.get_running_loop().run_in_executor(self.service.executor, call)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def aclose(self):
        pass

    def build_request(self, method, url, **kwargs):
        return httpx.Request(method, url, headers={**self.headers, **kwargs.pop("headers", {})}, **kwargs)

    async def send(self, request, stream=False):
        if stream:
            context = SourceStream(self, request.method, str(request.url), dict(request.headers))
            response = await context.__aenter__()
            response._context = context
            return response
        return await self.request(request.method, str(request.url), headers=dict(request.headers))

    def stream(self, method, url, headers=None, **kwargs):
        return SourceStream(self, method, url, {**self.headers, **dict(headers or {})}, kwargs)


class SourceStream:
    def __init__(self, client, method, url, headers, kwargs=None):
        self.client, self.method, self.url = client, method, str(url)
        self.headers = dict(httpx.Headers(headers))
        self.kwargs = kwargs or {}
        self.lease = None
        self.raw = None

    def open(self):
        for attempt in range(2):
            try:
                return self._open()
            except httpx.HTTPStatusError as exc:
                if attempt or self.method.upper() not in ("GET", "HEAD"):
                    raise
                if not exc.response.extensions.get('animelab_geo_blocked'):
                    raise
                domain = exc.request.url.host
                if not self.client.service.rotate_proxy(domain, automatic=True):
                    raise

    def _open(self):
        service = self.client.service
        url = self.url
        method = self.method
        kwargs = dict(self.kwargs)
        allow_html = kwargs.pop('_allow_html',False)
        follow_ssl = kwargs.pop('_follow_ssl_redirects',True)
        verifying = kwargs.pop("verify_challenge", False)
        for _ in range(7):
            if self.client.url_validator:
                self.client.url_validator(url)
            if not is_safe_url(url):
                raise ValueError("URL source non autorisée")
            state = service.state(url)
            if service.verification_required(state, url, verifying):
                raise VerificationRequired(state.blocked_url)
            service.pace(state)
            self.lease = service.lease(state)
            transport = self.lease.__enter__()
            try:
                self.raw = transport.request(method, url, headers=service.identity_headers(state, self.headers), stream=True,
                                             allow_redirects=False, timeout=service.timeout(self.client.timeout), **kwargs)
                response = httpx.Response(self.raw.status_code, headers=response_headers(self.raw),
                                          request=httpx.Request(method, self.raw.url))
                service.classify(state, response, url, streaming=True)
                if self.client.follow_redirects and response.status_code in (301, 302, 303, 307, 308) and response.headers.get("location"):
                    target = urljoin(url, response.headers["location"])
                    if follow_ssl or urlparse(target).scheme == urlparse(url).scheme:
                        if (urlparse(target).scheme,urlparse(target).netloc) != (urlparse(url).scheme,urlparse(url).netloc):
                            self.headers.pop("authorization", None)
                            self.headers.pop("cookie", None)
                        if (response.status_code==303 and method.upper()!='HEAD') or (method.upper()=='POST' and response.status_code in (301,302)):
                            method='GET'
                            for key in ('content','data','json'): kwargs.pop(key,None)
                            for key in ('content-type','content-length','transfer-encoding'): self.headers.pop(key,None)
                        self.close()
                        kwargs.pop("params", None)
                        url = target
                        continue
                # HTML is never a media stream; inspect initial bytes before rejecting disguised binary segments.
                content_type = response.headers.get("content-type", "").lower()
                if not allow_html and response.status_code != 429 and (
                        "text/html" in content_type or response.status_code in (403, 451)):
                    raw_iter = iter(self.raw.iter_content())
                    if response.status_code in (403, 451):
                        body = bytearray()
                        for chunk in raw_iter:
                            body.extend(chunk)
                            if len(body) >= 65536:
                                break
                        response = httpx.Response(response.status_code, headers=response.headers, content=bytes(body), request=response.request)
                        service.classify(state, response, url)
                        if _looks_like_html_bytes(bytes(body)):
                            raise httpx.HTTPStatusError("Réponse HTML reçue à la place du média", request=response.request, response=response)
                        response.raise_for_status()
                    else:
                        prefix = bytearray()
                        for chunk in raw_iter:
                            prefix.extend(chunk)
                            if len(prefix) >= 2048:
                                break
                        if not prefix or _looks_like_html_bytes(bytes(prefix)):
                            body = bytearray(prefix)
                            if len(body) < 65536:
                                for chunk in raw_iter:
                                    body.extend(chunk)
                                    if len(body) >= 65536:
                                        break
                            response = httpx.Response(response.status_code, headers=response.headers, content=bytes(body), request=response.request)
                            service.classify(state, response, url)
                            raise httpx.HTTPStatusError("Réponse HTML reçue à la place du média", request=response.request, response=response)
                        self.response = SourceStreamResponse(
                            self,
                            response,
                            initial_chunks=[bytes(prefix)],
                            raw_iter=raw_iter,
                        )
                        return self.response
                if response.status_code == 429:
                    delay = retry_delay(response.headers.get("retry-after"))
                    with state.condition:
                        state.cooldown = max(state.cooldown, time.monotonic() + delay)
                    raise RateLimited(response, delay)
                if not allow_html and response.status_code in (403, 451):
                    response.raise_for_status()
                self.response = SourceStreamResponse(self, response)
                return self.response
            except CurlRequestError as exc:
                self.close()
                kind = network_error_kind(exc)
                state.last_error = kind
                raise SourceNetworkError(f"Erreur réseau ({kind}) pour {state.domain}", kind, url) from exc
            except BaseException:
                self.close()
                raise
        raise ValueError("Trop de redirections")

    def close(self):
        try:
            if self.raw is not None:
                self.raw.close()
                self.raw = None
        finally:
            if self.lease is not None:
                lease, self.lease = self.lease, None
                lease.__exit__(None, None, None)

    async def __aenter__(self):
        for hook in self.client.event_hooks.get("request", []):
            await hook(httpx.Request(self.method, self.url))
        # Shield initialization so cancellation cannot abandon an acquired lease.
        opening = asyncio.ensure_future(asyncio.get_running_loop().run_in_executor(self.client.service.executor, self.open))
        try:
            return await asyncio.shield(opening)
        except asyncio.CancelledError:
            await opening
            await asyncio.to_thread(self.close)
            raise

    async def __aexit__(self, *args):
        await asyncio.to_thread(self.close)


class SourceStreamResponse:
    def __init__(self, context, response, initial_chunks=None, raw_iter=None):
        self._context, self._response = context, response
        self.status_code, self.headers, self.url = response.status_code, response.headers, response.url
        self.request = response.request
        self._initial_chunks = list(initial_chunks or ())
        self._raw_iter = raw_iter

    def raise_for_status(self):
        self._response.raise_for_status()

    async def aiter_bytes(self, chunk_size=65536):
        while self._initial_chunks:
            buffered = self._initial_chunks.pop(0)
            for offset in range(0, len(buffered), chunk_size):
                yield buffered[offset:offset + chunk_size]
        iterator = self._raw_iter if self._raw_iter is not None else iter(self._context.raw.iter_content())
        self._raw_iter = None
        sentinel = object()
        while True:
            try:
                chunk = await asyncio.to_thread(next, iterator, sentinel)
            except CurlRequestError as exc:
                kind = network_error_kind(exc)
                raise SourceNetworkError(f"Lecture du média interrompue ({kind}) pour {self.url.host}",
                                         kind, str(self.url)) from exc
            if chunk is sentinel:
                return
            for offset in range(0, len(chunk), chunk_size):
                yield chunk[offset:offset + chunk_size]

    async def aiter_raw(self, chunk_size=65536):
        async for chunk in self.aiter_bytes(chunk_size):
            yield chunk

    async def aclose(self):
        await asyncio.to_thread(self._context.close)


source_http = SourceHTTPService()
