import importlib
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from curl_cffi.requests import Cookies
import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from animelab.db.database import Base
from animelab.models.download_task import DownloadStatus, DownloadTask, DownloadTaskEntity
from animelab.services.extensions.aniyomi.container import AniyomiContainerSource
from animelab.services.extensions.aniyomi.dex_parser import SourceRecipe
from animelab.services.network.verification.browser import BrowserVerificationService
from animelab.services.downloads.manager import DownloadManagerService
from animelab.services.media.contracts import ResolvedMedia
from animelab.services.extensions.recipes.plans import compile_operations
from animelab.services.extensions.recipes.runtime import _hanime_handshake_decrypt, _hanime_handshake_encrypt
from animelab.services.network.http import SourceHTTPService, VerificationRequired
from animelab.services.sources.resolvers import resolve_imported


class _FakeSession:
    def __init__(self, handler, **options):
        self.handler = handler
        self.options = options
        self.cookies = Cookies()
        self.closed = False

    def request(self, method, url, **kwargs):
        return self.handler(self, method, url, kwargs)

    def close(self):
        self.closed = True


class _OkRaw:
    def __init__(self, url, status=200, headers=None, content=b"{}"):
        self.url = url
        self.status_code = status
        self.headers = httpx.Headers(headers or {})
        self.content = content

    def close(self):
        pass


def _make_memory_db(monkeypatch):
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    lib_mod = importlib.import_module("animelab.services.library.service")
    dm_mod = importlib.import_module("animelab.services.downloads.manager")
    monkeypatch.setattr(lib_mod, "SessionLocal", factory)
    return lib_mod.library_service, dm_mod, factory


def test_library_save_task_persists_verification_url_on_update(monkeypatch):
    lib, _, factory = _make_memory_db(monkeypatch)
    task = DownloadTask(
        id="hanime-update-1",
        animeName="Test Hanime",
        fileName="Test Hanime - Episode 1 [EN].mp4",
        fileUrl="https://hanime.tv/videos/hentai/test-hanime",
        downloadPageUrl="https://hanime.tv/videos/hentai/test-hanime",
        status=DownloadStatus.DOWNLOADING,
    )
    lib.save_task(task)

    task.status = DownloadStatus.VERIFICATION_REQUIRED
    task.verificationUrl = "https://hanime.tv/videos/hentai/test-hanime"
    task.error = "Vérification nécessaire pour hanime.tv"
    lib.save_task(task)

    with factory() as db:
        row = db.query(DownloadTaskEntity).filter(DownloadTaskEntity.id == task.id).first()
        assert row is not None
        assert row.status == DownloadStatus.VERIFICATION_REQUIRED.value
        assert row.verificationUrl == "https://hanime.tv/videos/hentai/test-hanime"


def test_init_from_db_heals_missing_verification_url_and_resumes_subdomain(monkeypatch, tmp_path):
    lib, dm_mod, factory = _make_memory_db(monkeypatch)
    with factory() as db:
        db.add(
            DownloadTaskEntity(
                id="hanime-stuck-1",
                animeName="Ane wa Yanmama",
                fileName="Ane wa Yanmama - Episode 1 [EN].mp4",
                fileUrl="https://hanime.tv/videos/hentai/ane-wa-yanmama",
                downloadPageUrl="https://hanime.tv/videos/hentai/ane-wa-yanmama",
                animeUrl="https://hanime.tv/videos/hentai/ane-wa-yanmama",
                status=DownloadStatus.VERIFICATION_REQUIRED.value,
                verificationUrl=None,
                error="Vérification nécessaire pour hanime.tv",
                source="eu.kanade.tachiyomi.animeextension.en.hanime",
            )
        )
        db.commit()

    transport = SourceHTTPService(storage=tmp_path / "sessions")
    monkeypatch.setattr(dm_mod, "source_http", transport)

    manager = DownloadManagerService()
    monkeypatch.setattr(manager, "_load_preferences", lambda: None)
    monkeypatch.setattr(manager, "_trigger_process_queue", lambda: None)
    manager.init_from_db()

    restored = manager.tasks["hanime-stuck-1"]
    assert restored.verificationUrl == "https://hanime.tv/videos/hentai/ane-wa-yanmama"
    assert transport.state("https://hanime.tv").blocked_url == "https://hanime.tv/videos/hentai/ane-wa-yanmama"

    # Also keep an auth.hanime.tv task blocked and queued for resume when hanime.tv is verified.
    sub_task = DownloadTask(
        id="hanime-sub-1",
        status=DownloadStatus.VERIFICATION_REQUIRED,
        verificationUrl="https://auth.hanime.tv/api/v11/handshake",
        downloadPageUrl="https://hanime.tv/videos/hentai/ane-wa-yanmama",
    )
    transport.state("https://auth.hanime.tv").blocked_url = sub_task.verificationUrl
    manager.tasks[sub_task.id] = sub_task

    assert manager.resume_verified_domain("hanime.tv") == 0

    transport.state("https://hanime.tv").blocked_url = None
    transport.state("https://auth.hanime.tv").blocked_url = None
    resumed = manager.resume_verified_domain("hanime.tv")
    assert resumed == 2
    assert restored.status == DownloadStatus.PENDING and restored.verificationUrl is None
    assert sub_task.status == DownloadStatus.PENDING and sub_task.verificationUrl is None


def test_source_http_inherits_parent_dot_cookies_and_ua_on_subdomain(tmp_path):
    seen = []

    def handler(session, method, url, kwargs):
        jar_cookies = {c.name: c.value for c in session.cookies.jar}
        seen.append((url, kwargs["headers"]["user-agent"], jar_cookies))
        return _OkRaw(url)

    service = SourceHTTPService(
        storage=tmp_path / "sessions",
        session_factory=lambda **opts: _FakeSession(handler, **opts),
    )
    service.adopt_browser_identity("https://hanime.tv", "Verified Hanime Browser UA")
    parent_state = service.state("https://hanime.tv")
    parent_state.cookies.set_cookie(service.cookie(".hanime.tv", "cf_clearance", "clear123"))
    parent_state.cookies.set_cookie(service.cookie("hanime.tv", "host_only", "no_inherit"))
    service._save(parent_state)

    # Child subdomain inherits .hanime.tv dot cookie and parent UA, but not host-only cookie.
    service.request("POST", "https://auth.hanime.tv/api/v11/handshake")
    assert len(seen) == 1
    assert seen[0][1] == "Verified Hanime Browser UA"
    assert seen[0][2].get("cf_clearance") == "clear123"
    assert "host_only" not in seen[0][2]
    # Unchanged parent cookie should not be duplicated into auth.hanime.tv own jar.
    assert not [c for c in service.state("https://auth.hanime.tv").cookies if c.name == "cf_clearance"]

    # Sibling unrelated domain does not inherit anything.
    service.request("GET", "https://other.example/test")
    assert seen[-1][1] != "Verified Hanime Browser UA"
    assert "cf_clearance" not in seen[-1][2]

    # Explicit subdomain UA still wins over parent UA.
    service.adopt_browser_identity("https://auth.hanime.tv", "Explicit Sub UA")
    service.request("POST", "https://auth.hanime.tv/api/v11/handshake")
    assert seen[-1][1] == "Explicit Sub UA"


@pytest.mark.asyncio
async def test_browser_verification_complete_unblocks_subdomains(tmp_path):
    from animelab.core.browser_settings import VerificationSettings

    transport = SourceHTTPService(storage=tmp_path / "sessions")
    service = BrowserVerificationService(transport, VerificationSettings(tmp_path / "browser.json"))
    parent = transport.state("https://hanime.tv")
    sub = transport.state("https://auth.hanime.tv")
    other = transport.state("https://other.example")
    parent.blocked_url = "https://hanime.tv/videos/hentai/test"
    sub.blocked_url = "https://auth.hanime.tv/api/v11/handshake"
    other.blocked_url = "https://other.example/watch"

    mechanism = SimpleNamespace(
        cookies=AsyncMock(return_value=[]),
        push=AsyncMock(),
        close=AsyncMock(),
    )
    service.mechanisms["browser"] = mechanism
    service.jobs["job-hanime"] = {
        "id": "job-hanime",
        "domain": "hanime.tv",
        "url": "https://hanime.tv/videos/hentai/test",
        "mode": "browser",
        "created": 1e12,
        "browserCookies": {},
        "engineCookies": {},
        "routeProxy": parent.proxy,
        "routeGeneration": parent.generation,
    }

    res = await service.complete("job-hanime")
    assert res["success"] is True
    assert parent.blocked_url is None
    assert sub.blocked_url is None
    assert other.blocked_url == "https://other.example/watch"


def test_compile_operations_upgrades_legacy_hanime_recipe():
    legacy = SourceRecipe(
        pkg="eu.kanade.tachiyomi.animeextension.en.hanime",
        name="hanime.tv",
        base_url="https://hanime.tv",
        runtime={
            "catalogue": {"url": "https://guest.freeanimehentai.net/api/v11/search_hvs", "kind": "flat"},
            "players": {"url": "{base}/api/v8/video?id={slug}", "response": "streams"},
        },
    )
    compile_operations(legacy)
    assert legacy.runtime["players"]["response"] == "hanime_handshake"
    assert legacy.runtime["players"]["url"] == "https://auth.hanime.tv/api/v11/handshake"
    assert legacy.runtime["players"]["headers"]["Referer"] == "https://player.hanime.tv/"


@pytest.mark.asyncio
async def test_hanime_handshake_normalizes_challenge_and_forwards_headers_to_resolved_media(tmp_path):
    recipe = SourceRecipe(
        pkg="eu.kanade.tachiyomi.animeextension.en.hanime",
        name="hanime.tv",
        base_url="https://hanime.tv",
    )
    container = AniyomiContainerSource(recipe)

    # 1. Challenge raised on auth.hanime.tv handshake normalizes VerificationRequired to video HTML page
    def blocked_handshake(method, url, **kwargs):
        if "handshake" in url:
            raise VerificationRequired(url)
        return _OkRaw(url)

    with patch("animelab.services.extensions.recipes.runtime.source_http.request", side_effect=blocked_handshake):
        with pytest.raises(VerificationRequired) as exc_info:
            await container.get_episode_sources("https://hanime.tv/videos/hentai/ane-wa-yanmama-junyuu-chuu-1")
    assert exc_info.value.url == "https://hanime.tv/videos/hentai/ane-wa-yanmama-junyuu-chuu-1"

    # 2. Successful handshake yields HLS stream + Referer/Origin forwarded through resolve_imported -> ResolvedMedia
    enc = _hanime_handshake_encrypt({
        "sources": [{"kind": "normal", "height": 1080, "src": "https://cdn.example/video_token_no_ext", "type": "application/x-mpegURL"}]
    })

    def ok_handshake(method, url, **kwargs):
        if method == "POST":
            payload = _hanime_handshake_decrypt(json.loads(kwargs["content"])["token"])
            assert payload["slug"] == "ane-wa-yanmama-junyuu-chuu-1"
            return _OkRaw(url, status=200, headers={"x-token": enc})
        return _OkRaw(url, status=200)

    class _ManagerStub:
        async def resolve_imported_video_stream(self, url, referer=None, preferred_quality=None, source_info=None):
            return await DownloadManagerService.resolve_imported_video_stream(
                self, url, referer=referer, preferred_quality=preferred_quality, source_info=source_info
            )

        def get_headers_for_url(self, url, server_type="imported"):
            return {"User-Agent": "TestUA"}

        async def estimate_hls_size(self, url, headers=None, server_type="imported"):
            assert headers is not None
            assert headers.get("Referer") == "https://player.hanime.tv/"
            assert headers.get("Origin") == "https://player.hanime.tv"
            return 123456

        def _update_resolved_subtitles(self, task, subtitles, target_url):
            pass

    task = DownloadTask(
        id="resolve-hanime-1",
        fileUrl="https://hanime.tv/videos/hentai/ane-wa-yanmama-junyuu-chuu-1",
        source="eu.kanade.tachiyomi.animeextension.en.hanime",
        savePath=str(tmp_path / "ep1.mp4"),
    )
    stub = _ManagerStub()
    with patch("animelab.services.extensions.recipes.runtime.source_http.request", side_effect=ok_handshake):
        with patch("animelab.services.extensions.service.extension_service.get_container_source_by_id", return_value=container):
            direct, server, _ = await resolve_imported(stub, task, task.fileUrl, skip_local=False)

    assert direct == "https://cdn.example/video_token_no_ext"
    assert server == "direct"
    info = json.loads(task.mediaJson)
    assert info.get("format") == "hls"
    info.update(videoUrl=direct, subtitles=json.loads(task.subtitlesJson), headers=task.requestHeaders)
    media = ResolvedMedia.from_info(info, task.fileUrl)
    assert media.protocol == "hls"
    assert media.headers.get("Referer") == "https://player.hanime.tv/"
    assert media.headers.get("Origin") == "https://player.hanime.tv"


def test_batch_download_accepts_api_marker_recipe_selectors(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from animelab.routers import download as download_router
    from animelab.services.extensions.service import extension_service

    api_recipe = SourceRecipe(
        pkg="eu.kanade.tachiyomi.animeextension.en.hanime",
        name="hanime.tv",
        base_url="https://hanime.tv",
        popular_selector="api:hanime",
        search_selector="api:hanime",
        latest_selector="api:hanime",
    )
    container = AniyomiContainerSource(api_recipe)
    captured = {}

    def fake_batch(anime_name, episodes, source="french-manga"):
        captured["anime_name"] = anime_name
        captured["episodes"] = episodes
        captured["source"] = source
        return [SimpleNamespace(id="batch-1")]

    monkeypatch.setattr(extension_service, "get_container_source_by_id", lambda sid: container)
    monkeypatch.setattr(extension_service, "get_visible_extensions", lambda: [])
    monkeypatch.setattr(download_router.download_manager, "start_batch_download", fake_batch)

    app = FastAPI()
    app.include_router(download_router.router)

    with TestClient(app) as client:
        resp = client.post(
            "/api/download/batch",
            json={
                "animeName": "Ane wa Yanmama",
                "source": "eu.kanade.tachiyomi.animeextension.en.hanime",
                "episodes": [{"number": 1, "url": "https://hanime.tv/videos/hentai/ane-wa-yanmama-junyuu-chuu-1"}],
            },
        )
    assert resp.status_code == 200, resp.text
    assert resp.json()["success"] is True
    assert resp.json()["count"] == 1
    assert captured["source"] == "eu.kanade.tachiyomi.animeextension.en.hanime"


def test_android_verification_window_scopes_new_clearance_cookie_to_parent_dot_domain(tmp_path):
    from android_runtime import VerificationWindow
    from animelab.services.network.verification.cookies import merge

    seen = []

    def handler(session, method, url, kwargs):
        seen.append({c.name: c.value for c in session.cookies.jar})
        return _OkRaw(url)

    bridge = SimpleNamespace(
        userAgent=lambda: "Android WebView UA",
        setCookies=lambda *args: None,
        open=lambda *args: None,
        cookies=lambda url: "cf_clearance=android_clear_xyz",
        close=lambda url: None,
    )
    target_url = "https://hanime.tv/videos/hentai/demo"
    VerificationWindow.seed_cookies(target_url, [], bridge)
    window = VerificationWindow(target_url, bridge)
    records = window.get_cookie_records()
    assert len(records) == 1
    assert records[0]["name"] == "cf_clearance"
    assert records[0]["domain"] == ".hanime.tv"
    assert records[0]["path"] == "/"

    service = SourceHTTPService(
        storage=tmp_path / "sessions",
        session_factory=lambda **opts: _FakeSession(handler, **opts),
    )
    state = service.state(target_url)
    merge(service, target_url, records, {}, {}, (state.proxy, state.generation), visible_only=True)

    service.request("POST", "https://auth.hanime.tv/api/v11/handshake")
    assert len(seen) == 1
    assert seen[0].get("cf_clearance") == "android_clear_xyz"
