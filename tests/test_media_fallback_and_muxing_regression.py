"""Regression tests for generic fallback extraction, HLS+separate_audio muxing,
bot-check VerificationRequired propagation, and companion extractor installation.
"""
from __future__ import annotations

import http.cookiejar
import io
import json
import shutil
import subprocess
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest
from sqlalchemy.orm import sessionmaker

from animelab.db.database import create_database_engine
from animelab.db.migrations import migrate
from animelab.models.download_task import DownloadStatus, DownloadTask
from animelab.services.downloads.backends import TransferPlanner
from animelab.services.downloads.manager import DownloadManagerService
from animelab.services.extractors.ytdlp_fallback import YtDlpFallbackExtractor
from animelab.services.library.service import library_service
from animelab.services.media.contracts import ResolvedMedia, UnsupportedMedia
from animelab.services.network.http import VerificationRequired, source_http
from animelab.services.sources.plugins.manager import NativePluginManager
from animelab.services.sources.plugins.trust import (
    compute_bytes_sha256,
    generate_ed25519_keypair,
    sign_digest,
)


@pytest.fixture
def isolated_library(tmp_path, monkeypatch):
    import importlib

    module = importlib.import_module("animelab.services.library.service")
    engine = create_database_engine("sqlite:///" + str(tmp_path / "media_reg.sqlite3"))
    migrate(engine)
    monkeypatch.setattr(module, "SessionLocal", sessionmaker(bind=engine))
    yield engine
    engine.dispose()


def test_planner_accepts_hls_separate_audio_when_muxing_supported(monkeypatch):
    manager = DownloadManagerService()
    monkeypatch.setattr(manager, "is_ffmpeg_available", lambda: True)
    planner = TransferPlanner(manager)

    hls_separate = ResolvedMedia.from_info(
        {
            "videoUrl": "https://cdn.media-host.example/hls/playlist/index.m3u8",
            "requirements": ["separate_audio"],
            "audioTracks": [
                {
                    "url": "https://cdn.media-host.example/audio/track0.m4a",
                    "lang": "und",
                    "label": "medium",
                    "format": "m4a",
                    "required": True,
                }
            ],
        }
    )
    assert hls_separate.protocol == "hls"
    assert hls_separate.requirements == frozenset({"separate_audio"})

    assert planner.select(hls_separate, {"mode": "ORIGINAL", "strict": False}).name == "hls-native"
    assert planner.select(hls_separate, {"mode": "MKV_SOFT", "strict": False}).name == "hls-native"
    assert planner.select(hls_separate, {"mode": "MKV_SOFT", "strict": True}).name == "hls-native"
    assert planner.select(hls_separate, {"mode": "MP4_HARD", "strict": True}).name == "hls-native"

    hls_aes_separate = ResolvedMedia(
        url=hls_separate.url,
        protocol="hls",
        requirements=frozenset({"aes128", "separate_audio"}),
    )
    assert planner.select(hls_aes_separate, {"mode": "ORIGINAL", "strict": False}).name == "hls-native"

    with pytest.raises(UnsupportedMedia):
        planner.select(hls_separate, None)
    with pytest.raises(UnsupportedMedia):
        planner.select(hls_separate, {"mode": "SIDECAR", "strict": True})
    monkeypatch.setattr(manager, "is_ffmpeg_available", lambda: False)
    with pytest.raises(UnsupportedMedia):
        planner.select(hls_separate, {"mode": "ORIGINAL", "strict": False})


@pytest.mark.asyncio
async def test_hls_video_only_with_separate_audio_downloads_and_muxes_end_to_end(
    isolated_library, tmp_path, monkeypatch
):
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("FFmpeg and FFprobe required")

    seg_ts = tmp_path / "src_seg.ts"
    audio_m4a = tmp_path / "src_audio.m4a"
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-f", "lavfi", "-i", "color=c=blue:s=320x180:d=1",
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-f", "mpegts", str(seg_ts),
        ],
        check=True,
        timeout=20,
    )
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
            "-c:a", "aac", str(audio_m4a),
        ],
        check=True,
        timeout=20,
    )
    seg_bytes = seg_ts.read_bytes()
    audio_bytes = audio_m4a.read_bytes()
    playlist = (
        "#EXTM3U\n"
        "#EXT-X-VERSION:3\n"
        "#EXT-X-PLAYLIST-TYPE:VOD\n"
        "#EXT-X-TARGETDURATION:2\n"
        "#EXTINF:1.0,\n"
        "https://cdn.media-host.example/seg0.ts\n"
        "#EXT-X-ENDLIST\n"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("index.m3u8"):
            return httpx.Response(200, text=playlist, headers={"content-type": "application/vnd.apple.mpegurl"})
        if url.endswith("seg0.ts"):
            return httpx.Response(200, content=seg_bytes, headers={"content-length": str(len(seg_bytes))})
        if url.endswith("audio.m4a"):
            return httpx.Response(200, content=audio_bytes, headers={"content-type": "audio/mp4"})
        return httpx.Response(404)

    manager = DownloadManagerService()
    dl_dir = tmp_path / "downloads"
    dl_dir.mkdir()
    manager.download_dir = str(dl_dir)
    monkeypatch.setattr(manager, "broadcast_update", lambda _t: None)
    monkeypatch.setattr("animelab.services.media.output_processor.is_safe_url", lambda _u: True)
    monkeypatch.setattr(
        manager,
        "_create_async_client",
        lambda **kwargs: httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False),
    )

    audio_track = {
        "url": "https://cdn.media-host.example/audio.m4a",
        "lang": "und",
        "label": "Audio",
        "format": "m4a",
        "required": True,
    }
    save_path = dl_dir / "demo_hls_mux.mp4"
    task = DownloadTask(
        id="hls-sep-audio-1",
        animeName="Demo Media",
        episodeNumber=1,
        fileName=save_path.name,
        fileUrl="https://cdn.media-host.example/watch/1",
        downloadPageUrl="https://cdn.media-host.example/watch/1",
        directDownloadUrl="https://cdn.media-host.example/index.m3u8",
        savePath=str(save_path),
        source="demo-media",
        mediaJson=json.dumps({"requirements": ["separate_audio"], "audioTracks": [audio_track]}),
    )
    library_service.save_task(task)

    media = ResolvedMedia.from_info(
        {
            "videoUrl": "https://cdn.media-host.example/index.m3u8",
            "requirements": ["separate_audio"],
            "audioTracks": [audio_track],
        }
    )
    result = await manager.transfer_worker.planner.transfer(task, media)
    assert result.complete is True
    assert result.backend == "hls-native"
    assert task.status == DownloadStatus.COMPLETED
    assert save_path.is_file() and save_path.stat().st_size > 0
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(save_path)],
        capture_output=True,
        text=True,
        check=True,
    )
    streams = json.loads(probe.stdout)["streams"]
    codec_types = {s.get("codec_type") for s in streams}
    assert "video" in codec_types
    assert "audio" in codec_types


@pytest.mark.asyncio
async def test_ytdlp_fallback_raises_verification_required_on_bot_check(monkeypatch):
    class FakeYDL:
        def __init__(self, opts):
            self.cookiejar = http.cookiejar.CookieJar()

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=False):
            raise RuntimeError("ERROR: Sign in to confirm you\u2019re not a bot.")

    import yt_dlp

    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeYDL)
    monkeypatch.setattr("animelab.services.extractors.ytdlp_fallback._export_session_cookies", lambda _u: None)

    with pytest.raises(VerificationRequired):
        await YtDlpFallbackExtractor().extract("https://media-host.example/watch/123")


@pytest.mark.asyncio
async def test_ytdlp_fallback_exports_session_cookies_and_selects_separate_audio(monkeypatch):
    jar = http.cookiejar.CookieJar()
    jar.set_cookie(
        http.cookiejar.Cookie(
            version=0,
            name="session_token",
            value="abc123",
            port=None,
            port_specified=False,
            domain=".media-host.example",
            domain_specified=True,
            domain_initial_dot=True,
            path="/",
            path_specified=True,
            secure=True,
            expires=None,
            discard=True,
            comment=None,
            comment_url=None,
            rest={},
        )
    )
    seen_cookies: list[str] = []

    class FakeYDL:
        def __init__(self, opts):
            self.cookiejar = http.cookiejar.CookieJar()

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=False):
            seen_cookies.extend(c.name for c in self.cookiejar)
            return {
                "extractor": "media-host",
                "formats": [
                    {
                        "url": "https://cdn.media-host.example/video-1080p.mp4",
                        "ext": "mp4",
                        "height": 1080,
                        "vcodec": "avc1",
                        "acodec": "none",
                        "protocol": "https",
                        "filesize": 1000,
                    },
                    {
                        "url": "https://cdn.media-host.example/audio.m4a",
                        "ext": "m4a",
                        "vcodec": "none",
                        "acodec": "mp4a",
                        "protocol": "https",
                        "filesize": 200,
                    },
                ],
            }

    import yt_dlp

    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeYDL)
    monkeypatch.setattr("animelab.services.extractors.ytdlp_fallback._export_session_cookies", lambda _u: jar)

    res = await YtDlpFallbackExtractor().extract("https://www.media-host.example/watch/123", preferred_quality="1080p")
    assert res is not None
    assert "session_token" in seen_cookies
    assert res.video_url == "https://cdn.media-host.example/video-1080p.mp4"
    assert res.quality == "1080p"
    assert "separate_audio" in res.requirements
    assert len(res.audio_tracks) == 1
    assert res.audio_tracks[0]["url"] == "https://cdn.media-host.example/audio.m4a"


@pytest.mark.asyncio
async def test_transfer_worker_surfaces_verification_required_without_retrying(
    isolated_library, tmp_path, monkeypatch
):
    manager = DownloadManagerService()
    manager.download_dir = str(tmp_path)
    monkeypatch.setattr(manager, "broadcast_update", lambda _t: None)

    resolve_attempts = 0

    async def fake_resolve(_ctx, _task, **_kwargs):
        nonlocal resolve_attempts
        resolve_attempts += 1
        raise VerificationRequired("https://www.media-host.example/watch/456")

    monkeypatch.setattr(manager.transfer_worker.resolvers, "resolve", fake_resolve)

    task = DownloadTask(
        id="media-verif-no-retry",
        animeName="Demo Media",
        episodeNumber=1,
        fileName="video.mp4",
        fileUrl="https://www.media-host.example/watch/456",
        savePath=str(tmp_path / "video.mp4"),
        source="demo-media",
    )
    library_service.save_task(task)

    state = source_http.state("https://www.media-host.example/watch/456")
    old_blocked = state.blocked_url
    try:
        await manager.transfer_worker._execute_download(task)
        assert resolve_attempts == 1
        assert task.status == DownloadStatus.VERIFICATION_REQUIRED
        assert task.verificationUrl == "https://www.media-host.example/watch/456"
    finally:
        state.blocked_url = old_blocked


@pytest.mark.asyncio
async def test_install_from_repository_auto_installs_companion_extractor(tmp_path, monkeypatch):
    priv_pem, pub_pem = generate_ed25519_keypair()

    def build_zip(manifest: dict, entry_name: str, code: str) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("manifest.json", json.dumps(manifest))
            zf.writestr(entry_name, code)
        return buf.getvalue()

    src_manifest = {
        "id": "demo-media",
        "name": "DemoMedia",
        "version": "1.0.0",
        "apiVersion": 1,
        "kind": "source",
        "format": "python",
        "lang": "all",
        "baseUrl": "https://demo.media.example",
        "domains": ["demo.media.example"],
        "entry": "source.py",
    }
    src_code = (
        "from animelab.sdk import SourcePlugin\n"
        "class Plugin(SourcePlugin):\n"
        "    id = 'demo-media'\n"
        "    name = 'DemoMedia'\n"
        "    async def search(self, query): return []\n"
        "    async def get_anime_details(self, url): return None\n"
    )
    ext_manifest = {
        "id": "demo-media-extractor",
        "name": "DemoMedia Extractor",
        "version": "1.0.0",
        "apiVersion": 1,
        "kind": "extractor",
        "format": "python",
        "lang": "all",
        "domains": ["demo.media.example"],
        "entry": "extractor.py",
    }
    ext_code = (
        "from animelab.sdk import ExtractorPlugin\n"
        "class Plugin(ExtractorPlugin):\n"
        "    id = 'demo-media-extractor'\n"
        "    name = 'DemoMedia Extractor'\n"
        "    domains = ['demo.media.example']\n"
        "    async def extract(self, url, referer=None, preferred_quality=None): return None\n"
    )

    src_zip = build_zip(src_manifest, "source.py", src_code)
    ext_zip = build_zip(ext_manifest, "extractor.py", ext_code)
    src_sha = compute_bytes_sha256(src_zip)
    ext_sha = compute_bytes_sha256(ext_zip)

    index_payload = {
        "plugins": [
            {
                **src_manifest,
                "sha256": src_sha,
                "signature": sign_digest(src_sha, priv_pem),
                "downloadUrl": "https://repo.example/demo-media-1.0.0.zip",
            },
            {
                **ext_manifest,
                "sha256": ext_sha,
                "signature": sign_digest(ext_sha, priv_pem),
                "downloadUrl": "https://repo.example/demo-media-extractor-1.0.0.zip",
            },
        ]
    }

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("index.json"):
            return httpx.Response(200, json=index_payload)
        if url.endswith("demo-media-1.0.0.zip"):
            return httpx.Response(200, content=src_zip)
        if url.endswith("demo-media-extractor-1.0.0.zip"):
            return httpx.Response(200, content=ext_zip)
        return httpx.Response(404)

    orig_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda *args, **kwargs: orig_async_client(transport=httpx.MockTransport(handler), trust_env=False),
    )

    catalog_dir = tmp_path / "empty_catalog"
    catalog_dir.mkdir()
    mgr = NativePluginManager(plugins_dir=tmp_path / "plugins", catalog_dir=catalog_dir)
    monkeypatch.setattr(mgr, "_sync_extractor_overrides", MagicMock())
    mgr.add_repository("https://repo.example/index.json", name="Test Repo", public_key_pem=pub_pem.decode())
    await mgr.refresh_repositories()

    rec = await mgr.install_from_repository("demo-media")
    assert rec["id"] == "demo-media"
    assert rec["origin"] == "installed"

    listing = {p["id"]: p for p in mgr.list_plugins()["plugins"]}
    assert "demo-media-extractor" in listing
    assert listing["demo-media-extractor"]["origin"] == "installed"
    assert listing["demo-media-extractor"]["status"] == "active"
