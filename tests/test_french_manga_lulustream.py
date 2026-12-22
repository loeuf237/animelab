import json

from animelab.services.extractors.lulustream import is_lulu_url, parse_lulu_sources
from animelab.services.sources.french_manga import ScrapingService

PLAYERS = {
    "vf": {},
    "vostfr": {
        "1": {"vidzy": "https://vidzy.live/embed-abc.html", "luluvid": "https://lplaygo.com/e/xyz"},
        # The site mislabels hosters: key "vidzy" can hold a Lulustream URL.
        "2": {"vidzy": "https://lplaygo.com/e/two", "luluvid": "https://vidara.so/e/q"},
        "3": {"vidzy": "https://vidzy.live/embed-three.html"},
    },
}


def test_lulu_hosts_detected():
    assert is_lulu_url("https://lplaygo.com/e/x")
    assert is_lulu_url("https://lulustream.com/e/x")
    assert not is_lulu_url("https://vidzy.live/embed-x.html")


def test_episode_prefers_lulustream_and_falls_back_to_vidzy():
    eps = {e.number: e for e in ScrapingService(lazy=True).parse_episodes_from_json(json.dumps(PLAYERS))}
    assert eps[1].playerUrl == "https://lplaygo.com/e/xyz" and eps[1].downloadPageUrl == "https://lplaygo.com/e/xyz"
    assert eps[2].playerUrl == "https://lplaygo.com/e/two"
    assert eps[3].playerUrl.startswith("https://vidzy.live/embed-three")
    assert eps[3].downloadPageUrl.endswith("/d/three_n")


def test_parse_lulu_sources_plain_jwplayer_config():
    html = '<script>jwplayer("v").setup({sources:[{file:"https://cdn.tnmr.org/a/master.m3u8?t=1\\u0026s=2"}]})</script>'
    assert parse_lulu_sources(html) == ["https://cdn.tnmr.org/a/master.m3u8?t=1&s=2"]


MASTER = (
    '#EXTM3U\n\n'
    '#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="subs0",NAME="Français",LANGUAGE="fr",AUTOSELECT=YES,DEFAULT=YES,'
    'URI="https://cdn.tnmr.org/lang/fre/index.m3u8?t=1&s=2"\n\n'
    '#EXT-X-STREAM-INF:PROGRAM-ID=1,BANDWIDTH=1587783,RESOLUTION=1280x720,SUBTITLES="subs0"\n'
    'https://cdn.tnmr.org/v_h/index-v1-a1.m3u8?t=1&s=2\n'
)


def test_master_is_split_into_muxed_variant_and_subtitle_track():
    from animelab.services.extractors.lulustream import parse_lulu_master
    from animelab.services.media.contracts import validate_hls_capabilities

    video, subs = parse_lulu_master(MASTER, "https://cdn.tnmr.org/m/master.m3u8")
    assert video == "https://cdn.tnmr.org/v_h/index-v1-a1.m3u8?t=1&s=2"
    assert subs[0]["url"].startswith("https://cdn.tnmr.org/lang/fre/index.m3u8")
    assert subs[0]["lang"] == "fr" and subs[0]["label"] == "Français"
    # The raw master is what used to fail with "pistes séparées non prises en charge".
    import pytest
    from animelab.services.media.contracts import UnsupportedMedia
    with pytest.raises(UnsupportedMedia):
        validate_hls_capabilities(MASTER)
    # The variant (AES-128, muxed audio) is accepted by the native engine.
    validate_hls_capabilities('#EXTM3U\n#EXT-X-KEY:METHOD=AES-128,URI="k"\n#EXTINF:10,\nseg.ts\n')


def test_media_playlist_is_left_alone():
    from animelab.services.extractors.lulustream import parse_lulu_master
    url = "https://cdn.tnmr.org/v/index.m3u8"
    assert parse_lulu_master("#EXTM3U\n#EXTINF:10,\nseg.ts\n", url) == (url, [])


def test_hls_webvtt_segments_are_merged_without_duplicates():
    from animelab.services.subtitles.service import merge_webvtt_segments, hls_playlist_segments, is_hls_playlist
    assert is_hls_playlist("#EXTM3U\n#EXTINF:10,\nseg-1.vtt")
    assert hls_playlist_segments("#EXTM3U\n#EXTINF:10,\nseg-1.vtt?x=1\n", "https://h/a/i.m3u8") == ["https://h/a/seg-1.vtt?x=1"]
    cue = "00:00:11.000 --> 00:00:12.000\nBonjour"
    merged = merge_webvtt_segments([
        "WEBVTT\r\n\r\n",
        f"WEBVTT\r\nX-TIMESTAMP-MAP=MPEGTS:0,LOCAL:00:00:00.000\r\n\r\n{cue}\r\n\r\n",
        f"WEBVTT\r\n\r\n{cue}\r\n\r\n00:00:13.000 --> 00:00:14.000\nSalut",
    ])
    assert merged.startswith("WEBVTT\n\n") and merged.count("WEBVTT") == 1
    assert merged.count("Bonjour") == 1 and "Salut" in merged and "X-TIMESTAMP-MAP" not in merged


def test_fetch_hls_webvtt_downloads_every_segment():
    import asyncio
    from animelab.services.subtitles.service import fetch_hls_webvtt

    class Resp:
        def __init__(self, text): self.text = text
        def raise_for_status(self): pass

    class Client:
        async def get(self, url, headers=None):
            return Resp(f"WEBVTT\n\n00:00:0{url[-5]}.000 --> 00:00:0{url[-5]}.500\nL{url[-5]}")

    playlist = "#EXTM3U\n#EXTINF:10,\nhttps://h/seg-1.vtt\n#EXTINF:10,\nhttps://h/seg-2.vtt\n"
    out = asyncio.run(fetch_hls_webvtt(Client(), playlist, "https://h/i.m3u8"))
    assert "L1" in out and "L2" in out


def test_luplaylu_and_cdn_tnmr_detected():
    from animelab.services.extractors.lulustream import is_lulu_cdn_url

    assert is_lulu_url("https://luplaylu.com/e/abc")
    assert is_lulu_cdn_url("https://cdn1015.cdn-tnmr.org/x.m3u8")
    assert is_lulu_cdn_url("https://a.tnmr.org/x.m3u8")
    assert not is_lulu_cdn_url("https://example.com/x.m3u8")


def test_lulustream_extractor_propagates_redirect_ua_and_rejects_403_master(monkeypatch):
    import asyncio
    import httpx
    from animelab.services.extractors.lulustream import LulustreamExtractor
    from animelab.services.network.http import source_http

    embed_html = '<script>jwplayer("v").setup({sources:[{file:"https://cdn1015.cdn-tnmr.org/hls2/01/master.m3u8?t=1"}]})</script>'
    webview_ua = "Mozilla/5.0 (X11; Linux x86_64) HeadlessChrome/158.0.0.0 Safari/537.36"

    monkeypatch.setattr(
        source_http,
        "_effective_user_agent",
        lambda state: webview_ua if state.domain == "luplaylu.com" else None,
    )

    seen_master_headers = []
    master_status = 200

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "lplaygo.com":
            return httpx.Response(301, headers={"Location": "https://luplaylu.com/e/abc"})
        if request.url.host == "luplaylu.com":
            return httpx.Response(200, text=embed_html)
        if request.url.host == "cdn1015.cdn-tnmr.org":
            seen_master_headers.append(dict(request.headers))
            if master_status != 200:
                return httpx.Response(master_status, text="Forbidden")
            return httpx.Response(200, text=MASTER)
        raise AssertionError(f"Unexpected host: {request.url}")

    ext = LulustreamExtractor()
    monkeypatch.setattr(
        ext,
        "create_async_client",
        lambda **kwargs: httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
            follow_redirects=True,
            headers=kwargs.get("headers"),
        ),
    )

    res = asyncio.run(ext.extract("https://lplaygo.com/e/abc"))
    assert res is not None
    assert res.video_url == "https://cdn.tnmr.org/v_h/index-v1-a1.m3u8?t=1&s=2"
    assert seen_master_headers[0]["user-agent"] == webview_ua
    assert seen_master_headers[0]["referer"] == "https://luplaylu.com/"
    assert res.headers["User-Agent"] == webview_ua
    assert res.headers["Referer"] == "https://luplaylu.com/"
    assert res.subtitles[0]["headers"] == res.headers

    master_status = 403
    assert asyncio.run(ext.extract("https://lplaygo.com/e/abc")) is None


def test_fetch_hls_webvtt_retries_503_and_respects_cancel(monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock
    import httpx
    from animelab.services.subtitles.service import fetch_hls_webvtt

    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    attempts = {"seg1": 0}

    class Resp:
        def __init__(self, status_code, text):
            self.status_code = status_code
            self.text = text

        def raise_for_status(self):
            if self.status_code >= 400:
                req = httpx.Request("GET", "https://h/seg-1.vtt")
                raise httpx.HTTPStatusError("err", request=req, response=httpx.Response(self.status_code, request=req))

    class Client:
        async def get(self, url, headers=None):
            if url.endswith("seg-1.vtt"):
                attempts["seg1"] += 1
                if attempts["seg1"] == 1:
                    return Resp(503, "Service Unavailable")
            return Resp(200, f"WEBVTT\n\n00:00:0{url[-5]}.000 --> 00:00:0{url[-5]}.500\nL{url[-5]}")

    playlist = "#EXTM3U\n#EXTINF:10,\nhttps://h/seg-1.vtt\n#EXTINF:10,\nhttps://h/seg-2.vtt\n"
    out = asyncio.run(fetch_hls_webvtt(Client(), playlist, "https://h/i.m3u8", concurrency=2, retries=3))
    assert attempts["seg1"] == 2
    assert "L1" in out and "L2" in out

    cancelled_calls = []

    class CancelClient:
        async def get(self, url, headers=None):
            cancelled_calls.append(url)
            return Resp(200, "")

    out_cancelled = asyncio.run(
        fetch_hls_webvtt(CancelClient(), playlist, "https://h/i.m3u8", cancel_check=lambda: True)
    )
    assert out_cancelled == ""
    assert cancelled_calls == []


def test_stage_budget_hold_keeps_task_runs_contiguous():
    import asyncio
    import threading
    from animelab.models.download_task import DownloadTask
    from animelab.services.downloads.stages.budget import StageBudget

    async def scenario():
        budget = StageBudget(1)
        first, second = DownloadTask(), DownloadTask()
        order = []
        second_started = threading.Event()

        def step(label):
            order.append(label)

        async def run_first():
            async with budget.hold(first):
                await budget.run(first, {}, step, "first-assemble")
                await asyncio.sleep(0.02)
                await budget.run(first, {}, step, "first-mux")

        async def run_second():
            await asyncio.sleep(0.005)
            await budget.run(second, {}, lambda: (second_started.set(), order.append("second")))

        await asyncio.gather(run_first(), run_second())
        assert order == ["first-assemble", "first-mux", "second"]
        assert second_started.is_set()
        assert budget.active == 0

    asyncio.run(scenario())


def test_ytdlp_fallback_rejects_generic_embed_html_response(monkeypatch):
    import asyncio
    import sys
    import types
    from animelab.services.extractors.ytdlp_fallback import YtDlpFallbackExtractor

    class FakeYoutubeDL:
        def __init__(self, opts):
            self.opts = opts

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=False):
            return {
                "extractor": "generic",
                "url": "https://luplaylu.com/e/hos0th5m1pc3",
                "ext": "html",
            }

    fake_ytdlp = types.ModuleType("yt_dlp")
    fake_ytdlp.YoutubeDL = FakeYoutubeDL
    fake_net = types.ModuleType("yt_dlp.networking")
    fake_common = types.ModuleType("yt_dlp.networking.common")
    fake_common.Response = object
    fake_exc = types.ModuleType("yt_dlp.networking.exceptions")
    fake_exc.HTTPError = Exception
    monkeypatch.setitem(sys.modules, "yt_dlp", fake_ytdlp)
    monkeypatch.setitem(sys.modules, "yt_dlp.networking", fake_net)
    monkeypatch.setitem(sys.modules, "yt_dlp.networking.common", fake_common)
    monkeypatch.setitem(sys.modules, "yt_dlp.networking.exceptions", fake_exc)

    result = asyncio.run(YtDlpFallbackExtractor().extract("https://luplaylu.com/e/hos0th5m1pc3"))
    assert result is None


def test_cancel_download_clears_orphaned_verification_block(monkeypatch):
    from animelab.models.download_task import DownloadStatus, DownloadTask
    from animelab.services.downloads.manager import DownloadManagerService
    from animelab.services.library.service import library_service
    from animelab.services.network.http import source_http

    manager = DownloadManagerService()
    monkeypatch.setattr(library_service, "save_task", lambda task: None)
    monkeypatch.setattr(manager, "broadcast_update", lambda task: None)
    monkeypatch.setattr(manager, "_trigger_process_queue", lambda: None)

    url_one = "https://luplaylu.test/e/ep8"
    url_two = "https://luplaylu.test/e/ep9"
    state = source_http.state(url_one)
    old = (state.blocked_url, state.blocked_scope, state.last_error)
    try:
        state.blocked_url = url_one
        state.blocked_scope = "domain"
        state.last_error = "challenge"

        first = DownloadTask(
            status=DownloadStatus.VERIFICATION_REQUIRED,
            verificationUrl=url_one,
            fileUrl=url_one,
            downloadPageUrl=url_one,
        )
        second = DownloadTask(
            status=DownloadStatus.VERIFICATION_REQUIRED,
            verificationUrl=url_two,
            fileUrl=url_two,
            downloadPageUrl=url_two,
        )
        manager.tasks = {first.id: first, second.id: second}

        assert manager.cancel_download(first.id)
        assert state.blocked_url == url_one

        assert manager.cancel_download(second.id)
        assert state.blocked_url is None
        assert state.last_error is None
    finally:
        state.blocked_url, state.blocked_scope, state.last_error = old


def test_merge_webvtt_segments_handles_advancing_timestamp_map_and_cue_ids():
    from animelab.services.subtitles.service import merge_webvtt_segments

    merged_relative = merge_webvtt_segments([
        (
            "WEBVTT\r\n"
            "X-TIMESTAMP-MAP=MPEGTS:90000,LOCAL:00:00:00.000\r\n\r\n"
            "NOTE Segment 0\r\n\r\n"
            "1\r\n"
            "00:00:01.000 --> 00:00:04.000\r\n"
            "Premiere ligne\r\n\r\n"
            "2\r\n"
            "00:00:08.000 --> 00:00:10.000\r\n"
            "Fin seg 0"
        ),
        (
            "WEBVTT\r\n"
            "X-TIMESTAMP-MAP=MPEGTS:990000,LOCAL:00:00:00.000\r\n\r\n"
            "1\r\n"
            "00:00:01.500 --> 00:00:03.500\r\n"
            "Apres dix secondes"
        ),
    ])
    assert "NOTE Segment 0" not in merged_relative
    assert "X-TIMESTAMP-MAP" not in merged_relative
    assert "00:00:11.500 --> 00:00:13.500\nApres dix secondes" in merged_relative
    assert merged_relative.index("Fin seg 0") < merged_relative.index("Apres dix secondes")

    # Constant X-TIMESTAMP-MAP keeps cues unshifted, strips segment-local cue IDs, and deduplicates.
    merged_constant = merge_webvtt_segments([
        "WEBVTT\nX-TIMESTAMP-MAP=MPEGTS:900000,LOCAL:00:00:00.000\n\n2\n00:00:08.000 --> 00:00:12.000\nFrontiere\n",
        "WEBVTT\nX-TIMESTAMP-MAP=MPEGTS:900000,LOCAL:00:00:00.000\n\n1\n00:00:08.000 --> 00:00:12.000\nFrontiere\n\n2\n00:00:12.000 --> 00:00:14.000\nB\n",
    ])
    assert merged_constant.count("Frontiere") == 1
    assert "00:00:08.000 --> 00:00:12.000\nFrontiere" in merged_constant
    assert "00:00:12.000 --> 00:00:14.000\nB" in merged_constant


def test_assemble_hls_preserves_continuous_ts_pts_without_concat_drift(tmp_path, monkeypatch):
    import shutil
    import subprocess
    import pytest

    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.skip("FFmpeg and ffprobe required")

    from animelab.models.download_task import DownloadTask
    from animelab.services.downloads.manager import DownloadManagerService
    from animelab.services.library.service import library_service

    # Produce staggered A/V HLS segments (audio offset early so TS segment format.duration
    # exceeds true video PTS length, reproducing Lulustream's concat-demuxer drift).
    src_dir = tmp_path / "hls_src"
    src_dir.mkdir()
    master_m3u8 = src_dir / "play.m3u8"
    subprocess.run([
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i", "testsrc=size=160x90:rate=24:duration=12",
        "-f", "lavfi", "-itsoffset", "-0.09", "-i", "sine=frequency=440:sample_rate=48000:duration=12",
        "-c:v", "libx264", "-preset", "ultrafast", "-g", "24", "-keyint_min", "24", "-sc_threshold", "0",
        "-c:a", "aac",
        "-f", "hls", "-hls_time", "3", "-hls_list_size", "0",
        str(master_m3u8),
    ], check=True)

    seg_files = sorted(src_dir.glob("*.ts"))
    assert len(seg_files) >= 3
    extinfs = [
        float(line.split(":", 1)[1].rstrip(","))
        for line in master_m3u8.read_text().splitlines()
        if line.startswith("#EXTINF:")
    ]

    segs_dir = tmp_path / "segments"
    segs_dir.mkdir()
    for idx, seg_file in enumerate(seg_files):
        seg_file.replace(segs_dir / f"seg_{idx:05d}.ts")

    manager = DownloadManagerService()
    manager.download_dir = str(tmp_path)
    monkeypatch.setattr(library_service, "save_task", lambda task: None)
    monkeypatch.setattr(manager, "broadcast_update", lambda task: None)

    out_mp4 = tmp_path / "episode.mp4"
    task = DownloadTask(
        animeName="Drift Test",
        episodeNumber=1,
        fileName=out_mp4.name,
        savePath=str(out_mp4),
        subtitlesJson=json.dumps([{"url": "https://cdn.test/sub.vtt", "lang": "fr", "label": "Français"}]),
    )
    ok = manager.media_pipeline._assemble_hls(
        task, out_mp4, segs_dir, len(seg_files), segment_durations=extinfs
    )
    assert ok and out_mp4.is_file()

    pts_lines = subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time", "-of", "csv=p=0", str(out_mp4)],
        text=True,
    ).splitlines()
    vtimes = sorted(float(x) for x in pts_lines if x and x != "N/A")
    assert len(vtimes) == 288
    gaps = [vtimes[i + 1] - vtimes[i] for i in range(len(vtimes) - 1) if (vtimes[i + 1] - vtimes[i]) > 0.08]
    assert gaps == [], f"Unexpected inter-segment PTS freeze gaps: {gaps}"
    assert abs((vtimes[-1] - vtimes[0]) - (12.0 - 1.0 / 24.0)) < 0.15

    # Now mux an absolute WebVTT track into MKV and confirm duration stays aligned.
    vtt_path = tmp_path / "episode.sub1.Francais.vtt"
    vtt_path.write_text("WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nDebut\n\n00:00:10.500 --> 00:00:11.800\nFin\n", encoding="utf-8")
    task.savePathSubtitle = json.dumps([str(vtt_path)])
    task.subtitlesJson = json.dumps([{"url": "https://cdn.test/sub.vtt", "lang": "fr", "label": "Français", "path": str(vtt_path)}])
    manager.media_pipeline._mux_subtitles_with_ffmpeg(task)
    assert task.savePath.endswith(".mkv")
    srt_out = subprocess.check_output(
        ["ffmpeg", "-v", "error", "-i", task.savePath, "-map", "0:s:0", "-f", "srt", "-"],
        text=True,
    )
    assert "00:00:10,500 --> 00:00:11,800" in srt_out and "Fin" in srt_out


def test_output_processor_acquire_inputs_supports_hls_webvtt_subtitles(tmp_path, monkeypatch):
    import asyncio
    from pathlib import Path
    import httpx
    import pytest

    from animelab.models.download_task import DownloadTask
    from animelab.services.downloads.manager import DownloadManagerService
    from animelab.services.library.service import library_service
    from animelab.services.media.output_processor import LocalTrack, OutputError
    from animelab.services.media.output_profiles import snapshot

    master_video = tmp_path / "ep.mp4"
    master_video.write_bytes(b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isom")

    manager = DownloadManagerService()
    manager.download_dir = str(tmp_path)
    monkeypatch.setattr(library_service, "save_task", lambda task: None)
    monkeypatch.setattr(manager, "broadcast_update", lambda task: None)
    monkeypatch.setattr("animelab.services.media.output_processor.is_safe_url", lambda url, *a, **kw: True)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/subs/index.m3u8":
            return httpx.Response(200, text="#EXTM3U\n#EXTINF:10,\nseg-1.vtt\n#EXTINF:10,\nseg-2.vtt\n")
        if request.url.path == "/subs/seg-1.vtt":
            return httpx.Response(200, text="WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nSalut\n")
        if request.url.path == "/subs/seg-2.vtt":
            return httpx.Response(200, text="WEBVTT\n\n00:00:11.000 --> 00:00:12.000\nSuite\n")
        raise AssertionError(f"Unexpected URL: {request.url}")

    monkeypatch.setattr(
        manager,
        "_create_async_client",
        lambda **kwargs: httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
            follow_redirects=True,
            headers=kwargs.get("headers"),
        ),
    )

    proc = manager.media_pipeline.output_processor
    sub_track = LocalTrack(
        id="sub:hls1",
        kind="subtitle",
        path=master_video,
        lang="fr",
        label="Français",
        codec="vtt",
        remote={"url": "https://cdn.example/subs/index.m3u8", "headers": {}},
    )
    video_track = LocalTrack(id="v:0", kind="video", path=master_video, codec="h264")
    audio_track = LocalTrack(id="a:0", kind="audio", path=master_video, codec="aac")

    task = DownloadTask(
        animeName="Test",
        episodeNumber=1,
        fileName="ep.mp4",
        savePath=str(master_video),
        outputProfileJson=snapshot({"mode": "MKV_SOFT"}),
    )
    state = {"source": str(master_video), "resources": {}}
    task.mediaJson = json.dumps({"outputState": state})

    monkeypatch.setattr(proc, "inventory", lambda t, create_master=False: ([video_track, audio_track, sub_track], {"streams": [], "format": {}}))
    monkeypatch.setattr(proc, "select", lambda t, tracks: tracks)

    asyncio.run(proc.acquire_inputs(task))
    resources = json.loads(task.mediaJson)["outputState"]["resources"]
    cached_sub = Path(resources["sub:hls1"]["path"])
    assert cached_sub.is_file() and cached_sub.suffix == ".vtt"
    merged_text = cached_sub.read_text(encoding="utf-8")
    assert "Salut" in merged_text and "Suite" in merged_text

    # Audio tracks pointing to .m3u8 playlists remain rejected.
    bad_audio = LocalTrack(
        id="a:hls1",
        kind="audio",
        path=master_video,
        codec="aac",
        remote={"url": "https://cdn.example/audio/index.m3u8", "headers": {}},
    )
    monkeypatch.setattr(proc, "select", lambda t, tracks: [video_track, bad_audio])
    with pytest.raises(OutputError, match="segmenté"):
        asyncio.run(proc.acquire_inputs(task))


# --- Expired / deleted hoster files: explicit error, no retries --------------------------------

EXPIRED_HTML = (
    '<html><body><center><div>File is no longer available as it expired or has been deleted.'
    '</div></center></body></html>'
)


def _lulu_extractor_with(monkeypatch, handler):
    import httpx
    from animelab.services.extractors.lulustream import LulustreamExtractor

    ext = LulustreamExtractor()
    monkeypatch.setattr(
        ext,
        "create_async_client",
        lambda **kwargs: httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
            follow_redirects=True,
            headers=kwargs.get("headers"),
        ),
    )
    return ext


def test_is_lulu_unavailable_page_detects_removal_notice():
    from animelab.services.extractors.lulustream import is_lulu_unavailable_page

    assert is_lulu_unavailable_page(EXPIRED_HTML)
    assert is_lulu_unavailable_page("<p>File Not Found</p>")
    assert not is_lulu_unavailable_page('<script>jwplayer("v").setup({sources:[{file:"https://c/x.m3u8"}]})</script>')
    assert not is_lulu_unavailable_page("")


def test_lulustream_extractor_raises_media_unavailable_on_expired_page_and_410(monkeypatch):
    import asyncio
    import httpx
    import pytest
    from animelab.errors import MediaUnavailableError

    status = {"code": 200}

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status["code"], text=EXPIRED_HTML)

    ext = _lulu_extractor_with(monkeypatch, handler)
    with pytest.raises(MediaUnavailableError) as info:
        asyncio.run(ext.extract("https://lplaygo.com/e/gone"))
    assert info.value.code == "media_unavailable"
    assert info.value.retryable is False
    assert info.value.hoster == "Lulustream"
    assert "Lulustream" in str(info.value)

    status["code"] = 410
    with pytest.raises(MediaUnavailableError):
        asyncio.run(ext.extract("https://lplaygo.com/e/gone"))

    # A plain server error stays a soft failure (retry-able), not a permanent removal.
    status["code"] = 503
    assert asyncio.run(ext.extract("https://lplaygo.com/e/gone")) is None


def test_extractor_registry_does_not_fall_back_to_ytdlp_for_unavailable_media(monkeypatch):
    import asyncio
    import pytest
    from animelab.errors import MediaUnavailableError
    from animelab.services.extractors.registry import ExtractorRegistry

    registry = ExtractorRegistry()
    registry._ensure_loaded()
    fallback_calls = []

    async def lulu_extract(self, url, referer=None, preferred_quality=None):
        raise MediaUnavailableError(hoster="Lulustream", url=url)

    async def fallback_extract(url, referer=None, preferred_quality=None):
        fallback_calls.append(url)
        return None

    lulu = registry.find_extractor("https://lplaygo.com/e/gone")
    monkeypatch.setattr(type(lulu), "extract", lulu_extract)
    monkeypatch.setattr(registry._fallback_extractor, "extract", fallback_extract)

    with pytest.raises(MediaUnavailableError):
        asyncio.run(registry.extract("https://lplaygo.com/e/gone"))
    assert fallback_calls == []


def _imported_task(source="french-manga"):
    from animelab.models.download_task import DownloadTask

    return DownloadTask(
        animeName="Sparks",
        episodeNumber=6,
        fileName="Sparks - Episode 6 [VF].mp4",
        fileUrl="https://lplaygo.com/e/gone",
        source=source,
    )


def test_resolve_imported_surfaces_media_unavailable_instead_of_generic_error():
    import asyncio
    import pytest
    from animelab.errors import MediaUnavailableError
    from animelab.services.sources.resolvers import resolve_imported

    class Ctx:
        async def resolve_imported_video_stream(self, url, **kwargs):
            raise MediaUnavailableError(hoster="Lulustream", url=url)

    task = _imported_task()
    with pytest.raises(MediaUnavailableError):
        asyncio.run(resolve_imported(Ctx(), task, task.fileUrl, False))


def test_resolve_imported_builtin_source_generic_error_names_the_source():
    import asyncio
    import pytest
    from animelab.services.sources.resolvers import resolve_imported

    class Ctx:
        async def resolve_imported_video_stream(self, url, **kwargs):
            return None

    task = _imported_task("french-manga")
    with pytest.raises(ValueError) as info:
        asyncio.run(resolve_imported(Ctx(), task, task.fileUrl, False))
    assert "(french-manga)" in str(info.value)
    assert "importée" not in str(info.value)


def test_transfer_worker_fails_fast_without_retries_on_media_unavailable(tmp_path, monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock
    from animelab.errors import MediaUnavailableError
    from animelab.models.download_task import DownloadStatus
    from animelab.services.downloads.manager import DownloadManagerService
    from animelab.services.downloads.stages.transfer import TransferWorker
    from animelab.services.library.service import library_service

    manager = DownloadManagerService()
    manager.download_dir = str(tmp_path)
    monkeypatch.setattr(manager, "broadcast_update", lambda task: None)
    monkeypatch.setattr(manager, "_recover_muxed_file", lambda task: None)
    monkeypatch.setattr(library_service, "save_task", lambda task: None)

    worker = TransferWorker(manager)
    resolve = AsyncMock(side_effect=MediaUnavailableError(hoster="Lulustream", url="https://lplaygo.com/e/gone"))
    monkeypatch.setattr(worker.resolvers, "resolve", resolve)
    sleeps = []

    async def fake_sleep(delay):
        sleeps.append(delay)

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)

    task = _imported_task()
    task.savePath = str(tmp_path / "ep.mp4")
    asyncio.run(worker._execute_download(task))

    assert task.status == DownloadStatus.FAILED
    assert task.retryCount == 0
    assert resolve.await_count == 1
    assert sleeps == []
    assert "Lulustream" in task.error and "Reprise" not in task.error


def test_lulu_master_fallback_url_strips_lang_urlset():
    from animelab.services.extractors.lulustream import lulu_master_fallback_url

    with_lang = "https://cdn.tnmr.org/hls2/01/00001/,abc_h,lang/eng/abc_eng,.urlset/master.m3u8?t=1"
    assert lulu_master_fallback_url(with_lang) == "https://cdn.tnmr.org/hls2/01/00001/,abc_h,.urlset/master.m3u8?t=1"
    assert lulu_master_fallback_url("https://cdn.tnmr.org/hls2/01/00001/,abc_h,.urlset/master.m3u8?t=1") == ""
    assert lulu_master_fallback_url("") == ""


def test_lulustream_extractor_retries_plain_master_when_lang_urlset_404s(monkeypatch):
    import asyncio
    import httpx

    lang_master = "https://cdn1015.cdn-tnmr.org/hls2/01/00001/,abc_h,lang/eng/abc_eng,.urlset/master.m3u8?t=1"
    plain_master = "https://cdn1015.cdn-tnmr.org/hls2/01/00001/,abc_h,.urlset/master.m3u8?t=1"
    embed_html = f'<script>jwplayer("v").setup({{sources:[{{file:"{lang_master}"}}]}})</script>'
    requested_urls = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested_urls.append(str(request.url))
        if request.url.host == "lplaygo.com":
            return httpx.Response(200, text=embed_html)
        if str(request.url) == lang_master:
            return httpx.Response(404, text="Not Found")
        if str(request.url) == plain_master:
            return httpx.Response(200, text=MASTER)
        raise AssertionError(f"Unexpected URL: {request.url}")

    ext = _lulu_extractor_with(monkeypatch, handler)
    res = asyncio.run(ext.extract("https://lplaygo.com/e/abc"))
    assert res is not None
    assert res.video_url == "https://cdn.tnmr.org/v_h/index-v1-a1.m3u8?t=1&s=2"
    assert requested_urls == ["https://lplaygo.com/e/abc", lang_master, plain_master]
