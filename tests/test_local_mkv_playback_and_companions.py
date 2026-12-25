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
