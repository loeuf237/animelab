import json
from unittest.mock import AsyncMock, patch
import pytest
from animelab.services.aniyomi_container import AniyomiContainerSource
from animelab.services.aniyomi_dex_parser import SourceRecipe

@pytest.mark.asyncio
async def test_json_recipe_search_detail_sources():
    recipe = SourceRecipe(
        pkg="eu.kanade.tachiyomi.animeextension.en.hanime",
        name="Hanime",
        base_url="https://hanime.tv",
    )
    container = AniyomiContainerSource(recipe)

    fake_catalog = [
        {
            "id": 101,
            "name": "Overflow Season 1",
            "slug": "overflow-season-1",
            "poster_url": "https://hanime-cdn.com/images/posters/overflow.jpg",
            "description": "<p>Super anime</p>",
            "tags": ["romance", "comedy"],
            "created_at_unix": 1700000000,
        },
        {
            "id": 102,
            "name": "Another Title",
            "slug": "another-title",
            "poster_url": "https://hanime-cdn.com/images/posters/another.jpg",
            "description": "Another description",
            "tags": ["action"],
            "created_at_unix": 1600000000,
        },
    ]

    with patch.object(container, "_fetch_html", new_callable=AsyncMock, return_value=json.dumps(fake_catalog)):

        # 1. Search
        search_res = await container.search_anime("overflow")
        assert len(search_res) == 1
        assert search_res[0].title == "Overflow Season 1"
        assert search_res[0].url == "https://hanime.tv/videos/hentai/overflow-season-1"

        # 2. Latest
        latest_res = await container.get_latest_releases()
        assert len(latest_res) == 2
        assert latest_res[0].title == "Overflow Season 1"

        # 3. Detail
        detail = await container.get_anime_detail("https://hanime.tv/videos/hentai/overflow-season-1")
        assert detail is not None
        assert detail.title == "Overflow Season 1"
        assert detail.synopsis == "Super anime"
        assert len(detail.episodes) == 1

        # 4. Sources via Hanime v11 handshake + fallback to v8
        from animelab.services.recipe_runtime import _hanime_handshake_decrypt, _hanime_handshake_encrypt, source_http

        handshake_requests = []

        def fake_request(method, target_url, **kwargs):
            handshake_requests.append((method, target_url, dict(kwargs.get("headers") or {}), kwargs.get("content")))
            if method == "POST" and "handshake" in target_url:
                body = json.loads(kwargs["content"])
                decrypted_req = _hanime_handshake_decrypt(body["token"])
                assert decrypted_req["directive"] == "htv_player_handshake"
                assert decrypted_req["slug"] == "overflow-season-1"
                resp_token = _hanime_handshake_encrypt({
                    "sources": [
                        {"kind": "preroll", "height": 1080, "src": "https://ads.example/ad.mp4"},
                        {"kind": "normal", "height": 720, "src": "https://cdn.hanime.tv/720p/stream", "type": "application/x-mpegURL"},
                        {"kind": "normal", "height": 1080, "src": "/cdn/1080p/manifest.m3u8"},
                    ]
                })
                return type("Resp", (), {"status_code": 200, "headers": {"x-token": resp_token}})()
            return type("Resp", (), {"status_code": 200, "headers": {}})()

        with patch.object(source_http, "request", side_effect=fake_request):
            sources = await container.get_episode_sources("https://hanime.tv/videos/hentai/overflow-season-1")
            assert len(sources) == 2
            assert [s["quality"] for s in sources] == ["1080p", "720p"]
            assert sources[0]["url"] == "https://hanime.tv/cdn/1080p/manifest.m3u8"
            assert sources[0]["format"] == "hls"
            assert sources[1]["format"] == "hls"
            assert sources[0]["headers"]["Referer"] == "https://player.hanime.tv/"
            assert sources[0]["headers"]["Origin"] == "https://player.hanime.tv"
            post_headers = next(h for m, _, h, _ in handshake_requests if m == "POST")
            assert post_headers["x-signature-version"] == "web2"
            assert "x-signature" in post_headers and "x-time" in post_headers

        # Fallback to v8 manifest when handshake does not yield x-token
        fake_api_manifest = {
            "videos_manifest": {
                "servers": [
                    {
                        "name": "Server 1",
                        "streams": [
                            {"height": "1080", "url": "https://cdn.hanime.tv/1080p/manifest.m3u8"},
                            {"height": "720", "url": "https://cdn.hanime.tv/720p/manifest.m3u8"},
                        ]
                    }
                ]
            }
        }
        with patch.object(source_http, "request", return_value=type("Resp", (), {"status_code": 503, "headers": {}})()):
            with patch.object(container, "_fetch_html", new_callable=AsyncMock, return_value=json.dumps(fake_api_manifest)):
                sources = await container.get_episode_sources("https://hanime.tv/videos/hentai/overflow-season-1")
                assert len(sources) == 2
                assert sources[0]["server"] == "Server 1"
                assert sources[0]["quality"] == "1080p"
                assert sources[0]["headers"]["Referer"] == "https://player.hanime.tv/"

@pytest.mark.asyncio
async def test_episode_recipe_js_array_extraction():
    recipe = SourceRecipe(
        pkg="eu.kanade.tachiyomi.animeextension.fr.animesama",
        name="Anime-Sama",
        base_url="https://anime-sama.fr",
    )
    container = AniyomiContainerSource(recipe)

    fake_detail_html = '''
    <html>
        <body>
            <h1 id="titreAnime">Solo Leveling</h1>
            <img id="coverAnime" src="/images/solo_leveling.jpg" />
            <p id="synopsis">L'histoire du plus faible des chasseurs devenant le plus fort.</p>
            <script>
                var eps1 = ['https://video.sibnet.ru/shell.php?videoid=111', 'https://video.sibnet.ru/shell.php?videoid=222'];
                var eps2 = ['https://sendvid.com/ep1', 'https://sendvid.com/ep2'];
            </script>
        </body>
    </html>
    '''

    with patch.object(container, "_fetch_html", new_callable=AsyncMock) as mock_fetch:
        mock_fetch.return_value = fake_detail_html

        detail = await container.get_anime_detail("https://anime-sama.fr/catalogue/solo-leveling/saison1/vostfr/")
        assert detail is not None
        assert detail.title == "Solo Leveling"
        assert len(detail.episodes) == 2
        assert detail.episodes[0].number == 1
        assert detail.episodes[0].playerUrl.startswith("https://video.sibnet.ru/shell.php?videoid=111")
        assert detail.episodes[1].number == 2
        assert detail.episodes[1].playerUrl.startswith("https://video.sibnet.ru/shell.php?videoid=222")

    # Test sources d'un épisode direct
    sources = await container.get_episode_sources("https://video.sibnet.ru/shell.php?videoid=111")
    assert len(sources) == 1
    assert sources[0]["server"] == "Sibnet"
    assert sources[0]["url"].startswith("https://video.sibnet.ru/shell.php?videoid=111")


@pytest.mark.asyncio
async def test_serialized_data_recipe_runs_for_unknown_package_without_dispatch():
    recipe = SourceRecipe(pkg='independent.publisher', base_url='https://independent.example', runtime={
        'catalogue': {'url': '{base}/catalogue.json', 'kind': 'flat',
            'entry_url': '{base}/series/{slug}', 'version': 'VO',
            'popular_order': 'views', 'latest_order': 'created_at_unix'},
    })
    source = AniyomiContainerSource(SourceRecipe.from_dict(json.loads(json.dumps(recipe.to_dict()))))
    source._fetch_html = AsyncMock(return_value=json.dumps([{
        'id': 1, 'title': 'Example', 'slug': 'example', 'genres': ['Adventure'], 'poster': '',
    }]))
    results = await source.search_anime('Example')
    assert results[0].url == 'https://independent.example/series/example'
    detail = await source.get_anime_detail(results[0].url)
    assert detail.title == 'Example'
    assert detail.genres == ['Adventure']
    assert source._fetch_html.await_count == 1


@pytest.mark.asyncio
async def test_literal_arrays_preserve_missing_player_positions():
    source = AniyomiContainerSource(SourceRecipe(pkg='independent.arrays', base_url='https://independent.example', runtime={
        'episodes': {'kind': 'js_arrays', 'array_pattern': r'(?:var|let|const)\s+(eps\w*)\s*=\s*\[([^\]]*)\]'},
    }))
    source._fetch_html = AsyncMock(return_value='''<h1>Example</h1><script>
        var eps1 = ['', 'https://sendvid.com/two'];
        var eps2 = ['https://sendvid.com/one', null];
    </script>''')
    detail = await source.get_anime_detail('https://independent.example/show')
    assert [(e.number, e.playerUrl) for e in detail.episodes] == [
        (1, 'https://sendvid.com/one'), (2, 'https://sendvid.com/two'),
    ]


@pytest.mark.asyncio
async def test_animesama_inline_lien_bdd_and_oe_panneau_resolution():
    recipe = SourceRecipe(
        pkg="eu.kanade.tachiyomi.animeextension.fr.animesama",
        name="Anime-Sama",
        base_url="https://anime-sama.to",
    )
    container = AniyomiContainerSource(recipe)

    catalogue_html = """
    <html>
      <body>
        <h4 id="titreOeuvre">Kpop Demon Hunter</h4>
        <img id="coverOeuvre" src="/s2/posters/kpop.jpg" />
        <p>Les membres d'un groupe de K-Pop célèbre doivent concilier leur vie.</p>
        <div class="oe-panneaux-grille">
          <a class="oe-panneau" href="film/vostfr/">
            <span class="oe-panneau-titre">Film</span>
          </a>
          <a class="oe-panneau oe-panneau-scan" href="scan/vf/">
            <span class="oe-panneau-titre">Scans</span>
          </a>
        </div>
        <script>
          /* panneauAnime("Nom", "saison1/vostfr"); */
        </script>
      </body>
    </html>
    """
    film_html = """
    <html>
      <body>
        <h4 id="titreOeuvre">Kpop Demon Hunter</h4>
        <script data-source="bdd">
          var eps1 = ["lien:87070"];
          var eps2 = ["lien:87071"];
          var epsMeta = {"87070":["movearnpre.com",2],"87071":["ansembed.net"]};
          var epsJeton = "token-initial";
          var epsOrdreFinal = true;
        </script>
      </body>
    </html>
    """
    refreshed_film_html = film_html.replace("token-initial", "token-fresh")

    async def fake_fetch(url, *args, **kwargs):
        if url.rstrip("/") == "https://anime-sama.to/catalogue/kpop-demon-hunter":
            return catalogue_html
        if url.rstrip("/") == "https://anime-sama.to/catalogue/kpop-demon-hunter/film/vostfr":
            return refreshed_film_html if getattr(fake_fetch, "expired", False) else film_html
        if "/api/lien.php" in url:
            if "j=token-initial" in url:
                fake_fetch.expired = True
                return json.dumps({"erreur": "expire"})
            if "j=token-fresh" in url and "l=87071" in url:
                return json.dumps({"u": "https://ansembed.net/embed-z7afc32pdkcf.html"})
            if "l=87070" in url:
                return json.dumps({"u": "https://movearnpre.com/embed/dead.html"})
        return ""

    with patch.object(container, "_fetch_html", side_effect=fake_fetch):
        detail = await container.get_anime_detail("https://anime-sama.to/catalogue/kpop-demon-hunter/film/vostfr/")
        assert detail is not None
        assert detail.title == "Kpop Demon Hunter — Film"
        assert len(detail.episodes) == 1
        assert "l=87071" in detail.episodes[0].playerUrl.split("#", 1)[0]

        sources = await container.get_episode_sources(detail.episodes[0].playerUrl)
        assert len(sources) == 2
        assert sources[0]["url"] == "https://ansembed.net/embed-z7afc32pdkcf.html"
        assert sources[0]["server"] == "Vidmoly"


@pytest.mark.asyncio
async def test_onclick_episodes_and_single_film_fallbacks():
    wiflix = AniyomiContainerSource(
        SourceRecipe(
            pkg="eu.kanade.tachiyomi.animeextension.fr.wiflix",
            name="Wiflix",
            base_url="https://flemmix.org",
            episode_list_selector=".hostsblock div:has(a[onclick*=https])",
        )
    )
    wiflix_html = """
    <html>
      <body>
        <h1>Anime Wiflix</h1>
        <div class="hostsblock">
          <div class="ep1vf">
            <a href="#" onclick="loadVideo('https://video.sibnet.ru/shell.php?videoid=999')">Épisode 1</a>
            <a href="javascript:void(0)" onclick="loadVideo('https://sendvid.com/abc')">Mirror 2</a>
          </div>
        </div>
      </body>
    </html>
    """
    with patch.object(wiflix, "_fetch_html", new_callable=AsyncMock, return_value=wiflix_html):
        detail = await wiflix.get_anime_detail("https://flemmix.org/anime-wiflix.html")
        assert len(detail.episodes) == 1
        assert detail.episodes[0].playerUrl.startswith("https://video.sibnet.ru/shell.php?videoid=999#players=")

    vostfree = AniyomiContainerSource(
        SourceRecipe(
            pkg="eu.kanade.tachiyomi.animeextension.fr.vostfree",
            name="Vostfree",
            base_url="https://vostfree.ws",
            episode_list_selector="select.new_player_selector option",
        )
    )
    vostfree_film_html = """
    <html>
      <body>
        <h1>Film Unique Vostfree</h1>
        <div id="buttons_1"><div id="btn_1">Lecteur</div></div>
      </body>
    </html>
    """
    with patch.object(vostfree, "_fetch_html", new_callable=AsyncMock, return_value=vostfree_film_html):
        film_detail = await vostfree.get_anime_detail("https://vostfree.ws/123-film.html")
        assert len(film_detail.episodes) == 1
        assert film_detail.episodes[0].playerUrl == "https://vostfree.ws/123-film.html?episode=1"
