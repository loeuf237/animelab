import httpx
import json
import pytest
from unittest.mock import patch, AsyncMock, MagicMock
from fastapi.testclient import TestClient

from run import app
from animelab.services.extensions.aniyomi.dex_parser import AniyomiDexParser, SourceRecipe
from animelab.services.extensions.aniyomi.container import AniyomiContainerSource
from animelab.services.extensions.service import ExtensionService

@pytest.fixture(scope="module")
def client():
    with TestClient(app, headers={"Accept-Language": "fr"}) as c:
        yield c

def test_dex_parser_heuristics():
    """Vérifie la génération des heuristiques de scraping quand aucun APK n'est fourni."""
    recipe = SourceRecipe(
        pkg="eu.kanade.tachiyomi.animeextension.fr.testsource",
        base_url="https://testsource.example.com"
    )
    AniyomiDexParser._fill_heuristics(recipe)

    assert recipe.search_request_path == "/?s={query}"
    assert "title" in recipe.item_title_selector
    assert "a[href]" in recipe.item_link_selector
    assert "img" in recipe.item_thumb_selector

@pytest.mark.asyncio
async def test_container_source_parsing():
    """Vérifie le parsing HTML dans le conteneur Aniyomi."""
    recipe = SourceRecipe(
        pkg="eu.kanade.tachiyomi.animeextension.fr.testsource",
        name="TestSource",
        base_url="https://testsource.example.com",
        search_request_path="/search?q={query}",
        search_selector=".anime-entry",
        item_title_selector=".title",
        item_link_selector="a",
        item_thumb_selector="img",
        episode_list_selector=".episodes-list a",
    )
    source = AniyomiContainerSource(recipe)

    sample_search_html = """
    <html>
        <body>
            <div class="anime-entry">
                <a href="/anime/naruto-shippuden">
                    <img src="https://testsource.example.com/covers/naruto.jpg" />
                    <span class="title">Naruto Shippuden</span>
                </a>
            </div>
            <div class="anime-entry">
                <a href="/anime/bleach">
                    <img src="/covers/bleach.jpg" />
                    <span class="title">Bleach</span>
                </a>
            </div>
        </body>
    </html>
    """
    with patch.object(source, "_fetch_html", new_callable=AsyncMock) as mock_fetch:
        mock_fetch.return_value = sample_search_html
        results = await source.search_anime("naruto")
        assert len(results) == 2
        assert results[0].title == "Naruto Shippuden"
        assert results[0].url == "https://testsource.example.com/anime/naruto-shippuden"
        assert results[0].imageUrl == "https://testsource.example.com/covers/naruto.jpg"
        assert results[1].title == "Bleach"
        assert results[1].url == "https://testsource.example.com/anime/bleach"

    sample_detail_html = """
    <html>
        <head><title>Naruto Shippuden Details</title></head>
        <body>
            <h1 class="title">Naruto Shippuden</h1>
            <div class="synopsis">Un jeune ninja en quête de reconnaissance...</div>
            <div class="episodes-list">
                <a href="/watch/naruto-ep-1">Épisode 1</a>
                <a href="/watch/naruto-ep-2">Épisode 2</a>
            </div>
        </body>
    </html>
    """
    with patch("animelab.services.extensions.aniyomi.container.is_safe_url", return_value=True):
        with patch.object(source, "_fetch_html", new_callable=AsyncMock) as mock_fetch:
            mock_fetch.return_value = sample_detail_html
            detail = await source.get_anime_detail("https://testsource.example.com/anime/naruto-shippuden")
            assert detail is not None
            assert detail.title == "Naruto Shippuden"
            assert "jeune ninja" in detail.synopsis
            assert len(detail.episodes) == 2
            assert detail.episodes[0].number == 1
            assert detail.episodes[0].playerUrl == "https://testsource.example.com/watch/naruto-ep-1"
            assert detail.episodes[1].number == 2

@pytest.mark.asyncio
async def test_extension_service_business_rules(tmp_path):
    """
    Les dépôts coexistent et les nouvelles extensions restent désactivées.
    """
    db_file = str(tmp_path / "test_extensions.sqlite3")
    service = ExtensionService(db_path=db_file)

    # Dépôt 1 : 2 extensions
    repo1_data = [
        {
            "pkg": "eu.kanade.tachiyomi.animeextension.fr.repo1_alpha",
            "name": "Repo1 Alpha",
            "lang": "fr",
            "version": "1.0",
            "apk": "repo1_alpha.apk",
            "sources": [{"baseUrl": "https://alpha.repo1.com"}],
        },
        {
            "pkg": "eu.kanade.tachiyomi.animeextension.fr.repo1_beta",
            "name": "Repo1 Beta",
            "lang": "fr",
            "version": "1.0",
            "apk": "repo1_beta.apk",
            "sources": [{"baseUrl": "https://beta.repo1.com"}],
        }
    ]

    mock_resp1 = MagicMock()
    mock_resp1.status_code = 200
    mock_resp1.json.return_value = repo1_data
    mock_resp1.content = json.dumps(repo1_data).encode()

    with patch("animelab.services.network.http.AsyncSourceClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp1
        res1 = await service.import_repository("https://example.com/repo1/index.min.json")
        assert res1["success"] is True
        assert res1["count"] == 2

    # RÈGLE 2: Par défaut, toutes les sources importées sont désactivées
    visible1 = service.get_visible_extensions()
    assert len(visible1) == 2
    for ext in visible1:
        assert ext["is_enabled"] == 0, "Toutes les sources importées doivent être désactivées par défaut"

    assert len(service.get_enabled_container_sources()) == 0

    # Un deuxième dépôt complète le catalogue sans masquer le premier.
    repo2_data = [
        {
            "pkg": "eu.kanade.tachiyomi.animeextension.en.repo2_gamma",
            "name": "Repo2 Gamma",
            "lang": "en",
            "version": "2.0",
            "apk": "repo2_gamma.apk",
            "sources": [{"baseUrl": "https://gamma.repo2.com"}],
        }
    ]

    mock_resp2 = MagicMock()
    mock_resp2.status_code = 200
    mock_resp2.json.return_value = repo2_data
    mock_resp2.content = json.dumps(repo2_data).encode()

    with patch("animelab.services.network.http.AsyncSourceClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp2
        res2 = await service.import_repository("https://example.com/repo2/index.min.json")
        assert res2["success"] is True
        assert res2["count"] == 1

    visible2 = service.get_visible_extensions()
    assert len(visible2) == 3
    assert {entry['name'] for entry in visible2} == {'Repo1 Alpha', 'Repo1 Beta', 'Repo2 Gamma'}
    assert all(not entry['is_enabled'] for entry in visible2)

    # Activation manuelle d'une extension du deuxième dépôt.
    gamma_id = next(entry['id'] for entry in visible2 if entry['name'] == 'Repo2 Gamma')
    with patch("animelab.services.extensions.service.is_safe_url", return_value=True), patch.object(service, "_compile_extension_recipe", new_callable=AsyncMock) as mock_compile:
        mock_compile.return_value = SourceRecipe(
            pkg="eu.kanade.tachiyomi.animeextension.en.repo2_gamma",
            name="Repo2 Gamma",
            base_url="https://gamma.repo2.com"
        ).to_dict()

        toggle_res = await service.toggle_extension(gamma_id, True)
        assert toggle_res["success"] is True
        assert toggle_res["is_enabled"] is True

    # Vérification en mémoire et whitelist SSRF
    enabled_sources = service.get_enabled_container_sources()
    assert len(enabled_sources) == 1
    assert enabled_sources[0].pkg == "eu.kanade.tachiyomi.animeextension.en.repo2_gamma"
    assert "gamma.repo2.com" in service.get_allowed_domains()

    # Désactivation
    toggle_off = await service.toggle_extension(gamma_id, False)
    assert toggle_off["is_enabled"] is False
    assert len(service.get_enabled_container_sources()) == 0
    assert "gamma.repo2.com" not in service.get_allowed_domains()

def test_api_extensions_routes(client):
    """Teste les routes API du routeur extensions."""
    # 1. Page HTML /extensions
    resp = client.get('/extensions', follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers['location'] == '/app/extensions'

    # 2. Liste des extensions
    resp_list = client.get("/api/extensions/list")
    assert resp_list.status_code == 200
    data = resp_list.json()
    assert "extensions" in data
    assert isinstance(data["extensions"], list)

@pytest.mark.asyncio
async def test_flat_json_catalogue_search_and_detail():
    """Vérifie la recherche et les détails via une recette JSON catalogue déclarative générique."""
    from animelab.services.extensions.aniyomi.container import AniyomiContainerSource
    recipe = SourceRecipe(
        pkg="eu.kanade.tachiyomi.animeextension.en.demoflat",
        name="DemoFlat",
        base_url="https://demoflat.example",
        runtime={
            "catalogue": {
                "url": "{base}/api/catalog.json",
                "kind": "flat",
                "aliases": {"title": ["name"], "poster": ["poster_url"], "genres": ["tags"]},
                "entry_url": "{base}/videos/{slug}",
                "version": "EN",
                "search_fields": ["title", "name", "slug", "search_titles", "genres"],
                "popular_order": "likes",
                "latest_order": "created_at_unix",
            }
        },
    )
    source = AniyomiContainerSource(recipe)

    mock_catalog = [
        {
            "id": 1234,
            "name": "Starlight Season 1",
            "slug": "starlight-season-1",
            "search_titles": "Starlight Season 1",
            "poster_url": "https://cdn.demoflat.example/posters/starlight.jpg",
            "description": "<p>A stellar adventure.</p>",
            "tags": ["romance", "comedy"],
            "created_at_unix": 1600000000,
        },
        {
            "id": 5678,
            "name": "Another Show",
            "slug": "another-show",
            "search_titles": "Another Show",
            "poster_url": "https://cdn.demoflat.example/posters/another.jpg",
            "description": "Another synopsis",
            "tags": ["action"],
            "created_at_unix": 1500000000,
        },
    ]

    with patch.object(source, "_fetch_html", new_callable=AsyncMock, return_value=json.dumps(mock_catalog)):
        results = await source.search_anime("starlight")
        assert len(results) == 1
        assert results[0].title == "Starlight Season 1"
        assert results[0].url == "https://demoflat.example/videos/starlight-season-1"
        assert results[0].imageUrl == "https://cdn.demoflat.example/posters/starlight.jpg"
        assert results[0].source == "eu.kanade.tachiyomi.animeextension.en.demoflat"

        latest = await source.get_latest_releases()
        assert len(latest) == 2
        assert latest[0].title == "Starlight Season 1"

        detail = await source.get_anime_detail("https://demoflat.example/videos/starlight-season-1")
        assert detail is not None
        assert detail.title == "Starlight Season 1"
        assert detail.synopsis == "A stellar adventure."
        assert len(detail.episodes) == 1
        assert detail.episodes[0].downloadPageUrl == "https://demoflat.example/videos/starlight-season-1"

@pytest.mark.asyncio
async def test_resolve_imported_video_stream():
    """Vérifie la résolution de flux directs via les extracteurs enregistrés (HLS et MP4)."""
    from animelab.services.downloads.manager import download_manager
    from animelab.services.extractors.base import BaseVideoExtractor, ExtractorResult
    from animelab.services.extractors.registry import extractor_registry

    class StubHlsExtractor(BaseVideoExtractor):
        name = "DemoHls"
        domains = ["demo-hls.example"]

        async def extract(self, url: str, referer=None, preferred_quality=None):
            return ExtractorResult(
                video_url="https://cdn.example.com/hls/master.m3u8",
                server_name=self.name,
            )

    class StubMp4Extractor(BaseVideoExtractor):
        name = "DemoMp4"
        domains = ["demo-mp4.example"]

        async def extract(self, url: str, referer=None, preferred_quality=None):
            return ExtractorResult(
                video_url="https://cdn.example.com/v/abcdef12345/123456.mp4",
                server_name=self.name,
            )

    with patch.object(extractor_registry, "_loaded", True), \
         patch.object(extractor_registry, "_extractors", [StubHlsExtractor(), StubMp4Extractor()]):
        with patch.object(download_manager, "estimate_hls_size", new_callable=AsyncMock) as mock_est:
            mock_est.return_value = 150_000_000
            res = await download_manager.resolve_imported_video_stream("https://demo-hls.example/embed-test.html")
            assert res is not None
            assert res["videoUrl"] == "https://cdn.example.com/hls/master.m3u8"
            assert res["serverType"] == "DemoHls"
            assert res["size"] == 150_000_000

        with patch.object(download_manager, "get_remote_file_size", new_callable=AsyncMock) as mock_sz:
            mock_sz.return_value = 250_000_000
            res = await download_manager.resolve_imported_video_stream("https://demo-mp4.example/shell.php?videoid=123456")
            assert res is not None
            assert res["videoUrl"] == "https://cdn.example.com/v/abcdef12345/123456.mp4"
            assert res["serverType"] == "DemoMp4"
            assert res["size"] == 250_000_000

def test_download_task_source_propagation():
    """Vérifie la propagation du champ source dans start_download et start_batch_download."""
    from animelab.services.downloads.manager import download_manager

    with patch("animelab.services.downloads.manager.library_service.save_task"), \
         patch("animelab.services.downloads.manager.library_service.save_tasks_batch"), \
         patch.object(download_manager, "check_existing_file", return_value=None), \
         patch.object(download_manager, "_trigger_process_queue"):

        task = download_manager.start_download(
            anime_name="Custom Anime",
            episode_number=1,
            download_page_url="https://ansembed.net/embed-123.html",
            file_name="Custom Anime - Episode 1.mp4",
            source="eu.kanade.tachiyomi.animeextension.fr.animesama"
        )
        assert task.source == "eu.kanade.tachiyomi.animeextension.fr.animesama"
        download_manager.tasks.pop(task.id, None)
        if task.id in download_manager.task_order:
            download_manager.task_order.remove(task.id)

        batch_tasks = download_manager.start_batch_download(
            anime_name="Batch Anime",
            episodes=[
                {"number": 1, "url": "https://video.sibnet.ru/shell.php?videoid=999", "fileName": "Batch - 1.mp4"}
            ],
            source="eu.kanade.tachiyomi.animeextension.fr.animesama"
        )
        assert len(batch_tasks) == 1
        assert batch_tasks[0].source == "eu.kanade.tachiyomi.animeextension.fr.animesama"
        for bt in batch_tasks:
            download_manager.tasks.pop(bt.id, None)
            if bt.id in download_manager.task_order:
                download_manager.task_order.remove(bt.id)


def test_dex_parser_heuristics_never_inject_hardcoded_third_party_urls():
    """Vérifie que _fill_heuristics reste 100% générique sans aucune URL tierce codée en dur."""
    recipe = SourceRecipe(pkg="eu.kanade.tachiyomi.animeextension.fr.unknownext")
    AniyomiDexParser._fill_heuristics(recipe)
    assert recipe.base_url == ""
    assert recipe.search_request_path == "/?s={query}"
    assert recipe.item_title_selector
    assert recipe.item_link_selector == "a[href]"


@pytest.mark.asyncio
async def test_extension_update_detection_and_user_triggered_upgrade(tmp_path, extension_apk):
    """Vérifie la détection de nouvelle version sans écrasement automatique et la mise à jour au souhait de l'utilisateur."""
    db_file = str(tmp_path / "test_updates.sqlite3")
    service = ExtensionService(db_path=db_file)

    repo_v1 = [
        {
            "pkg": "eu.kanade.tachiyomi.animeextension.fr.demoext",
            "name": "Demo Extension",
            "lang": "fr",
            "version": "1.4.29",
            "apk": "demoext-1.4.29.apk",
            "sources": [{"baseUrl": "https://demoext.example"}],
        }
    ]
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.content = extension_apk('https://demoext.example')
    mock_resp.json.side_effect = lambda: repo_v1

    with patch("animelab.services.network.http.AsyncSourceClient.get", new_callable=AsyncMock) as mock_get, \
         patch("animelab.services.extensions.service.is_safe_url", return_value=True):
        async def response_for_url(url, **kwargs):
            if str(url).endswith('.json'):
                return httpx.Response(200, json=repo_v1, request=httpx.Request('GET', str(url)))
            return mock_resp
        mock_get.side_effect = response_for_url
        await service.import_repository("https://example.com/repo/index.min.json")
        ext = service.get_visible_extensions()[0]
        await service.toggle_extension(ext["id"], True)

        installed_ext = service.get_visible_extensions()[0]
        assert installed_ext["is_installed"] is True
        assert installed_ext["installed_version"] == "1.4.29"
        assert installed_ext["available_version"] == "1.4.29"
        assert installed_ext["has_update"] is False
        assert installed_ext["capabilities_summary"]["search"] is True

        # Une nouvelle version 1.4.30 est publiée sur le dépôt
        repo_v1[0] = {
            **repo_v1[0],
            "version": "1.4.30",
            "apk": "demoext-1.4.30.apk",
        }
        check_res = await service.check_updates()
        assert check_res["success"] is True
        assert check_res["count"] == 1
        assert check_res["updates"][0]["installed_version"] == "1.4.29"
        assert check_res["updates"][0]["available_version"] == "1.4.30"

        # Tant que l'utilisateur n'a pas cliqué sur "Mettre à jour", installed_version reste 1.4.29
        pending_ext = service.get_visible_extensions()[0]
        assert pending_ext["installed_version"] == "1.4.29"
        assert pending_ext["available_version"] == "1.4.30"
        assert pending_ext["has_update"] is True

        # L'utilisateur déclenche la mise à jour à son souhait
        upd_res = await service.update_extension(ext["id"])
        assert upd_res["success"] is True
        assert upd_res["installed_version"] == "1.4.30"
        assert upd_res["has_update"] is False

        updated_ext = service.get_visible_extensions()[0]
        assert updated_ext["installed_version"] == "1.4.30"
        assert updated_ext["available_version"] == "1.4.30"
        assert updated_ext["has_update"] is False

