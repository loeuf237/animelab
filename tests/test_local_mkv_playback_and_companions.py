"""Regression tests for native MKV multi-audio/subtitles, companion auto-install,
Core edition source settings, and YouTube verification auto-close guard."""
from __future__ import annotations

import io
import json
import shutil
import subprocess
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from animelab.core import config as app_config
from animelab.errors import install_error_handlers
from animelab.models.download_task import DownloadStatus, DownloadTask
from animelab.routers import media
from animelab.services.downloads.manager import download_manager
from animelab.services.network.verification.platform import ChromiumVerification
from animelab.services.sources.plugins.manager import NativePluginManager
from animelab.services.sources.settings import SourceSettingsService


def _make_dual_audio_dual_sub_mkv(tmp_path: Path) -> Path:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("ffmpeg not installed in test environment")

    sub_fr = tmp_path / "fr.srt"
    sub_en = tmp_path / "en.srt"
    sub_fr.write_text(
        "1\n00:00:00,000 --> 00:00:01,500\nBonjour le monde\n",
        encoding="utf-8",
    )
    sub_en.write_text(
        "1\n00:00:00,000 --> 00:00:01,500\nHello world\n",
        encoding="utf-8",
    )
    out_mkv = tmp_path / "Sample Dual Audio - Episode 1 [MULTI].mkv"
    cmd = [
        ffmpeg,
        "-y",
        "-f",
        "lavfi",
        "-i",
        "color=c=black:s=160x90:d=2:r=24",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=2",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=880:duration=2",
        "-i",
        str(sub_fr),
        "-i",
        str(sub_en),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-map",
        "2:a:0",
        "-map",
        "3:s:0",
        "-map",
        "4:s:0",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-c:s",
        "srt",
        "-metadata:s:a:0",
        "language=jpn",
        "-metadata:s:a:0",
        "title=Japonais (VO)",
        "-metadata:s:a:1",
        "language=fre",
        "-metadata:s:a:1",
        "title=Français (VF)",
        "-metadata:s:s:0",
        "language=fre",
        "-metadata:s:s:0",
        "title=Français (Complet)",
        "-metadata:s:s:1",
        "language=eng",
        "-metadata:s:s:1",
        "title=English",
        str(out_mkv),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert res.returncode == 0, f"ffmpeg failed: {res.stderr}"
    return out_mkv


def _make_plugin_zip(manifest: dict, code: str, filename: str = "source.py") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", json.dumps(manifest))
        zf.writestr(filename, code)
    return buf.getvalue()


def test_mkv_embedded_subtitles_and_multi_audio_streaming(tmp_path: Path, monkeypatch):
    mkv_path = _make_dual_audio_dual_sub_mkv(tmp_path)
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(app_config.settings, "CACHE_DIR", str(cache_dir))

    task = DownloadTask(
        id="mkv-task-1",
        animeName="Sample Dual Audio",
        animeUrl="https://example.test/sample-dual",
        episodeNumber=1,
        version="MULTI",
        source="demo",
        fileName=mkv_path.name,
        fileUrl="https://example.test/sample-dual/ep-1",
        savePath=str(mkv_path),
        status=DownloadStatus.COMPLETED,
    )
    monkeypatch.setattr(download_manager, "tasks", {"mkv-task-1": task})

    app = FastAPI()
    install_error_handlers(app)
    app.include_router(media.router)

    with TestClient(app) as client:
        # 1. Resolve stream must prioritize local disk and expose MKV tracks + embedded subtitles.
        resolved = client.get(
            "/api/media/stream/resolve",
            params={
                "animeName": "Sample Dual Audio",
                "episodeNumber": 1,
                "episodeUrl": "https://unreachable.invalid/ep-1",
                "animeUrl": "https://example.test/sample-dual",
                "version": "MULTI",
                "taskId": "mkv-task-1",
            },
        )
        assert resolved.status_code == 200
        payload = resolved.json()
        assert payload["isDownloaded"] is True
        assert payload["container"] == "mkv"
        assert payload["streamUrl"] == "/api/media/stream/mkv-task-1"
        assert len(payload["audioTracks"]) == 2
        assert payload["audioTracks"][0]["srclang"] in ("ja", "jpn")
        assert payload["audioTracks"][1]["srclang"] in ("fr", "fre", "fra")
        assert payload["audioTracks"][1]["src"] == "/api/media/stream/mkv-task-1?audioTrack=1"

        embedded_subs = [s for s in payload["subtitles"] if s.get("embedded")]
        assert len(embedded_subs) == 2
        assert embedded_subs[0]["srclang"] in ("fr", "fre", "fra")
        assert embedded_subs[0]["src"].startswith("/api/media/stream/mkv-task-1/embedded-subtitle/")

        # 2. /api/media/tracks/{task_id} returns identical MKV metadata.
        tracks_res = client.get("/api/media/tracks/mkv-task-1")
        assert tracks_res.status_code == 200
        tracks_data = tracks_res.json()
        assert tracks_data["container"] == "mkv"
        assert len(tracks_data["audioTracks"]) == 2
        assert len(tracks_data["subtitles"]) == 2

        # 3. Embedded subtitle extraction returns valid WebVTT with dialog text.
        vtt_res = client.get(embedded_subs[0]["src"])
        assert vtt_res.status_code == 200
        assert "text/vtt" in vtt_res.headers.get("content-type", "")
        assert "WEBVTT" in vtt_res.text
        assert "Bonjour le monde" in vtt_res.text

        # 4. Multi-audio track #1 remuxes to MP4 and supports HTTP Range requests.
        audio_res = client.get(
            "/api/media/stream/mkv-task-1?audioTrack=1",
            headers={"Range": "bytes=0-1023"},
        )
        assert audio_res.status_code == 206
        assert "video/mp4" in audio_res.headers.get("content-type", "")
        assert len(audio_res.content) == 1024


@pytest.mark.asyncio
async def test_companion_extractors_auto_installed_from_manifest(tmp_path: Path):
    mgr = NativePluginManager(plugins_dir=tmp_path / "plugins", catalog_dir=tmp_path / "empty")
    mgr._ensure_loaded()

    src_zip = _make_plugin_zip(
        {
            "id": "demo-va",
            "name": "DemoVA",
            "version": "1.3.0",
            "apiVersion": 1,
            "kind": "source",
            "format": "json",
            "entry": "recipe.json",
            "companions": ["comp-a", "comp-b"],
        },
        json.dumps(
            {
                "id": "demo-va",
                "name": "DemoVA",
                "base_url": "https://demo.example",
                "search_request_path": "/?s={query}",
                "search_selector": "article",
                "episode_list_selector": "a.ep",
            }
        ),
        filename="recipe.json",
    )
    ext_code = (
        "from animelab.sdk import ExtractorPlugin, ExtractorResult\n"
        "class Plugin(ExtractorPlugin):\n"
        "    async def extract(self, url, referer=None, preferred_quality=None):\n"
        "        return ExtractorResult(video_url=url)\n"
    )
    comp_a_zip = _make_plugin_zip(
        {
            "id": "comp-a",
            "name": "CompA",
            "version": "1.0.0",
            "apiVersion": 1,
            "kind": "extractor",
            "format": "python",
            "entry": "extractor.py",
            "domains": ["comp-a.example"],
        },
        ext_code,
        filename="extractor.py",
    )
    comp_b_zip = _make_plugin_zip(
        {
            "id": "comp-b",
            "name": "CompB",
            "version": "1.0.0",
            "apiVersion": 1,
            "kind": "extractor",
            "format": "python",
            "entry": "extractor.py",
            "domains": ["comp-b.example"],
        },
        ext_code,
        filename="extractor.py",
    )

    zips = {
        "https://repo.example/demo-va.zip": src_zip,
        "https://repo.example/comp-a.zip": comp_a_zip,
        "https://repo.example/comp-b.zip": comp_b_zip,
    }
    mgr._remote_index = {
        "demo-va": {
            "id": "demo-va",
            "kind": "source",
            "format": "json",
            "version": "1.3.0",
            "apiVersion": 1,
            "downloadUrl": "https://repo.example/demo-va.zip",
        },
        "comp-a": {
            "id": "comp-a",
            "kind": "extractor",
            "format": "python",
            "version": "1.0.0",
            "apiVersion": 1,
            "downloadUrl": "https://repo.example/comp-a.zip",
        },
        "comp-b": {
            "id": "comp-b",
            "kind": "extractor",
            "format": "python",
            "version": "1.0.0",
            "apiVersion": 1,
            "downloadUrl": "https://repo.example/comp-b.zip",
        },
    }
    mgr._save_index_cache()

    class FakeResp:
        def __init__(self, content: bytes):
            self.status_code = 200
            self.content = content

        def raise_for_status(self):
            return None

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url: str):
            return FakeResp(zips[url])

    with patch("httpx.AsyncClient", FakeClient):
        await mgr.install_from_repository("demo-va")

    assert (mgr.installed_dir / "demo-va" / "manifest.json").is_file()
    assert (mgr.installed_dir / "comp-a" / "manifest.json").is_file()
    assert (mgr.installed_dir / "comp-b" / "manifest.json").is_file()


def test_core_edition_exposes_manually_installed_source_settings(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("ANIMELAB_CORE_EDITION", "1")
    mgr = NativePluginManager(plugins_dir=tmp_path / "plugins", catalog_dir=tmp_path / "empty")
    src_dir = mgr.installed_dir / "custom-va"
    src_dir.mkdir(parents=True)
    (src_dir / "manifest.json").write_text(
        json.dumps(
            {
                "id": "custom-va",
                "name": "CustomVA",
                "version": "1.3.0",
                "apiVersion": 1,
                "kind": "source",
                "format": "json",
                "lang": "fr",
                "baseUrl": "https://custom-va.example",
                "supportedServers": ["myTV", "VOE"],
                "entry": "recipe.json",
            }
        ),
        encoding="utf-8",
    )
    (src_dir / "recipe.json").write_text(
        json.dumps(
            {
                "id": "custom-va",
                "name": "CustomVA",
                "base_url": "https://custom-va.example",
                "search_request_path": "/?s={query}",
                "search_selector": "article",
                "episode_list_selector": "a.ep",
            }
        ),
        encoding="utf-8",
    )
    mgr.reload()

    svc = SourceSettingsService(db_path=str(tmp_path / "core_settings.sqlite3"))
    with patch("animelab.services.sources.plugins.native_plugin_manager", mgr):
        entries = svc.get_all_sources_with_settings()
    assert len(entries) == 1
    assert entries[0]["id"] == "custom-va"
    assert entries[0]["name"] == "CustomVA"


@pytest.mark.asyncio
async def test_plugin_declared_auth_verification_waits_for_fresh_auth_cookies(tmp_path: Path):
    mgr = NativePluginManager(plugins_dir=tmp_path / "plugins", catalog_dir=tmp_path / "empty")
    src_dir = mgr.installed_dir / "auth-demo"
    src_dir.mkdir(parents=True)
    (src_dir / "manifest.json").write_text(
        json.dumps(
            {
                "id": "auth-demo",
                "name": "AuthDemo",
                "version": "1.0.0",
                "apiVersion": 1,
                "kind": "source",
                "format": "json",
                "baseUrl": "https://www.media-platform.example",
                "domains": ["media-platform.example", "www.media-platform.example"],
                "requiresAuthVerification": True,
                "verificationAuthCookies": ["auth_session", "auth_token"],
                "entry": "recipe.json",
            }
        ),
        encoding="utf-8",
    )
    (src_dir / "recipe.json").write_text(
        json.dumps(
            {
                "id": "auth-demo",
                "name": "AuthDemo",
                "base_url": "https://www.media-platform.example",
                "search_request_path": "/?s={query}",
                "search_selector": "article",
                "episode_list_selector": "a.ep",
            }
        ),
        encoding="utf-8",
    )
    mgr.reload()
    req_auth, cookies = mgr.get_verification_auth_hints("www.media-platform.example")
    assert req_auth is True
    assert set(cookies) == {"auth_session", "auth_token"}

    fake_proc = SimpleNamespace(poll=lambda: None)
    fake_service = SimpleNamespace(
        _cdp=AsyncMock(
            return_value={
                "targetInfos": [
                    {
                        "type": "page",
                        "url": "https://www.media-platform.example/watch/123",
                        "title": "Media Platform",
                    }
                ]
            }
        )
    )
    anon_cookies = [
        {"name": "visitor_id", "value": "abc", "domain": ".media-platform.example"},
        {"name": "PREF", "value": "tz=UTC", "domain": ".media-platform.example"},
    ]
    job = {
        "autoClose": True,
        "headless": False,
        "process": fake_proc,
        "port_file": "/tmp/fake-port",
        "created": time.monotonic() - 10.0,
        "domain": "media-platform.example",
        "requiresAuth": req_auth,
        "authCookies": list(cookies),
        "capturedCookies": anon_cookies,
        "initialCookieValues": {},
        "clearTicks": 0,
    }
    # Anonymous cookies must NEVER trigger auto-close.
    assert await ChromiumVerification.ready_to_auto_close(fake_service, job) is False
    assert await ChromiumVerification.ready_to_auto_close(fake_service, job) is False

    # Once a plugin-declared auth cookie arrives, auto-close triggers after 2 clear ticks.
    job["capturedCookies"] = anon_cookies + [
        {"name": "auth_token", "value": "fresh-session-token", "domain": ".media-platform.example"}
    ]
    assert await ChromiumVerification.ready_to_auto_close(fake_service, job) is False
    assert await ChromiumVerification.ready_to_auto_close(fake_service, job) is True


@pytest.mark.asyncio
async def test_android_persistent_webview_never_pushes_back_and_mirrors_cookies_to_apex(tmp_path):
    """Android CookieManager must never receive destructive pushbacks mid-login, and new cookies
    must default to path='/' + .apex domain and mirror to apex on completion."""
    from android_runtime import VerificationWindow
    from animelab.core.browser_settings import VerificationSettings
    from animelab.services.network.http import SourceHTTPService
    from animelab.services.network.verification.browser import BrowserVerificationService

    transport = SourceHTTPService(storage=tmp_path / "sessions")
    try:
        target_url = "https://www.videos.example/watch?v=demo123"
        sub_state = transport.state(target_url)
        sub_state.blocked_url = target_url
        apex_state = transport.state("https://videos.example/")
        apex_state.blocked_url = "https://videos.example/api"

        push_calls: list = []
        bridge = SimpleNamespace(
            userAgent=lambda: "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 Chrome/131.0.0.0 Mobile Safari/537.36",
            setCookies=lambda url, data: push_calls.append((url, data)),
            open=lambda *args: None,
            cookies=lambda url: "SAPISID=fresh-token; __Host-GAPS=host-only; SID=sid-val",
            close=lambda url: None,
            isOpen=lambda url: True,
        )

        win = VerificationWindow(target_url, bridge, auto_close=True, requires_auth=True, auth_cookies=["SAPISID"])
        records = win.get_cookie_records()
        by_name = {r["name"]: r for r in records}
        assert by_name["SAPISID"]["path"] == "/"
        assert by_name["SAPISID"]["domain"] == ".videos.example"
        assert by_name["__Host-GAPS"]["domain"] == "www.videos.example"
        assert by_name["__Host-GAPS"]["path"] == "/"

        service = BrowserVerificationService(transport, VerificationSettings(tmp_path / "browser.json"))
        job = {
            "id": "android-auth-1",
            "domain": "www.videos.example",
            "url": target_url,
            "mode": "webview",
            "created": time.monotonic(),
            "routeProxy": sub_state.proxy,
            "routeGeneration": sub_state.generation,
            "browserCookies": {},
            "engineCookies": {},
            "window": win,
        }
        service.jobs[job["id"]] = job

        await service.synchronize(job)
        assert push_calls == []

        res = await service.complete(job["id"])
        assert res["success"] is True
        assert sub_state.blocked_url is None
        assert apex_state.blocked_url is None
        apex_names = {c.name for c in apex_state.cookies}
        assert "SAPISID" in apex_names
        assert "SID" in apex_names
        for c in apex_state.cookies:
            if c.name in ("SAPISID", "SID"):
                assert c.path == "/"
    finally:
        transport.close()


def test_android_saf_exported_mkv_probes_tracks_subtitles_and_remuxes_audio(tmp_path, monkeypatch):
    """On Android after export, private savePath is removed and only content:// export URI remains.
    Track probing, embedded subtitle extraction, and audio-track remuxing must work via SAF URI."""
    import json as _json
    from animelab.core import platform_events
    from animelab.models.download_task import DownloadStatus, DownloadTask
    from animelab.routers import media as media_router

    saf_uri = "content://media/external/downloads/999"
    task = DownloadTask(
        id="android-saf-mkv-1",
        animeName="Frieren",
        episodeNumber=1,
        version="MULTI",
        fileName="Frieren - Episode 1 [MULTI].mkv",
        savePath=str(tmp_path / "deleted-private-copy.mkv"),
        exportUrisJson=_json.dumps([saf_uri]),
        status=DownloadStatus.COMPLETED,
    )

    monkeypatch.setattr(media_router, "_resolve_local_media_record", lambda tid: task if tid == task.id else None)
    monkeypatch.setattr(platform_events, "exported_copy_size_handler", lambda uri: 12345678 if uri == saf_uri else None)
    monkeypatch.setattr(platform_events, "exported_copy_exists_handler", lambda uri: uri == saf_uri)
    monkeypatch.setattr(platform_events, "read_exported_copy_handler", lambda uri, off, length: b"MKVDATA")

    ffprobe_json = _json.dumps({
        "format": {"format_name": "matroska,webm"},
        "streams": [
            {"index": 0, "codec_type": "video", "codec_name": "h264"},
            {"index": 1, "codec_type": "audio", "codec_name": "aac", "channels": 2,
             "tags": {"language": "jpn", "title": "Japonais"}, "disposition": {"default": 1}},
            {"index": 2, "codec_type": "audio", "codec_name": "aac", "channels": 2,
             "tags": {"language": "fra", "title": "Français"}, "disposition": {"default": 0}},
            {"index": 3, "codec_type": "subtitle", "codec_name": "ass",
             "tags": {"language": "fra", "title": "Français Complet"}, "disposition": {"default": 1}},
        ],
    })

    def fake_run(cmd, **kwargs):
        if "ffprobe" in cmd[0]:
            assert saf_uri in cmd
            return SimpleNamespace(returncode=0, stdout=f"[matroska] info\n{ffprobe_json}", stderr="")
        out_path = Path(cmd[-1])
        if out_path.suffix == ".vtt":
            out_path.write_text("WEBVTT\n\n00:00:01.000 --> 00:00:03.000\nBonjour SAF\n", encoding="utf-8")
        else:
            out_path.write_bytes(b"REMUXED-MP4-BYTES")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(media_router.media_tools, "which", lambda name: f"/android/{name}")
    monkeypatch.setattr(media_router.media_tools, "run", fake_run)
    monkeypatch.setattr(media_router.settings, "CACHE_DIR", tmp_path / "cache")

    from fastapi.testclient import TestClient
    from run import app

    client = TestClient(app)

    tracks_resp = client.get(f"/api/media/tracks/{task.id}")
    assert tracks_resp.status_code == 200
    tracks_data = tracks_resp.json()
    assert tracks_data["container"] == "mkv"
    assert len(tracks_data["audioTracks"]) == 2
    assert tracks_data["audioTracks"][1]["srclang"] == "fra"
    assert len(tracks_data["subtitles"]) == 1
    assert tracks_data["subtitles"][0]["embedded"] is True
    assert tracks_data["subtitles"][0]["src"] == f"/api/media/stream/{task.id}/embedded-subtitle/3"

    sub_resp = client.get(f"/api/media/stream/{task.id}/embedded-subtitle/3")
    assert sub_resp.status_code == 200
    assert "Bonjour SAF" in sub_resp.text

    audio_resp = client.get(f"/api/media/stream/{task.id}?audioTrack=1")
    assert audio_resp.status_code == 200
    assert audio_resp.content == b"REMUXED-MP4-BYTES"


def test_eval_js_script_supports_android_bridge_and_desktop_v8(monkeypatch):
    """Generic eval_js_script must capture console.log output on Desktop V8 and Android bridge."""
    import json as _json
    from animelab.services.extensions.seanime import runtime as seanime_rt

    # Desktop MiniRacer path
    assert seanime_rt.is_embedded_js_available() is True
    out = seanime_rt.eval_js_script("const x = 6 * 7; console.log(JSON.stringify({ answer: x }));")
    assert _json.loads(out) == {"answer": 42}

    # Android SeanimeJsBridge.evalScript path
    captured: list[tuple[str, int]] = []
    fake_bridge = SimpleNamespace(
        isAvailable=lambda: True,
        evalScript=lambda script, ms: (
            captured.append((script, ms))
            or _json.dumps({"ok": True, "stdout": '{"solved":true}'})
        ),
    )
    orig_android = seanime_rt.seanime_runtime._android
    try:
        seanime_rt.seanime_runtime.configure_android(fake_bridge)
        assert seanime_rt.is_embedded_js_available() is True
        android_out = seanime_rt.eval_js_script("console.log('hi')", timeout_ms=25_000)
        assert android_out == '{"solved":true}'
        assert captured == [("console.log('hi')", 25_000)]
    finally:
        seanime_rt.seanime_runtime._android = orig_android
