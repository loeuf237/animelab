from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from fastapi.testclient import TestClient
from run import app
from animelab.db.database import init_db
from animelab.services.sources.registry import source_registry

@pytest.fixture(scope="module")
def client():
    init_db()
    # Page rendering tests should not depend on a live source challenge.
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(source_registry, "_natives", {})
        with TestClient(app, headers={"Accept-Language": "fr"}) as c:
            yield c

def test_html_pages(client):
    for path, target in [('/', '/app/'), ('/downloads', '/app/downloads'),
                         ('/library', '/app/library'), ('/history', '/app/history')]:
        response = client.get(path, follow_redirects=False)
        assert response.status_code == 303
        assert response.headers['location'] == target

def test_download_settings(client):
    # GET settings
    resp = client.get("/api/download/settings")
    assert resp.status_code == 200
    data = resp.json()
    assert "maxConcurrentDownloads" in data
    assert "globalSpeedLimit" in data

    # POST settings
    resp = client.post("/api/download/settings", json={
        "maxConcurrentDownloads": 4,
        "globalSpeedLimit": 2048000,
        "plexOrganization": True,
        "selectedUserAgent": "Chrome"
    })
    assert resp.status_code == 200
    assert resp.json().get("success") is True

    # Verify updated settings
    resp = client.get("/api/download/settings")
    data = resp.json()
    assert data["maxConcurrentDownloads"] == 4
    assert data["globalSpeedLimit"] == 2048000
    assert data["plexOrganization"] is True
    assert data["selectedUserAgent"] == "Chrome"

def test_favorites_api(client):
    url = "https://example.com/anime/test-api"
    title = "Test API Anime"

    # Add favorite
    resp = client.post("/api/favorites", json={
        "url": url,
        "title": title,
        "imageUrl": "https://img.com/pic.jpg",
        "source": "french-manga"
    })
    assert resp.status_code == 200
    assert resp.json().get("success") is True

    # Check favorite
    resp = client.get(f"/api/favorites/check?url={url}")
    assert resp.status_code == 200
    assert resp.json().get("isFavorite") is True

    # Auto download toggle
    resp = client.patch("/api/favorites/auto-download", json={
        "url": url,
        "autoDownload": True
    })
    assert resp.status_code == 200
    assert resp.json().get("success") is True

    # Delete favorite
    resp = client.request("DELETE", "/api/favorites", json={"url": url})
    assert resp.status_code == 200
    assert resp.json().get("success") is True

def test_progress_api(client):
    url = "https://example.com/anime/progress-test"
    resp = client.post("/api/progress/watched", json={
        "animeUrl": url,
        "animeName": "Progress Test",
        "episodeNumber": "5",
        "version": "VOSTFR"
    })
    assert resp.status_code == 200
    assert resp.json().get("success") is True

    # Check progress
    resp = client.get(f"/api/progress?animeUrl={url}")
    assert resp.status_code == 200
    progs = resp.json()
    assert len(progs) > 0
    assert progs[0]["episodeNumber"] == 5
    assert progs[0]["watched"] is True

def test_download_controls(client):
    resp = client.post("/api/download/pause-all")
    assert resp.status_code == 200

    resp = client.post("/api/download/resume-all")
    assert resp.status_code == 200

    resp = client.post("/api/download/clean")
    assert resp.status_code == 200

    resp = client.get("/api/download/status")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)

def test_system_storage_api(client):
    resp = client.get("/api/system/storage")
    assert resp.status_code == 200
    data = resp.json()
    assert "totalBytes" in data
    assert "usedBytes" in data
    assert "freeBytes" in data
    assert "usedPercent" in data

def test_watchdog_check_api(client):
    resp = client.post("/api/watchdog/check")
    assert resp.status_code == 200
    data = resp.json()
    assert data.get("success") is True
    assert "newEpisodes" in data

def test_downloads_bookmark_preserves_query(client):
    response = client.get('/downloads?lang=en', follow_redirects=False)
    assert response.status_code == 303
    assert response.headers['location'] == '/app/downloads?lang=en'

def test_settings_page(client):
    response = client.get('/settings', follow_redirects=False)
    assert response.status_code == 303
    assert response.headers['location'] == '/app/settings'

def test_system_storage_real_stats(client):
    resp = client.get("/api/system/storage")
    assert resp.status_code == 200
    data = resp.json()
    assert data["totalBytes"] > 0
    assert data["freeBytes"] > 0
    assert data["usedBytes"] >= 0
    assert "downloadDir" in data

def test_clear_history_memory_sync(client):
    from animelab.services.downloads.manager import download_manager
    from animelab.models.download_task import DownloadTask, DownloadStatus
    task = DownloadTask(
        id="test-clear-sync-1",
        animeName="Test Sync Anime",
        episodeNumber=1,
        fileName="test_sync.mp4",
        downloadPageUrl="https://example.com/test",
        status=DownloadStatus.COMPLETED
    )
    download_manager.tasks[task.id] = task
    download_manager.task_order.append(task.id)

    resp = client.request("DELETE", "/api/history?animeName=Test%20Sync%20Anime")
    assert resp.status_code == 200
    assert "test-clear-sync-1" not in download_manager.tasks

def test_detect_source_from_url(monkeypatch):
    from animelab.routers.anime import detect_source_from_url
    src_a = SimpleNamespace(name="Alpha", lang="fr", base_url="https://alpha.example", domains=["alpha.example", "alpha-mirror.example"])
    src_b = SimpleNamespace(name="Beta", lang="fr", base_url="https://beta.example", domains=["beta.example"])
    monkeypatch.setattr(source_registry, "_natives", {"alpha": src_a, "beta": src_b})
    assert detect_source_from_url("https://alpha.example/anime/toradora/") == "alpha"
    assert detect_source_from_url("https://alpha-mirror.example/anime/toradora/") == "alpha"
    assert detect_source_from_url("https://sub.beta.example/anime/naruto/") == "beta"
    assert detect_source_from_url("https://unknown.com/anime/test", fallback="default-source") == "default-source"

def test_search_api_contextual_and_grouping(client, monkeypatch):
    from animelab.models.anime import AnimeResult

    async def mock_alpha_search(q):
        return [
            AnimeResult(id="a1", title="Alpha Anime 1", url="https://alpha.example/anime/1", source="alpha"),
            AnimeResult(id="a2", title="Alpha Anime 2", url="https://alpha.example/anime/2", source="alpha"),
        ]

    async def mock_beta_search(q):
        return [
            AnimeResult(id="b1", title="Beta Anime 1", url="https://beta.example/anime/1", source="beta"),
        ]

    async def mock_gamma_search(q):
        return [
            AnimeResult(id="g1", title="Gamma Anime 1", url="https://gamma.example/anime/1", source="gamma"),
        ]

    from animelab.services.extensions.service import extension_service
    monkeypatch.setattr(
        source_registry,
        "_natives",
        {
            "alpha": SimpleNamespace(name="Alpha", lang="fr", base_url="https://alpha.example", search_anime=mock_alpha_search),
            "beta": SimpleNamespace(name="Beta", lang="fr", base_url="https://beta.example", search_anime=mock_beta_search),
            "gamma": SimpleNamespace(name="Gamma", lang="en", base_url="https://gamma.example", search_anime=mock_gamma_search),
        },
    )
    monkeypatch.setattr(extension_service, "get_enabled_container_sources", lambda: [])

    # 1. source=all -> Multi-sources grouped in order: alpha, beta, gamma
    resp = client.get("/api/search?q=test&source=all")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 4
    assert data[0]["source"] == "alpha"
    assert data[1]["source"] == "alpha"
    assert data[2]["source"] == "beta"
    assert data[3]["source"] == "gamma"

    # 2. source=alpha -> Only alpha results, no fallback
    resp = client.get("/api/search?q=test&source=alpha")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 2
    assert all(d["source"] == "alpha" for d in data)

    # 3. source=beta -> Only beta results
    resp = client.get("/api/search?q=test&source=beta")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["source"] == "beta"

def test_tachiyomi_detail_page_and_source_correction(client, monkeypatch):
    from animelab.models.anime import AnimeDetail, Episode

    async def mock_beta_detail(url):
        return AnimeDetail(
            title="Toradora!",
            url=url,
            imageUrl="https://example.com/poster.jpg",
            synopsis="Une histoire d'amour et de tigre de poche.",
            genres=["Comédie", "Romance", "Tranche de vie"],
            episodes=[
                Episode(number=1, title="Tigre et Dragon", version="VOSTFR", playerUrl="https://example.com/p1"),
                Episode(number=2, title="Ryuuji et Taiga", version="VOSTFR", playerUrl="https://example.com/p2"),
            ],
            source="beta",
        )

    monkeypatch.setattr(
        source_registry,
        "_natives",
        {
            "alpha": SimpleNamespace(name="Alpha", lang="fr", base_url="https://alpha.example", domains=["alpha.example"], get_anime_detail=AsyncMock(return_value=None)),
            "beta": SimpleNamespace(name="Beta", lang="fr", base_url="https://beta.example", domains=["beta.example"], get_anime_detail=mock_beta_detail),
        },
    )

    # Vue obtains detail through the same API; source correction stays server-side.
    response = client.get('/api/anime', params={
        'url': 'https://beta.example/anime/toradora/', 'source': 'alpha'})
    assert response.status_code == 200
    data = response.json()
    assert data['source'] == 'beta'
    assert data['anime']['title'] == 'Toradora!'
    assert 'tigre de poche' in data['anime']['synopsis']
    assert len(data['anime']['episodes']) == 2
    assert data['anime']['episodes'][0]['title'] == 'Tigre et Dragon'

