import json

from animelab.services.extractors.lulustream import is_lulu_url, parse_lulu_sources
from animelab.services.scraping_service import ScrapingService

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
    from animelab.services.media_contracts import validate_hls_capabilities

    video, subs = parse_lulu_master(MASTER, "https://cdn.tnmr.org/m/master.m3u8")
    assert video == "https://cdn.tnmr.org/v_h/index-v1-a1.m3u8?t=1&s=2"
    assert subs[0]["url"].startswith("https://cdn.tnmr.org/lang/fre/index.m3u8")
    assert subs[0]["lang"] == "fr" and subs[0]["label"] == "Français"
    # The raw master is what used to fail with "pistes séparées non prises en charge".
    import pytest
    from animelab.services.media_contracts import UnsupportedMedia
    with pytest.raises(UnsupportedMedia):
        validate_hls_capabilities(MASTER)
    # The variant (AES-128, muxed audio) is accepted by the native engine.
    validate_hls_capabilities('#EXTM3U\n#EXT-X-KEY:METHOD=AES-128,URI="k"\n#EXTINF:10,\nseg.ts\n')


def test_media_playlist_is_left_alone():
    from animelab.services.extractors.lulustream import parse_lulu_master
    url = "https://cdn.tnmr.org/v/index.m3u8"
    assert parse_lulu_master("#EXTM3U\n#EXTINF:10,\nseg.ts\n", url) == (url, [])


def test_hls_webvtt_segments_are_merged_without_duplicates():
    from animelab.services.subtitle_service import merge_webvtt_segments, hls_playlist_segments, is_hls_playlist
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
    from animelab.services.subtitle_service import fetch_hls_webvtt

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
    from animelab.services.source_http import source_http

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
    from animelab.services.subtitle_service import fetch_hls_webvtt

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
    from animelab.services.download_stages.budget import StageBudget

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
    from animelab.services.download_manager import DownloadManagerService
    from animelab.services.library_service import library_service
    from animelab.services.source_http import source_http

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
