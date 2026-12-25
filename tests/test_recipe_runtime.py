"""Unit tests for the generic serializable JSON/HTML RecipeRuntime interpreter."""
import json
from unittest.mock import AsyncMock, patch
import pytest

from animelab.services.extensions.aniyomi.container import AniyomiContainerSource
from animelab.services.extensions.aniyomi.dex_parser import SourceRecipe
from animelab.services.extensions.recipes.plans import section_listing_plan


@pytest.mark.asyncio
async def test_json_recipe_search_detail_sources():
    recipe = SourceRecipe(
        pkg="eu.kanade.tachiyomi.animeextension.en.demojson",
        name="DemoJson",
        base_url="https://demojson.example",
        runtime={
            "catalogue": {
                "url": "{base}/api/catalog.json",
                "kind": "flat",
                "aliases": {"title": ["name"], "poster": ["poster_url"], "genres": ["tags"]},
                "entry_url": "{base}/videos/{slug}",
                "version": "EN",
                "search_fields": ["title", "name", "slug", "genres"],
                "popular_order": "likes",
                "latest_order": "created_at_unix",
            },
            "players": {
                "url": "{base}/api/video?id={slug}",
                "response": "json",
                "servers": "videos_manifest.servers",
                "streams": "streams",
                "quality": "height",
                "headers": {"Referer": "https://player.demojson.example/"},
            },
        },
    )
    container = AniyomiContainerSource(recipe)

    fake_catalog = [
        {
            "id": 101,
            "name": "Starlight Season 1",
            "slug": "starlight-season-1",
            "poster_url": "https://cdn.demojson.example/posters/starlight.jpg",
            "description": "<p>Super anime</p>",
            "tags": ["romance", "comedy"],
            "created_at_unix": 1700000000,
        },
        {
            "id": 102,
            "name": "Another Title",
            "slug": "another-title",
            "poster_url": "https://cdn.demojson.example/posters/another.jpg",
            "description": "Another description",
            "tags": ["action"],
            "created_at_unix": 1600000000,
        },
    ]

    with patch.object(container, "_fetch_html", new_callable=AsyncMock, return_value=json.dumps(fake_catalog)):
        search_res = await container.search_anime("starlight")
        assert len(search_res) == 1
        assert search_res[0].title == "Starlight Season 1"
        assert search_res[0].url == "https://demojson.example/videos/starlight-season-1"

        latest_res = await container.get_latest_releases()
        assert len(latest_res) == 2
        assert latest_res[0].title == "Starlight Season 1"

        detail = await container.get_anime_detail("https://demojson.example/videos/starlight-season-1")
        assert detail is not None
        assert detail.title == "Starlight Season 1"
        assert detail.synopsis == "Super anime"
        assert len(detail.episodes) == 1


@pytest.mark.asyncio
async def test_episode_recipe_js_array_extraction():
    recipe = SourceRecipe(
        pkg="eu.kanade.tachiyomi.animeextension.fr.demojs",
        name="DemoJs",
        base_url="https://demojs.example",
        details_title_selector="#titreAnime, h1",
        details_thumb_selector="#coverAnime, .poster img",
        details_synopsis_selector="#synopsis, .synopsis",
        runtime={
            "episodes": {
                "kind": "js_arrays",
                "array_pattern": r"(?:var|let|const)\s+(eps\w*)\s*=\s*\[([^\]]*)\]",
                "pages_pattern": r"panneauAnime\([^,]+,\s*[\"']([^\"']+)[\"']\)",
                "script_path": "episodes.js",
            }
        },
    )
    container = AniyomiContainerSource(recipe)

    fake_detail_html = '''
    <html>
        <body>
            <h1 id="titreAnime">Solo Leveling</h1>
            <img id="coverAnime" src="/images/solo_leveling.jpg" />
            <p id="synopsis">L'histoire du plus faible des chasseurs devenant le plus fort.</p>
            <script>
                var eps1 = ['https://host1.example/e/111', 'https://host1.example/e/222'];
                var eps2 = ['https://host2.example/ep1', 'https://host2.example/ep2'];
            </script>
        </body>
    </html>
    '''

    with patch.object(container, "_fetch_html", new_callable=AsyncMock, return_value=fake_detail_html):
        detail = await container.get_anime_detail("https://demojs.example/catalogue/solo-leveling/saison1/vostfr/")
        assert detail is not None
        assert detail.title == "Solo Leveling"
        assert len(detail.episodes) == 2
        assert detail.episodes[0].number == 1
        assert detail.episodes[0].playerUrl.startswith("https://host1.example/e/111")
        assert detail.episodes[1].number == 2
        assert detail.episodes[1].playerUrl.startswith("https://host1.example/e/222")

    from animelab.services.extractors.base import BaseVideoExtractor
    from animelab.services.extractors.registry import extractor_registry

    class StubHost(BaseVideoExtractor):
        name = "DemoHost"
        domains = ["host1.example"]

        async def extract(self, url, referer=None, preferred_quality=None):
            return None

    with patch.object(extractor_registry, "_loaded", True), \
         patch.object(extractor_registry, "_extractors", [StubHost()]):
        sources = await container.get_episode_sources("https://host1.example/e/111")
    assert len(sources) == 1
    assert sources[0]["server"] == "DemoHost"
    assert sources[0]["url"].startswith("https://host1.example/e/111")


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
        var eps1 = ['', 'https://host2.example/two'];
        var eps2 = ['https://host2.example/one', null];
    </script>''')
    detail = await source.get_anime_detail('https://independent.example/show')
    assert [(e.number, e.playerUrl) for e in detail.episodes] == [
        (1, 'https://host2.example/one'), (2, 'https://host2.example/two'),
    ]


@pytest.mark.asyncio
async def test_declarative_inline_lien_bdd_and_oe_panneau_resolution():
    recipe = SourceRecipe(
        pkg="eu.kanade.tachiyomi.animeextension.fr.demobdd",
        name="DemoBDD",
        base_url="https://demobdd.example",
        runtime={
            "exclude_urls": ["/scan/"],
            "listing_expansion": section_listing_plan(),
            "episodes": {
                "kind": "js_arrays",
                "array_pattern": r"(?:var|let|const)\s+(eps\w*)\s*=\s*\[([^\]]*)\]",
                "pages_pattern": r"panneauAnime\([^,]+,\s*[\"']([^\"']+)[\"']\)",
                "script_path": "episodes.js",
            },
        },
    )
    container = AniyomiContainerSource(recipe)

    catalogue_html = """
    <html>
      <body>
        <h4 id="titreOeuvre">Demo Show</h4>
        <img id="coverOeuvre" src="/s2/posters/demo.jpg" />
        <p>Synopsis de démonstration.</p>
        <div class="oe-panneaux-grille">
          <a class="oe-panneau" href="film/vostfr/">
            <span class="oe-panneau-titre">Film</span>
          </a>
          <a class="oe-panneau oe-panneau-scan" href="scan/vf/">
            <span class="oe-panneau-titre">Scans</span>
          </a>
        </div>
      </body>
    </html>
    """
    film_html = """
    <html>
      <body>
        <h4 id="titreOeuvre">Demo Show</h4>
        <script data-source="bdd">
          var eps1 = ["lien:87070"];
          var eps2 = ["lien:87071"];
          var epsMeta = {"87070":["dead-host.example",2],"87071":["host-ok.example"]};
          var epsJeton = "token-initial";
          var epsOrdreFinal = true;
        </script>
      </body>
    </html>
    """
    refreshed_film_html = film_html.replace("token-initial", "token-fresh")

    async def fake_fetch(url, *args, **kwargs):
        if url.rstrip("/") == "https://demobdd.example/catalogue/demo-show":
            return catalogue_html
        if url.rstrip("/") == "https://demobdd.example/catalogue/demo-show/film/vostfr":
            return refreshed_film_html if getattr(fake_fetch, "expired", False) else film_html
        if "/api/lien.php" in url:
            if "j=token-initial" in url:
                fake_fetch.expired = True
                return json.dumps({"erreur": "expire"})
            if "j=token-fresh" in url and "l=87071" in url:
                return json.dumps({"u": "https://host-ok.example/embed-abc.html"})
            if "l=87070" in url:
                return json.dumps({"u": "https://dead-host.example/embed/dead.html"})
        return ""

    from animelab.services.extractors.base import BaseVideoExtractor
    from animelab.services.extractors.registry import extractor_registry

    class StubHostOk(BaseVideoExtractor):
        name = "HostOk"
        domains = ["host-ok.example"]

        async def extract(self, url, referer=None, preferred_quality=None):
            return None

    with patch.object(extractor_registry, "_loaded", True), \
         patch.object(extractor_registry, "_extractors", [StubHostOk()]):
        with patch.object(container, "_fetch_html", side_effect=fake_fetch):
            detail = await container.get_anime_detail("https://demobdd.example/catalogue/demo-show/film/vostfr/")
            assert detail is not None
            assert detail.title == "Demo Show — Film"
            assert len(detail.episodes) == 1
            assert "l=87071" in detail.episodes[0].playerUrl.split("#", 1)[0]

            sources = await container.get_episode_sources(detail.episodes[0].playerUrl)
            assert len(sources) == 2
            assert sources[0]["url"] == "https://host-ok.example/embed-abc.html"
            assert sources[0]["server"] == "HostOk"


@pytest.mark.asyncio
async def test_onclick_episodes_and_single_film_fallbacks():
    onclick_source = AniyomiContainerSource(
        SourceRecipe(
            pkg="eu.kanade.tachiyomi.animeextension.fr.demoonclick",
            name="DemoOnClick",
            base_url="https://demoonclick.example",
            episode_list_selector=".hostsblock div:has(a[onclick*=https])",
        )
    )
    onclick_html = """
    <html>
      <body>
        <h1>Anime Demo</h1>
        <div class="hostsblock">
          <div class="ep1vf">
            <a href="#" onclick="loadVideo('https://host1.example/embed/999')">Épisode 1</a>
            <a href="javascript:void(0)" onclick="loadVideo('https://host2.example/abc')">Mirror 2</a>
          </div>
        </div>
      </body>
    </html>
    """
    with patch.object(onclick_source, "_fetch_html", new_callable=AsyncMock, return_value=onclick_html):
        detail = await onclick_source.get_anime_detail("https://demoonclick.example/anime-demo.html")
        assert len(detail.episodes) == 1
        assert detail.episodes[0].playerUrl.startswith("https://host1.example/embed/999#players=")

    buttons_source = AniyomiContainerSource(
        SourceRecipe(
            pkg="eu.kanade.tachiyomi.animeextension.fr.demobuttons",
            name="DemoButtons",
            base_url="https://demobuttons.example",
            episode_list_selector="select.new_player_selector option",
        )
    )
    buttons_film_html = """
    <html>
      <body>
        <h1>Film Unique Demo</h1>
        <div id="buttons_1"><div id="btn_1">Lecteur</div></div>
      </body>
    </html>
    """
    with patch.object(buttons_source, "_fetch_html", new_callable=AsyncMock, return_value=buttons_film_html):
        film_detail = await buttons_source.get_anime_detail("https://demobuttons.example/123-film.html")
        assert len(film_detail.episodes) == 1
        assert film_detail.episodes[0].playerUrl == "https://demobuttons.example/123-film.html?episode=1"
