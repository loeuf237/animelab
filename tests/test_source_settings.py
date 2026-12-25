import pytest
from fastapi.testclient import TestClient
from run import app
from animelab.services.sources.plugins import native_plugin_manager
from animelab.services.sources.settings import source_settings_service


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def demo_native_catalog(monkeypatch):
    monkeypatch.setattr(
        native_plugin_manager,
        "list_plugins",
        lambda: {
            "plugins": [
                {
                    "id": "demo-source",
                    "name": "Demo Source",
                    "kind": "source",
                    "origin": "bundled",
                    "lang": "fr",
                    "baseUrl": "https://demo-source.example",
                    "description": "Demo native source",
                    "supportedVoices": ["VOSTFR", "VF"],
                    "supportedServers": ["VOE", "Sibnet"],
                    "supportedQualities": ["1080p", "720p"],
                    "supportsCustomBaseUrl": True,
                }
            ]
        },
    )


def test_source_settings_service_persistence(demo_native_catalog):
    """Vérifie la persistance SQLite et la récupération des paramètres par source."""
    saved = source_settings_service.save_source_settings("demo-source", {
        "quality_strategy": "lowest",
        "default_server": "voe",
    })
    assert saved["quality_strategy"] == "lowest"
    assert saved["default_server"] == "voe"

    retrieved = source_settings_service.get_source_settings("demo-source")
    assert retrieved["quality_strategy"] == "lowest"
    assert retrieved["default_server"] == "voe"

    # Test pour une extension importée
    saved_ext = source_settings_service.save_source_settings("eu.kanade.tachiyomi.animeextension.fr.demoext", {
        "preferred_host": "sibnet",
    })
    assert saved_ext["preferred_host"] == "sibnet"

    retrieved_ext = source_settings_service.get_source_settings("eu.kanade.tachiyomi.animeextension.fr.demoext")
    assert retrieved_ext["preferred_host"] == "sibnet"

    # Vérification dans la liste globale
    all_sources = source_settings_service.get_all_sources_with_settings()
    demo = next((s for s in all_sources if s["id"] == "demo-source"), None)
    assert demo is not None
    assert demo["settings"]["quality_strategy"] == "lowest"


def test_sources_api_endpoints(client, demo_native_catalog):
    """Teste les endpoints GET et POST de /api/sources/settings."""
    # 1. GET /api/sources/settings
    resp = client.get("/api/sources/settings")
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert "sources" in data
    assert any(s["id"] == "demo-source" for s in data["sources"])

    # 2. POST /api/sources/settings/demo-source
    post_resp = client.post(
        "/api/sources/settings/demo-source",
        json={"quality_strategy": "highest", "default_server": "VOE"},
    )
    assert post_resp.status_code == 200
    pdata = post_resp.json()
    assert pdata["success"] is True
    assert pdata["settings"]["quality_strategy"] == "highest"

    # 3. Vérification GET unitaire et capacités dynamiques du manifest
    get_resp = client.get("/api/sources/settings/demo-source")
    assert get_resp.status_code == 200
    body = get_resp.json()
    assert body["settings"]["quality_strategy"] == "highest"
    assert body["capabilities"]["supportedServers"] == ["VOE", "Sibnet"]
    assert body["capabilities"]["supportedVoices"] == ["VOSTFR", "VF"]
