"""Regression tests for Aniyomi/Anikku DEX parser, container engine, and Android bridge fixes."""
import io
import json
import struct
import zipfile
from unittest.mock import AsyncMock

import httpx
import pytest

import android_runtime
from animelab.services.extensions import android as native
from animelab.services.extensions.aniyomi.container import (
    AniyomiContainerSource,
    _join_base_url,
    _safe_select,
)
from animelab.services.extensions.aniyomi.dex_parser import (
    AniyomiDexParser,
    SourceRecipe,
    _reconstruct_request_path,
    _reconstruct_search_path,
)
from animelab.services.extensions.observability import APIOnlyExtensionError, classify
from animelab.services.network.http import source_http


def _uleb128(val: int) -> bytes:
    out = bytearray()
    while True:
        b = val & 0x7F
        val >>= 7
        if val:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _build_synthetic_dex_apk(
    *,
    class_desc: str,
    super_desc: str,
    method_const_strings: dict[str, list[str]],
) -> bytes:
    """Build a minimal valid APK containing classes.dex with real class_defs/methods/const-string."""
    all_strings = list(
        dict.fromkeys(
            [class_desc, super_desc]
            + list(method_const_strings.keys())
            + [s for vals in method_const_strings.values() for s in vals]
        )
    )
    str_index = {s: idx for idx, s in enumerate(all_strings)}
    types = [class_desc, super_desc]
    type_index = {t: idx for idx, t in enumerate(types)}
    method_names = list(method_const_strings.keys())

    header_size = 0x70
    str_ids_off = header_size
    type_ids_off = str_ids_off + 4 * len(all_strings)
    proto_ids_off = type_ids_off + 4 * len(types)
    method_ids_off = proto_ids_off
    class_defs_off = method_ids_off + 8 * len(method_names)
    data_start = class_defs_off + 32

    dex = bytearray(data_start)
    dex[:8] = b"dex\n035\x00"

    for i, s in enumerate(all_strings):
        struct.pack_into("<I", dex, str_ids_off + 4 * i, len(dex))
        raw = s.encode("utf-8")
        dex.extend(_uleb128(len(s)))
        dex.extend(raw)
        dex.append(0)

    for i, t in enumerate(types):
        struct.pack_into("<I", dex, type_ids_off + 4 * i, str_index[t])

    for i, m_name in enumerate(method_names):
        # class_idx (H), proto_idx (H), name_idx (I)
        struct.pack_into("<HHI", dex, method_ids_off + 8 * i, type_index[class_desc], 0, str_index[m_name])

    code_offsets: list[int] = []
    for m_name in method_names:
        while len(dex) % 4:
            dex.append(0)
        code_offsets.append(len(dex))
        insns = bytearray()
        for s in method_const_strings[m_name]:
            # const-string v0, string@idx -> opcode 0x1A, reg 0x00, 16-bit string idx
            insns.extend(struct.pack("<BBH", 0x1A, 0x00, str_index[s]))
        insns.extend(struct.pack("<H", 0x0E00))  # return-void
        insns_size = len(insns) // 2
        dex.extend(struct.pack("<HHHHII", 1, 0, 0, 0, 0, insns_size))
        dex.extend(insns)

    class_data_off = len(dex)
    # 0 static fields, 0 instance fields, 0 direct methods, N virtual methods
    dex.extend(_uleb128(0))
    dex.extend(_uleb128(0))
    dex.extend(_uleb128(0))
    dex.extend(_uleb128(len(method_names)))
    prev_idx = 0
    for idx, code_off in enumerate(code_offsets):
        dex.extend(_uleb128(idx - prev_idx))
        prev_idx = idx
        dex.extend(_uleb128(0x0001))  # ACC_PUBLIC
        dex.extend(_uleb128(code_off))

    struct.pack_into(
        "<IIIIIIII",
        dex,
        class_defs_off,
        type_index[class_desc],
        0x0001,
        type_index[super_desc],
        0,
        0,
        0,
        class_data_off,
        0,
    )

    struct.pack_into("<II", dex, 0x38, len(all_strings), str_ids_off)
    struct.pack_into("<II", dex, 0x40, len(types), type_ids_off)
    struct.pack_into("<II", dex, 0x48, 0, proto_ids_off)
    struct.pack_into("<II", dex, 0x58, len(method_names), method_ids_off)
    struct.pack_into("<II", dex, 0x60, 1, class_defs_off)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("classes.dex", bytes(dex))
    return buf.getvalue()


def test_reconstruct_request_and_search_paths():
    assert _reconstruct_request_path(["&status=ongoing", "/anime?page="]) == "/anime?page=1&status=ongoing"
    assert _reconstruct_request_path(["&"]) == ""
    assert _reconstruct_request_path(["/movies/page/", "/"]) == "/movies/page/1/"
    assert _reconstruct_request_path(["/page/", "/?m_orderby=views"]) == "/page/1/?m_orderby=views"
    assert _reconstruct_request_path(["bad path with spaces", "/catalog?page="]) == "/catalog?page=1"

    assert _reconstruct_search_path(["/page/", "/?s="]) == ("/page/1/?s={query}", "s")
    assert _reconstruct_search_path(["/search/title/"]) == ("/search/title/{query}", "")
    assert _reconstruct_search_path(["&", "/filter?keyword="]) == ("/filter?keyword={query}", "keyword")


def test_dex_parser_filters_pagination_and_picks_element_titles():
    apk = _build_synthetic_dex_apk(
        class_desc="Leu/kanade/tachiyomi/animeextension/en/demo/Demo;",
        super_desc="Leu/kanade/tachiyomi/animesource/online/ParsedAnimeHttpSource;",
        method_const_strings={
            "getBaseUrl": ["https://demo.example/v1"],
            "popularAnimeRequest": ["&", "/anime?page="],
            "searchAnimeRequest": ["/search/title/"],
            "popularAnimeParse": ["div.pagination a.next", "li.next", "div.anime-grid div.card"],
            "popularAnimeFromElement": ["https://demo.example/ignore", "h4.tt", "img.poster"],
        },
    )
    recipe = AniyomiDexParser.parse_apk(apk, pkg_name="eu.kanade.tachiyomi.animeextension.en.demo")
    assert recipe.base_url == "https://demo.example/v1"
    assert recipe.popular_request_path == "/anime?page=1"
    assert recipe.search_request_path == "/search/title/{query}"
    assert recipe.popular_selector == "div.anime-grid div.card"
    assert "next" not in recipe.popular_selector.lower()
    assert recipe.item_title_selector == "h4.tt"
    assert recipe.item_thumb_selector == "img.poster"
    assert not recipe.runtime.get("api_only_apk")


def test_api_only_apk_detection_and_classification():
    # 1. A GraphQL APK now extracts an executable pure-Python api_plan
    gql_apk = _build_synthetic_dex_apk(
        class_desc="Leu/kanade/tachiyomi/animeextension/en/apionly/ApiOnly;",
        super_desc="Leu/kanade/tachiyomi/animesource/online/AnimeHttpSource;",
        method_const_strings={
            "getBaseUrl": ["https://graphql.api.example"],
            "popularAnimeRequest": ["/graphql"],
            "popularAnimeParse": ["application/json", "query { Page { media { id } } }"],
        },
    )
    gql_recipe = AniyomiDexParser.parse_apk(gql_apk, pkg_name="eu.kanade.tachiyomi.animeextension.en.apionly")
    api_plan = gql_recipe.runtime.get("api_plan")
    assert isinstance(api_plan, dict)
    assert api_plan["kind"] == "graphql"
    assert api_plan["graphql_endpoint"] == "https://graphql.api.example/graphql"
    assert "Page" in api_plan["graphql_queries"]["popular"]
    assert not gql_recipe.runtime.get("api_only_apk")

    # 2. An opaque compiled API APK with no extractable paths/queries still classifies as api_only_apk
    opaque_apk = _build_synthetic_dex_apk(
        class_desc="Leu/kanade/tachiyomi/animeextension/en/opaque/OpaqueApi;",
        super_desc="Leu/kanade/tachiyomi/animesource/online/AnimeHttpSource;",
        method_const_strings={
            "getBaseUrl": ["https://opaque.api.example"],
            "popularAnimeParse": ["application/json", "bearer "],
        },
    )
    opaque_recipe = AniyomiDexParser.parse_apk(opaque_apk, pkg_name="eu.kanade.tachiyomi.animeextension.en.opaque")
    assert opaque_recipe.runtime.get("api_only_apk") is True

    source = AniyomiContainerSource(opaque_recipe)
    assert classify(APIOnlyExtensionError("android only")) == ("unsupported", "api_only_apk")
    with pytest.raises(APIOnlyExtensionError):
        import asyncio
        asyncio.run(source.get_popular_anime())


def test_join_base_url_and_jsoup_contains_translation():
    assert _join_base_url("https://api.example/v1", "/anime/list") == "https://api.example/v1/anime/list"
    assert _join_base_url("https://api.example/v1", "/v1/anime/list") == "https://api.example/v1/anime/list"
    assert _join_base_url("https://api.example", "/anime/list") == "https://api.example/anime/list"

    from bs4 import BeautifulSoup

    soup = BeautifulSoup("<div><span>Streaming</span><span>Trailer</span></div>", "html.parser")
    matched = _safe_select(soup, "span:contains(Streaming), span:containsOwn(Trailer)")
    assert [el.get_text(strip=True) for el in matched] == ["Streaming", "Trailer"]


@pytest.mark.asyncio
async def test_container_handles_trailing_equals_page_404_noise_and_popover_episodes():
    recipe = SourceRecipe(
        pkg="eu.kanade.tachiyomi.animeextension.en.yuzono",
        base_url="https://yuzono.example/v1",
        popular_request_path="/movies/page/1/",
        popular_selector="div.grid a",
        search_request_path="/?s=",
        search_selector="div.grid a",
        item_title_selector="span.title, a",
        episode_list_selector="#episodeLists",
    )
    source = AniyomiContainerSource(recipe)
    seen_urls: list[str] = []

    async def fake_fetch(url: str, method: str = "GET", data=None, timeout: float = 10.0) -> str:
        seen_urls.append(url)
        if url.endswith("/v1/movies/page/1/"):
            req = httpx.Request("GET", url)
            raise httpx.HTTPStatusError("404", request=req, response=httpx.Response(404, request=req))
        if url.endswith("/v1/movies/"):
            return """
            <div class="grid">
              <a href="/tip/">Tip Hub</a>
              <a href="https://ads.other-tracker.invalid/click">Ad</a>
              <a href="/anime/solo-leveling"><span class="title">Solo Leveling</span></a>
            </div>
            """
        if "/v1/?s=solo+leveling" in url:
            return '<div class="grid"><a href="/anime/solo-leveling"><span class="title">Solo Leveling</span></a></div>'
        if "/anime/solo-leveling" in url:
            return """
            <h1>Solo Leveling</h1>
            <a id="episodeLists" data-toggle="popover"
               data-content="&lt;a href='/anime/solo-leveling/episode/1'&gt;Episode 1&lt;/a&gt;&lt;a href='/anime/solo-leveling/episode/2'&gt;Episode 2&lt;/a&gt;"
               href="#">Liste des épisodes</a>
            """
        raise AssertionError(f"Unexpected URL: {url}")

    source._fetch_html = fake_fetch  # type: ignore[method-assign]

    popular = await source.get_popular_anime()
    assert seen_urls == [
        "https://yuzono.example/v1/movies/page/1/",
        "https://yuzono.example/v1/movies/",
    ]
    assert [a.title for a in popular] == ["Solo Leveling"]
    assert popular[0].url == "https://yuzono.example/v1/anime/solo-leveling"

    searched = await source.search_anime("solo leveling")
    assert seen_urls[-1] == "https://yuzono.example/v1/?s=solo+leveling"
    assert [a.title for a in searched] == ["Solo Leveling"]

    detail = await source.get_anime_detail("https://yuzono.example/v1/anime/solo-leveling")
    assert detail is not None
    assert [ep.number for ep in detail.episodes] == [1, 2]
    assert detail.episodes[0].playerUrl == "https://yuzono.example/v1/anime/solo-leveling/episode/1"


@pytest.mark.asyncio
async def test_android_apk_seasons_expansion_and_clear_cookies(monkeypatch):
    monkeypatch.setattr(native, "_bridge", object())
    pkg_info = {"pkg": "fixture.seasons", "name": "SeasonsDemo", "version": "16.1", "versionCode": "1"}
    src_meta = {
        "id": "1234",
        "name": "SeasonsDemo",
        "lang": "fr",
        "baseUrl": "https://seasons.example",
        "supportsLatest": True,
    }
    src = native.AndroidAPKSource(pkg_info, src_meta)

    async def fake_call(operation: str, payload):
        if operation == "detail":
            u = payload.get("url", "")
            if u.endswith("/season/1"):
                return {"anime": payload, "episodes": [{"url": "/watch/s1e1", "name": "Episode 1", "episode_number": 1.0}]}
            if u.endswith("/season/2"):
                return {"anime": payload, "episodes": [{"url": "/watch/s2e1", "name": "Episode 1", "episode_number": 1.0}]}
            return {
                "anime": {
                    "url": "/anime/main",
                    "title": "Demo Anime",
                    "description": "Synopsis",
                    "fetch_type": "SEASONS",
                },
                "episodes": [],
                "seasons": [
                    {"url": "/season/1", "title": "Saison 1", "season_number": 1.0},
                    {"url": "/season/2", "title": "Saison 2", "season_number": 2.0},
                ],
            }
        raise AssertionError(f"Unexpected op: {operation}")

    monkeypatch.setattr(src, "call", fake_call)
    detail = await src.get_anime_detail("https://seasons.example/anime/main")
    assert detail is not None
    assert len(detail.episodes) == 2
    assert detail.episodes[0].title == "Saison 1 — Episode 1"
    assert detail.episodes[1].nativeMetadata["season"] == 2

    called_requests: list[dict] = []

    class FakeBridge:
        def invoke(self, raw: str):
            called_requests.append(json.loads(raw))
            return json.dumps({"ok": True, "result": {"cleared": 2}})

    monkeypatch.setattr(native, "_bridge", FakeBridge())
    removed = await native.clear_cookies("seasons.example")
    assert removed == 2
    assert called_requests[0]["operation"] == "clear_cookies"
    assert called_requests[0]["payload"]["domain"] == "seasons.example"


def test_android_runtime_extension_http_deduplicates_clearance_cookies(tmp_path, monkeypatch):
    recorded_headers: list[tuple[str, str]] = []

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def request(self, method: str, url: str, headers=None, content=None, max_response_bytes=None, _follow_ssl_redirects=True):
            recorded_headers.extend((headers or {}).items())
            return httpx.Response(
                200,
                text="ok",
                headers={"content-type": "text/plain"},
                request=httpx.Request(method, url),
            )

    monkeypatch.setattr(source_http, "async_client", lambda **kwargs: FakeClient())
    state = source_http.state("https://demo.example/page")
    state.cookies.set_cookie(
        source_http.cookie(".demo.example", "cf_clearance", "fresh_token", "/", True)
    )

    payload = json.dumps(
        {
            "method": "GET",
            "url": "https://demo.example/page",
            "headers": [["Cookie", "cf_clearance=stale_token; session=abc"]],
            "body": "",
        }
    )
    res = json.loads(android_runtime.extension_http(payload))
    assert res["status"] == 200
    cookie_headers = [v for k, v in recorded_headers if k.lower() == "cookie"]
    assert cookie_headers == ["session=abc"]


def test_yuzono_audit_base_url_and_request_path_fixes():
    from pathlib import Path
    from animelab.services.extensions.aniyomi.dex_parser import _is_valid_base_url, _sanitize_selector

    # Accept valid single-char subdomain hosts (e.g. m.asd.homes, l.ennovelas-tv.com)
    assert _is_valid_base_url("https://m.asd.homes")
    assert _is_valid_base_url("https://l.ennovelas-tv.com")
    # Reject anti-bot/script/query URLs discovered in Yuzono DEX literals
    assert not _is_valid_base_url("https://check.ddos-guard.net/check.js")
    assert not _is_valid_base_url("https://api.mycdn.moe/sblink.php?id=")

    # Trailing pagination fragments without explicit number
    assert _reconstruct_request_path(["/listeler/populer/sayfa-"]) == "/listeler/populer/sayfa-1"
    assert _reconstruct_request_path(["/animes?p="]) == "/animes?p=1"
    assert _reconstruct_request_path(["/videos?offset="]) == "/videos?offset=0"

    # Selector sanitization strips invalid fragments, literal 'uwu', and detail-only leakage
    cleaned = _sanitize_selector('.content[data-name=", div.listupd article, #, uwu, div.info-content', exclude_detail_only=True)
    assert cleaned == "div.listupd article"

    # Verify Android host runtime fixes from Phase 4 are present
    root = Path(__file__).resolve().parents[1]
    rules = (root / "android/extension-runtime/consumer-rules.pro").read_text()
    assert "fi.iki.elonen.**" in rules and "org.nanohttpd.**" in rules
    http_source = (root / "android/extension-runtime/src/main/java/eu/kanade/tachiyomi/animesource/online/AnimeHttpSource.kt").read_text()
    assert "relatedAnimeListRequest(anime: SAnime): Request" in http_source
    prefs = (root / "android/extension-runtime/src/main/java/com/animan/extensions/ExtensionPreferences.kt").read_text()
    assert "runCatching { preference.summary?.toString() }" in prefs
    runtime_service = (root / "android/extension-runtime/src/main/java/com/animan/extensions/ExtensionRuntimeService.kt").read_text()
    assert "okhttp3.OkHttp.initialize(app)" in runtime_service
    assert "source.getHosterList(episode)" in runtime_service
    network_helper = (root / "android/extension-runtime/src/main/java/eu/kanade/tachiyomi/network/NetworkHelper.kt").read_text()
    assert "okhttp3.OkHttp.initialize(" in network_helper


def test_dex_parser_preserves_authoritative_base_url_and_animethemes_separation():
    apk = _build_synthetic_dex_apk(
        class_desc="Leu/kanade/tachiyomi/animeextension/ar/arabseed/ArabSeed;",
        super_desc="Leu/kanade/tachiyomi/animesource/online/ParsedAnimeHttpSource;",
        method_const_strings={
            "<init>": ["https://check.ddos-guard.net/check.js"],
            "popularAnimeRequest": ["/listupd/sayfa-"],
            "popularAnimeParse": ["div.info-content", "div.listupd article"],
            "episodeListSelector": ["div.eplister > ul > li > a", "uwu"],
        },
    )
    recipe = AniyomiDexParser.parse_apk(
        apk,
        pkg_name="eu.kanade.tachiyomi.animeextension.ar.arabseed",
        default_base_url="https://m.asd.homes",
    )
    assert recipe.base_url == "https://m.asd.homes"
    assert recipe.multisrc_theme == "animethemes"
    assert "div.info-content" not in recipe.popular_selector
    assert "div.listupd article" in recipe.popular_selector
    assert recipe.episode_list_selector == "div.eplister > ul > li > a"


@pytest.mark.asyncio
async def test_container_handles_null_dooplayer_embed_and_missing_iframe_src(monkeypatch):
    recipe = SourceRecipe(
        name="NullEmbedTest",
        pkg="eu.kanade.tachiyomi.animeextension.en.nullemd",
        base_url="https://demo.example",
        episode_list_selector="a.ep-link",
    )
    source = AniyomiContainerSource(recipe)

    async def fake_fetch(url: str, method: str = "GET", data=None, timeout: float = 10.0):
        if "dooplayer" in url and "source=1" in url:
            return json.dumps({"embed_url": None})
        if "dooplayer" in url and "source=2" in url:
            raise httpx.HTTPStatusError("404", request=httpx.Request("GET", url), response=httpx.Response(404))
        return """
        <html><body>
          <ul id="playeroptionsul">
            <li data-post="42" data-nume="1" data-type="tv">S1</li>
            <li data-post="42" data-nume="2" data-type="tv">S2</li>
          </ul>
          <iframe src=""></iframe>
          <iframe src="//vidmoly.to/embed-abc123.html"></iframe>
        </body></html>
        """

    monkeypatch.setattr(source, "_fetch_html", fake_fetch)
    players = await source.get_episode_sources("https://demo.example/ep-1")
    assert len(players) == 1
    assert players[0]["url"] == "https://vidmoly.to/embed-abc123.html"
    assert players[0]["server"] == "Vidmoly"


@pytest.mark.asyncio
async def test_android_apk_without_supports_latest_falls_back_to_popular_and_keeps_catalogue_error_message(monkeypatch):
    from fastapi import FastAPI
    from animelab.routers.sources import router as sources_router
    from animelab.services.sources.catalogue import SourceCatalogueService
    from animelab.services.extensions.service import extension_service

    monkeypatch.setattr(native, "_bridge", object())
    pkg_info = {"pkg": "eu.kanade.tachiyomi.animeextension.all.xvideos", "name": "Xvideos", "version": "14.4", "versionCode": "1"}
    src_meta = {
        "id": "8016727706963226859",
        "name": "Xvideos",
        "lang": "all",
        "baseUrl": "https://www.xvideos.com",
        "supportsLatest": False,
    }
    apk_source = native.AndroidAPKSource(pkg_info, src_meta)
    seen_ops: list[tuple[str, dict]] = []

    async def fake_call(operation: str, payload=None):
        seen_ops.append((operation, dict(payload or {})))
        if operation == "popular":
            return {"results": [{"url": "/video.1/demo", "title": "Demo Video"}], "hasNextPage": False}
        raise AssertionError(f"Unexpected op: {operation}")

    monkeypatch.setattr(apk_source, "call", fake_call)
    monkeypatch.setattr(extension_service, "get_container_source_by_id", lambda sid: apk_source if sid == apk_source.source_id else None)
    monkeypatch.setattr(extension_service, "get_enabled_container_sources", lambda: [apk_source])

    catalogue = SourceCatalogueService()
    page = await catalogue.browse(apk_source.source_id, mode="latest")
    assert seen_ops == [("popular", {"page": 1, "query": ""})]
    assert len(page["results"]) == 1
    assert page["results"][0].title == "Demo Video"

    # Explicit CatalogueError keeps its specific messageKey instead of generic "Certains paramètres sont invalides."
    app = FastAPI()
    app.include_router(sources_router)

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        bad_browse = await client.get(f"/api/sources/{apk_source.source_id}/catalogue?mode=invalid")
        assert bad_browse.status_code == 400
        assert bad_browse.json()["problem"]["messageKey"] == "Opération indisponible pour cette source APK."

        bad_stream = await client.get(f"/api/sources/{apk_source.source_id}/catalogue/stream?mode=invalid")
        assert bad_stream.status_code == 200
        events = [json.loads(line) for line in bad_stream.text.splitlines() if line.strip()]
        assert events[0]["type"] == "error"
        assert events[0]["problem"]["messageKey"] == "Opération indisponible pour cette source APK."


@pytest.mark.asyncio
async def test_dex_parser_and_container_support_single_video_xvideos_flow(monkeypatch):
    from animelab.services.sources.registry import SourceRegistry

    apk = _build_synthetic_dex_apk(
        class_desc="Leu/kanade/tachiyomi/animeextension/all/xvideos/Xvideos;",
        super_desc="Leu/kanade/tachiyomi/animesource/online/ParsedAnimeHttpSource;",
        method_const_strings={
            "<init>": ["https://www.xvideos.com"],
            "popularAnimeRequest": ["/new/"],
            "popularAnimeSelector": ["div#main div#content div.mozaique.cust-nb-cols > div"],
            "popularAnimeFromElement": ["div.thumb-inside div.thumb a", "div.thumb-under p.title", "div.thumb-inside div.thumb a img"],
            "latestUpdatesRequest": ["not used"],
            "animeDetailsParse": ["h2.page-title", "div.video-metadata ul li a span"],
            "episodeListParse": ["Video"],
            "videoListParse": ["html5player.setVideoUrl", "setVideoHLS('", "VideoUrlHigh('", "VideoUrlLow('"],
        },
    )
    recipe = AniyomiDexParser.parse_apk(
        apk,
        pkg_name="eu.kanade.tachiyomi.animeextension.all.xvideos",
        default_base_url="https://www.xvideos.com",
    )
    assert recipe.supports_latest is False
    assert recipe.popular_request_path == "/new/{page}"
    assert recipe.search_selector == "div#main div#content div.mozaique.cust-nb-cols > div"
    assert recipe.details_title_selector == "h2.page-title"
    assert recipe.details_genre_selector == "div.video-metadata ul li a span"
    assert recipe.runtime.get("single_video") is True

    source = AniyomiContainerSource(recipe)
    registered = SourceRegistry().describe(source.pkg, source)
    assert registered.capabilities.detail is True
    assert registered.capabilities.popular is True
    assert registered.capabilities.latest is False

    seen_urls: list[str] = []

    async def fake_fetch(url: str, method: str = "GET", data=None, timeout: float = 10.0):
        seen_urls.append(url)
        if url.endswith("/new/"):
            req = httpx.Request("GET", url)
            raise httpx.HTTPStatusError("404", request=req, response=httpx.Response(404, request=req))
        if url.endswith("/new/1"):
            return """
            <div id="main"><div id="content"><div class="mozaique cust-nb-cols">
              <div>
                <div class="thumb-inside"><div class="thumb"><a href="/video.abc123/demo_clip"><img data-src="https://img.example/t.jpg"></a></div></div>
                <div class="thumb-under"><p class="title"><a href="/video.abc123/demo_clip">Demo Clip</a></p></div>
              </div>
            </div></div></div>
            """
        if "/video.abc123/demo_clip" in url:
            return """
            <html><body>
              <h2 class="page-title">Demo Clip HD</h2>
              <div class="video-metadata"><ul><li><a><span>Action</span></a></li></ul></div>
              <script>
                html5player.setVideoUrlLow('https://cdn.example/low.mp4');
                html5player.setVideoUrlHigh('https://cdn.example/high.mp4');
                html5player.setVideoHLS('https://cdn.example/hls.m3u8');
              </script>
            </body></html>
            """
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(source, "_fetch_html", fake_fetch)
    popular = await source.get_popular_anime(1)
    assert len(popular) == 1
    assert popular[0].title == "Demo Clip"
    assert popular[0].url == "https://www.xvideos.com/video.abc123/demo_clip"

    # Also test trailing-slash /new/ -> /new/1 retry helper directly
    source.recipe.popular_request_path = "/new/"
    retried = await source.get_popular_anime(1)
    assert len(retried) == 1
    assert any(u.endswith("/new/") for u in seen_urls) and any(u.endswith("/new/1") for u in seen_urls)

    detail = await source.get_anime_detail(popular[0].url)
    assert detail is not None
    assert detail.title == "Demo Clip HD"
    assert detail.genres == ["Action"]
    assert len(detail.episodes) == 1
    assert detail.episodes[0].playerUrl == popular[0].url

    monkeypatch.setattr("animelab.services.extensions.aniyomi.container.is_safe_url", lambda u, **kw: u.startswith("https://"))
    streams = await source.get_episode_sources(detail.episodes[0].playerUrl)
    assert [(s["quality"], s["format"], s["url"]) for s in streams] == [
        ("HLS", "hls", "https://cdn.example/hls.m3u8"),
        ("High", "mp4", "https://cdn.example/high.mp4"),
        ("Low", "mp4", "https://cdn.example/low.mp4"),
    ]


@pytest.mark.asyncio
async def test_compile_extension_recipe_refreshes_stale_404_apk_and_auto_heals_catalogue(tmp_path, monkeypatch):
    from animelab.services.extensions.service import ExtensionService
    from animelab.services.sources.catalogue import SourceCatalogueService

    cache = tmp_path / "apks"
    cache.mkdir()
    monkeypatch.setattr("animelab.services.extensions.service.APKS_DIR", cache)
    monkeypatch.setattr("animelab.services.extensions.service.is_safe_url", lambda url: True)

    fresh_apk = _build_synthetic_dex_apk(
        class_desc="Leu/kanade/tachiyomi/animeextension/all/xvideos/Xvideos;",
        super_desc="Leu/kanade/tachiyomi/animesource/online/ParsedAnimeHttpSource;",
        method_const_strings={
            "<init>": ["https://www.xvideos.com"],
            "popularAnimeRequest": ["/new/"],
            "popularAnimeSelector": ["div#main div#content div.mozaique.cust-nb-cols > div"],
            "latestUpdatesRequest": ["not used"],
            "animeDetailsParse": ["h2.page-title"],
            "episodeListParse": ["Video"],
            "videoListParse": ["html5player.setVideoUrl", "setVideoHLS('"],
        },
    )
    service = ExtensionService(str(tmp_path / "ext.sqlite"))
    pkg = "eu.kanade.tachiyomi.animeextension.all.xvideos"
    with service._get_conn() as conn:
        repo_id = conn.execute(
            "INSERT INTO extension_repos(url, name, is_active) VALUES (?, ?, 1)",
            ("https://repo.example/index.min.json", "Repo"),
        ).lastrowid
        empty_recipe = SourceRecipe(pkg=pkg, name="Xvideos", base_url="https://www.xvideos.com").to_dict()
        conn.execute(
            """
            INSERT INTO imported_extensions
            (repo_id, pkg, name, lang, version, installed_version, available_version, apk_url, available_apk_url, base_url, recipe_json, is_enabled)
            VALUES (?, ?, 'Xvideos', 'all', '14.3', '14.3', '14.3', ?, ?, 'https://www.xvideos.com', ?, 1)
            """,
            (
                repo_id,
                pkg,
                "https://repo.example/apk/aniyomi-all.xvideos-v14.3.apk",
                "https://repo.example/apk/aniyomi-all.xvideos-v14.3.apk",
                json.dumps(empty_recipe),
            ),
        )
    service._load_enabled_sources()

    async def fake_fetch_catalog(url: str) -> bytes:
        return json.dumps([
            {
                "pkg": pkg,
                "name": "Aniyomi: Xvideos",
                "lang": "all",
                "version": "14.4",
                "code": 144,
                "apk": "aniyomi-all.xvideos-v14.4.apk",
                "sources": [{"name": "Xvideos", "lang": "all", "id": "1", "baseUrl": "https://www.xvideos.com"}],
            }
        ]).encode()

    seen_apk_urls: list[str] = []

    async def fake_get(client, url: str, **kwargs):
        seen_apk_urls.append(url)
        if url.endswith("v14.3.apk"):
            return httpx.Response(404, request=httpx.Request("GET", url))
        if url.endswith("v14.4.apk"):
            return httpx.Response(200, content=fresh_apk, request=httpx.Request("GET", url))
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(service, "_fetch_catalog_bytes", fake_fetch_catalog)
    monkeypatch.setattr("animelab.services.network.http.AsyncSourceClient.get", fake_get)
    monkeypatch.setattr("animelab.services.extensions.service.extension_service", service)
    monkeypatch.setattr("animelab.services.sources.catalogue.extension_service", service)

    catalogue = SourceCatalogueService()

    async def fake_html(svc, url, method="GET", data=None):
        return (
            '<div id="main"><div id="content"><div class="mozaique cust-nb-cols">'
            '<div><a href="/video.abc/clip"><img data-src="/t.jpg"></a><h3>Clip</h3></div>'
            '</div></div></div>',
            url,
        )

    monkeypatch.setattr(catalogue, "html", fake_html)
    page = await catalogue.browse(pkg, mode="popular")
    assert any(u.endswith("v14.3.apk") for u in seen_apk_urls)
    assert any(u.endswith("v14.4.apk") for u in seen_apk_urls)
    assert len(page["results"]) == 1
    assert page["results"][0].title == "Clip"
    repaired_src = service.get_container_source_by_id(pkg)
    assert repaired_src is not None
    assert repaired_src.recipe.popular_request_path == "/new/{page}"
    assert repaired_src.recipe.runtime.get("single_video") is True
