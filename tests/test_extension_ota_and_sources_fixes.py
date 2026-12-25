"""Regression tests for HLS signed token propagation, stale repository index retry,
release-time extension merging, and automatic in-app OTA extension updates.
"""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
from unittest.mock import patch
import zipfile

import httpx
import pytest

from animelab.services.media.hls import parse_hls_master_full, resolve_hls_uri
from animelab.services.sources.plugins.manager import NativePluginManager
from animelab.services.sources.plugins.trust import (
    compute_bytes_sha256,
    generate_ed25519_keypair,
    sign_digest,
)
from animelab.services.sources.plugins.updater import NativeExtensionUpdater
from scripts.sync_release_extensions import sync_extensions


def _make_zip(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, content in files.items():
            zf.writestr(name, content.encode("utf-8"))
    return buf.getvalue()


def _sample_source_py(marker: str) -> str:
    return (
        "from animelab.sdk import AnimeResult, SourcePlugin\n"
        "class Plugin(SourcePlugin):\n"
        f"    marker = {marker!r}\n"
        "    async def search_anime(self, query: str):\n"
        f"        return [AnimeResult(id='1', title={marker!r}, url='https://example.org/1', source=self.id)]\n"
        "    async def get_anime_detail(self, url: str):\n"
        "        return None\n"
        "    async def get_latest_releases(self):\n"
        "        return []\n"
        "def create_plugin(ctx=None):\n"
        "    return Plugin(ctx=ctx)\n"
    )


def _sample_extractor_py(ext_id: str, domain: str) -> str:
    return (
        "from animelab.sdk import ExtractorPlugin, ExtractorResult\n"
        "class Plugin(ExtractorPlugin):\n"
        f"    id = {ext_id!r}\n"
        f"    name = {ext_id!r}\n"
        f"    domains = [{domain!r}]\n"
        "    async def extract(self, url, referer=None, preferred_quality=None):\n"
        "        return ExtractorResult(video_url='https://cdn.example.org/v.m3u8', server_name=self.name)\n"
        "def create_plugin(ctx=None):\n"
        "    return Plugin(ctx=ctx)\n"
    )


def test_hls_resolve_uri_inherits_signed_query_params():
    base = "https://u14.vidzy.org/hls/81fec659cee9/master.m3u8?s=TOK123&e=1798188611"
    assert (
        resolve_hls_uri(base, "v_src/index.m3u8")
        == "https://u14.vidzy.org/hls/81fec659cee9/v_src/index.m3u8?s=TOK123&e=1798188611"
    )
    assert (
        resolve_hls_uri(
            "https://u14.vidzy.org/hls/81fec659cee9/v_src/index.m3u8?s=TOK123&e=1798188611",
            "seg0000.ts",
        )
        == "https://u14.vidzy.org/hls/81fec659cee9/v_src/seg0000.ts?s=TOK123&e=1798188611"
    )
    # Cross-origin URI must NOT leak tokens.
    assert resolve_hls_uri(base, "https://other.example.com/seg0.ts") == "https://other.example.com/seg0.ts"


def test_parse_hls_master_full_extracts_audio_subtitles_and_signed_variants():
    master = """#EXTM3U
#EXT-X-VERSION:6
#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="aud",NAME="French",LANGUAGE="fr",DEFAULT=YES,AUTOSELECT=YES,URI="a0/index.m3u8"
#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="subs",NAME="Francais",LANGUAGE="fr",DEFAULT=NO,URI="s0/index.m3u8"
#EXT-X-STREAM-INF:BANDWIDTH=900000,RESOLUTION=722x360,AUDIO="aud",SUBTITLES="subs"
v_sd/index.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=7053808,RESOLUTION=1916x956,AUDIO="aud",SUBTITLES="subs"
v_src/index.m3u8
"""
    master_url = "https://u14.vidzy.org/hls/abc/master.m3u8?s=SIG&e=999"
    variants, subtitles, audio = parse_hls_master_full(master, master_url)
    assert len(variants) == 2
    assert variants[0].url == "https://u14.vidzy.org/hls/abc/v_src/index.m3u8?s=SIG&e=999"
    assert variants[0].audio_group == "aud"
    assert len(audio) == 1
    assert audio[0].url == "https://u14.vidzy.org/hls/abc/a0/index.m3u8?s=SIG&e=999"
    assert audio[0].lang == "fr"
    assert len(subtitles) == 1
    assert subtitles[0]["url"] == "https://u14.vidzy.org/hls/abc/s0/index.m3u8?s=SIG&e=999"


@pytest.mark.asyncio
async def test_install_from_repository_refreshes_and_retries_on_stale_404(tmp_path: Path):
    priv_pem, pub_pem = generate_ed25519_keypair()
    pkg_v2 = _make_zip(
        {
            "manifest.json": json.dumps(
                {
                    "id": "youtube",
                    "name": "YouTube",
                    "version": "1.0.2",
                    "apiVersion": 1,
                    "kind": "source",
                    "format": "python",
                    "entry": "source.py",
                }
            ),
            "source.py": _sample_source_py("youtube-v102"),
        }
    )
    sha_v2 = compute_bytes_sha256(pkg_v2)
    sig_v2 = sign_digest(sha_v2, priv_pem)

    mgr = NativePluginManager(plugins_dir=tmp_path / "plugins", catalog_dir=tmp_path / "catalog")
    mgr.reload()
    repo_url = "https://repo.example/index.min.json"
    mgr.add_repository(repo_url, name="TestRepo", public_key_pem=pub_pem.decode("utf-8"))
    # Seed stale cached index pointing to deleted 1.0.0 archive (reproduces Galaxy S9 bug).
    mgr._remote_index = {
        "youtube": {
            "id": "youtube",
            "name": "YouTube",
            "version": "1.0.0",
            "apiVersion": 1,
            "kind": "source",
            "format": "python",
            "downloadUrl": "https://repo.example/packages/sources/youtube-1.0.0.zip",
            "repositoryUrl": repo_url,
            "publicKeyPem": pub_pem.decode("utf-8"),
            "sha256": "deadbeef",
            "signature": "stale",
        }
    }

    async def fake_get(self, url, *args, **kwargs):
        req = httpx.Request("GET", str(url))
        if str(url).endswith("youtube-1.0.0.zip"):
            return httpx.Response(404, request=req)
        if str(url) == repo_url:
            return httpx.Response(
                200,
                request=req,
                json={
                    "plugins": [
                        {
                            "id": "youtube",
                            "name": "YouTube",
                            "version": "1.0.2",
                            "apiVersion": 1,
                            "kind": "source",
                            "format": "python",
                            "downloadUrl": "https://repo.example/packages/sources/youtube-1.0.2.zip",
                            "sha256": sha_v2,
                            "signature": sig_v2,
                        }
                    ]
                },
            )
        if str(url).endswith("youtube-1.0.2.zip"):
            return httpx.Response(200, request=req, content=pkg_v2)
        return httpx.Response(404, request=req)

    with patch.object(httpx.AsyncClient, "get", fake_get):
        rec = await mgr.install_from_repository("youtube")

    assert rec["version"] == "1.0.2"
    assert rec["status"] == "active"
    assert mgr.get_source_by_id("youtube") is not None


def test_sync_release_extensions_verifies_and_loads_bundled_code(tmp_path: Path):
    priv_pem, pub_pem = generate_ed25519_keypair()
    dist_dir = tmp_path / "dist"
    catalog_dir = tmp_path / "catalog"

    src_zip = _make_zip(
        {
            "manifest.json": json.dumps(
                {
                    "id": "remote-src",
                    "name": "Remote Src",
                    "version": "1.2.0",
                    "apiVersion": 1,
                    "kind": "source",
                    "format": "python",
                    "entry": "source.py",
                }
            ),
            "source.py": _sample_source_py("bundled-from-remote"),
        }
    )
    ext_zip = _make_zip(
        {
            "manifest.json": json.dumps(
                {
                    "id": "remote-ext",
                    "name": "Remote Ext",
                    "version": "1.0.0",
                    "apiVersion": 1,
                    "kind": "extractor",
                    "format": "python",
                    "domains": ["remote-cdn.example"],
                    "entry": "extractor.py",
                }
            ),
            "extractor.py": _sample_extractor_py("remote-ext", "remote-cdn.example"),
        }
    )
    (dist_dir / "packages/sources").mkdir(parents=True)
    (dist_dir / "packages/extractors").mkdir(parents=True)
    (dist_dir / "packages/sources/remote-src-1.2.0.zip").write_bytes(src_zip)
    (dist_dir / "packages/extractors/remote-ext-1.0.0.zip").write_bytes(ext_zip)

    src_sha = compute_bytes_sha256(src_zip)
    ext_sha = compute_bytes_sha256(ext_zip)
    index_payload = {
        "schemaVersion": 1,
        "sdkApiVersion": 1,
        "generatedAt": "2026-12-25T05:00:00+00:00",
        "plugins": [
            {
                "id": "remote-src",
                "name": "Remote Src",
                "version": "1.2.0",
                "apiVersion": 1,
                "kind": "source",
                "format": "python",
                "sha256": src_sha,
                "signature": sign_digest(src_sha, priv_pem),
                "downloadUrl": "packages/sources/remote-src-1.2.0.zip",
            },
            {
                "id": "remote-ext",
                "name": "Remote Ext",
                "version": "1.0.0",
                "apiVersion": 1,
                "kind": "extractor",
                "format": "python",
                "domains": ["remote-cdn.example"],
                "sha256": ext_sha,
                "signature": sign_digest(ext_sha, priv_pem),
                "downloadUrl": "packages/extractors/remote-ext-1.0.0.zip",
            },
        ],
    }
    min_text = json.dumps(index_payload, separators=(",", ":"))
    (dist_dir / "index.min.json").write_text(min_text, encoding="utf-8")
    min_sha = hashlib.sha256(min_text.encode("utf-8")).hexdigest()
    (dist_dir / "index.min.json.sig").write_text(sign_digest(min_sha, priv_pem) + "\n", encoding="utf-8")

    meta = sync_extensions(
        catalog_dir=catalog_dir,
        public_key_pem=pub_pem,
        local_dist=dist_dir,
    )
    assert meta["count"] == 2
    assert (catalog_dir / "bundle_meta.json").is_file()

    mgr = NativePluginManager(plugins_dir=tmp_path / "plugins", catalog_dir=catalog_dir)
    mgr.reload()
    loaded_src = mgr.get_source_by_id("remote-src")
    assert loaded_src is not None
    assert getattr(loaded_src, "marker", None) == "bundled-from-remote"
    assert "remote-ext" in mgr._active_extractors

    # Tampered signature must be rejected.
    (dist_dir / "index.min.json.sig").write_text("AAAA\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Ed25519"):
        sync_extensions(catalog_dir=catalog_dir, public_key_pem=pub_pem, local_dist=dist_dir)


@pytest.mark.asyncio
async def test_auto_updater_updates_bundled_and_installs_new_official_extractor_only_when_signed(tmp_path: Path):
    priv_pem, pub_pem = generate_ed25519_keypair()
    catalog_dir = tmp_path / "catalog"
    plugins_dir = tmp_path / "plugins"

    # Bundled source at v1.0.0
    bundled_dir = catalog_dir / "sources" / "french-manga"
    bundled_dir.mkdir(parents=True)
    (bundled_dir / "manifest.json").write_text(
        json.dumps(
            {
                "id": "french-manga",
                "name": "French-Manga",
                "version": "1.0.0",
                "apiVersion": 1,
                "kind": "source",
                "format": "python",
                "entry": "source.py",
            }
        ),
        encoding="utf-8",
    )
    (bundled_dir / "source.py").write_text(_sample_source_py("bundled-v100"), encoding="utf-8")

    # Remote signed v1.1.0 for french-manga + new official extractor vidara + unsigned third-party
    fm_v110 = _make_zip(
        {
            "manifest.json": json.dumps(
                {
                    "id": "french-manga",
                    "name": "French-Manga",
                    "version": "1.1.0",
                    "apiVersion": 1,
                    "kind": "source",
                    "format": "python",
                    "entry": "source.py",
                }
            ),
            "source.py": _sample_source_py("ota-v110"),
        }
    )
    vidara_v100 = _make_zip(
        {
            "manifest.json": json.dumps(
                {
                    "id": "vidara",
                    "name": "Vidara",
                    "version": "1.0.0",
                    "apiVersion": 1,
                    "kind": "extractor",
                    "format": "python",
                    "domains": ["vidara.to"],
                    "entry": "extractor.py",
                }
            ),
            "extractor.py": _sample_extractor_py("vidara", "vidara.to"),
        }
    )
    fm_sha = compute_bytes_sha256(fm_v110)
    vidara_sha = compute_bytes_sha256(vidara_v100)

    test_repo_url = "https://repo.example/index.min.json"
    (catalog_dir / "repositories.json").write_text(
        json.dumps(
            [
                {
                    "url": test_repo_url,
                    "name": "Bundled Signed Repo",
                    "publicKeyPem": pub_pem.decode("utf-8"),
                }
            ]
        ),
        encoding="utf-8",
    )

    mgr = NativePluginManager(plugins_dir=plugins_dir, catalog_dir=catalog_dir)
    mgr.reload()
    assert getattr(mgr.get_source_by_id("french-manga"), "marker", None) == "bundled-v100"

    # Also seed a local override plugin that must NOT be overwritten
    mgr.import_local_python(_sample_source_py("local-dev"), filename="custom-dev.py", auto_approve=True)

    async def fake_get(self, url, *args, **kwargs):
        req = httpx.Request("GET", str(url))
        if str(url) == test_repo_url:
            return httpx.Response(
                200,
                request=req,
                json={
                    "plugins": [
                        {
                            "id": "french-manga",
                            "name": "French-Manga",
                            "version": "1.1.0",
                            "apiVersion": 1,
                            "kind": "source",
                            "format": "python",
                            "downloadUrl": "https://raw.example/fm-1.1.0.zip",
                            "sha256": fm_sha,
                            "signature": sign_digest(fm_sha, priv_pem),
                        },
                        {
                            "id": "vidara",
                            "name": "Vidara",
                            "version": "1.0.0",
                            "apiVersion": 1,
                            "kind": "extractor",
                            "format": "python",
                            "domains": ["vidara.to"],
                            "downloadUrl": "https://raw.example/vidara-1.0.0.zip",
                            "sha256": vidara_sha,
                            "signature": sign_digest(vidara_sha, priv_pem),
                        },
                        {
                            "id": "unsigned-bad",
                            "name": "Unsigned",
                            "version": "2.0.0",
                            "apiVersion": 1,
                            "kind": "extractor",
                            "format": "python",
                            "downloadUrl": "https://raw.example/bad.zip",
                            "sha256": "abc",
                            "signature": "",
                        },
                        {
                            "id": "custom-dev",
                            "name": "Custom Dev",
                            "version": "9.9.9",
                            "apiVersion": 1,
                            "kind": "source",
                            "format": "python",
                            "downloadUrl": "https://raw.example/fm-1.1.0.zip",
                            "sha256": fm_sha,
                            "signature": sign_digest(fm_sha, priv_pem),
                        },
                    ]
                },
            )
        if str(url) == "https://raw.example/fm-1.1.0.zip":
            return httpx.Response(200, request=req, content=fm_v110)
        if str(url) == "https://raw.example/vidara-1.0.0.zip":
            return httpx.Response(200, request=req, content=vidara_v100)
        return httpx.Response(404, request=req)

    updater = NativeExtensionUpdater(manager=mgr)
    with patch.object(httpx.AsyncClient, "get", fake_get):
        result = await updater.check_and_apply_updates(force=True)

    updated_ids = {item["id"] for item in result["updated"]}
    assert updated_ids == {"french-manga", "vidara"}
    assert getattr(mgr.get_source_by_id("french-manga"), "marker", None) == "ota-v110"
    assert "vidara" in mgr._active_extractors
    assert "unsigned-bad" not in mgr._active_extractors
    assert getattr(mgr.get_source_by_id("custom-dev"), "marker", None) == "local-dev"
