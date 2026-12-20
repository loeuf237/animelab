import ast
import importlib
import json
from pathlib import Path
import re
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute

from animelab.core.config import settings
from animelab.core.progressive import (
    ALL_ROUTE_GROUPS,
    ROUTE_GROUP_SPECS,
    ProgressiveAppLoader,
    ProgressiveRouteMiddleware,
    path_requires_core_services,
    resolve_groups_for_path,
)
from animelab.services.extensions.service import ExtensionService
from animelab.services.sources.voiranime import VoirAnimeScrapingService


def _sample_path(template: str) -> str:
    return re.sub(r"\{[^}]+\}", "sample-id", template)


def test_every_route_group_endpoint_maps_back_to_its_owning_group():
    """Architectural invariant: zero unmapped routes in ROUTE_GROUP_SPECS."""
    unmapped: list[tuple[str, str, tuple[str, ...]]] = []
    for group, (module_name, attr_name) in ROUTE_GROUP_SPECS.items():
        router = getattr(importlib.import_module(module_name), attr_name)
        for route in router.routes:
            if not isinstance(route, APIRoute):
                continue
            sample = _sample_path(route.path)
            resolved = resolve_groups_for_path(sample)
            if group not in resolved:
                unmapped.append((group, route.path, resolved))
    assert unmapped == [], f"Routes missing owning progressive group mapping: {unmapped}"


@pytest.mark.parametrize(
    ("method", "path", "expected"),
    [
        ("GET", "/api/favorites", False),
        ("POST", "/api/favorites", False),
        ("GET", "/api/favorites/check", False),
        ("GET", "/api/progress", False),
        ("GET", "/api/history", False),
        ("DELETE", "/api/history", True),
        ("DELETE", "/api/history/task-123", True),
        ("GET", "/api/system/android/storage", True),
        ("POST", "/api/system/android/export", True),
        ("POST", "/api/system/android/storage/cleanup", True),
        ("POST", "/api/watchdog/check", True),
        ("GET", "/api/voiranime/search", True),
    ],
)
def test_path_requires_core_services_contract(method: str, path: str, expected: bool):
    assert path_requires_core_services(path, method) is expected


@pytest.mark.asyncio
async def test_library_stage0_then_mutating_routes_hydrate_core_services(tmp_path, monkeypatch):
    """Ensure mounting 'library' via GET /api/favorites never starves DELETE /api/history or Android export."""
    app = FastAPI()
    loader = ProgressiveAppLoader(app, progressive=True)
    app.add_middleware(ProgressiveRouteMiddleware, loader=loader)

    events: list[str] = []

    async def fake_ensure_db():
        events.append("ensure_db")
        loader._db_initialized = True

    async def fake_ensure_core():
        events.append("ensure_core")
        loader.core_initialized = True

    monkeypatch.setattr(loader, "ensure_db_ready", fake_ensure_db)
    monkeypatch.setattr(loader, "ensure_core_services", fake_ensure_core)

    import animelab.routers.library as lib_router

    class FakeManager:
        def clear_history_tasks(self, **_kwargs):
            events.append("clear_history_tasks")

        def purge_private_task_artifacts(self, _task):
            pass

        def get_task(self, _task_id):
            return None

    monkeypatch.setattr(lib_router, "download_manager", FakeManager())
    monkeypatch.setattr(lib_router.library_service, "get_all_favorites", lambda: [])
    monkeypatch.setattr(lib_router.library_service, "clear_history", lambda **_kwargs: None)

    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 1234))
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        r1 = await client.get("/api/favorites")
        assert r1.status_code == 200
        assert "library" in loader.loaded_groups
        assert loader.core_initialized is False
        assert "ensure_core" not in events

        r2 = await client.delete("/api/history")
        assert r2.status_code == 200
        assert loader.core_initialized is True
        assert events.index("ensure_core") < events.index("clear_history_tasks")


def test_voiranime_lazy_cache_loads_disk_at_most_once(tmp_path, monkeypatch):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / "latest_voir_anime.json"
    cache_file.write_text(
        json.dumps({
            "timestamp": 1700000000.0,
            "items": [
                {
                    "id": "a1",
                    "title": "Test Anime",
                    "url": "https://v6.voiranime.com/anime/test/",
                    "imageUrl": "https://v6.voiranime.com/img.jpg",
                    "source": "voir-anime",
                }
            ],
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(settings, "CACHE_DIR", cache_dir)

    read_calls = 0
    orig_load = json.load

    def tracked_load(*args, **kwargs):
        nonlocal read_calls
        read_calls += 1
        return orig_load(*args, **kwargs)

    monkeypatch.setattr(json, "load", tracked_load)

    service = VoirAnimeScrapingService(lazy=True)
    assert service._cache_loaded is False
    assert service.latest_cache == []

    service._ensure_persistent_cache_loaded()
    assert service._cache_loaded is True
    assert len(service.latest_cache) == 1
    assert read_calls == 1

    service._ensure_persistent_cache_loaded()
    assert read_calls == 1

    # Also verify empty/missing cache marks _cache_loaded=True
    cache_file.unlink()
    empty_svc = VoirAnimeScrapingService(lazy=True)
    empty_svc._ensure_persistent_cache_loaded()
    assert empty_svc._cache_loaded is True


def test_extension_service_lazy_get_allowed_domains_and_alias_sync_android(tmp_path, monkeypatch):
    from animelab.services.extensions import android as android_ext

    db_path = str(tmp_path / "ext_lazy.sqlite3")
    svc = ExtensionService(db_path=db_path, lazy=True)
    assert svc._initialized is False

    sync_calls = 0

    def fake_sync():
        nonlocal sync_calls
        sync_calls += 1
        svc._native_packages = [{"pkg": "ext.demo"}]
        svc._active_container_sources["aniyomi:1"] = SimpleNamespace(
            runtime="android-apk",
            base_url="https://demo-source.example/api",
        )

    monkeypatch.setattr(android_ext, "available", lambda: True)
    monkeypatch.setattr(svc, "sync_android_extensions", fake_sync)

    domains = svc.get_allowed_domains()
    assert svc._initialized is True
    assert sync_calls == 1
    assert "demo-source.example" in domains

    with pytest.raises(ValueError):
        svc.set_source_alias("not_valid_pkg!", "aniyomi:1")


def test_android_runtime_hooks_cover_every_non_library_route_group():
    src = Path("android_runtime.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    assert "_CORE_BRIDGE_NAMES" in src
    for group in ALL_ROUTE_GROUPS:
        if group == "library":
            continue
        assert f'"{group}"' in src or f"'{group}'" in src
    # Verify non-progressive eager branch calls _configure_core_bridges
    start_fn = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "start")
    start_src = ast.get_source_segment(src, start_fn) or ""
    assert "if not run.PROGRESSIVE_BOOT:" in start_src
    assert "_configure_core_bridges()" in start_src


@pytest.mark.asyncio
async def test_eager_vs_progressive_cold_start_route_parity(monkeypatch):
    """Architectural invariant: progressive cold-start yields the exact same mounted routes as eager boot."""
    eager_app = FastAPI()
    eager_loader = ProgressiveAppLoader(eager_app, progressive=False)
    eager_loader.mount_all_eager()

    lazy_app = FastAPI()
    lazy_loader = ProgressiveAppLoader(lazy_app, progressive=True)

    async def noop():
        lazy_loader._db_initialized = True

    async def noop_core():
        lazy_loader.core_initialized = True

    monkeypatch.setattr(lazy_loader, "ensure_db_ready", noop)
    monkeypatch.setattr(lazy_loader, "ensure_core_services", noop_core)

    for group, (module_name, attr_name) in ROUTE_GROUP_SPECS.items():
        router = getattr(importlib.import_module(module_name), attr_name)
        first_api = next(r for r in router.routes if isinstance(r, APIRoute))
        await lazy_loader.ensure_for_path(_sample_path(first_api.path), method=sorted(first_api.methods)[0])

    def route_signature(application: FastAPI) -> set[tuple[str, tuple[str, ...]]]:
        return {
            (r.path, tuple(sorted(r.methods or ())))
            for r in application.routes
            if isinstance(r, APIRoute)
        }

    assert route_signature(lazy_app) == route_signature(eager_app)


def test_lazy_facade_defers_extractor_and_subtitle_submodules():
    import subprocess
    import sys

    script = """
import json, sys
import animelab.services.extractors as ext_pkg
import animelab.services.subtitles as sub_pkg
before = {
    "ext_registry": "animelab.services.extractors.registry" in sys.modules,
    "ext_base": "animelab.services.extractors.base" in sys.modules,
    "sub_provider": "animelab.services.subtitles.provider" in sys.modules,
    "sub_sync": "animelab.services.subtitles.sync" in sys.modules,
}
_ = ext_pkg.BaseVideoExtractor
_ = sub_pkg.normalize_subtitles
after = {
    "ext_base": "animelab.services.extractors.base" in sys.modules,
    "sub_service": "animelab.services.subtitles.service" in sys.modules,
    "dir_has_registry": "extractor_registry" in dir(ext_pkg),
}
print(json.dumps({"before": before, "after": after}))
"""
    proc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(Path(__file__).resolve().parents[1]),
        capture_output=True,
        text=True,
        check=True,
        timeout=15,
    )
    data = json.loads(proc.stdout.strip().splitlines()[-1])
    assert all(v is False for v in data["before"].values()), data
    assert data["after"]["ext_base"] is True
    assert data["after"]["sub_service"] is True
    assert data["after"]["dir_has_registry"] is True

