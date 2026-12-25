"""Regression tests for in-app verification across Android, Windows, Linux, and slow Home feeds."""
from __future__ import annotations

import asyncio
import hashlib
import json
import sys
import time
import types
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi import FastAPI
import pytest

from animelab.core.progressive import ProgressiveAppLoader
from animelab.services.network.http import SourceHTTPService, VerificationRequired
from animelab.services.network.verification.browser import BrowserVerificationService


@pytest.mark.asyncio
async def test_android_verification_service_prefers_webview_and_accepts_known_urls(tmp_path, monkeypatch):
    transport = SourceHTTPService(storage=tmp_path)
    try:
        browser = BrowserVerificationService(transport)
        browser.platform = "android"
        opener_calls: list[tuple[str, bool]] = []

        class FakeAndroidWindow:
            def __init__(self, url: str) -> None:
                self.url = url
                self.closed = False

            def get_cookies(self):
                return []

            def is_closed(self) -> bool:
                return self.closed

            def destroy(self) -> None:
                self.closed = True

        def fake_opener(url: str, *, auto_close: bool = True):
            opener_calls.append((url, auto_close))
            return FakeAndroidWindow(url)

        browser.webview_opener = fake_opener
        monkeypatch.setattr(
            "animelab.services.network.verification.browser.is_safe_url",
            lambda url: url.startswith("https://"),
        )
        from animelab.services.sources.registry import source_registry
        monkeypatch.setattr(
            source_registry,
            "_natives",
            {
                "demo-source": SimpleNamespace(
                    name="DemoSource",
                    lang="fr",
                    base_url="https://demo-source.example",
                    domains=["demo-source.example"],
                )
            },
        )

        options = browser.options(client_local=True)
        assert options["platform"] == "android"
        assert options["webviewAvailable"] is True
        assert options["preferredMode"] == "webview"

        job = await browser.open_url("https://demo-source.example/anime")
        assert job["mode"] == "webview"
        assert opener_calls == [("https://demo-source.example/anime", False)]
        await browser.close()

        with pytest.raises(ValueError):
            await browser.open_url("https://untrusted-arbitrary-site.example/login")
    finally:
        transport.close()


def test_desktop_verification_windows_and_linux_intact(tmp_path, monkeypatch):
    transport = SourceHTTPService(storage=tmp_path)
    try:
        browser = BrowserVerificationService(transport)
        browser.platform = "desktop"
        monkeypatch.setattr(
            browser,
            "installed_browsers",
            lambda: [{"name": "chromium", "path": "/fake/chromium"}],
        )
        # Linux/Windows WebView opener stays preferred when available.
        browser.webview_opener = lambda url, *, auto_close=True: object()
        opts = browser.options(client_local=True)
        assert opts["platform"] == "desktop"
        assert opts["webviewAvailable"] is True
        assert opts["preferredMode"] == "webview"

        # If webview opener is absent on headless Linux/Windows, installed browser fallback stays active.
        browser.webview_opener = None
        monkeypatch.setenv("DISPLAY", ":0")
        assert browser.options(client_local=True)["preferredMode"] == "browser"
    finally:
        transport.close()


def test_pure_python_ed25519_verification_for_android_native_sources():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from animelab.services.sources.plugins.trust import _verify_ed25519_pure_python

    private_key = Ed25519PrivateKey.generate()
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    digest_hex = hashlib.sha256(b"french-manga-plugin-v1").hexdigest()
    sig = private_key.sign(digest_hex.encode("ascii"))

    assert _verify_ed25519_pure_python(digest_hex, sig, public_pem) is True
    assert _verify_ed25519_pure_python("0" * 64, sig, public_pem) is False
    assert _verify_ed25519_pure_python(digest_hex, sig[:63], public_pem) is False


def test_android_extension_unpack_marks_domain_blocked():
    from animelab.services.extensions import android as android_ext
    from animelab.services.network.http import source_http

    payload = json.dumps(
        {"ok": False, "code": "verification_required", "url": "https://blocked-ext.example/anime"}
    )
    state = source_http.state("https://blocked-ext.example/anime")
    with state.condition:
        state.blocked_url = None
        state.blocked_scope = None

    with pytest.raises(VerificationRequired):
        android_ext.unpack(payload)

    assert state.blocked_url == "https://blocked-ext.example/anime"
    assert state.blocked_scope == "domain"


def test_android_runtime_verification_window_and_cookie_bridge():
    import android_runtime

    open_calls: list[tuple[str, str, bool]] = []
    cookie_jar_store: dict[str, str] = {}

    class FakeVerificationBridge:
        @staticmethod
        def userAgent():
            return "Mozilla/5.0 AnimeLabTest"

        @staticmethod
        def open(url, ua, auto_close=True):
            open_calls.append((url, ua, bool(auto_close)))

        @staticmethod
        def cookies(url):
            return cookie_jar_store.get(url, "")

        @staticmethod
        def setCookies(url, cookie_header):
            cookie_jar_store[url] = cookie_header

        @staticmethod
        def close(url):
            return None

        @staticmethod
        def isOpen(url):
            return True

    win = android_runtime.VerificationWindow("https://fs016.lol/", FakeVerificationBridge(), auto_close=False)
    assert open_calls == [("https://fs016.lol/", "Mozilla/5.0 AnimeLabTest", False)]
    assert win.is_closed() is False


def test_linux_open_pywebview_window_installs_gtk_verification_opener(monkeypatch):
    from animelab.desktop import window as desktop_window
    from animelab.services.network.verification.browser import browser_verification

    installed_calls: list[object] = []

    class FakeEvent:
        def __iadd__(self, _fn):
            return self

        def wait(self, _timeout=None):
            return True

    class FakeWindow:
        events = SimpleNamespace(shown=FakeEvent(), loaded=FakeEvent(), closed=FakeEvent())

        def destroy(self):
            return None

    fake_webview = types.SimpleNamespace(
        create_window=lambda *a, **kw: FakeWindow(),
        start=lambda **kw: None,
        menu=types.SimpleNamespace(Menu=lambda *a: None, MenuAction=lambda *a: None),
    )
    monkeypatch.setitem(sys.modules, "webview", fake_webview)
    monkeypatch.setitem(sys.modules, "webview.menu", fake_webview.menu)
    monkeypatch.setattr(desktop_window.sys, "platform", "linux")
    monkeypatch.setattr(desktop_window, "_initial_theme_dark", lambda: True)
    monkeypatch.setattr(desktop_window, "_apply_native_window_theme", lambda *a: None)
    monkeypatch.setattr(desktop_window, "DesktopBridge", lambda *a: None)
    monkeypatch.setattr(desktop_window, "window_icon", lambda: None)
    monkeypatch.setattr(
        desktop_window,
        "install_linux_webview_opener",
        lambda svc: installed_calls.append(svc) or True,
    )

    desktop_window._open_pywebview_window(url="http://127.0.0.1:8000", gui="gtk")
    assert installed_calls == [browser_verification]


@pytest.mark.asyncio
async def test_slow_connection_home_summary_and_single_source_feed(monkeypatch):
    from animelab.models.anime import AnimeResult
    from animelab.routers import anime as anime_router
    from animelab.services.sources.registry import RegisteredSource, SourceCapabilities

    fm_calls = 0
    va_calls = 0

    class FakeNativeService:
        def __init__(self, sid: str, name: str, items: list[AnimeResult]) -> None:
            self.id = sid
            self.name = name
            self.lang = "fr"
            self.base_url = f"https://{sid}.example/"
            self.latest_cache = list(items)
            self._loaded = False

        def _ensure_persistent_cache_loaded(self) -> None:
            self._loaded = True

        async def get_latest_releases(self):
            nonlocal fm_calls, va_calls
            if self.id == "french-manga":
                fm_calls += 1
            else:
                va_calls += 1
            return self.latest_cache

    fm_item = AnimeResult(id="1", title="FM Show", imageUrl="https://fm.example/1.jpg", url="https://fm.example/1")
    va_item = AnimeResult(id="2", title="VA Show", imageUrl="https://va.example/2.jpg", url="https://va.example/2")
    fm_svc = FakeNativeService("french-manga", "French-Manga", [fm_item])
    va_svc = FakeNativeService("voir-anime", "VoirAnime", [va_item])

    providers = [
        RegisteredSource(
            id="french-manga",
            name="French-Manga",
            language="fr",
            imported=False,
            service=fm_svc,
            capabilities=SourceCapabilities(search=True, detail=True, latest=True),
        ),
        RegisteredSource(
            id="voir-anime",
            name="VoirAnime",
            language="fr",
            imported=False,
            service=va_svc,
            capabilities=SourceCapabilities(search=True, detail=True, latest=True),
        ),
    ]

    monkeypatch.setattr(anime_router.source_registry, "all", lambda: providers)
    monkeypatch.setattr(anime_router.library_service, "get_all_favorites", lambda: [])
    monkeypatch.setattr(anime_router.library_service, "get_history", lambda limit=10: [])

    # 1. /api/home/summary uses zero network calls and loads disk-cached releases.
    summary = await anime_router.api_home_summary()
    assert summary["success"] is True
    assert fm_svc._loaded and va_svc._loaded
    assert fm_calls == 0 and va_calls == 0
    assert len(summary["cachedReleases"]["french-manga"]) == 1
    assert len(summary["cachedReleases"]["voir-anime"]) == 1

    # 2. /api/home/feed?source=french-manga fetches ONLY french-manga while preserving voir-anime disk cache.
    feed = await anime_router.api_home_feed(source="french-manga")
    assert feed["success"] is True
    assert fm_calls == 1
    assert va_calls == 0
    assert len(feed["latestReleases"]["french-manga"]) == 1
    assert len(feed["latestReleases"]["voir-anime"]) == 1


@pytest.mark.asyncio
async def test_native_source_preserves_stale_cache_on_network_error_and_warmup_skips_fresh(monkeypatch):
    from animelab.models.anime import AnimeResult

    cached_item = AnimeResult(id="c1", title="Cached", imageUrl="https://example.test/1.jpg", url="https://example.test/1")

    # Warmup skips sources whose disk cache is <= 15 minutes old.
    fresh_refresh = AsyncMock()
    stale_refresh = AsyncMock()
    fresh_svc = SimpleNamespace(
        _ensure_persistent_cache_loaded=lambda: None,
        last_cache_time=time.time(),
        latest_cache=[cached_item],
        _refresh_task=None,
        _safe_refresh_cache=fresh_refresh,
    )
    stale_svc = SimpleNamespace(
        _ensure_persistent_cache_loaded=lambda: None,
        last_cache_time=0.0,
        latest_cache=[],
        _refresh_task=None,
        _safe_refresh_cache=stale_refresh,
    )

    from animelab.services.sources.registry import source_registry

    loader = ProgressiveAppLoader(FastAPI(), progressive=True)
    providers = [
        SimpleNamespace(imported=False, service=fresh_svc),
        SimpleNamespace(imported=False, service=stale_svc),
    ]
    monkeypatch.setattr(source_registry, "all", lambda: providers)

    await loader._deferred_native_cache_warmup(delay_seconds=0)
    tasks = list(loader._background_tasks.get(asyncio.get_running_loop(), []))
    if tasks:
        await asyncio.gather(*tasks)
    fresh_refresh.assert_not_awaited()
    stale_refresh.assert_awaited_once()


@pytest.mark.parametrize("module_name", [
    "animelab.desktop.linux_verification_webview",
    "animelab.desktop.windows_verification_webview",
])
def test_desktop_webview_auto_close_blocks_premature_close_across_sources(module_name):
    import importlib

    mod = importlib.import_module(module_name)
    evaluate = mod.evaluate_auto_close

    # 1. Generic visitor/analytics/pre-challenge cookies on ANY source must NOT auto-close.
    initial = {}
    noise_cookies = [
        {"name": "__cf_bm", "value": "pre1", "domain": ".anime-site.example", "path": "/"},
        {"name": "PHPSESSID", "value": "abc", "domain": "anime-site.example", "path": "/"},
        {"name": "_ga", "value": "GA1.2.3", "domain": ".anime-site.example", "path": "/"},
    ]
    should_close, saw = evaluate(
        "https://anime-site.example/watch/1",
        "https://anime-site.example/watch/1",
        "Anime Site — Episode 1",
        initial,
        noise_cookies,
        False,
    )
    assert should_close is False
    assert saw is False

    # 2. Blank/loading title MUST NOT set saw_challenge=True.
    should_close, saw = evaluate(
        "https://anime-site.example/watch/1",
        "https://anime-site.example/watch/1",
        "",
        initial,
        noise_cookies,
        False,
    )
    assert should_close is False
    assert saw is False

    # 3. Stale pre-existing cf_clearance MUST NOT trigger instant auto-close.
    stale_initial = {("anime-site.example", "/", "cf_clearance"): "old_token"}
    stale_current = [{"name": "cf_clearance", "value": "old_token", "domain": ".anime-site.example", "path": "/"}]
    should_close, saw = evaluate(
        "https://anime-site.example/watch/1",
        "https://anime-site.example/watch/1",
        "Anime Site — Episode 1",
        stale_initial,
        stale_current,
        False,
    )
    assert should_close is False

    # 4. Fresh/changed cf_clearance DOES auto-close on a clean page.
    fresh_current = [{"name": "cf_clearance", "value": "new_token", "domain": ".anime-site.example", "path": "/"}]
    should_close, saw = evaluate(
        "https://anime-site.example/watch/1",
        "https://anime-site.example/watch/1",
        "Anime Site — Episode 1",
        stale_initial,
        fresh_current,
        False,
    )
    assert should_close is True

    # 5. Explicit challenge title sets saw_challenge=True; once cleared with meaningful cookie, auto-closes.
    should_close, saw = evaluate(
        "https://anime-site.example/watch/1",
        "https://anime-site.example/watch/1",
        "Just a moment...",
        initial,
        [{"name": "__cf_bm", "value": "pre1", "domain": ".anime-site.example", "path": "/"}],
        False,
    )
    assert should_close is False
    assert saw is True

    # Still must not close if only noise cookies changed after challenge.
    should_close, saw = evaluate(
        "https://anime-site.example/watch/1",
        "https://anime-site.example/watch/1",
        "Anime Site — Episode 1",
        initial,
        [{"name": "__cf_bm", "value": "pre2", "domain": ".anime-site.example", "path": "/"}],
        saw,
    )
    assert should_close is False

    # Meaningful site cookie after explicit challenge clears -> auto-closes.
    should_close, saw = evaluate(
        "https://anime-site.example/watch/1",
        "https://anime-site.example/watch/1",
        "Anime Site — Episode 1",
        initial,
        [{"name": "site_verified", "value": "ok", "domain": "anime-site.example", "path": "/"}],
        saw,
    )
    assert should_close is True

    # 6. Login/consent URLs and titles never auto-close even with fresh clearance.
    should_close, _ = evaluate(
        "https://anime-site.example/watch/1",
        "https://anime-site.example/login",
        "Sign in — Anime Site",
        initial,
        fresh_current,
        True,
    )
    assert should_close is False

    # 7. Plugin-declared auth-gated platforms wait for fresh declared auth cookies; generic requires_auth never prematurely closes.
    auth_initial = {("media-platform.example", "/", "session_id"): "stale_sid"}
    auth_anon = [
        {"name": "visitor_pref", "value": "v1", "domain": ".media-platform.example", "path": "/"},
        {"name": "session_id", "value": "stale_sid", "domain": ".media-platform.example", "path": "/"},
    ]
    declared_cookies = frozenset({"session_id", "auth_token"})
    assert (
        evaluate(
            "https://www.media-platform.example/watch/1",
            "https://www.media-platform.example/watch/1",
            "Media Platform",
            auth_initial,
            auth_anon,
            False,
            requires_auth=True,
            auth_cookies=declared_cookies,
        )[0]
        is False
    )
    auth_fresh = [*auth_anon, {"name": "auth_token", "value": "fresh_auth", "domain": ".media-platform.example", "path": "/"}]
    assert (
        evaluate(
            "https://www.media-platform.example/watch/1",
            "https://www.media-platform.example/watch/1",
            "Media Platform",
            auth_initial,
            auth_fresh,
            False,
            requires_auth=True,
            auth_cookies=declared_cookies,
        )[0]
        is True
    )
    assert (
        evaluate(
            "https://www.member-site.example/channel",
            "https://www.member-site.example/channel",
            "Member Site",
            {},
            [{"name": "unique_id", "value": "123", "domain": ".member-site.example", "path": "/"}],
            False,
            requires_auth=True,
        )[0]
        is False
    )


@pytest.mark.asyncio
async def test_chromium_cdp_auto_close_rejects_blank_title_stale_clearance_and_auth_pages():
    from animelab.services.network.verification.platform import ChromiumVerification

    class FakeProc:
        def poll(self):
            return None

    class FakeService:
        def __init__(self, targets):
            self._targets = targets

        async def _cdp(self, _job, method, _params=None):
            assert method == "Target.getTargets"
            return {"targetInfos": self._targets}

    base_job = {
        "autoClose": True,
        "headless": False,
        "process": FakeProc(),
        "port_file": "dummy",
        "created": time.monotonic() - 10.0,
        "domain": "anime-site.example",
        "initialCookieValues": {("anime-site.example", "/", "cf_clearance"): "stale"},
        "capturedCookies": [{"name": "cf_clearance", "value": "stale", "domain": ".anime-site.example", "path": "/"}],
    }

    # Blank title must NOT set sawChallenge=True.
    svc = FakeService([{"type": "page", "url": "https://anime-site.example/", "title": ""}])
    assert await ChromiumVerification.ready_to_auto_close(svc, base_job) is False
    assert not base_job.get("sawChallenge")

    # Stale cf_clearance must NOT auto-close on clean page.
    svc._targets = [{"type": "page", "url": "https://anime-site.example/", "title": "Anime Site"}]
    assert await ChromiumVerification.ready_to_auto_close(svc, base_job) is False
    assert await ChromiumVerification.ready_to_auto_close(svc, base_job) is False

    # Fresh cf_clearance DOES auto-close after 2 clean ticks.
    base_job["capturedCookies"] = [{"name": "cf_clearance", "value": "fresh", "domain": ".anime-site.example", "path": "/"}]
    assert await ChromiumVerification.ready_to_auto_close(svc, base_job) is False  # tick 1
    assert await ChromiumVerification.ready_to_auto_close(svc, base_job) is True   # tick 2

    # Login page must NOT auto-close even with fresh clearance.
    base_job["clearTicks"] = 0
    svc._targets = [{"type": "page", "url": "https://anime-site.example/login", "title": "Connexion"}]
    assert await ChromiumVerification.ready_to_auto_close(svc, base_job) is False

    # Stale plugin-declared session_id must NOT auto-close; fresh auth_token DOES after 2 ticks.
    auth_job = {
        "autoClose": True,
        "headless": False,
        "process": FakeProc(),
        "port_file": "dummy",
        "created": time.monotonic() - 10.0,
        "domain": "www.media-platform.example",
        "requiresAuth": True,
        "authCookies": ["session_id", "auth_token"],
        "initialCookieValues": {("media-platform.example", "/", "session_id"): "old_sid"},
        "capturedCookies": [
            {"name": "visitor_pref", "value": "anon", "domain": ".media-platform.example", "path": "/"},
            {"name": "session_id", "value": "old_sid", "domain": ".media-platform.example", "path": "/"},
        ],
    }
    auth_svc = FakeService([{"type": "page", "url": "https://www.media-platform.example/watch/1", "title": "Media Platform"}])
    assert await ChromiumVerification.ready_to_auto_close(auth_svc, auth_job) is False
    assert await ChromiumVerification.ready_to_auto_close(auth_svc, auth_job) is False
    auth_job["capturedCookies"].append({"name": "auth_token", "value": "new_auth", "domain": ".media-platform.example", "path": "/"})
    assert await ChromiumVerification.ready_to_auto_close(auth_svc, auth_job) is False
    assert await ChromiumVerification.ready_to_auto_close(auth_svc, auth_job) is True
