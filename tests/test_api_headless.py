from types import SimpleNamespace
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from fastapi.testclient import TestClient
from pathlib import Path

from run import app
from animelab.models.anime import AnimeDetail, Episode, AnimeResult
from animelab.services.sources.registry import source_registry

@pytest.fixture
def client():
    return TestClient(app)

def test_cors_headers(client):
    """Vérifie que les requêtes cross-origin reçoivent les en-têtes CORS nécessaires."""
    resp = client.options(
        "/api/anime/detail",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "Authorization,Content-Type",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "GET" in resp.headers.get("access-control-allow-methods", "")

@pytest.mark.asyncio
async def test_api_anime_detail_success(client):
    mock_detail = AnimeDetail(
        title="Solo Leveling",
        url="https://anime-sama.fr/catalogue/solo-leveling",
        imageUrl="https://anime-sama.fr/images/solo.jpg",
        synopsis="Chasseur de rang E devenant invincible.",
        genres=["Action", "Fantasy"],
        version="VOSTFR",
        episodes=[
            Episode(
                number=1,
                title="Épisode 01",
                playerUrl="https://video.sibnet.ru/shell.php?videoid=111",
                downloadPageUrl="https://video.sibnet.ru/shell.php?videoid=111",
                version="VOSTFR",
            ),
            Episode(
                number=2,
                title="Épisode 02",
                playerUrl="https://video.sibnet.ru/shell.php?videoid=222",
                downloadPageUrl="https://video.sibnet.ru/shell.php?videoid=222",
                version="VOSTFR",
            ),
        ],
    )

    demo_src = SimpleNamespace(
        name="DemoSource",
        lang="fr",
        base_url="https://demo-source.example",
        domains=["demo-source.example"],
        get_anime_detail=AsyncMock(return_value=mock_detail),
    )
    with patch("animelab.services.extensions.service.extension_service.get_container_source_by_id", return_value=None):
        with patch.object(source_registry, "_natives", {"demo-source": demo_src}):
            resp = client.get(
                "/api/anime/detail",
                params={
                    "url": "https://demo-source.example/anime/solo-leveling",
                    "source": "demo-source",
                },
            )

            assert resp.status_code == 200
            data = resp.json()
            assert data["success"] is True
            assert data["source"] == "demo-source"
            assert data["anime"]["title"] == "Solo Leveling"
            assert data["totalEpisodes"] == 2
            assert len(data["anime"]["episodes"]) == 2
            ep1 = data["anime"]["episodes"][0]
            assert ep1["number"] == 1
            assert "Épisode 1" in ep1["title"] or "Épisode 01" in ep1["title"]
            assert "isWatched" in ep1
            assert "isDownloaded" in ep1

@pytest.mark.asyncio
async def test_api_anime_detail_not_found(client):
    demo_src = SimpleNamespace(
        name="DemoSource",
        lang="fr",
        base_url="https://demo-source.example",
        domains=["demo-source.example"],
        get_anime_detail=AsyncMock(return_value=None),
    )
    with patch.object(source_registry, "_natives", {"demo-source": demo_src}):
        resp = client.get(
            "/api/anime/detail",
            params={
                "url": "https://demo-source.example/anime/introuvable",
                "source": "demo-source",
            },
        )
        assert resp.status_code == 404
        assert resp.json()["detail"] == "Anime introuvable ou URL invalide"

@pytest.mark.asyncio
async def test_api_home_feed(client):
    mock_releases = [
        AnimeResult(
            id="1",
            title="Dandadan",
            url="https://demo-source.example/anime/dandadan",
            imageUrl="https://demo-source.example/dandadan.jpg",
            episodeInfo="Épisode 01",
            source="demo-source",
        )
    ]

    demo_src = SimpleNamespace(
        name="DemoSource",
        lang="fr",
        base_url="https://demo-source.example",
        get_latest_releases=AsyncMock(return_value=mock_releases),
    )
    with patch.object(source_registry, "_natives", {"demo-source": demo_src}):
        resp = client.get("/api/home/feed")
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert len(data["latestReleases"]["demo-source"]) == 1
        assert data["latestReleases"]["demo-source"][0]["title"] == "Dandadan"
        assert "favorites" in data
        assert "enabledExtensions" in data


@pytest.mark.asyncio
async def test_api_home_summary_skips_remote_scraping(client):
    m_demo = AsyncMock(return_value=[])
    demo_src = SimpleNamespace(
        name="DemoSource",
        lang="fr",
        base_url="https://demo-source.example",
        get_latest_releases=m_demo,
    )
    with patch.object(source_registry, "_natives", {"demo-source": demo_src}):
        resp = client.get("/api/home/summary")
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert "favorites" in data
        assert "recentHistory" in data
        assert "enabledNativeSources" in data
        assert "enabledExtensions" in data
        assert "cachedReleases" in data
        m_demo.assert_not_called()

@pytest.mark.asyncio
async def test_api_source_feed(client):
    mock_releases = [
        AnimeResult(
            id="1",
            title="Bleach TYBW",
            url="https://demo-source.example/anime/bleach",
            imageUrl="https://demo-source.example/bleach.jpg",
            episodeInfo="Épisode 27",
            source="demo-source",
        )
    ]

    demo_src = SimpleNamespace(
        name="DemoSource",
        lang="fr",
        base_url="https://demo-source.example",
        get_latest_releases=AsyncMock(return_value=mock_releases),
    )
    with patch.object(source_registry, "_natives", {"demo-source": demo_src}):
        resp = client.get("/api/sources/demo-source/feed")
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["source"] == "demo-source"
        assert len(data["releases"]) == 1
        assert data["releases"][0]["title"] == "Bleach TYBW"

@pytest.mark.skipif(
    not (Path(__file__).resolve().parents[1] / "frontend/dist/index.html").is_file(),
    reason="SPA not built: cd frontend && npm ci && npm run build",
)
def test_spa_serving(client):
    """Vérifie que la SPA Vue 3 est servie par FastAPI sous /spa et /app."""
    resp = client.get("/spa")
    assert resp.status_code == 200
    assert "text/html" in resp.headers.get("content-type", "")
    assert "AnimeLab" in resp.text

    resp_sub = client.get("/spa/favorites")
    assert resp_sub.status_code == 200
    assert "text/html" in resp_sub.headers.get("content-type", "")

