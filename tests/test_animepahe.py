from animelab.services.extensions.service import extension_service
from animelab.services.sources.french_manga import scraping_service
from animelab.services.sources.voiranime import voiranime_service
import json
from unittest.mock import patch, AsyncMock
import pytest
from fastapi.testclient import TestClient

from run import app
from animelab.security.policy import is_safe_url
from animelab.services.sources.animepahe import animepahe_service
from animelab.models.anime import AnimeResult, AnimeDetail


@pytest.fixture(autouse=True)
def isolated_feed_cache(monkeypatch):
    # Mocked API payloads must never overwrite the application's persistent feed.
    original = animepahe_service.latest_cache, animepahe_service.last_cache_time
    monkeypatch.setattr(animepahe_service, '_save_persistent_cache', lambda: None)
    yield
    animepahe_service.latest_cache, animepahe_service.last_cache_time = original


@pytest.mark.asyncio
async def test_animepahe_search_parsing():
    mock_payload = {
        "total": 2,
        "data": [
            {
                "id": 101,
                "title": "Sousou no Frieren",
                "session": "frieren123",
                "poster": "https://i.animepahe.ru/posters/frieren.jpg",
                "type": "TV",
                "episodes": 28,
                "status": "Finished",
                "season": "Fall",
                "year": 2023
            },
            {
                "id": 102,
                "title": "Frieren Special",
                "session": "frieren_sp",
                "poster": "https://i.animepahe.ru/posters/frieren_sp.jpg",
                "type": "Special",
                "episodes": 1,
                "status": "Finished",
                "season": "",
                "year": 2024
            }
        ]
    }

    with patch.object(animepahe_service, "_fetch_api", new_callable=AsyncMock) as mock_api:
        mock_api.return_value = mock_payload
        results = await animepahe_service.search_anime("frieren")

        assert len(results) == 2
        assert results[0].title == "Sousou no Frieren"
        assert results[0].source == "animepahe"
        assert "frieren123" in results[0].url
        assert "28" in results[0].episodeInfo
        assert "Fall 2023" in results[0].episodeInfo


@pytest.mark.asyncio
async def test_animepahe_airing_releases():
    mock_airing = {
        "total": 1,
        "data": [
            {
                "id": 201,
                "anime_id": 55,
                "anime_title": "Oshi no Ko Season 2",
                "anime_session": "oshisession",
                "episode": 11,
                "snapshot": "https://i.animepahe.ru/snapshots/oshi.jpg"
            }
        ]
    }

    with patch.object(animepahe_service, "_fetch_api", new_callable=AsyncMock) as mock_api:
        mock_api.return_value = mock_airing
        await animepahe_service.refresh_cache()
        releases = await animepahe_service.get_latest_releases()

        assert len(releases) >= 1
        found = [r for r in releases if r.title == "Oshi no Ko Season 2"]
        assert len(found) == 1
        assert found[0].episodeInfo == "Épisode 11"
        assert found[0].source == "animepahe"


@pytest.mark.asyncio
async def test_animepahe_detail_and_multi_page_episodes():
    sample_detail_html = """
    <!DOCTYPE html>
    <html>
    <head>
        <meta name="id" content="98765">
    </head>
    <body>
        <h1 class="title-wrapper">Sousou no Frieren</h1>
        <div class="anime-synopsis">L'histoire suit l'elfe Frieren après la défaite du roi démon.</div>
        <div class="anime-genre">
            <a href="/genre/adventure">Adventure</a>
            <a href="/genre/fantasy">Fantasy</a>
        </div>
        <div class="anime-poster">
            <a href="https://i.animepahe.ru/posters/frieren_large.jpg"></a>
        </div>
    </body>
    </html>
    """

    page_1_releases = {
        "current_page": 1,
        "last_page": 2,
        "data": [
            {"id": 1, "episode": 1, "session": "ep1session", "snapshot": "https://i.animepahe.ru/ep1.jpg", "title": "Épisode 1"}
        ]
    }
    page_2_releases = {
        "current_page": 2,
        "last_page": 2,
        "data": [
            {"id": 2, "episode": 2, "session": "ep2session", "snapshot": "https://i.animepahe.ru/ep2.jpg", "title": "Épisode 2"}
        ]
    }

    async def mock_fetch_api_side_effect(path, timeout=8.0):
        if "page=1" in path:
            return page_1_releases
        if "page=2" in path:
            return page_2_releases
        return None

    class MockResponse:
        status_code = 200
        text = sample_detail_html

    class MockAsyncClient:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            pass
        async def get(self, url):
            return MockResponse()

    with patch.object(animepahe_service, "_get_async_client", return_value=MockAsyncClient()):
        with patch.object(animepahe_service, "_fetch_api", side_effect=mock_fetch_api_side_effect):
            detail = await animepahe_service.get_anime_detail("https://animepahe.ru/anime/oshisession")

            assert detail is not None
            assert detail.title == "Sousou no Frieren"
            assert "Frieren" in detail.synopsis
            assert "Adventure" in detail.genres
            assert len(detail.episodes) == 2
            assert detail.episodes[0].number == 1
            assert detail.episodes[1].number == 2
            assert "ep1session" in detail.episodes[0].playerUrl
            assert "ep2session" in detail.episodes[1].playerUrl


@pytest.mark.asyncio
async def test_animepahe_get_episode_sources():
    sample_play_html = """
    <div id="resolutionMenu">
        <button class="dropdown-item" data-src="https://kwik.cx/e/abc1" data-resolution="720" data-audio="jpn">720p</button>
        <button class="dropdown-item" data-src="https://kwik.cx/e/abc2" data-resolution="1080" data-audio="jpn">1080p</button>
    </div>
    """

    class MockResponse:
        status_code = 200
        text = sample_play_html

    class MockAsyncClient:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            pass
        async def get(self, url):
            return MockResponse()

    with patch.object(animepahe_service, "_get_async_client", return_value=MockAsyncClient()):
        sources = await animepahe_service.get_episode_sources("https://animepahe.ru/play/frieren/ep1")

        assert len(sources) == 2
        assert sources[0]["quality"] == "720p"
        assert sources[0]["url"] == "https://kwik.cx/e/abc1"
        assert sources[1]["quality"] == "1080p"
        assert sources[1]["url"] == "https://kwik.cx/e/abc2"


@pytest.mark.asyncio
async def test_kwik_stream_extraction_unpack():
    # Dean Edwards packed JavaScript embedding a direct .mp4 URL
    # eval(function(p,a,c,k,e,d)...)
    # Using try_unpack to unpack and find the mp4 stream
    packed_html = """
    <!DOCTYPE html>
    <html>
    <head><title>Kwik</title></head>
    <body>
    <script type='text/javascript'>
    eval(function(p,a,c,k,e,d){while(c--)if(k[c])p=p.replace(new RegExp('\\b'+c+'\\b','g'),k[c]);return p;}('const 0="1://2.3/4.5";',6,6,'video_src|https|na-01.kwik|cx|teststream|mp4'.split('|')))
    </script>
    </body>
    </html>
    """

    class MockResponse:
        status_code = 200
        text = packed_html
        def raise_for_status(self): pass

    class MockAsyncClient:
        def __init__(self, *args, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            pass
        async def get(self, url):
            return MockResponse()

    with patch("animelab.services.sources.animepahe.source_http.async_client", side_effect=MockAsyncClient):
        stream_url = await animepahe_service.extract_kwik_stream("https://kwik.cx/e/testembed")
        assert stream_url is not None
        assert "https://na-01.kwik.cx/teststream.mp4" in stream_url


def test_animepahe_security_ssrf_whitelist():
    from animelab.security.policy import ALLOWED_SCRAPING_DOMAINS

    # Whitelisted legitimate AnimePahe and Kwik domains
    assert is_safe_url("https://animepahe.ru/anime/test", allowed_domains=ALLOWED_SCRAPING_DOMAINS) is True
    assert is_safe_url("https://animepahe.com/api?m=search&q=naruto", allowed_domains=ALLOWED_SCRAPING_DOMAINS) is True
    assert is_safe_url("https://kwik.cx/e/123456", allowed_domains=ALLOWED_SCRAPING_DOMAINS) is True
    assert is_safe_url("https://i.animepahe.com/posters/123.jpg", allowed_domains=ALLOWED_SCRAPING_DOMAINS) is True

    # Malicious or SSRF payloads must be rejected
    assert is_safe_url("http://127.0.0.1:8080/admin") is False
    assert is_safe_url("http://169.254.169.254/latest/meta-data/") is False
    assert is_safe_url("https://evil-animepahe.com.attacker.com/steal", allowed_domains=ALLOWED_SCRAPING_DOMAINS) is False
    assert is_safe_url("https://animepahe.com.evil.com/phish", allowed_domains=ALLOWED_SCRAPING_DOMAINS) is False
    assert is_safe_url("file:///etc/passwd") is False


def test_routes_animepahe_search_integration(monkeypatch):
    from animelab.services.sources.french_stream import french_stream_service
    from animelab.services.extensions.seanime.service import seanime_service

    monkeypatch.setattr(scraping_service, 'search_anime', AsyncMock(return_value=[]))
    monkeypatch.setattr(voiranime_service, 'search_anime', AsyncMock(return_value=[]))
    monkeypatch.setattr(french_stream_service, 'search_anime', AsyncMock(return_value=[]))
    monkeypatch.setattr(extension_service, 'get_enabled_container_sources', lambda: [])
    monkeypatch.setattr(seanime_service, 'get_enabled_sources', lambda: [])
    client = TestClient(app)

    # 1. Search with source=animepahe
    mock_results = [
        AnimeResult(
            id="1",
            title="Dandadan",
            imageUrl="https://i.animepahe.ru/dandadan.jpg",
            url="https://animepahe.ru/anime/dandadan",
            version="VOST / Sub",
            type="Anime",
            episodeInfo="Épisode 12",
            source="animepahe"
        )
    ]

    with patch.object(animepahe_service, "search_anime", new_callable=AsyncMock) as mock_search:
        mock_search.return_value = mock_results

        resp = client.get('/search?q=dandadan&source=animepahe', follow_redirects=False)
        assert resp.status_code == 303
        assert resp.headers['location'] == '/app/?q=dandadan&source=animepahe&search=1'
        mock_search.assert_not_awaited()

    # 2. Search API with source=all includes animepahe
    with patch.object(animepahe_service, "search_anime", new_callable=AsyncMock) as mock_search:
        mock_search.return_value = mock_results

        resp = client.get("/api/search?q=dandadan&source=all")
        assert resp.status_code == 200
        data = resp.json()
        assert any(item.get("source") == "animepahe" and "Dandadan" in item.get("title", "") for item in data)


@pytest.mark.asyncio
async def test_resolve_stream_animepahe():
    client = TestClient(app)

    with patch.object(animepahe_service, "get_episode_sources", new_callable=AsyncMock) as mock_sources:
        mock_sources.return_value = [
            {"name": "Kwik 720p (VO (Sub))", "server": "kwik", "quality": "720p", "url": "https://kwik.cx/e/ep720", "audio": "jpn"},
            {"name": "Kwik 1080p (VO (Sub))", "server": "kwik", "quality": "1080p", "url": "https://kwik.cx/e/ep1080", "audio": "jpn"},
        ]
        with patch.object(animepahe_service, "extract_kwik_stream", new_callable=AsyncMock) as mock_kwik:
            mock_kwik.return_value = "https://stream.kwik.cx/video720.mp4"

            resp = client.get(
                "/api/media/stream/resolve",
                params={
                    "animeName": "Test Anime",
                    "episodeNumber": 1,
                    "episodeUrl": "https://animepahe.ru/play/session/ep1",
                    "source": "animepahe"
                }
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["success"] is True
            assert data["serverType"] == "kwik"
            assert data["streamUrl"] == "https://stream.kwik.cx/video720.mp4"
            assert "Kwik 720p (VO (Sub))" in data["qualities"]


@pytest.mark.asyncio
async def test_animepahe_episode_size_estimation_avoids_kwik_spam():
    from animelab.services.downloads.manager import download_manager

    with patch.object(animepahe_service, "get_episode_sources", new_callable=AsyncMock) as mock_sources:
        mock_sources.return_value = [
            {"name": "Kwik 360p (VO (Sub))", "server": "kwik", "quality": "360p", "url": "https://kwik.cx/e/ep360", "audio": "jpn"},
            {"name": "Kwik 720p (VO (Sub))", "server": "kwik", "quality": "720p", "url": "https://kwik.cx/e/ep720", "audio": "jpn"},
            {"name": "Kwik 1080p (VO (Sub))", "server": "kwik", "quality": "1080p", "url": "https://kwik.cx/e/ep1080", "audio": "jpn"},
        ]
        with patch.object(animepahe_service, "extract_kwik_stream", new_callable=AsyncMock) as mock_kwik:
            info = await download_manager.get_or_resolve_episode_info(
                "https://animepahe.ru/play/session/ep1",
                preferred_quality="720p"
            )

            # extract_kwik_stream must NOT be called to avoid rate-limiting Kwik
            mock_kwik.assert_not_called()

            assert info is not None
            assert info.size > 0
            assert "MB" in info.formatted_size or "Mo" in info.formatted_size
            qualities_sizes = json.loads(info.qualities_sizes_json)
            assert "Kwik 360p (VO (Sub))" in qualities_sizes
            assert "Kwik 720p (VO (Sub))" in qualities_sizes
            assert "Kwik 1080p (VO (Sub))" in qualities_sizes


@pytest.mark.asyncio
async def test_animepahe_api_challenge_normalizes_to_landing_page(monkeypatch):
    from animelab.services.network.http import VerificationRequired, source_http

    class _BlockedClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def get(self, url):
            raise VerificationRequired(url)

    state = source_http.state("https://animepahe.pw/")
    old_blocked = state.blocked_url, state.blocked_scope, state.last_error
    try:
        monkeypatch.setattr(animepahe_service, "_get_async_client", lambda **kw: _BlockedClient())
        with pytest.raises(VerificationRequired) as exc_info:
            await animepahe_service._fetch_api("/api?m=airing&page=1")
        assert exc_info.value.url == "https://animepahe.pw/"
        assert state.blocked_url == "https://animepahe.pw/"
        assert state.blocked_scope == "domain"
    finally:
        with state.condition:
            state.blocked_url, state.blocked_scope, state.last_error = old_blocked


@pytest.mark.asyncio
async def test_animepahe_sources_beautifulsoup_and_pickdownload_fallback(monkeypatch):
    play_html = """
    <div id="resolutionMenu">
        <button data-audio="eng" data-av1="0" class="item" data-resolution="1080" data-src="https://kwik.si/e/eng1080" data-fansub="SubsPlease">1080p</button>
    </div>
    """
    pick_html = """
    <div id="pickDownload">
        <a href="https://pahe.win/AbCdEf" target="_blank">SubsPlease · 720p (120MB)</a>
    </div>
    """

    def _client_for(body):
        class _Resp:
            status_code = 200
            text = body

        class _Client:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                pass

            async def get(self, url):
                assert "animepahe." in url
                return _Resp()

        return _Client()

    monkeypatch.setattr(animepahe_service, "_get_async_client", lambda **kw: _client_for(play_html))
    sources = await animepahe_service.get_episode_sources("https://animepahe.ru/play/sess/ep1")
    assert len(sources) == 1
    assert sources[0]["url"] == "https://kwik.si/e/eng1080"
    assert sources[0]["quality"] == "1080p"
    assert sources[0]["headers"]["Referer"] == "https://kwik.si/"

    monkeypatch.setattr(animepahe_service, "_get_async_client", lambda **kw: _client_for(pick_html))
    fallback = await animepahe_service.get_episode_sources("https://animepahe.ru/play/sess/ep2")
    assert len(fallback) == 1
    assert fallback[0]["url"] == "https://pahe.win/AbCdEf"
    assert fallback[0]["quality"] == "720p"


@pytest.mark.asyncio
async def test_kwik_hunter_decode_and_pahe_win_post_flow(monkeypatch):
    from animelab.services.downloads.manager import DownloadManagerService
    from animelab.models.download_task import DownloadTask
    from animelab.services.sources.resolvers import resolve_animepahe
    from animelab.services.extractors.unpacking import unpack_kwik_hunter

    # Encode a realistic Kwik /f/ download form using Hunter (h,u,n,t,e,r) base-7 cipher.
    plain_js = '<form action="/d/token123" method="POST"><input type="hidden" name="_token" value="tok999"></form>'
    alphabet = "abcdefghi"
    base = 7
    offset = 17
    delim = alphabet[base]

    def _to_base(num: int) -> str:
        digits = []
        while num:
            digits.append(alphabet[num % base])
            num //= base
        return "".join(reversed(digits)) or alphabet[0]

    encoded_payload = delim.join(_to_base(ord(ch) + offset) for ch in plain_js) + delim
    hunter_script = (
        f'<script>eval(function(h,u,n,t,e,r){{...}}'
        f'("{encoded_payload}",66,"{alphabet}",{offset},{base},28))</script>'
    )
    decoded = unpack_kwik_hunter(hunter_script)
    assert decoded and plain_js in decoded[0]

    calls = []

    class _FakeResp:
        def __init__(self, url, text="", headers=None, status=200):
            self.url = url
            self.text = text
            self.headers = headers or {}
            self.status_code = status

        def raise_for_status(self):
            pass

    class _FakeClient:
        def __init__(self, **kw):
            self.kw = kw

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def get(self, url):
            calls.append(("GET", url, self.kw.get("headers", {})))
            if "pahe.win" in url:
                return _FakeResp(url, '<a class="btn redirect" href="https://kwik.cx/f/token123">Continue</a>')
            return _FakeResp(url, hunter_script)

        async def post(self, url, data=None, headers=None, allow_redirects=False, follow_redirects=False):
            calls.append(("POST", url, data, headers))
            return _FakeResp(url, "", headers={"location": "https://uwucdn.top/stream/video.mp4"})

    monkeypatch.setattr("animelab.services.sources.animepahe.source_http.async_client", lambda **kw: _FakeClient(**kw))

    task = DownloadTask(
        id="ap-1",
        animeName="Dandadan",
        fileName="Dandadan - Episode 1.mp4",
        fileUrl="https://pahe.win/redirect1",
        source="animepahe",
    )
    ctx = DownloadManagerService()
    direct, server, _ = await resolve_animepahe(ctx, task, task.fileUrl, skip_local=False)
    assert direct == "https://uwucdn.top/stream/video.mp4"
    assert server == "kwik"
    assert task.selectedServer == "kwik"
    assert task.requestHeaders["Referer"] == "https://pahe.win/"
    assert any(c[0] == "POST" and c[1] == "https://kwik.cx/d/token123" and c[2] == {"_token": "tok999"} for c in calls)


def test_animepahe_cdn_domains_and_headers():
    from animelab.security.policy import ALLOWED_SCRAPING_DOMAINS
    from animelab.services.extractors import extractor_registry

    assert "uwucdn.top" in ALLOWED_SCRAPING_DOMAINS
    assert "nextcdn.org" in ALLOWED_SCRAPING_DOMAINS
    headers = extractor_registry.get_headers_for_url("https://eu-01.uwucdn.top/stream/seg.ts", "kwik")
    assert headers["Referer"] == "https://kwik.cx/"
    assert headers["Origin"] == "https://kwik.cx"


@pytest.mark.asyncio
async def test_animepahe_play_urls_route_to_animepahe_resolver_not_imported(monkeypatch):
    """AnimePahe /play/ pages on .pw or .org must never be hijacked to resolve_imported."""
    from animelab.models.download_task import DownloadTask
    from animelab.services.downloads.manager import DownloadManagerService
    from animelab.services.extractors import extractor_registry
    from animelab.services.sources.resolvers import SourceResolverRegistry

    assert extractor_registry.is_known_embed("https://animepahe.pw/play/abc/def") is False
    assert extractor_registry.is_known_embed("https://animepahe.org/play/abc/def") is False
    assert extractor_registry.is_known_embed("https://kwik.cx/e/token") is True

    registry = SourceResolverRegistry()
    ctx = DownloadManagerService()
    for url in (
        "https://animepahe.pw/play/abc/def",
        "https://animepahe.org/play/abc/def",
        "https://kwik.cx/e/token123",
        "https://pahe.win/redirect1",
    ):
        task = DownloadTask(
            id="ap-route",
            animeName="One Piece",
            fileName="One Piece - Episode 1 [Sub].mp4",
            fileUrl=url,
            source="animepahe",
        )
        assert registry.select(ctx, task, url) == "animepahe"

    # End-to-end resolution of an animepahe.org /play/ episode via SourceResolverRegistry.resolve
    play_url = "https://animepahe.org/play/onepiece/ep1session"
    monkeypatch.setattr(
        animepahe_service,
        "get_episode_sources",
        AsyncMock(return_value=[{"name": "Kwik 720p", "server": "kwik", "quality": "720p", "url": "https://kwik.cx/e/xyz"}]),
    )
    monkeypatch.setattr(
        animepahe_service,
        "extract_kwik_stream",
        AsyncMock(return_value="https://vault-01.uwucdn.top/stream/ep1.m3u8"),
    )
    task = DownloadTask(
        id="ap-e2e",
        animeName="One Piece",
        fileName="One Piece - Episode 1 [Sub].mp4",
        fileUrl=play_url,
        source="animepahe",
    )
    media = await registry.resolve(ctx, task, need_resolve=True, skip_local=False)
    assert media.url == "https://vault-01.uwucdn.top/stream/ep1.m3u8"
    assert task.selectedServer == "kwik"


def test_animepahe_prefers_verified_mirror_in_candidate_bases(tmp_path, monkeypatch):
    from animelab.services.network.http import SourceHTTPService

    transport = SourceHTTPService(storage=tmp_path / "cookies", min_interval=0)
    try:
        monkeypatch.setattr("animelab.services.sources.animepahe.source_http", transport)
        original_base = animepahe_service.base_url
        original_backups = list(animepahe_service.backup_urls)
        try:
            animepahe_service.base_url = "https://animepahe.org"
            animepahe_service.backup_urls = ["https://animepahe.pw", "https://animepahe.org"]
            pw_state = transport.state("https://animepahe.pw/")
            pw_state.cookies.set_cookie(transport.cookie("animepahe.pw", "__ddg2_", "verified-token", "/", True, None))
            assert animepahe_service._get_candidate_bases()[0] == "https://animepahe.pw"
        finally:
            animepahe_service.base_url = original_base
            animepahe_service.backup_urls = original_backups
    finally:
        transport.close()


