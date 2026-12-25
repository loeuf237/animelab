"""Regression tests for source settings hosters, Core edition isolation, and 1DM Android notifications."""
from __future__ import annotations

import json
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

import android_runtime
from animelab.core.config import is_core_edition
from animelab.models.download_task import DownloadStatus, DownloadTask, ExportStatus
from animelab.services.app.updates import select_platform_asset
from animelab.services.sources.plugins.manager import (
    NativePluginManager,
    default_repositories,
)
from animelab.services.sources.settings import SourceSettingsService


def test_source_capabilities_read_dynamically_from_plugin_manifest(tmp_path: Path):
    fake_catalog = tmp_path / "catalog"
    src_dir = fake_catalog / "sources" / "sample-src"
    src_dir.mkdir(parents=True)
    (src_dir / "manifest.json").write_text(
        json.dumps(
            {
                "id": "sample-src",
                "name": "Sample Source",
                "version": "1.2.0",
                "apiVersion": 1,
                "kind": "source",
                "format": "json",
                "baseUrl": "https://sample.example.test",
                "iconUrl": "https://sample.example.test/icon.png",
                "proxyImages": True,
                "supportedVoices": ["VOSTFR", "VF"],
                "supportedServers": ["HostA", "HostB"],
                "supportedQualities": ["1080p", "720p"],
                "supportsCustomBaseUrl": True,
                "entry": "recipe.json",
            }
        ),
        encoding="utf-8",
    )
    (src_dir / "recipe.json").write_text(
        json.dumps(
            {
                "id": "sample-src",
                "name": "Sample Source",
                "base_url": "https://sample.example.test",
                "search_request_path": "/?s={query}",
                "search_selector": "article",
                "episode_list_selector": "a.ep",
            }
        ),
        encoding="utf-8",
    )

    mgr = NativePluginManager(plugins_dir=tmp_path / "plugins", catalog_dir=fake_catalog)
    svc = SourceSettingsService(db_path=str(tmp_path / "settings.sqlite3"))
    with patch("animelab.services.sources.plugins.native_plugin_manager", mgr):
        caps = svc.get_source_capabilities("sample-src")
        assert caps["supportedVoices"] == ["VOSTFR", "VF"]
        assert caps["supportedServers"] == ["HostA", "HostB"]
        assert caps["supportedQualities"] == ["1080p", "720p"]
        assert caps["supportsCustomBaseUrl"] is True

        # Unknown source with no installed plugin must return empty capabilities (zero hardcoded sources).
        unknown_caps = svc.get_source_capabilities("uninstalled-source")
        assert unknown_caps["supportedServers"] == []


def test_core_edition_disables_default_repos_and_bundled_sources(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("ANIMELAB_CORE_EDITION", "1")
    assert is_core_edition() is True
    assert default_repositories() == []

    # Even if a catalog directory exists on disk, Core edition must ignore it completely.
    fake_catalog = tmp_path / "catalog"
    src_dir = fake_catalog / "sources" / "french-manga"
    src_dir.mkdir(parents=True)
    (src_dir / "manifest.json").write_text(
        json.dumps(
            {
                "id": "french-manga",
                "name": "French-Manga",
                "version": "1.1.0",
                "apiVersion": 1,
                "kind": "source",
                "format": "python",
            }
        ),
        encoding="utf-8",
    )

    mgr = NativePluginManager(plugins_dir=tmp_path / "plugins", catalog_dir=fake_catalog)
    listing = mgr.list_plugins()
    assert listing["coreEdition"] is True
    assert listing["repositories"] == []
    assert listing["plugins"] == []
    assert mgr.get_active_sources() == {}

    settings_svc = SourceSettingsService(db_path=str(tmp_path / "core.sqlite3"))
    with patch("animelab.services.sources.plugins.native_plugin_manager", mgr):
        assert settings_svc.get_all_sources_with_settings() == []


def test_core_edition_detected_from_android_flavor_and_asset_selection(monkeypatch):
    monkeypatch.delenv("ANIMELAB_CORE_EDITION", raising=False)
    monkeypatch.setenv("ANIMELAB_ANDROID_FLAVOR", "core")
    assert is_core_edition() is True

    assets = [
        {"name": "AnimeLab-v1.0.0-Android-arm64.apk"},
        {"name": "AnimeLab-v1.0.0-Android-core-arm64.apk"},
        {"name": "AnimeLab-v1.0.0-Android-standard-arm64.apk"},
    ]
    assert select_platform_asset(assets, runtime="android", android_flavor="core")["name"] == (
        "AnimeLab-v1.0.0-Android-core-arm64.apk"
    )
    assert select_platform_asset(assets, runtime="android", android_flavor="standard")["name"] == (
        "AnimeLab-v1.0.0-Android-standard-arm64.apk"
    )
    assert select_platform_asset(assets, runtime="android", android_flavor="full")["name"] == (
        "AnimeLab-v1.0.0-Android-arm64.apk"
    )


def test_android_1dm_notification_snapshot_builds_eta_percent_and_order():
    t_downloading = DownloadTask(
        id="dl-1",
        animeName="Frieren",
        episodeNumber=4,
        fileName="Frieren_04.mp4",
        status=DownloadStatus.DOWNLOADING,
        progress=50.0,
        downloadedBytes=50 * 1024 * 1024,
        totalBytes=100 * 1024 * 1024,
    )
    t_downloading.speed = 2 * 1024 * 1024  # 2 MB/s -> 25s ETA

    t_hls = DownloadTask(
        id="dl-2",
        animeName="Dandadan",
        episodeNumber=2,
        fileName="Dandadan_02.mp4",
        status=DownloadStatus.DOWNLOADING,
        progress=25.0,
        downloadedBytes=10 * 1024 * 1024,
        totalBytes=0,  # HLS estimated via progress -> ~30 MB left
    )
    t_hls.speed = 1 * 1024 * 1024  # 1 MB/s -> ~30s ETA

    t_paused = DownloadTask(
        id="dl-3",
        animeName="One Piece",
        episodeNumber=1100,
        fileName="One_Piece_1100.mp4",
        status=DownloadStatus.PAUSED,
        progress=70.0,
    )
    t_paused.paused = True

    t_done = DownloadTask(
        id="dl-4",
        animeName="Finished",
        episodeNumber=1,
        fileName="Finished_01.mp4",
        status=DownloadStatus.COMPLETED,
        progress=100.0,
    )
    t_exporting = DownloadTask(
        id="dl-5",
        animeName="Exporting",
        episodeNumber=3,
        fileName="Exporting_03.mp4",
        status=DownloadStatus.COMPLETED,
        progress=100.0,
        exportStatus=ExportStatus.EXPORTING,
    )

    snap = android_runtime.build_download_notification_snapshot(
        [t_paused, t_done, t_hls, t_downloading, t_exporting],
        max_items=3,
    )
    assert snap["activeCount"] == 3
    assert snap["pausedCount"] == 1
    assert snap["hiddenCount"] == 1
    assert snap["aggregateSpeedBytes"] == 3 * 1024 * 1024
    assert snap["aggregateEtaSeconds"] == 30
    assert len(snap["items"]) == 3
    # Active tasks come before paused task
    assert all(item["status"] != "PAUSED" for item in snap["items"])

    by_id = {item["id"]: item for item in snap["items"]}
    assert by_id["dl-1"]["title"] == "Frieren · Ep. 4"
    assert by_id["dl-1"]["progress"] == 50
    assert by_id["dl-1"]["etaSeconds"] == 26 or by_id["dl-1"]["etaSeconds"] == 25
    assert by_id["dl-2"]["etaSeconds"] == 30


def test_android_notification_commands_dispatch_per_task_actions():
    dispatched = []
    fake_loop = SimpleNamespace(call_soon_threadsafe=lambda fn, *args: dispatched.append((fn, args)))
    fake_dm = MagicMock()

    with patch.object(android_runtime, "_loop", fake_loop), patch(
        "animelab.services.downloads.manager.download_manager", fake_dm
    ):
        assert android_runtime.command("pause_task", "task-42") is True
        assert android_runtime.command("resume_task", "task-42") is True
        assert android_runtime.command("cancel_task", "task-42") is True
        assert android_runtime.command("pause_all") is True
        assert android_runtime.command("resume_all") is True
        with pytest.raises(ValueError):
            android_runtime.command("invalid_cmd")

    assert dispatched == [
        (fake_dm.pause_download, ("task-42",)),
        (fake_dm.resume_download, ("task-42",)),
        (fake_dm.cancel_download, ("task-42",)),
        (fake_dm.pause_all_downloads, ()),
        (fake_dm.resume_all_downloads, ()),
    ]


def test_inspect_apk_core_rejects_bundled_sources_catalog(tmp_path: Path):
    import struct
    from scripts.android_release import inspect_apk

    # Minimal 64-bit ARM64 ELF header with 16 KB aligned LOAD segment
    ehdr = bytearray(64)
    ehdr[0:4] = b"\x7fELF"
    ehdr[4:6] = b"\x02\x01"
    struct.pack_into("<H", ehdr, 18, 183)  # EM_AARCH64
    struct.pack_into("<Q", ehdr, 32, 64)  # e_phoff
    struct.pack_into("<HH", ehdr, 54, 56, 1)  # e_phentsize, e_phnum
    phdr = bytearray(56)
    struct.pack_into("<I", phdr, 0, 1)  # PT_LOAD
    struct.pack_into("<Q", phdr, 16, 0)
    struct.pack_into("<Q", phdr, 40, 4096)
    struct.pack_into("<Q", phdr, 48, 16384)
    elf = bytes(ehdr + phdr)

    def make_apk(name: str, extra: dict[str, bytes] | None = None) -> Path:
        apk_path = tmp_path / name
        with zipfile.ZipFile(apk_path, "w") as zf:
            zf.writestr("assets/frontend/dist/index.html", b"<html></html>")
            zf.writestr("assets/android_runtime.py", b"pass")
            zf.writestr("assets/animelab/services/downloads/manager.py", b"pass")
            zf.writestr("assets/curl_cffi/_wrapper.so", elf)
            zf.writestr("assets/pydantic_core/_pydantic_core.so", elf)
            zf.writestr("lib/arm64-v8a/libffmpegkit.so", elf)
            zf.writestr("classes.dex", b"dex\n035\x00")
            zf.writestr("AndroidManifest.xml", b"manifest")
            for k, v in (extra or {}).items():
                zf.writestr(k, v)
        return apk_path

    clean_core = make_apk("core-clean.apk")
    report = inspect_apk(clean_core, require_optimized=False, flavor="core")
    assert report["distribution_flavor"] == "core"
    assert report["bundled_extensions_present"] is False

    polluted_core = make_apk(
        "core-polluted.apk",
        {"assets/animelab/sources_catalog/sources/french-manga/manifest.json": b"{}"},
    )
    with pytest.raises(ValueError, match="Core APK must not bundle any sources_catalog"):
        inspect_apk(polluted_core, require_optimized=False, flavor="core")

    full_missing_sync = make_apk("full-unsynced.apk")
    with pytest.raises(ValueError, match="missing synced animelab-sources bundle_meta.json"):
        inspect_apk(full_missing_sync, require_optimized=False, flavor="full", require_bundled_extensions=True)


@pytest.mark.asyncio
async def test_core_edition_add_repo_auto_installs_all_video_extractors(tmp_path: Path, monkeypatch):
    """On Core edition, adding a repository URL must automatically install all video extractors
    advertised by that repo, and OTA updates must install newly published signed extractors too."""
    import io
    import json
    import httpx
    from fastapi import FastAPI
    from animelab.routers import extensions as ext_router
    from animelab.services.sources.plugins.manager import NativePluginManager
    from animelab.services.sources.plugins.trust import (
        compute_bytes_sha256,
        generate_ed25519_keypair,
        sign_digest,
    )
    from animelab.services.sources.plugins.updater import NativeExtensionUpdater

    monkeypatch.setenv("ANIMELAB_CORE_EDITION", "1")
    priv_pem, pub_pem = generate_ed25519_keypair()

    def build_zip(files: dict[str, str]) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            for fname, content in files.items():
                zf.writestr(fname, content)
        return buf.getvalue()

    def extractor_py(eid: str, domain: str) -> str:
        return (
            "from animelab.sdk import ExtractorPlugin\n"
            f"class Plugin(ExtractorPlugin):\n"
            f"    id = {eid!r}\n"
            f"    name = {eid!r}\n"
            "    version = '1.0.0'\n"
            f"    domains = [{domain!r}]\n"
            "    async def extract(self, url, referer=None, preferred_quality=None):\n"
            "        return None\n"
            "def create_plugin(ctx=None):\n"
            "    return Plugin(ctx=ctx)\n"
        )

    ext1_zip = build_zip({
        "manifest.json": json.dumps({
            "id": "mirror-alpha",
            "name": "Mirror Alpha",
            "version": "1.0.0",
            "apiVersion": 1,
            "kind": "extractor",
            "format": "python",
            "domains": ["alpha.example"],
            "entry": "extractor.py",
        }),
        "extractor.py": extractor_py("mirror-alpha", "alpha.example"),
    })
    ext2_zip = build_zip({
        "manifest.json": json.dumps({
            "id": "mirror-beta",
            "name": "Mirror Beta",
            "version": "1.0.0",
            "apiVersion": 1,
            "kind": "extractor",
            "format": "python",
            "domains": ["beta.example"],
            "entry": "extractor.py",
        }),
        "extractor.py": extractor_py("mirror-beta", "beta.example"),
    })
    ext3_zip = build_zip({
        "manifest.json": json.dumps({
            "id": "mirror-gamma",
            "name": "Mirror Gamma",
            "version": "1.0.0",
            "apiVersion": 1,
            "kind": "extractor",
            "format": "python",
            "domains": ["gamma.example"],
            "entry": "extractor.py",
        }),
        "extractor.py": extractor_py("mirror-gamma", "gamma.example"),
    })
    sha1, sha2, sha3 = compute_bytes_sha256(ext1_zip), compute_bytes_sha256(ext2_zip), compute_bytes_sha256(ext3_zip)
    sig1, sig2, sig3 = sign_digest(sha1, priv_pem), sign_digest(sha2, priv_pem), sign_digest(sha3, priv_pem)

    repo_url = "https://repo.example/index.min.json"
    include_gamma = False

    async def fake_get(self, url, *args, **kwargs):
        req = httpx.Request("GET", str(url))
        u = str(url)
        if u == repo_url:
            plugins = [
                {
                    "id": "demo-source",
                    "name": "Demo Source",
                    "version": "1.0.0",
                    "apiVersion": 1,
                    "kind": "source",
                    "format": "python",
                    "downloadUrl": "https://repo.example/packages/demo-source.zip",
                    "sha256": "0" * 64,
                    "signature": "sig",
                },
                {
                    "id": "mirror-alpha",
                    "name": "Mirror Alpha",
                    "version": "1.0.0",
                    "apiVersion": 1,
                    "kind": "extractor",
                    "format": "python",
                    "downloadUrl": "https://repo.example/packages/mirror-alpha.zip",
                    "sha256": sha1,
                    "signature": sig1,
                },
                {
                    "id": "mirror-beta",
                    "name": "Mirror Beta",
                    "version": "1.0.0",
                    "apiVersion": 1,
                    "kind": "extractor",
                    "format": "python",
                    "downloadUrl": "https://repo.example/packages/mirror-beta.zip",
                    "sha256": sha2,
                    "signature": sig2,
                },
            ]
            if include_gamma:
                plugins.append({
                    "id": "mirror-gamma",
                    "name": "Mirror Gamma",
                    "version": "1.0.0",
                    "apiVersion": 1,
                    "kind": "extractor",
                    "format": "python",
                    "downloadUrl": "https://repo.example/packages/mirror-gamma.zip",
                    "sha256": sha3,
                    "signature": sig3,
                })
            return httpx.Response(200, request=req, json={"publicKeyPem": pub_pem.decode("utf-8"), "plugins": plugins})
        if u.endswith("mirror-alpha.zip"):
            return httpx.Response(200, request=req, content=ext1_zip)
        if u.endswith("mirror-beta.zip"):
            return httpx.Response(200, request=req, content=ext2_zip)
        if u.endswith("mirror-gamma.zip"):
            return httpx.Response(200, request=req, content=ext3_zip)
        return httpx.Response(404, request=req)

    mgr = NativePluginManager(plugins_dir=tmp_path / "plugins", catalog_dir=tmp_path / "empty_catalog")
    mgr.reload()

    app = FastAPI()
    app.include_router(ext_router.router)

    import animelab.services.sources.plugins as plugins_pkg

    monkeypatch.setattr(plugins_pkg, "native_plugin_manager", mgr)

    with patch.object(httpx.AsyncClient, "get", fake_get):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1") as client:
            resp = await client.post(
                "/api/extensions/native/repositories",
                json={"url": repo_url, "name": "User Repo"},
            )
            assert resp.status_code == 200
            body = resp.json()
            installed_ids = {item["id"] for item in body["installedExtractors"]}
            assert installed_ids == {"mirror-alpha", "mirror-beta"}

        active_extractors = set(mgr._active_extractors.keys())
        assert {"mirror-alpha", "mirror-beta"}.issubset(active_extractors)
        # Sources stay remote until the user installs them explicitly.
        by_id = {p["id"]: p for p in mgr.list_plugins()["plugins"]}
        assert by_id["demo-source"]["origin"] == "remote"
        assert by_id["mirror-alpha"]["status"] == "active"
        assert by_id["mirror-beta"]["status"] == "active"

        # Later, a third signed extractor is added to the user-configured Core repo -> OTA installs it automatically.
        include_gamma = True
        updater = NativeExtensionUpdater(manager=mgr)
        ota_res = await updater.check_and_apply_updates(force=True)
        assert any(u["id"] == "mirror-gamma" and u["reason"] == "new_extractor" for u in ota_res["updated"])
        assert "mirror-gamma" in mgr._active_extractors
