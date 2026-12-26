"""Tests for the Hybrid Desktop Anikku engine (Phase A JSON/GraphQL + Phase C JVM worker)."""
from __future__ import annotations

import json
import os
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from animelab.services.extensions.aniyomi import desktop_jvm
from animelab.services.extensions.aniyomi.api_interpreter import (
    ApiRecipeInterpreter,
    build_graphql_variables,
    evaluate_json_path,
    extract_serial_descriptor_schemas,
    normalize_graphql_query,
)
from animelab.services.extensions.aniyomi.container import AniyomiContainerSource
from animelab.services.extensions.aniyomi.dex_parser import SourceRecipe


def test_json_path_evaluator_expressions():
    payload = {
        "data": {
            "Page": {
                "media": [
                    {"id": 10, "title": {"romaji": "First Anime"}, "cover": {"large": "https://img.example/1.jpg"}},
                    {"id": 20, "title": {"english": "Second Anime"}, "cover": {"large": "https://img.example/2.jpg"}},
                ]
            }
        }
    }
    assert evaluate_json_path(payload, "$.data.Page.media[0].id") == 10
    assert evaluate_json_path(payload, "data.Page.media[*].id") == [10, 20]
    assert evaluate_json_path(payload, "data.missing | data.Page.media[1].title.english") == "Second Anime"
    assert len(evaluate_json_path(payload, "..media")) == 2


def test_graphql_normalization_and_variable_binding():
    kotlin_gql = """
        query (
            %page: Int,
            %perPage: Int,
            %search: String,
            %type: MediaType,
            %sort: [MediaSort],
            %isAdult: Boolean
        ) {
            Page(page: %page, perPage: %perPage) {
                media(search: %search, type: %type, sort: %sort, isAdult: %isAdult) {
                    id
                    title { romaji english }
                }
            }
        }
    """
    norm = normalize_graphql_query(kotlin_gql)
    assert norm.startswith("query (")
    assert "$page: Int" in norm
    assert "%page" not in norm

    vars_pop = build_graphql_variables(norm, operation="popular", page=2)
    assert vars_pop["page"] == 2
    assert vars_pop["perPage"] == 24
    assert vars_pop["type"] == "ANIME"
    assert vars_pop["sort"] == ["POPULARITY_DESC"]
    assert vars_pop["isAdult"] is False
    assert "search" not in vars_pop

    vars_search = build_graphql_variables(norm, operation="search", page=1, search="naruto")
    assert vars_search["search"] == "naruto"
    assert vars_search["sort"] == ["SEARCH_MATCH"]


def test_extract_serial_descriptor_schemas_from_dalvik_events():
    events = {
        ("La/b;", "<clinit>"): [
            (
                "V",
                [
                    ("str", "a.b.MediaDto"),
                    ("call", ("Lkotlinx/serialization/internal/PluginGeneratedSerialDescriptor;", "<init>", "V")),
                    ("str", "id"),
                    ("call", ("Lkotlinx/serialization/internal/PluginGeneratedSerialDescriptor;", "addElement", "V")),
                    ("str", "title"),
                    ("call", ("Lkotlinx/serialization/internal/PluginGeneratedSerialDescriptor;", "addElement", "V")),
                    ("str", "poster_url"),
                    ("call", ("Lkotlinx/serialization/internal/PluginGeneratedSerialDescriptor;", "addElement", "V")),
                    ("str", "synopsis"),
                    ("call", ("Lkotlinx/serialization/internal/PluginGeneratedSerialDescriptor;", "addElement", "V")),
                    ("str", "episodes"),
                    ("call", ("Lkotlinx/serialization/internal/PluginGeneratedSerialDescriptor;", "addElement", "V")),
                ],
            )
        ]
    }
    schema = extract_serial_descriptor_schemas(events)
    assert "id" in schema["id_keys"]
    assert "title" in schema["title_keys"]
    assert "poster_url" in schema["image_keys"]
    assert "synopsis" in schema["synopsis_keys"]
    assert "episodes" in schema["episode_keys"]


@pytest.mark.asyncio
async def test_phase_a_graphql_interpreter_end_to_end():
    recipe = SourceRecipe(
        pkg="eu.kanade.tachiyomi.animeextension.en.mockgql",
        name="MockGQL",
        base_url="https://api.example",
        runtime={
            "api_plan": {
                "kind": "graphql",
                "api_base_url": "https://api.example",
                "graphql_endpoint": "https://api.example/graphql",
                "graphql_queries": {
                    "popular": "query ($page: Int, $perPage: Int) { Page(page: $page, perPage: $perPage) { media { id title { english } coverImage { large } } } }",
                    "detail": "query ($id: Int) { Media(id: $id) { id title { english } description genres streamingEpisodes { title url thumbnail } } }",
                },
                "detail_path": "/anime/{id}",
                "schema_fields": {},
            }
        },
    )
    container = AniyomiContainerSource(recipe)
    assert container.api_interpreter is not None

    async def fake_request_json(url, *, method="GET", json_body=None, timeout=15.0):
        assert url == "https://api.example/graphql"
        assert method == "POST"
        if "Page(" in (json_body or {}).get("query", ""):
            return {
                "data": {
                    "Page": {
                        "media": [
                            {
                                "id": 101,
                                "title": {"english": "Starlight Odyssey"},
                                "coverImage": {"large": "https://cdn.example/101.jpg"},
                            },
                            {
                                "id": 102,
                                "title": {"english": "Blade Chronicles"},
                                "coverImage": {"large": "https://cdn.example/102.jpg"},
                            },
                        ]
                    }
                }
            }
        return {
            "data": {
                "Media": {
                    "id": 101,
                    "title": {"english": "Starlight Odyssey"},
                    "description": "Sci-fi adventure",
                    "genres": ["Sci-Fi", "Action"],
                    "streamingEpisodes": [
                        {"title": "Episode 1", "url": "https://cdn.example/video/ep1.m3u8", "thumbnail": "https://cdn.example/ep1.jpg"}
                    ],
                }
            }
        }

    with patch.object(container.api_interpreter, "_request_json", side_effect=fake_request_json):
        items = await container.get_popular_anime(1)
        assert len(items) == 2
        assert items[0].title == "Starlight Odyssey"
        assert items[0].url == "https://api.example/anime/101"

        detail = await container.get_anime_detail(items[0].url)
        assert detail is not None
        assert detail.synopsis == "Sci-fi adventure"
        assert detail.genres == ["Sci-Fi", "Action"]
        assert len(detail.episodes) == 1
        assert detail.episodes[0].playerUrl == "https://cdn.example/video/ep1.m3u8"

        sources = await container.get_episode_sources(detail.episodes[0].playerUrl)
        assert len(sources) == 1
        assert sources[0]["url"] == "https://cdn.example/video/ep1.m3u8"
        assert sources[0]["is_hls"] is True


@pytest.mark.asyncio
async def test_phase_a_rest_json_unique_urls_when_detail_path_has_no_placeholder():
    recipe = SourceRecipe(
        pkg="eu.kanade.tachiyomi.animeextension.en.mockrest",
        name="MockREST",
        base_url="https://rest.example",
        runtime={
            "api_plan": {
                "kind": "rest_json",
                "api_base_url": "https://rest.example",
                "popular_path": "/api/top?page=",
                "detail_path": "/api/anime/",
                "schema_fields": {},
            }
        },
    )
    container = AniyomiContainerSource(recipe)
    assert container.api_interpreter is not None

    async def fake_request_json(url, *, method="GET", json_body=None, timeout=15.0):
        assert url == "https://rest.example/api/top?page=1"
        return {
            "records": [
                {"id": 1, "title": "Alpha", "slug": "alpha", "poster": "/img/a.jpg"},
                {"id": 2, "title": "Beta", "slug": "beta", "poster": "/img/b.jpg"},
            ]
        }

    with patch.object(container.api_interpreter, "_request_json", side_effect=fake_request_json):
        items = await container.get_popular_anime(1)
        assert len(items) == 2
        assert {it.url for it in items} == {
            "https://rest.example/api/anime/alpha",
            "https://rest.example/api/anime/beta",
        }


def test_desktop_jvm_disable_env_forces_python_fallback(monkeypatch):
    monkeypatch.setenv("ANIMELAB_DISABLE_DESKTOP_JVM", "1")
    assert desktop_jvm.available(force_refresh=True) is False
    status = desktop_jvm.runtime_status(force_refresh=True)
    assert status["available"] is False
    assert status["disabled"] is True
    assert desktop_jvm.desktop_jvm_runtime.is_running is False


@pytest.mark.asyncio
async def test_hybrid_container_prefers_jvm_when_available_and_falls_back_when_disabled(tmp_path, monkeypatch):
    fake_apk = tmp_path / "demo.apk"
    fake_apk.write_bytes(b"PK\x03\x04fake")

    recipe = SourceRecipe(
        pkg="eu.kanade.tachiyomi.animeextension.en.hybrid",
        name="HybridDemo",
        base_url="https://hybrid.example",
        runtime={
            "api_plan": {
                "kind": "rest_json",
                "api_base_url": "https://hybrid.example",
                "popular_path": "/api/list",
                "schema_fields": {},
            }
        },
    )
    container = AniyomiContainerSource(recipe, apk_path=fake_apk)

    # 1. With Desktop JVM enabled, container delegates to DesktopJvmSource first
    monkeypatch.delenv("ANIMELAB_DISABLE_DESKTOP_JVM", raising=False)
    fake_jvm_delegate = AsyncMock()
    fake_jvm_delegate.get_popular_anime.return_value = ["from-jvm"]
    with patch.object(desktop_jvm, "available", return_value=True), patch.object(
        desktop_jvm, "DesktopJvmSource", return_value=fake_jvm_delegate
    ):
        res = await container.get_popular_anime(1)
        assert res == ["from-jvm"]
        fake_jvm_delegate.get_popular_anime.assert_awaited_once_with(page=1)

    # 2. With Desktop JVM disabled, container falls back seamlessly to Phase A ApiRecipeInterpreter
    container2 = AniyomiContainerSource(recipe, apk_path=fake_apk)
    monkeypatch.setenv("ANIMELAB_DISABLE_DESKTOP_JVM", "1")
    with patch.object(container2.api_interpreter, "fetch_listing", new=AsyncMock(return_value=["from-phase-a"])) as mock_a:
        res2 = await container2.get_popular_anime(1)
        assert res2 == ["from-phase-a"]
        mock_a.assert_awaited_once_with("popular", page=1)


def _make_fake_java_script(path: Path, version: str = "21.0.5") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        path.write_text(f'@echo off\r\necho openjdk version "{version}" 1>&2\r\n', encoding="utf-8")
    else:
        path.write_text(f'#!/bin/sh\necho \'openjdk version "{version}"\' >&2\n', encoding="utf-8")
        path.chmod(0o755)
    return path


def test_desktop_jvm_prefers_system_java_over_managed_jre(tmp_path, monkeypatch):
    monkeypatch.delenv("ANIMELAB_DISABLE_DESKTOP_JVM", raising=False)
    monkeypatch.delenv("ANIMELAB_JVM_JAVA", raising=False)
    runtime_dir = tmp_path / "user-runtime"
    monkeypatch.setenv("ANIMELAB_JVM_RUNTIME_DIR", str(runtime_dir))

    exe_name = "java.exe" if os.name == "nt" else "java"
    sys_java = _make_fake_java_script(tmp_path / "sys-jdk" / "bin" / exe_name, "21.0.4")
    managed_java = _make_fake_java_script(runtime_dir / "jre" / "bin" / exe_name, "21.0.5")

    with patch.object(desktop_jvm, "_system_java_candidates", return_value=[sys_java]), patch.object(
        desktop_jvm, "_app_roots", return_value=[tmp_path]
    ):
        found, major, kind = desktop_jvm.find_java_executable(force_refresh=True)
        assert found == str(sys_java.resolve())
        assert major == 21
        assert kind == "system"

    # When no system Java 17+ exists, falls back cleanly to managed lightweight JRE
    with patch.object(desktop_jvm, "_system_java_candidates", return_value=[]), patch.object(
        desktop_jvm, "_app_roots", return_value=[tmp_path]
    ):
        found, major, kind = desktop_jvm.find_java_executable(force_refresh=True)
        assert found == str(managed_java.resolve())
        assert major == 21
        assert kind == "managed_jlink"


def _serve_mock_runtime_release(files: dict[str, bytes]):
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    requested_paths: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            requested_paths.append(self.path)
            if self.path == "/release":
                base = f"http://127.0.0.1:{self.server.server_port}"
                payload = {
                    "tag_name": "desktop-jvm-runtime",
                    "assets": [
                        {
                            "name": name,
                            "size": len(content),
                            "browser_download_url": f"{base}/assets/{name}",
                        }
                        for name, content in files.items()
                    ],
                }
                body = json.dumps(payload).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path.startswith("/assets/"):
                name = self.path.removeprefix("/assets/")
                if name in files:
                    body = files[name]
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
            self.send_response(404)
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, requested_paths


def _make_jre_archive_bytes(tmp_path: Path, platform_label: str) -> tuple[str, bytes]:
    import tarfile
    import zipfile

    exe_name = "java.exe" if platform_label.startswith("Windows") else "java"
    jre_src = tmp_path / "jre_src"
    _make_fake_java_script(jre_src / "bin" / exe_name, "21.0.6")
    if platform_label.startswith("Windows"):
        archive_path = tmp_path / f"runtime-anikku-jre-{platform_label}.zip"
        with zipfile.ZipFile(archive_path, "w") as zf:
            for item in jre_src.rglob("*"):
                if item.is_file():
                    zf.write(item, Path("jre") / item.relative_to(jre_src))
    else:
        archive_path = tmp_path / f"runtime-anikku-jre-{platform_label}.tar.gz"
        with tarfile.open(archive_path, "w:gz") as tf:
            tf.add(jre_src, arcname="jre")
    return archive_path.name, archive_path.read_bytes()


def test_jvm_installer_bridge_only_when_system_java_present(tmp_path, monkeypatch):
    import hashlib
    from animelab.services.extensions.aniyomi import jvm_installer

    monkeypatch.delenv("ANIMELAB_DISABLE_DESKTOP_JVM", raising=False)
    monkeypatch.delenv("ANIMELAB_JVM_JAVA", raising=False)
    monkeypatch.delenv("ANIMELAB_JVM_RUNTIME_JAR", raising=False)
    runtime_dir = tmp_path / "managed_runtime"
    monkeypatch.setenv("ANIMELAB_JVM_RUNTIME_DIR", str(runtime_dir))

    label = jvm_installer.current_platform_label()
    assert label is not None
    exe_name = "java.exe" if os.name == "nt" else "java"
    sys_java = _make_fake_java_script(tmp_path / "sys-java" / "bin" / exe_name, "21.0.2")

    bridge_bytes = b"PK\x03\x04mock-anikku-bridge-jar"
    jre_name, jre_bytes = _make_jre_archive_bytes(tmp_path, label)
    sums = (
        f"{hashlib.sha256(bridge_bytes).hexdigest()}  {jvm_installer.BRIDGE_ASSET_NAME}\n"
        f"{hashlib.sha256(jre_bytes).hexdigest()}  {jre_name}\n"
    ).encode("utf-8")

    server, requested = _serve_mock_runtime_release(
        {
            jvm_installer.BRIDGE_ASSET_NAME: bridge_bytes,
            jre_name: jre_bytes,
            "SHA256SUMS.txt": sums,
        }
    )
    try:
        monkeypatch.setenv("ANIMELAB_JVM_RUNTIME_RELEASE_URL", f"http://127.0.0.1:{server.server_port}/release")
        installer = jvm_installer.DesktopJvmInstaller()
        with patch.object(desktop_jvm, "_system_java_candidates", return_value=[sys_java]), patch.object(
            desktop_jvm, "_app_roots", return_value=[tmp_path]
        ):
            before = installer.status(force_refresh=True)
            assert before["system_java_available"] is True
            assert before["available"] is False
            assert before["recommended_action"] == "install_bridge"

            after = installer.install(mode="auto")
            assert after["available"] is True
            assert after["jre_kind"] == "system"
            assert after["signature_verified"] is False
            assert (runtime_dir / jvm_installer.LOCAL_BRIDGE_NAME).is_file()
            assert not (runtime_dir / "jre").exists()
            assert f"/assets/{jre_name}" not in requested
    finally:
        server.shutdown()
        server.server_close()


def test_jvm_installer_full_install_with_optional_signature_and_uninstall(tmp_path, monkeypatch):
    import base64
    import hashlib
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ed25519
    from animelab.services.extensions.aniyomi import jvm_installer

    monkeypatch.delenv("ANIMELAB_DISABLE_DESKTOP_JVM", raising=False)
    monkeypatch.delenv("ANIMELAB_JVM_JAVA", raising=False)
    monkeypatch.delenv("ANIMELAB_JVM_RUNTIME_JAR", raising=False)
    runtime_dir = tmp_path / "managed_runtime_full"
    monkeypatch.setenv("ANIMELAB_JVM_RUNTIME_DIR", str(runtime_dir))

    label = jvm_installer.current_platform_label()
    assert label is not None

    priv = ed25519.Ed25519PrivateKey.generate()
    pub_pem = priv.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode("utf-8")
    monkeypatch.setenv("ANIMELAB_UPDATE_PUBLIC_KEY_PEM", pub_pem)

    bridge_bytes = b"PK\x03\x04mock-anikku-bridge-jar-signed"
    jre_name, jre_bytes = _make_jre_archive_bytes(tmp_path, label)
    sums = (
        f"{hashlib.sha256(bridge_bytes).hexdigest()}  {jvm_installer.BRIDGE_ASSET_NAME}\n"
        f"{hashlib.sha256(jre_bytes).hexdigest()}  {jre_name}\n"
    ).encode("utf-8")
    sums_sha = hashlib.sha256(sums).hexdigest().encode("ascii")
    valid_sig = base64.b64encode(priv.sign(sums_sha))

    server, requested = _serve_mock_runtime_release(
        {
            jvm_installer.BRIDGE_ASSET_NAME: bridge_bytes,
            jre_name: jre_bytes,
            "SHA256SUMS.txt": sums,
            "SHA256SUMS.txt.sig": valid_sig,
        }
    )
    try:
        monkeypatch.setenv("ANIMELAB_JVM_RUNTIME_RELEASE_URL", f"http://127.0.0.1:{server.server_port}/release")
        installer = jvm_installer.DesktopJvmInstaller()
        with patch.object(desktop_jvm, "_system_java_candidates", return_value=[]), patch.object(
            desktop_jvm, "_app_roots", return_value=[tmp_path]
        ):
            before = installer.status(force_refresh=True)
            assert before["system_java_available"] is False
            assert before["available"] is False
            assert before["recommended_action"] == "install_full"

            after = installer.install(mode="auto")
            assert after["available"] is True
            assert after["jre_kind"] == "managed_jlink"
            assert after["managed_jre_installed"] is True
            assert after["signature_verified"] is True
            assert f"/assets/{jre_name}" in requested

            # Second install call with same hashes skips re-downloading both JAR and JRE
            requested.clear()
            again = installer.install(mode="auto")
            assert again["available"] is True
            assert f"/assets/{jvm_installer.BRIDGE_ASSET_NAME}" not in requested
            assert f"/assets/{jre_name}" not in requested

            removed = installer.uninstall()
            assert removed["available"] is False
            assert removed["managed_has_files"] is False
            assert not (runtime_dir / "jre").exists()
    finally:
        server.shutdown()
        server.server_close()


def test_desktop_jvm_auto_invalidates_cache_on_cross_process_install_and_uses_release_metadata(tmp_path, monkeypatch):
    monkeypatch.delenv("ANIMELAB_DISABLE_DESKTOP_JVM", raising=False)
    monkeypatch.delenv("ANIMELAB_JVM_JAVA", raising=False)
    monkeypatch.delenv("ANIMELAB_JVM_RUNTIME_JAR", raising=False)
    runtime_dir = tmp_path / "cross_proc_runtime"
    monkeypatch.setenv("ANIMELAB_JVM_RUNTIME_DIR", str(runtime_dir))

    exe_name = "java.exe" if os.name == "nt" else "java"
    with patch.object(desktop_jvm, "_system_java_candidates", return_value=[]), patch.object(
        desktop_jvm, "_app_roots", return_value=[tmp_path]
    ):
        # Prime cache with negative result (simulating FastAPI worker started before Qt Launcher install)
        assert desktop_jvm.available(force_refresh=True) is False

        # Simulate another process extracting a jlink JRE + bridge JAR into ~/.animan/runtime
        jre_root = runtime_dir / "jre"
        (jre_root / "bin").mkdir(parents=True, exist_ok=True)
        (jre_root / "lib").mkdir(parents=True, exist_ok=True)
        (jre_root / "bin" / exe_name).write_bytes(b"fake-exe")
        (jre_root / "lib" / "modules").write_bytes(b"fake-modules")
        (jre_root / "release").write_text('JAVA_VERSION="21.0.6"\n', encoding="utf-8")
        (runtime_dir / "animelab-desktop-extension-runtime.jar").write_bytes(b"PK\x03\x04jar")

        # Even WITHOUT force_refresh=True, fingerprint change invalidates cache immediately
        # and `release` metadata verifies the managed jlink JRE without running subprocess
        assert desktop_jvm.available(force_refresh=False) is True
        st = desktop_jvm.runtime_status(force_refresh=False)
        assert st["available"] is True
        assert st["jre_kind"] == "managed_jlink"
        assert st["java_version"] == 21


def test_jvm_installer_rejects_forged_signature_and_bad_sha256(tmp_path, monkeypatch):
    import base64
    import hashlib
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ed25519
    from animelab.services.extensions.aniyomi import jvm_installer

    runtime_dir = tmp_path / "managed_bad"
    monkeypatch.setenv("ANIMELAB_JVM_RUNTIME_DIR", str(runtime_dir))
    priv = ed25519.Ed25519PrivateKey.generate()
    pub_pem = priv.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode("utf-8")
    monkeypatch.setenv("ANIMELAB_UPDATE_PUBLIC_KEY_PEM", pub_pem)

    # 1. Forged signature is rejected even though signature is optional when absent
    bridge_bytes = b"PK\x03\x04bridge"
    sums = f"{hashlib.sha256(bridge_bytes).hexdigest()}  {jvm_installer.BRIDGE_ASSET_NAME}\n".encode("utf-8")
    forged_sig = base64.b64encode(b"0" * 64)
    server, _ = _serve_mock_runtime_release(
        {
            jvm_installer.BRIDGE_ASSET_NAME: bridge_bytes,
            "SHA256SUMS.txt": sums,
            "SHA256SUMS.txt.sig": forged_sig,
        }
    )
    try:
        monkeypatch.setenv("ANIMELAB_JVM_RUNTIME_RELEASE_URL", f"http://127.0.0.1:{server.server_port}/release")
        installer = jvm_installer.DesktopJvmInstaller()
        with pytest.raises(ValueError, match="Invalid Ed25519 signature"):
            installer.install(mode="bridge")
    finally:
        server.shutdown()
        server.server_close()

    # 2. Bad SHA-256 is rejected without installing the JAR
    bad_sums = f"{'a' * 64}  {jvm_installer.BRIDGE_ASSET_NAME}\n".encode("utf-8")
    server2, _ = _serve_mock_runtime_release(
        {
            jvm_installer.BRIDGE_ASSET_NAME: bridge_bytes,
            "SHA256SUMS.txt": bad_sums,
        }
    )
    try:
        monkeypatch.setenv("ANIMELAB_JVM_RUNTIME_RELEASE_URL", f"http://127.0.0.1:{server2.server_port}/release")
        installer2 = jvm_installer.DesktopJvmInstaller()
        with pytest.raises(ValueError, match="SHA-256 mismatch"):
            installer2.install(mode="bridge")
        assert not (runtime_dir / jvm_installer.LOCAL_BRIDGE_NAME).exists()
    finally:
        server2.shutdown()
        server2.server_close()


def test_safe_extract_archive_blocks_path_traversal(tmp_path):
    import zipfile
    from animelab.services.extensions.aniyomi import jvm_installer

    evil_zip = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil_zip, "w") as zf:
        zf.writestr("../escape.txt", "pwned")
    with pytest.raises(ValueError, match="Unsafe zip entry path"):
        jvm_installer._safe_extract_archive(evil_zip, tmp_path / "out")


@pytest.mark.asyncio
async def test_desktop_jvm_router_endpoints(tmp_path, monkeypatch):
    import httpx
    from fastapi import FastAPI
    from animelab.routers.extensions import router as ext_router
    from animelab.services.extensions.aniyomi import jvm_installer

    app = FastAPI()
    app.include_router(ext_router)

    fake_status = {
        "available": False,
        "running": False,
        "supported": True,
        "disabled": False,
        "platform_label": "Linux-x64",
        "system_java_available": False,
        "recommended_action": "install_full",
        "estimated_download_mb": 45,
        "installing": False,
        "phase": "idle",
        "percent": 0,
        "downloaded_bytes": 0,
        "total_bytes": 0,
        "current_file": "",
        "error": None,
        "managed_has_files": False,
    }
    monkeypatch.setattr(jvm_installer.jvm_runtime_installer, "status", lambda force_refresh=False: fake_status)
    monkeypatch.setattr(
        jvm_installer.jvm_runtime_installer,
        "start_install",
        lambda mode="auto": {**fake_status, "installing": True, "phase": "downloading"},
    )
    monkeypatch.setattr(
        jvm_installer.jvm_runtime_installer,
        "cancel_install",
        lambda: {**fake_status, "installing": False, "phase": "cancelling"},
    )
    monkeypatch.setattr(jvm_installer.jvm_runtime_installer, "uninstall", lambda: fake_status)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        r = await client.get("/api/extensions/desktop-jvm/status")
        assert r.status_code == 200
        assert r.json()["recommended_action"] == "install_full"

        r_inst = await client.post("/api/extensions/desktop-jvm/install", json={"mode": "auto"})
        assert r_inst.status_code == 200
        assert r_inst.json()["installing"] is True

        r_bad = await client.post("/api/extensions/desktop-jvm/install", json={"mode": "invalid"})
        assert r_bad.status_code == 400

        r_cancel = await client.post("/api/extensions/desktop-jvm/cancel")
        assert r_cancel.status_code == 200
        assert r_cancel.json()["phase"] == "cancelling"

        r_del = await client.delete("/api/extensions/desktop-jvm")
        assert r_del.status_code == 200
        assert r_del.json()["managed_has_files"] is False
