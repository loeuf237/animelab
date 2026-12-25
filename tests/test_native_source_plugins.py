"""Tests for AnimeLab SDK v1, layered source/extractor plugins, trust store, CLI, and REST API."""
from __future__ import annotations

import importlib
import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from animelab.api.contracts import ContractRoute
from animelab.models.anime import AnimeDetail, AnimeResult, Episode
from animelab.routers.extensions import router as extensions_router
from animelab.sdk import SDK_API_VERSION
from animelab.services.extractors.registry import ExtractorRegistry
from animelab.services.sources.plugins.manager import (
    NativePluginManager,
    default_repositories,
    resolve_catalog_dir,
)
from animelab.services.sources.plugins.trust import (
    compute_bytes_sha256,
    compute_directory_sha256,
    generate_ed25519_keypair,
    sign_digest,
    verify_ed25519_signature,
)
from animelab.services.sources.registry import SourceRegistry


def _json_recipe(plugin_id: str = "demo-json", base_url: str = "https://demo.example") -> str:
    return json.dumps(
        {
            "id": plugin_id,
            "name": "Demo JSON",
            "version": "1.2.0",
            "lang": "fr",
            "baseUrl": base_url,
            "searchPath": "/?s={query}",
            "searchSelector": "article.card",
            "latestPath": "/",
            "latestSelector": "article.card",
            "titleSelector": "h2",
            "linkSelector": "a",
            "imageSelector": "img",
            "episodeListSelector": ".eps a",
            "supportsLatest": True,
        }
    )


def _python_source(plugin_id: str = "demo-source", version: str = "2.0.0", title_prefix: str = "Override") -> str:
    return f'''
from animelab.sdk import AnimeDetail, AnimeResult, Episode, SourcePlugin

MANIFEST = {{
    "id": "{plugin_id}",
    "name": "Custom {plugin_id}",
    "version": "{version}",
    "apiVersion": {SDK_API_VERSION},
    "kind": "source",
    "format": "python",
    "lang": "fr",
    "baseUrl": "https://override.example",
    "domains": ["override.example"],
}}

class Plugin(SourcePlugin):
    async def get_latest_releases(self):
        return [AnimeResult(id="1", title="{title_prefix} Latest", url="https://override.example/1", source=self.id)]

    async def search_anime(self, query: str):
        return [AnimeResult(id="q1", title="{title_prefix} " + query, url="https://override.example/q1", source=self.id)]

    async def get_anime_detail(self, url: str):
        return AnimeDetail(id="1", title="{title_prefix} Detail", url=url, source=self.id,
                           episodes=[Episode(number=1, title="Ep 1", url="https://override.example/ep1")])
'''


def _python_extractor(plugin_id: str = "demo-ext", domain: str = "demo-host.example", version: str = "1.0.0") -> str:
    return f'''
from animelab.sdk import ExtractorPlugin, ExtractorResult

MANIFEST = {{
    "id": "{plugin_id}",
    "name": "Extractor {plugin_id}",
    "version": "{version}",
    "apiVersion": {SDK_API_VERSION},
    "kind": "extractor",
    "format": "python",
    "lang": "all",
    "domains": ["{domain}"],
}}

class Plugin(ExtractorPlugin):
    async def extract(self, url: str, referer=None, preferred_quality=None):
        return ExtractorResult(video_url="https://cdn.example/bundled.m3u8", server_name=self.name)
'''


def _create_test_catalog(base_dir: Path) -> Path:
    catalog = base_dir / "catalog"
    for sid, name in (("demo-source", "Demo Source"), ("second-source", "Second Source")):
        sdir = catalog / "sources" / sid
        sdir.mkdir(parents=True, exist_ok=True)
        (sdir / "manifest.json").write_text(
            json.dumps(
                {
                    "id": sid,
                    "name": name,
                    "version": "1.0.0",
                    "apiVersion": SDK_API_VERSION,
                    "kind": "source",
                    "format": "python",
                    "entry": "source.py",
                    "lang": "fr",
                    "baseUrl": f"https://{sid}.example",
                    "domains": [f"{sid}.example"],
                }
            ),
            encoding="utf-8",
        )
        (sdir / "source.py").write_text(_python_source(sid, "1.0.0", "Bundled"), encoding="utf-8")

    for eid, domain in (("demo-ext", "demo-host.example"), ("second-ext", "second-host.example")):
        edir = catalog / "extractors" / eid
        edir.mkdir(parents=True, exist_ok=True)
        (edir / "manifest.json").write_text(
            json.dumps(
                {
                    "id": eid,
                    "name": f"Extractor {eid}",
                    "version": "1.0.0",
                    "apiVersion": SDK_API_VERSION,
                    "kind": "extractor",
                    "format": "python",
                    "entry": "extractor.py",
                    "lang": "all",
                    "domains": [domain],
                }
            ),
            encoding="utf-8",
        )
        (edir / "extractor.py").write_text(_python_extractor(eid, domain), encoding="utf-8")
    return catalog


def test_bundled_catalog_loads_all_sources_and_extractors(tmp_path: Path) -> None:
    # Clean source tree (Core edition) has zero hardcoded bundled plugins or repositories.
    core_mgr = NativePluginManager(plugins_dir=tmp_path / "core_plugins", catalog_dir=resolve_catalog_dir())
    assert core_mgr.list_plugins()["repositories"] == []

    # Release-merged catalog loads all bundled sources and extractors dynamically.
    catalog_dir = _create_test_catalog(tmp_path)
    mgr = NativePluginManager(plugins_dir=tmp_path / "plugins", catalog_dir=catalog_dir)
    listing = mgr.list_plugins()
    assert listing["sdkApiVersion"] == SDK_API_VERSION
    ids = {p["id"] for p in listing["plugins"]}
    assert {"demo-source", "second-source"}.issubset(ids)
    assert {"demo-ext", "second-ext"}.issubset(ids)
    active = mgr.get_active_sources()
    assert set(active.keys()) == {"demo-source", "second-source"}


def test_local_json_import_activates_without_trust_gate(tmp_path: Path) -> None:
    mgr = NativePluginManager(plugins_dir=tmp_path, catalog_dir=resolve_catalog_dir())
    rec = mgr.import_local_json(_json_recipe("custom-html"))
    assert rec["id"] == "custom-html"
    assert rec["format"] == "json"
    assert rec["origin"] == "local"
    assert rec["status"] == "active"
    assert rec["trusted"] is True
    assert rec["pendingApproval"] is False

    registry = SourceRegistry(natives=mgr.get_active_sources())
    reg = registry.get("custom-html")
    assert reg.id == "custom-html"
    assert reg.base_url == "https://demo.example"


def test_python_ast_import_trust_approval_tamper_revocation_and_shared_block(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sentinel = tmp_path / "executed.flag"
    code = _python_source("evil-check") + f'\nfrom pathlib import Path\nPath("{sentinel.as_posix()}").write_text("ran")\n'
    mgr = NativePluginManager(plugins_dir=tmp_path, catalog_dir=resolve_catalog_dir())

    # 1. Import must inspect MANIFEST via AST without executing module top-level code.
    rec = mgr.import_local_python(code, filename="evil.py")
    assert not sentinel.exists()
    assert rec["status"] == "pending_approval"
    assert rec["pendingApproval"] is True
    assert mgr.get_source_by_id("evil-check") is None

    # 2. Explicit SHA-256 approval loads and activates it.
    approved = mgr.approve_python_plugin("evil-check", rec["sha256"])
    assert sentinel.exists()
    assert approved["status"] == "active"
    assert mgr.get_source_by_id("evil-check") is not None

    # 3. Modifying the script on disk invalidates its SHA-256 approval immediately.
    source_file = mgr.local_dir / "evil-check" / "source.py"
    source_file.write_text(_python_source("evil-check", version="2.0.1"), encoding="utf-8")
    mgr.reload()
    assert mgr.get_source_by_id("evil-check") is None
    updated_rec = next(p for p in mgr.list_plugins()["plugins"] if p["id"] == "evil-check")
    assert updated_rec["pendingApproval"] is True

    # 4. Shared worker blocks custom Python import/execution unless opted in.
    monkeypatch.setenv("ANIMELAB_SHARED_WORKER", "1")
    monkeypatch.delenv("ANIMELAB_ALLOW_CUSTOM_PYTHON_SOURCES", raising=False)
    with pytest.raises(PermissionError):
        mgr.import_local_python(_python_source("blocked-site"))


@pytest.mark.asyncio
async def test_precedence_hot_override_automatic_rollback_and_manual_rollback(tmp_path: Path) -> None:
    catalog_dir = _create_test_catalog(tmp_path)
    mgr = NativePluginManager(plugins_dir=tmp_path / "plugins", catalog_dir=catalog_dir)

    # Installed layer overrides bundled `demo-source`
    installed_dir = mgr.installed_dir / "demo-source"
    installed_dir.mkdir(parents=True)
    (installed_dir / "manifest.json").write_text(
        json.dumps(
            {
                "id": "demo-source",
                "name": "Demo Source",
                "version": "1.1.0",
                "apiVersion": SDK_API_VERSION,
                "kind": "source",
                "format": "python",
                "lang": "fr",
                "baseUrl": "https://override.example",
            }
        ),
        encoding="utf-8",
    )
    (installed_dir / "source.py").write_text(_python_source("demo-source", "1.1.0", "Installed"), encoding="utf-8")
    mgr.trust_store.approve("demo-source", compute_directory_sha256(installed_dir), fmt="python", origin="installed")
    mgr.reload()
    assert (await mgr.get_source_by_id("demo-source").search_anime("test"))[0].title == "Installed test"

    # Local layer overrides installed layer (`local > installed > bundled`)
    rec_local = mgr.import_local_python(_python_source("demo-source", "1.2.0", "Local"), auto_approve=True)
    assert rec_local["origin"] == "local"
    assert (await mgr.get_source_by_id("demo-source").search_anime("test"))[0].title == "Local test"

    # Broken local override triggers automatic rollback to bundled without crashing
    (mgr.local_dir / "demo-source" / "source.py").write_text("raise RuntimeError('broken source')\n", encoding="utf-8")
    mgr.trust_store.approve("demo-source", compute_directory_sha256(mgr.local_dir / "demo-source"), fmt="python", origin="local")
    mgr.reload()
    rec_err = next(p for p in mgr.list_plugins()["plugins"] if p["id"] == "demo-source")
    assert rec_err["status"] == "rolled_back"
    assert rec_err["origin"] == "bundled"
    assert "RuntimeError" in rec_err["error"]

    # Incompatible SDK apiVersion also triggers rollback
    (mgr.local_dir / "demo-source" / "manifest.json").write_text(
        json.dumps(
            {
                "id": "demo-source",
                "name": "Demo Source",
                "version": "9.0.0",
                "apiVersion": 99,
                "kind": "source",
                "format": "python",
            }
        ),
        encoding="utf-8",
    )
    mgr.reload()
    rec_compat = next(p for p in mgr.list_plugins()["plugins"] if p["id"] == "demo-source")
    assert rec_compat["status"] == "rolled_back"
    assert rec_compat["origin"] == "bundled"

    # Explicit rollback removes overrides cleanly
    rolled = mgr.rollback_to_bundled("demo-source")
    assert rolled["origin"] == "bundled"
    assert rolled["hasOverride"] is False


def test_ed25519_signing_and_repo_builder(tmp_path: Path) -> None:
    priv, pub = generate_ed25519_keypair()
    digest = "a" * 64
    sig = sign_digest(digest, priv)
    assert verify_ed25519_signature(digest, sig, pub) is True
    assert verify_ed25519_signature("b" * 64, sig, pub) is False

    # Build a static repository using scripts/build_sources_repo.py
    build_script = importlib.import_module("scripts.build_sources_repo")
    catalog_dir = _create_test_catalog(tmp_path)
    keys_dir = tmp_path / "keys"
    repo_out = tmp_path / "repo"
    assert build_script.main(["keygen", "--out-dir", str(keys_dir)]) == 0
    assert (
        build_script.main(
            [
                "build",
                "--catalog",
                str(catalog_dir),
                "--out",
                str(repo_out),
                "--base-url",
                "https://repo.example/static",
                "--sign-key",
                str(keys_dir / "private_key.pem"),
            ]
        )
        == 0
    )
    index = json.loads((repo_out / "index.json").read_text(encoding="utf-8"))
    assert len(index["plugins"]) == 4
    assert "publicKeyPem" in index
    pub_pem = index["publicKeyPem"].encode("utf-8")
    for entry in index["plugins"]:
        assert verify_ed25519_signature(entry["sha256"], entry["signature"], pub_pem)

    min_path = repo_out / "index.min.json"
    sig_path = repo_out / "index.min.json.sig"
    assert min_path.is_file()
    assert sig_path.is_file()
    min_sha = compute_bytes_sha256(min_path.read_bytes())
    assert verify_ed25519_signature(min_sha, sig_path.read_text(encoding="utf-8").strip(), pub_pem)


def test_bundled_repository_preconfigured_and_removal_persists(tmp_path: Path) -> None:
    _, pub = generate_ed25519_keypair()
    pub_pem = pub.decode("utf-8")
    repo_url = "https://repo.example/index.min.json"
    catalog_dir = tmp_path / "catalog"
    catalog_dir.mkdir(parents=True)
    # Without repositories.json (Core edition), no repository is preconfigured.
    assert default_repositories(catalog_dir) == []

    # With repositories.json merged during release build, repository is preconfigured and removal persists.
    (catalog_dir / "repositories.json").write_text(
        json.dumps([{"url": repo_url, "name": "Test Official", "publicKeyPem": pub_pem}]),
        encoding="utf-8",
    )
    mgr = NativePluginManager(plugins_dir=tmp_path / "plugins", catalog_dir=catalog_dir)
    repos = mgr.list_plugins()["repositories"]
    assert len(repos) == 1
    assert repos[0]["url"] == repo_url
    assert repos[0]["publicKeyPem"].strip() == pub_pem.strip()

    mgr.remove_repository(repo_url)
    mgr2 = NativePluginManager(plugins_dir=tmp_path / "plugins", catalog_dir=catalog_dir)
    assert mgr2.list_plugins()["repositories"] == []


@pytest.mark.asyncio
async def test_extractor_plugin_hot_override_in_extractor_registry(tmp_path: Path) -> None:
    reg = ExtractorRegistry()
    catalog_dir = _create_test_catalog(tmp_path)
    mgr = NativePluginManager(plugins_dir=tmp_path / "plugins", catalog_dir=catalog_dir)
    extractor_code = f'''
from animelab.sdk import ExtractorPlugin, ExtractorResult

MANIFEST = {{
    "id": "demo-ext",
    "name": "DemoExtOverride",
    "version": "1.5.0",
    "apiVersion": {SDK_API_VERSION},
    "kind": "extractor",
    "format": "python",
    "lang": "all",
    "domains": ["demo-host.example", "custom-host.test"],
}}

class Plugin(ExtractorPlugin):
    async def extract(self, url: str, referer=None, preferred_quality=None):
        return ExtractorResult(video_url="https://cdn.example/override.m3u8", server_name=self.name)
'''
    # Patch global extractor_registry during sync so our isolated registry receives override
    with patch("animelab.services.extractors.extractor_registry", reg):
        rec = mgr.import_local_python(extractor_code, filename="extractor.py", auto_approve=True)
        assert rec["status"] == "active"
        found = reg.find_extractor("https://custom-host.test/e/abc")
        assert found is not None
        assert found.name == "DemoExtOverride"
        result = await reg.extract("https://demo-host.example/e/xyz")
        assert result is not None
        assert result.video_url == "https://cdn.example/override.m3u8"


@pytest.mark.asyncio
async def test_native_plugin_rest_api_and_cli_tools(tmp_path: Path) -> None:
    catalog_dir = _create_test_catalog(tmp_path)
    mgr = NativePluginManager(plugins_dir=tmp_path / "plugins", catalog_dir=catalog_dir)
    app = FastAPI()
    app.router.route_class = ContractRoute
    app.include_router(extensions_router)

    with patch("animelab.services.sources.plugins.native_plugin_manager", mgr):
        with TestClient(app) as client:
            res = client.get("/api/extensions/native")
            assert res.status_code == 200
            assert len(res.json()["plugins"]) == 4

            imp = client.post(
                "/api/extensions/native/import",
                json={"format": "json", "content": _json_recipe("api-json-source"), "filename": "api-json.json"},
            )
            assert imp.status_code == 200
            assert imp.json()["id"] == "api-json-source"
            assert imp.json()["status"] == "active"

            imp_py = client.post(
                "/api/extensions/native/import",
                json={"format": "python", "content": _python_source("api-py-source", "1.0.0", "PyAPI")},
            )
            assert imp_py.status_code == 200
            assert imp_py.json()["pendingApproval"] is True
            sha = imp_py.json()["sha256"]

            trusted = client.post("/api/extensions/native/api-py-source/trust", json={"sha256": sha})
            assert trusted.status_code == 200
            assert trusted.json()["status"] == "active"

            diag = client.post("/api/extensions/native/api-py-source/diagnose", json={"query": "bleach"})
            assert diag.status_code == 200
            assert diag.json()["ok"] is True
            assert any(s["step"] == "search" and s["count"] == 1 for s in diag.json()["steps"])

            deleted = client.delete("/api/extensions/native/api-py-source")
            assert deleted.status_code == 200
            assert deleted.json()["deleted"] is True

    # Test scripts/source_dev.py init, validate, pack
    cli = importlib.import_module("scripts.source_dev")
    work = tmp_path / "dev"
    assert cli.main(["init", "my-cli-src", "--format", "json", "--name", "CLI Src", "--base-url", "https://cli.example", "--out-dir", str(work)]) == 0
    assert cli.main(["validate", str(work / "my-cli-src")]) == 0
    assert cli.main(["pack", str(work / "my-cli-src"), "--out", str(work / "dist")]) == 0
    assert (work / "dist" / "my-cli-src-1.0.0.zip").is_file()


def test_native_source_disable_persists_across_reloads_and_catalogue(tmp_path: Path) -> None:
    from animelab.services.sources.catalogue import SourceCatalogueService

    catalog_dir = _create_test_catalog(tmp_path)
    plugins_dir = tmp_path / "plugins"
    mgr = NativePluginManager(plugins_dir=plugins_dir, catalog_dir=catalog_dir)
    assert "demo-source" in mgr.get_active_sources()

    disabled = mgr.set_enabled("demo-source", False)
    assert disabled["enabled"] is False
    assert disabled["status"] == "disabled"
    assert "demo-source" not in mgr.get_active_sources()

    # Persisted across fresh manager instances
    mgr_reloaded = NativePluginManager(plugins_dir=plugins_dir, catalog_dir=catalog_dir)
    assert "demo-source" not in mgr_reloaded.get_active_sources()
    rec = next(p for p in mgr_reloaded.list_plugins()["plugins"] if p["id"] == "demo-source")
    assert rec["enabled"] is False
    assert rec["status"] == "disabled"

    with patch("animelab.services.sources.plugins.native_plugin_manager", mgr_reloaded):
        reg = SourceRegistry()
        assert "demo-source" not in [s.id for s in reg.all()]
        assert reg.get("demo-source").id == "demo-source"

        cat = SourceCatalogueService()
        assert "demo-source" not in [s["id"] for s in cat.sources()]

        # Disabling all bundled sources must leave zero native entries in catalogue
        mgr_reloaded.set_enabled("second-source", False)
        native_entries = [s for s in cat.sources() if s.get("type") == "native"]
        assert native_entries == []

    reenabled = mgr_reloaded.set_enabled("demo-source", True)
    assert reenabled["enabled"] is True
    assert reenabled["status"] == "active"
    assert "demo-source" in mgr_reloaded.get_active_sources()


def test_native_source_toggle_rest_endpoint(tmp_path: Path) -> None:
    catalog_dir = _create_test_catalog(tmp_path)
    mgr = NativePluginManager(plugins_dir=tmp_path / "plugins", catalog_dir=catalog_dir)
    app = FastAPI()
    app.router.route_class = ContractRoute
    app.include_router(extensions_router)

    with patch("animelab.services.sources.plugins.native_plugin_manager", mgr):
        with TestClient(app) as client:
            res_off = client.post("/api/extensions/native/demo-source/toggle", json={"enabled": False})
            assert res_off.status_code == 200
            assert res_off.json()["enabled"] is False
            assert res_off.json()["status"] == "disabled"

            res_on = client.post("/api/extensions/native/demo-source/toggle", json={"enabled": True})
            assert res_on.status_code == 200
            assert res_on.json()["enabled"] is True
            assert res_on.json()["status"] == "active"

            missing = client.post("/api/extensions/native/does-not-exist/toggle", json={"enabled": False})
            assert missing.status_code == 404


def test_remote_only_plugins_appear_as_available(tmp_path: Path) -> None:
    mgr = NativePluginManager(plugins_dir=tmp_path / "plugins", catalog_dir=resolve_catalog_dir())
    mgr._remote_index = {
        "youtube": {
            "id": "youtube",
            "name": "YouTube",
            "version": "1.0.0",
            "apiVersion": SDK_API_VERSION,
            "kind": "source",
            "format": "python",
            "lang": "all",
            "baseUrl": "https://www.youtube.com",
            "domains": ["youtube.com", "youtu.be"],
            "description": "YouTube source",
            "author": "AnimeLab",
            "sha256": "a" * 64,
            "signature": "sig",
            "downloadUrl": "https://repo.example/youtube-1.0.0.zip",
        },
        "youtube-extractor": {
            "id": "youtube-extractor",
            "name": "YouTube Extractor",
            "version": "1.0.0",
            "apiVersion": SDK_API_VERSION,
            "kind": "extractor",
            "format": "python",
            "lang": "all",
            "domains": ["youtube.com", "youtu.be"],
            "sha256": "b" * 64,
            "signature": "sig",
            "downloadUrl": "https://repo.example/youtube-extractor-1.0.0.zip",
        },
    }
    mgr._save_index_cache()
    mgr.reload()

    plugins_by_id = {p["id"]: p for p in mgr.list_plugins()["plugins"]}
    assert "youtube" in plugins_by_id
    assert plugins_by_id["youtube"]["origin"] == "remote"
    assert plugins_by_id["youtube"]["status"] == "available"
    assert plugins_by_id["youtube"]["kind"] == "source"
    assert plugins_by_id["youtube"]["availableVersion"] == "1.0.0"

    assert "youtube-extractor" in plugins_by_id
    assert plugins_by_id["youtube-extractor"]["origin"] == "remote"
    assert plugins_by_id["youtube-extractor"]["status"] == "available"
    assert plugins_by_id["youtube-extractor"]["kind"] == "extractor"
