import json
import subprocess

import httpx
import pytest

from animelab.media import tools as media_tools
from animelab.models.download_task import DownloadStatus, DownloadTask
from animelab.services.downloads.manager import download_manager
from animelab.services.extractors.lulustream import LulustreamExtractor
from animelab.services.media.hls import parse_hls_master, select_hls_variant, variants_to_quality_map
from animelab.services.media.integrity import DownloadVerificationService
from animelab.services.sources.french_manga import scraping_service


MULTI_QUALITY_MASTER = """#EXTM3U
#EXT-X-VERSION:3
#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="subs",NAME="French",LANGUAGE="fre",DEFAULT=YES,URI="https://cdn.example/subs_fr.vtt"
#EXT-X-STREAM-INF:BANDWIDTH=800000,RESOLUTION=640x360
https://cdn.example/360p/index.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=2500000,RESOLUTION=1280x720
https://cdn.example/720p/index.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=5000000,RESOLUTION=1920x1080
https://cdn.example/1080p/index.m3u8
"""


def test_animepahe_benign_aac_parametric_stereo_notice_does_not_fail_verification(tmp_path, monkeypatch):
    video = tmp_path / "animepahe_aac_ps.mp4"
    video.write_bytes(b"\x00\x00\x00\x20ftypisom" + b"\x11" * (60 * 1024))

    monkeypatch.setattr(media_tools, "which", lambda tool: tool if tool in ("ffprobe", "ffmpeg") else None)

    def fake_run(cmd, **_kwargs):
        if cmd[0] == "ffprobe":
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout=json.dumps({
                    "streams": [
                        {"codec_type": "video", "codec_name": "h264"},
                        {"codec_type": "audio", "codec_name": "aac"},
                    ],
                    "format": {"duration": "1420.0", "format_name": "mov,mp4"},
                }),
                stderr="",
            )
        return subprocess.CompletedProcess(
            cmd,
            0,
            stdout="",
            stderr=(
                "[aac @ 0x6d44145800] Parametric Stereo signaled to be not-present "
                "but was found in the bitstream.\n"
            ),
        )

    monkeypatch.setattr(media_tools, "run", fake_run)

    svc = DownloadVerificationService()
    res = svc.verify_file(str(video))
    assert res.valid is True
    assert res.status == "VALID"

    # Real decode errors or non-zero exit must still mark file as CORRUPTED
    def fail_decode(cmd, **_kwargs):
        if cmd[0] == "ffprobe":
            return fake_run(cmd)
        return subprocess.CompletedProcess(
            cmd,
            1,
            stdout="",
            stderr="[aac @ 0x6d44145800] Error submitting packet to decoder: Invalid data found when processing input\n",
        )

    monkeypatch.setattr(media_tools, "run", fail_decode)
    corrupt_res = svc.verify_file(str(video))
    assert corrupt_res.valid is False
    assert corrupt_res.status == "CORRUPTED"


def test_parse_hls_master_and_quality_selection():
    variants, subs = parse_hls_master(MULTI_QUALITY_MASTER, "https://cdn.example/master.m3u8")
    assert [v.label for v in variants] == ["1080p", "720p", "360p"]
    assert subs and subs[0]["lang"] == "fre"

    q_map = variants_to_quality_map(variants)
    assert list(q_map.keys()) == ["1080p", "720p", "360p"]

    assert select_hls_variant(variants, preferred_quality="720p").url == "https://cdn.example/720p/index.m3u8"
    assert select_hls_variant(variants, preferred_quality="480p").label == "360p"
    assert select_hls_variant(variants, preferred_quality="1080p").label == "1080p"
    assert select_hls_variant(variants, preferred_quality="auto").label == "1080p"
    assert select_hls_variant(variants, preferred_quality=None).label == "1080p"
    assert select_hls_variant(variants, preferred_quality="lowest").label == "360p"

    # Bandwidth-only master without RESOLUTION
    bw_master = """#EXTM3U
#EXT-X-STREAM-INF:BANDWIDTH=600000
low.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=3200000
high.m3u8
"""
    bw_variants, _ = parse_hls_master(bw_master, "https://cdn.example/master.m3u8")
    assert select_hls_variant(bw_variants, preferred_quality="1080p").url == "https://cdn.example/high.m3u8"
    assert select_hls_variant(bw_variants, preferred_quality="480p").url == "https://cdn.example/low.m3u8"


@pytest.mark.asyncio
async def test_lulustream_and_french_manga_honor_preferred_quality_and_expose_qualities(monkeypatch):
    lulu = LulustreamExtractor()

    def handler(request: httpx.Request) -> httpx.Response:
        if "lplaygo.com" in str(request.url):
            return httpx.Response(
                200,
                text='<script>sources: [{file:"https://edge.tnmr.org/master.m3u8"}]</script>',
            )
        return httpx.Response(200, text=MULTI_QUALITY_MASTER)

    monkeypatch.setattr(
        lulu,
        "create_async_client",
        lambda headers=None, **_kwargs: httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
            headers=headers,
            trust_env=False,
        ),
    )

    res_720 = await lulu.extract("https://lplaygo.com/e/demo", preferred_quality="720p")
    assert res_720 is not None
    assert res_720.quality == "720p"
    assert res_720.video_url == "https://cdn.example/720p/index.m3u8"
    assert list(res_720.qualities.keys()) == ["1080p", "720p", "360p"]

    class SyncFakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url, **_kwargs):
            req = httpx.Request("GET", url)
            if "luplaylu.com" in url or "lplaygo.com" in url:
                return httpx.Response(
                    200,
                    text='<script>sources: [{file:"https://edge.tnmr.org/master.m3u8"}]</script>',
                    request=req,
                )
            return httpx.Response(200, text=MULTI_QUALITY_MASTER, request=req)

    monkeypatch.setattr(scraping_service, "_get_client", lambda **_kwargs: SyncFakeClient())
    fm_info = scraping_service._extract_lulu_info("https://luplaylu.com/e/demo", preferred_quality="360p")
    assert fm_info["selectedQuality"] == "360p"
    assert fm_info["videoUrl"] == "https://cdn.example/360p/index.m3u8"
    assert json.loads(fm_info["videoQualities"])["720p"] == "https://cdn.example/720p/index.m3u8"


@pytest.mark.asyncio
async def test_hls_download_selects_requested_quality_passes_headers_and_tracks_progress(tmp_path, monkeypatch):
    seen_playlists: list[str] = []
    est_calls: list[dict] = []
    observed_snapshots: list[tuple[float, int, int]] = []

    task = DownloadTask(
        id="fm-hls-progress",
        animeName="Test",
        episodeNumber=1,
        fileName="fm_ep1.mp4",
        fileUrl="https://luplaylu.com/e/demo",
        directDownloadUrl="https://edge.tnmr.org/master.m3u8",
        savePath=str(tmp_path / "fm_ep1.mp4"),
        selectedQuality="720p",
        selectedServer="Lulustream",
    )
    task.requestHeaders = {"Referer": "https://luplaylu.com/", "User-Agent": "CustomUA/1.0"}

    async def fake_estimate(m3u8_url, headers=None, bandwidth=None, server_type=None, preferred_quality=None):
        est_calls.append({
            "url": m3u8_url,
            "headers": headers,
            "preferred_quality": preferred_quality,
        })
        return -1  # Force fallback calibration from real segment sizes!

    master_no_subs = """#EXTM3U
#EXT-X-STREAM-INF:BANDWIDTH=800000,RESOLUTION=640x360
https://cdn.example/360p/index.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=2500000,RESOLUTION=1280x720
https://cdn.example/720p/index.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=5000000,RESOLUTION=1920x1080
https://cdn.example/1080p/index.m3u8
"""

    def fake_handler(request: httpx.Request) -> httpx.Response:
        u = str(request.url)
        if u.endswith("master.m3u8"):
            return httpx.Response(200, text=master_no_subs)
        if u.endswith("index.m3u8"):
            seen_playlists.append(u)
            return httpx.Response(
                200,
                text=(
                    "#EXTM3U\n"
                    "#EXT-X-TARGETDURATION:4\n"
                    "#EXTINF:4.0,\nseg0.ts\n"
                    "#EXTINF:4.0,\nseg1.ts\n"
                    "#EXTINF:4.0,\nseg2.ts\n"
                    "#EXTINF:4.0,\nseg3.ts\n"
                    "#EXT-X-ENDLIST\n"
                ),
            )
        seg_bytes = b"\x47" * 2048
        return httpx.Response(200, content=seg_bytes, headers={"Content-Length": str(len(seg_bytes))})

    async def fake_assemble(t, output_path, segments_dir, total_segments, **_kwargs):
        output_path.write_bytes(b"\x00\x00\x00\x20ftypisom" + b"\x11" * (60 * 1024))
        t.status = DownloadStatus.COMPLETED
        t.progress = 100.0
        return True

    async def fake_finalize(t):
        t.status = DownloadStatus.COMPLETED

    monkeypatch.setattr(download_manager, "estimate_hls_size", fake_estimate)
    monkeypatch.setattr(
        download_manager,
        "_create_async_client",
        lambda **kwargs: httpx.AsyncClient(
            transport=httpx.MockTransport(fake_handler),
            headers=kwargs.get("headers"),
            trust_env=False,
        ),
    )
    monkeypatch.setattr(download_manager.media_pipeline, "assemble_hls", fake_assemble)
    monkeypatch.setattr(download_manager, "_finalize_task", fake_finalize)
    monkeypatch.setattr(
        download_manager,
        "broadcast_update",
        lambda t: observed_snapshots.append((t.progress, t.downloadedBytes, t.totalBytes)),
    )

    await download_manager._download_hls_stream(task, "https://edge.tnmr.org/master.m3u8")

    # 1. estimate_hls_size received requestHeaders + preferred_quality
    assert est_calls and est_calls[0]["headers"]["Referer"] == "https://luplaylu.com/"
    assert est_calls[0]["headers"]["User-Agent"] == "CustomUA/1.0"
    assert est_calls[0]["preferred_quality"] == "720p"

    # 2. Download selected the 720p variant (not the first 360p entry!)
    assert seen_playlists == ["https://cdn.example/720p/index.m3u8"]

    # 3. Dynamic progress and totalBytes estimation updated cleanly without byte overshoot
    in_flight = [s for s in observed_snapshots if s[1] > 0]
    assert in_flight
    assert any(p > 0 and total > 0 and dl <= total for p, dl, total in in_flight)
