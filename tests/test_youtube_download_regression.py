"""Regression tests for YouTube video download resolution, HLS+separate_audio muxing,
bot-check VerificationRequired propagation, and companion extractor installation.
"""
from __future__ import annotations

import http.cookiejar
import io
import json
import shutil
import subprocess
import types
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest
from sqlalchemy.orm import sessionmaker

from animelab.models.download_task import DownloadStatus, DownloadTask
from animelab.services.downloads.backends import TransferPlanner
from animelab.services.downloads.manager import DownloadManagerService
from animelab.services.extractors.ytdlp_fallback import YtDlpFallbackExtractor
from animelab.db.database import create_database_engine
from animelab.db.migrations import migrate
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
    engine = create_database_engine("sqlite:///" + str(tmp_path / "yt_reg.sqlite3"))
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
            "videoUrl": "https://manifest.googlevideo.com/api/manifest/hls_playlist/playlist/index.m3u8",
            "requirements": ["separate_audio"],
            "audioTracks": [
                {
                    "url": "https://rr2.googlevideo.com/videoplayback?itag=140",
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

    # ORIGINAL, MKV_SOFT, and MP4_HARD can mux separate audio via FFmpeg.
    assert planner.select(hls_separate, {"mode": "ORIGINAL", "strict": False}).name == "hls-native"
    assert planner.select(hls_separate, {"mode": "MKV_SOFT", "strict": False}).name == "hls-native"
    assert planner.select(hls_separate, {"mode": "MKV_SOFT", "strict": True}).name == "hls-native"
    assert planner.select(hls_separate, {"mode": "MP4_HARD", "strict": True}).name == "hls-native"

    # Encrypted HLS + separate audio also resolves to hls-native.
    hls_aes_separate = ResolvedMedia(
        url=hls_separate.url,
        protocol="hls",
        requirements=frozenset({"aes128", "separate_audio"}),
    )
    assert planner.select(hls_aes_separate, {"mode": "ORIGINAL", "strict": False}).name == "hls-native"

    # Without a profile, with SIDECAR, or without FFmpeg in ORIGINAL mode, reject explicitly.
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

    # Build a real video-only MPEG-TS segment and a real M4A audio track locally.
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
        "https://cdn.youtube.test/seg0.ts\n"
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
        "url": "https://cdn.youtube.test/audio.m4a",
        "lang": "und",
        "label": "medium",
        "format": "m4a",
        "required": True,
        "provenance": "youtube",
    }
    save_path = dl_dir / "yt_hls_mux.mp4"
    task = DownloadTask(
        id="yt-hls-separate-audio",
        animeName="YouTube",
        episodeNumber=1,
        fileName=save_path.name,
        fileUrl="https://www.youtube.com/watch?v=jNQXAC9IVRw",
        downloadPageUrl="https://www.youtube.com/watch?v=jNQXAC9IVRw",
        directDownloadUrl="https://cdn.youtube.test/index.m3u8",
        savePath=str(save_path),
        source="youtube",
        mediaJson=json.dumps({"requirements": ["separate_audio"], "audioTracks": [audio_track]}),
    )
    library_service.save_task(task)

    media = ResolvedMedia.from_info(
        {
            "videoUrl": "https://cdn.youtube.test/index.m3u8",
            "requirements": ["separate_audio"],
            "audioTracks": [audio_track],
        }
    )
    result = await manager.transfer_worker.planner.transfer(task, media)
    assert result.complete is True
    assert result.backend == "hls-native"
    assert task.status == DownloadStatus.COMPLETED
    assert save_path.is_file()

    probe = json.loads(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(save_path)],
            timeout=15,
        )
    )
    codec_types = {s.get("codec_type") for s in probe.get("streams", [])}
    assert {"video", "audio"} <= codec_types


@pytest.mark.asyncio
async def test_ytdlp_fallback_youtube_retries_android_sdkless_on_bot_check(monkeypatch):
    calls: list[dict] = []

    class FakeYoutubeDL:
        def __init__(self, opts):
            self.opts = opts
            self.cookiejar = http.cookiejar.CookieJar()

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=False):
            calls.append(dict(self.opts))
            clients = ((self.opts.get("extractor_args") or {}).get("youtube") or {}).get("player_client")
            if not clients:
                raise RuntimeError(
                    "ERROR: [youtube] jNQXAC9IVRw: Sign in to confirm you\u2019re not a bot."
                )
            assert "android_sdkless" in clients
            return {
                "extractor": "youtube",
                "formats": [
                    {
                        "url": "https://rr2.googlevideo.com/videoplayback?itag=136",
                        "ext": "mp4",
                        "height": 720,
                        "vcodec": "avc1.4d401f",
                        "acodec": "none",
                        "protocol": "https",
                        "filesize": 1200000,
                    },
                    {
                        "url": "https://rr2.googlevideo.com/videoplayback?itag=140",
                        "ext": "m4a",
                        "vcodec": "none",
                        "acodec": "mp4a.40.2",
                        "abr": 128,
                        "filesize": 300000,
                    },
                ],
                "subtitles": {
                    "en": [
                        {"url": "https://www.youtube.com/api/timedtext?fmt=json3", "ext": "json3"},
                        {"url": "https://www.youtube.com/api/timedtext?fmt=vtt", "ext": "vtt", "name": "English"},
                    ]
                },
            }

    fake_ytdlp = types.ModuleType("yt_dlp")
    fake_ytdlp.YoutubeDL = FakeYoutubeDL
    fake_net = types.ModuleType("yt_dlp.networking")
    fake_common = types.ModuleType("yt_dlp.networking.common")
    fake_common.Response = object
    fake_exc = types.ModuleType("yt_dlp.networking.exceptions")
    fake_exc.HTTPError = Exception
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp", fake_ytdlp)
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp.networking", fake_net)
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp.networking.common", fake_common)
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp.networking.exceptions", fake_exc)
    monkeypatch.setattr(
        "animelab.services.extractors.ytdlp_fallback._export_session_cookies",
        lambda _url: None,
    )

    res = await YtDlpFallbackExtractor().extract(
        "https://youtu.be/jNQXAC9IVRw",
        preferred_quality="720p",
    )
    assert res is not None
    assert len(calls) == 2
    assert res.video_url == "https://rr2.googlevideo.com/videoplayback?itag=136"
    assert res.quality == "720p"
    assert res.requirements == ["separate_audio"]
    assert len(res.audio_tracks) == 1
    assert res.audio_tracks[0]["url"] == "https://rr2.googlevideo.com/videoplayback?itag=140"
    assert res.size == 1500000
    # Only playable VTT subtitle kept (json3 filtered out).
    assert len(res.subtitles) == 1
    assert res.subtitles[0]["format"] == "vtt"


@pytest.mark.asyncio
async def test_ytdlp_fallback_youtube_raises_verification_required_when_bot_check_persists(
    monkeypatch,
):
    class FakeYoutubeDL:
        def __init__(self, opts):
            self.opts = opts
            self.cookiejar = http.cookiejar.CookieJar()

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=False):
            raise RuntimeError(
                "ERROR: [youtube] aqz-KE-bpKQ: Sign in to confirm you\u2019re not a bot."
            )

    fake_ytdlp = types.ModuleType("yt_dlp")
    fake_ytdlp.YoutubeDL = FakeYoutubeDL
    fake_net = types.ModuleType("yt_dlp.networking")
    fake_common = types.ModuleType("yt_dlp.networking.common")
    fake_common.Response = object
    fake_exc = types.ModuleType("yt_dlp.networking.exceptions")
    fake_exc.HTTPError = Exception
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp", fake_ytdlp)
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp.networking", fake_net)
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp.networking.common", fake_common)
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp.networking.exceptions", fake_exc)
    monkeypatch.setattr(
        "animelab.services.extractors.ytdlp_fallback._export_session_cookies",
        lambda _url: None,
    )

    with pytest.raises(VerificationRequired) as exc_info:
        await YtDlpFallbackExtractor().extract("https://www.youtube.com/shorts/aqz-KE-bpKQ")
    assert exc_info.value.url == "https://www.youtube.com/watch?v=aqz-KE-bpKQ"


@pytest.mark.asyncio
async def test_ytdlp_fallback_youtube_unauthenticated_no_formats_retries_and_prompts_verification(
    monkeypatch,
):
    attempted_clients: list[list[str] | None] = []

    class FakeYoutubeDL:
        def __init__(self, opts):
            self.opts = opts
            self.cookiejar = http.cookiejar.CookieJar()

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=False):
            clients = ((self.opts.get("extractor_args") or {}).get("youtube") or {}).get("player_client")
            attempted_clients.append(clients)
            if not clients:
                raise RuntimeError("ERROR: [youtube] jNQXAC9IVRw: No video formats found!")
            raise RuntimeError(
                "ERROR: [youtube] jNQXAC9IVRw: Sign in to confirm you\u2019re not a bot."
            )

    fake_ytdlp = types.ModuleType("yt_dlp")
    fake_ytdlp.YoutubeDL = FakeYoutubeDL
    fake_net = types.ModuleType("yt_dlp.networking")
    fake_common = types.ModuleType("yt_dlp.networking.common")
    fake_common.Response = object
    fake_exc = types.ModuleType("yt_dlp.networking.exceptions")
    fake_exc.HTTPError = Exception
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp", fake_ytdlp)
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp.networking", fake_net)
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp.networking.common", fake_common)
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp.networking.exceptions", fake_exc)
    monkeypatch.setattr(
        "animelab.services.extractors.ytdlp_fallback._export_session_cookies",
        lambda _url: None,
    )

    with pytest.raises(VerificationRequired) as exc_info:
        await YtDlpFallbackExtractor().extract("https://www.youtube.com/watch?v=jNQXAC9IVRw")
    assert exc_info.value.url == "https://www.youtube.com/watch?v=jNQXAC9IVRw"
    assert attempted_clients == [None, ["android_sdkless"], ["android_vr"]]


@pytest.mark.asyncio
async def test_ytdlp_fallback_youtube_without_js_runtime_prefers_cookieless_before_auth_cookies(
    monkeypatch,
):
    """On Android (no deno/node/bun/quickjs), yt-dlp disables visionos/android_sdkless
    when cookies are loaded, causing 'No video formats found!'. Trying cookieless first
    must succeed without failing even when YouTube cookies exist in source_http.
    """
    calls: list[tuple[bool, list[str] | None]] = []

    class FakeYoutubeDL:
        def __init__(self, opts):
            self.opts = opts
            self.cookiejar = http.cookiejar.CookieJar()

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=False):
            has_cookies = len(list(self.cookiejar)) > 0
            clients = ((self.opts.get("extractor_args") or {}).get("youtube") or {}).get("player_client")
            calls.append((has_cookies, clients))
            if has_cookies:
                raise RuntimeError("ERROR: [youtube] jNQXAC9IVRw: No video formats found!")
            return {
                "extractor": "youtube",
                "formats": [
                    {
                        "url": "https://manifest.googlevideo.com/api/manifest/hls_playlist/index.m3u8",
                        "ext": "mp4",
                        "height": 720,
                        "vcodec": "avc1.4d401f",
                        "acodec": "none",
                        "protocol": "m3u8_native",
                    },
                    {
                        "url": "https://rr2.googlevideo.com/videoplayback?itag=140",
                        "ext": "m4a",
                        "vcodec": "none",
                        "acodec": "mp4a.40.2",
                        "abr": 128,
                    },
                ],
            }

    jar = http.cookiejar.CookieJar()
    jar.set_cookie(
        http.cookiejar.Cookie(
            version=0,
            name="SAPISID",
            value="auth-cookie",
            port=None,
            port_specified=False,
            domain=".youtube.com",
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
            rfc2109=False,
        )
    )

    fake_ytdlp = types.ModuleType("yt_dlp")
    fake_ytdlp.YoutubeDL = FakeYoutubeDL
    fake_net = types.ModuleType("yt_dlp.networking")
    fake_common = types.ModuleType("yt_dlp.networking.common")
    fake_common.Response = object
    fake_exc = types.ModuleType("yt_dlp.networking.exceptions")
    fake_exc.HTTPError = Exception
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp", fake_ytdlp)
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp.networking", fake_net)
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp.networking.common", fake_common)
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp.networking.exceptions", fake_exc)
    monkeypatch.setattr(
        "animelab.services.extractors.ytdlp_fallback._detect_js_runtimes",
        lambda: {},
    )
    monkeypatch.setattr(
        "animelab.services.extractors.ytdlp_fallback._export_session_cookies",
        lambda _url: jar,
    )

    res = await YtDlpFallbackExtractor().extract("https://www.youtube.com/watch?v=jNQXAC9IVRw")
    assert res is not None
    assert calls == [(False, None)]
    assert res.video_url.endswith("index.m3u8")
    assert res.requirements == ["separate_audio"]


@pytest.mark.asyncio
async def test_ytdlp_fallback_youtube_ignores_anonymous_only_cookies(monkeypatch):
    seen_cookies: list[str] = []

    class FakeYoutubeDL:
        def __init__(self, opts):
            self.opts = opts
            self.cookiejar = http.cookiejar.CookieJar()

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=False):
            seen_cookies.extend(c.name for c in self.cookiejar)
            return {
                "extractor": "youtube",
                "url": "https://rr2.googlevideo.com/videoplayback?itag=18",
                "ext": "mp4",
            }

    jar = http.cookiejar.CookieJar()
    for name in ("VISITOR_INFO1_LIVE", "YSC", "CONSENT"):
        jar.set_cookie(
            http.cookiejar.Cookie(
                version=0,
                name=name,
                value="anon",
                port=None,
                port_specified=False,
                domain=".youtube.com",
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
                rfc2109=False,
            )
        )

    fake_ytdlp = types.ModuleType("yt_dlp")
    fake_ytdlp.YoutubeDL = FakeYoutubeDL
    fake_net = types.ModuleType("yt_dlp.networking")
    fake_common = types.ModuleType("yt_dlp.networking.common")
    fake_common.Response = object
    fake_exc = types.ModuleType("yt_dlp.networking.exceptions")
    fake_exc.HTTPError = Exception
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp", fake_ytdlp)
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp.networking", fake_net)
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp.networking.common", fake_common)
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp.networking.exceptions", fake_exc)
    monkeypatch.setattr(
        "animelab.services.extractors.ytdlp_fallback._detect_js_runtimes",
        lambda: {"node": {}},
    )
    monkeypatch.setattr(
        "animelab.services.extractors.ytdlp_fallback._export_session_cookies",
        lambda _url: jar,
    )

    res = await YtDlpFallbackExtractor().extract("https://www.youtube.com/watch?v=jNQXAC9IVRw")
    assert res is not None
    assert seen_cookies == []


@pytest.mark.asyncio
async def test_ytdlp_fallback_exports_youtube_session_cookies_into_cookiejar(monkeypatch):
    seen_cookies: list[str] = []

    class FakeYoutubeDL:
        def __init__(self, opts):
            self.opts = opts
            self.cookiejar = http.cookiejar.CookieJar()
            self.urlopen = "default_urlopen"

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=False):
            seen_cookies.extend(c.name for c in self.cookiejar)
            # On YouTube, yt-dlp keeps its own urlopen so SAPISIDHASH and client UA stay intact.
            assert self.urlopen == "default_urlopen"
            return {
                "extractor": "youtube",
                "url": "https://rr2.googlevideo.com/videoplayback?itag=18",
                "ext": "mp4",
            }

    jar = http.cookiejar.CookieJar()
    jar.set_cookie(
        http.cookiejar.Cookie(
            version=0,
            name="SAPISID",
            value="test-sapisid",
            port=None,
            port_specified=False,
            domain=".youtube.com",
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
            rfc2109=False,
        )
    )

    fake_ytdlp = types.ModuleType("yt_dlp")
    fake_ytdlp.YoutubeDL = FakeYoutubeDL
    fake_net = types.ModuleType("yt_dlp.networking")
    fake_common = types.ModuleType("yt_dlp.networking.common")
    fake_common.Response = object
    fake_exc = types.ModuleType("yt_dlp.networking.exceptions")
    fake_exc.HTTPError = Exception
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp", fake_ytdlp)
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp.networking", fake_net)
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp.networking.common", fake_common)
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp.networking.exceptions", fake_exc)
    monkeypatch.setattr(
        "animelab.services.extractors.ytdlp_fallback._detect_js_runtimes",
        lambda: {"node": {}},
    )
    monkeypatch.setattr(
        "animelab.services.extractors.ytdlp_fallback._export_session_cookies",
        lambda _url: jar,
    )

    res = await YtDlpFallbackExtractor().extract("https://www.youtube.com/watch?v=jNQXAC9IVRw")
    assert res is not None
    assert "SAPISID" in seen_cookies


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
        raise VerificationRequired("https://www.youtube.com/watch?v=aqz-KE-bpKQ")

    monkeypatch.setattr(manager.transfer_worker.resolvers, "resolve", fake_resolve)

    task = DownloadTask(
        id="yt-verif-no-retry",
        animeName="YouTube",
        episodeNumber=1,
        fileName="video.mp4",
        fileUrl="https://www.youtube.com/watch?v=aqz-KE-bpKQ",
        savePath=str(tmp_path / "video.mp4"),
        source="youtube",
    )
    library_service.save_task(task)

    state = source_http.state("https://www.youtube.com/watch?v=aqz-KE-bpKQ")
    old_blocked = state.blocked_url
    try:
        await manager.transfer_worker._execute_download(task)
        assert resolve_attempts == 1
        assert task.status == DownloadStatus.VERIFICATION_REQUIRED
        assert task.verificationUrl == "https://www.youtube.com/watch?v=aqz-KE-bpKQ"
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
        "id": "demo-tube",
        "name": "DemoTube",
        "version": "1.0.0",
        "apiVersion": 1,
        "kind": "source",
        "format": "python",
        "lang": "all",
        "baseUrl": "https://demo.tube",
        "domains": ["demo.tube"],
        "entry": "source.py",
    }
    src_code = (
        "from animelab.sdk import SourcePlugin\n"
        "class Plugin(SourcePlugin):\n"
        "    id = 'demo-tube'\n"
        "    name = 'DemoTube'\n"
        "    async def search(self, query): return []\n"
        "    async def get_anime_details(self, url): return None\n"
    )
    ext_manifest = {
        "id": "demo-tube-extractor",
        "name": "DemoTube Extractor",
        "version": "1.0.0",
        "apiVersion": 1,
        "kind": "extractor",
        "format": "python",
        "lang": "all",
        "domains": ["demo.tube"],
        "entry": "extractor.py",
    }
    ext_code = (
        "from animelab.sdk import ExtractorPlugin\n"
        "class Plugin(ExtractorPlugin):\n"
        "    id = 'demo-tube-extractor'\n"
        "    name = 'DemoTube Extractor'\n"
        "    domains = ['demo.tube']\n"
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
                "downloadUrl": "https://repo.example/demo-tube-1.0.0.zip",
            },
            {
                **ext_manifest,
                "sha256": ext_sha,
                "signature": sign_digest(ext_sha, priv_pem),
                "downloadUrl": "https://repo.example/demo-tube-extractor-1.0.0.zip",
            },
        ]
    }

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("index.json"):
            return httpx.Response(200, json=index_payload)
        if url.endswith("demo-tube-1.0.0.zip"):
            return httpx.Response(200, content=src_zip)
        if url.endswith("demo-tube-extractor-1.0.0.zip"):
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
    # Avoid mutating the global extractor registry during isolated unit test.
    monkeypatch.setattr(mgr, "_sync_extractor_overrides", MagicMock())
    mgr.add_repository("https://repo.example/index.json", name="Test Repo", public_key_pem=pub_pem.decode())
    await mgr.refresh_repositories()

    rec = await mgr.install_from_repository("demo-tube")
    assert rec["id"] == "demo-tube"
    assert rec["origin"] == "installed"

    listing = {p["id"]: p for p in mgr.list_plugins()["plugins"]}
    assert "demo-tube-extractor" in listing
    assert listing["demo-tube-extractor"]["origin"] == "installed"
    assert listing["demo-tube-extractor"]["status"] == "active"
