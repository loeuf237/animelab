import json
import subprocess
from types import SimpleNamespace

import httpx
import pytest

from animelab.media import tools as media_tools
from animelab.models.download_task import DownloadStatus, DownloadTask
from animelab.services.downloads.backends import TransferPlanner
from animelab.services.downloads.manager import download_manager
from animelab.services.extractors.base import BaseVideoExtractor, ExtractorResult
from animelab.services.extractors.registry import extractor_registry
from animelab.services.library.service import library_service
from animelab.services.media.contracts import ResolvedMedia
from animelab.services.media.integrity import DownloadVerificationService
from animelab.services.network.http import source_http


def test_ffprobe_verification_tolerates_ffmpegkit_interleaved_libav_logs(tmp_path, monkeypatch):
    video = tmp_path / "animepahe_ep13.mp4"
    video.write_bytes(b"\x00\x00\x00\x20ftypisom" + b"\x11" * (60 * 1024))

    monkeypatch.setattr(media_tools, "which", lambda tool: "ffprobe" if tool == "ffprobe" else None)
    seen_cmds: list[list[str]] = []

    def fake_run(cmd, **_kwargs):
        seen_cmds.append(list(cmd))
        noisy_json = (
            "{\n"
            "[h264 @ 0x7b12a80] non-existing PPS 0 referenced\n"
            '  "streams": [{"codec_type": "video", "codec_name": "h264"}],\n'
            '  "format": {"duration": "1420.5", "format_name": "mov,mp4,m4a,3gp,3g2,mj2"}\n'
            "}"
        )
        return subprocess.CompletedProcess(cmd, 0, stdout=noisy_json, stderr="")

    monkeypatch.setattr(media_tools, "run", fake_run)

    svc = DownloadVerificationService()
    res = svc.verify_file(str(video))
    assert res.valid is True
    assert res.status == "VALID"
    assert res.hasVideo is True
    assert any("-v" in cmd and "quiet" in cmd for cmd in seen_cmds)


def test_ffprobe_failure_ignores_lone_brace_and_fetches_diagnostic(tmp_path, monkeypatch):
    video = tmp_path / "corrupt.mp4"
    video.write_bytes(b"\x00\x00\x00\x20ftypisom" + b"\x22" * (60 * 1024))

    monkeypatch.setattr(media_tools, "which", lambda tool: "ffprobe" if tool == "ffprobe" else None)
    calls = 0

    def fake_run(cmd, **_kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            return subprocess.CompletedProcess(cmd, 1, stdout="{\n\n}\n", stderr="{\n\n}\n")
        return subprocess.CompletedProcess(
            cmd,
            1,
            stdout="",
            stderr="[mov,mp4,m4a @ 0x55] moov atom not found\n",
        )

    monkeypatch.setattr(media_tools, "run", fake_run)

    svc = DownloadVerificationService()
    res = svc.verify_file(str(video))
    assert res.valid is False
    assert res.status == "CORRUPTED"
    assert res.error is not None
    assert "moov atom not found" in res.error
    assert res.error.strip() != "Fichier vidéo corrompu : }"
    assert calls == 2


def test_verify_file_rejects_extm3u_playlist_before_running_ffprobe(tmp_path, monkeypatch):
    playlist = tmp_path / "hanime_playlist.mp4"
    playlist.write_bytes(b"#EXTM3U\n#EXT-X-VERSION:3\n" + b"#EXTINF:4.0,\nseg.ts\n" * 1800)

    called = False

    def fail_if_called(*_args, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("ffprobe must not run on plain-text #EXTM3U playlists")

    monkeypatch.setattr(media_tools, "which", lambda tool: "ffprobe" if tool == "ffprobe" else None)
    monkeypatch.setattr(media_tools, "run", fail_if_called)

    svc = DownloadVerificationService()
    res = svc.verify_file(str(playlist))
    assert res.valid is False
    assert res.status == "CORRUPTED"
    assert "EXTM3U" in (res.error or "")
    assert called is False


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("content_type", "body"),
    [
        ("application/vnd.apple.mpegurl", b"#EXTM3U\n#EXT-X-TARGETDURATION:10\n"),
        ("application/octet-stream", b"\xef\xbb\xbf  #EXTM3U\n#EXT-X-TARGETDURATION:10\n"),
    ],
)
async def test_non_m3u8_url_hls_stream_redirects_cleanly_to_hls_native(
    tmp_path, monkeypatch, content_type: str, body: bytes
):
    target = tmp_path / "hanime_ep1.mp4"
    task = DownloadTask(
        id="hls-redirect-test",
        animeName="Test",
        episodeNumber=1,
        fileName="hanime_ep1.mp4",
        fileUrl="https://hanime.tv/watch/1",
        directDownloadUrl="https://cdn.example/stream?token=xyz",
        savePath=str(target),
        source="aniyomi:hanime",
    )

    hls_calls: list[str] = []

    async def fake_hls_download(t: DownloadTask, m3u8_url: str):
        hls_calls.append(m3u8_url)
        t.status = DownloadStatus.COMPLETED
        t.downloadedBytes = 123456

    monkeypatch.setattr(library_service, "save_task", lambda _task: None)
    monkeypatch.setattr(download_manager, "_download_hls_stream", fake_hls_download)
    monkeypatch.setattr(
        download_manager,
        "_create_async_client",
        lambda **kwargs: httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda _req: httpx.Response(200, content=body, headers={"content-type": content_type})
            ),
            trust_env=False,
        ),
    )

    planner = TransferPlanner(download_manager)
    media = ResolvedMedia.from_info({"videoUrl": "https://cdn.example/stream?token=xyz"})
    assert media.protocol == "http"

    result = await planner.transfer(task, media)
    assert result.complete is True
    assert result.backend == "hls-native"
    assert hls_calls == ["https://cdn.example/stream?token=xyz"]
    assert not (tmp_path / "hanime_ep1.mp4.part").exists()
    info = json.loads(task.mediaJson)
    assert info["format"] == "hls"
    assert info["transferAttempt"]["backend"] == "hls-native"


@pytest.mark.asyncio
async def test_retry_corrupted_task_does_not_verify_before_resolving(tmp_path, monkeypatch):
    bad_file = tmp_path / "corrupt_retry.mp4"
    bad_file.write_bytes(b"#EXTM3U\nbad\n")

    task = DownloadTask(
        id="retry-no-early-verify",
        animeName="Test",
        episodeNumber=1,
        fileName="corrupt_retry.mp4",
        fileUrl="https://cdn.example/ep1",
        savePath=str(bad_file),
        verificationStatus="CORRUPTED",
        downloadedBytes=0,
    )

    events: list[str] = []
    from animelab.services.media.integrity import verification_service

    orig_verify = verification_service.verify_file

    def tracked_verify(*args, **kwargs):
        events.append("verify")
        return orig_verify(*args, **kwargs)

    async def fake_resolve(_ctx, _task, **_kwargs):
        events.append("resolve")
        raise ValueError("stop_after_resolve")

    monkeypatch.setattr(verification_service, "verify_file", tracked_verify)
    monkeypatch.setattr(download_manager.transfer_worker.resolvers, "resolve", fake_resolve)
    monkeypatch.setattr(download_manager, "is_client_online", lambda: _async_true())
    monkeypatch.setattr(library_service, "save_task", lambda _t: None)
    monkeypatch.setattr(download_manager, "broadcast_update", lambda _t: None)
    monkeypatch.setattr(task, "retryCount", 5)

    # Set retry loop max via task.retryCount already exhausted in loop by forcing 1 iteration fail
    from animelab.services.downloads.stages import transfer as transfer_mod

    monkeypatch.setattr(transfer_mod.asyncio, "sleep", lambda _s: _async_true())
    # Only verify phase ordering on first iteration: resolve runs before any verify
    await download_manager.transfer_worker._execute_download(task)
    assert events
    assert events[0] == "resolve"
    assert "verify" not in events


async def _async_true() -> bool:
    return True


@pytest.mark.asyncio
async def test_android_webview_ua_propagates_to_extractors(monkeypatch):
    android_ua = (
        "Mozilla/5.0 (Linux; Android 10; SCV38) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Version/4.0 Chrome/120.0.6099.144 Mobile Safari/537.36"
    )
    monkeypatch.setattr(source_http, "default_user_agent", android_ua)

    class DemoExtractor(BaseVideoExtractor):
        name = "DemoHost"
        domains = ["demo-host.example"]

        async def extract(self, url: str, referer=None, preferred_quality=None):
            hdrs = self.get_headers(url)
            async with self.create_async_client(headers=hdrs) as client:
                resp = await client.get(url)
                assert resp.status_code == 200
            return ExtractorResult(video_url="https://edge.example/hls/index.m3u8", server_name=self.name, headers=hdrs)

    ext = DemoExtractor()
    base_headers = BaseVideoExtractor.get_headers(ext, "https://demo-host.example/e/demo123")
    reg_headers = extractor_registry.get_headers_for_url("https://unmatched-ua-probe.example/video.mp4")
    assert base_headers["User-Agent"] == android_ua
    assert reg_headers["User-Agent"] == android_ua

    sent_uas: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent_uas.append((str(request.url), request.headers.get("user-agent", "")))
        return httpx.Response(200, text="ok")

    monkeypatch.setattr(
        ext,
        "create_async_client",
        lambda headers=None, **_kwargs: httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
            headers=headers,
            trust_env=False,
        ),
    )

    result = await ext.extract("https://demo-host.example/e/demo123")
    assert result is not None
    assert result.video_url == "https://edge.example/hls/index.m3u8"
    assert len(sent_uas) == 1
    assert sent_uas[0][1] == android_ua
    assert result.headers["User-Agent"] == android_ua
