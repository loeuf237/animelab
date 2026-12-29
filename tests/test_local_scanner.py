"""Tests for read-only local video folder / NAS scanner (#77)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from animelab.core.config import settings
from animelab.db.database import init_db
from animelab.db.sqlite_conn import sqlite_connection
from animelab.errors import install_error_handlers
from animelab.routers import anime as anime_router
from animelab.routers import library as library_router
from animelab.routers import media as media_router
from animelab.services.library import local_scanner
from animelab.services.media.local import local_media


@pytest.fixture(autouse=True)
def _isolated_scanner_db(tmp_path, monkeypatch):
    db_file = tmp_path / "scanner_test.db"
    monkeypatch.setattr(settings, "DATABASE_PATH", str(db_file))
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    import animelab.db.database as db_mod

    test_engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    monkeypatch.setattr(db_mod, "engine", test_engine)
    monkeypatch.setattr(db_mod, "SessionLocal", sessionmaker(bind=test_engine, autoflush=False, autocommit=False))
    init_db()
    with local_media._lock:
        local_media._entries.clear()
    yield
    test_engine.dispose()


def test_parse_local_episode_filename_conventions(tmp_path: Path) -> None:
    root = tmp_path / "anime"
    root.mkdir()

    # 1. Fansub bracketed tags
    f1 = root / "[SubGroup] Chronicles of Aether - 04 [1080p][HEVC][A1B2C3D4].mkv"
    m1 = local_scanner.parse_local_episode_filename(f1, root)
    assert m1["seriesTitle"] == "Chronicles of Aether"
    assert m1["episodeNumber"] == 4
    assert m1["season"] == 1

    # 2. Standard SxxExx with dots
    f2 = root / "Solar.Drift.Zero.S02E09.1080p.WEB-DL.mp4"
    m2 = local_scanner.parse_local_episode_filename(f2, root)
    assert m2["seriesTitle"] == "Solar Drift Zero"
    assert m2["season"] == 2
    assert m2["episodeNumber"] == 9

    # 3. Multi-season folder structure with VOSTFR version tag
    s_dir = root / "Kurogane Blade" / "Season 02"
    s_dir.mkdir(parents=True)
    f3 = s_dir / "Episode 12 (VOSTFR).mkv"
    m3 = local_scanner.parse_local_episode_filename(f3, root)
    assert m3["seriesTitle"] == "Kurogane Blade"
    assert m3["season"] == 2
    assert m3["episodeNumber"] == 12
    assert m3["version"] == "VOSTFR"


def test_path_validation_rejects_traversal_and_system_roots(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        local_scanner.validate_watch_folder_path("relative/folder")
    with pytest.raises(ValueError):
        local_scanner.validate_watch_folder_path(str(tmp_path / ".." / "etc"))
    with pytest.raises(ValueError):
        local_scanner.validate_watch_folder_path("/")
    with pytest.raises(ValueError):
        local_scanner.validate_watch_folder_path("/etc")
    with pytest.raises(ValueError):
        local_scanner.validate_watch_folder_path(str(tmp_path / "does-not-exist"))


def test_scan_detail_range_stream_sidecar_and_cold_rehydration(tmp_path: Path) -> None:
    watch_root = tmp_path / "nas_collection"
    series_dir = watch_root / "Chronicles of Aether" / "Season 01"
    series_dir.mkdir(parents=True)

    video_bytes = b"0123456789ABCDEF" * 64
    ep1 = series_dir / "[SubGroup] Chronicles of Aether - 01 [1080p].mp4"
    ep1.write_bytes(video_bytes)
    sub1 = series_dir / "[SubGroup] Chronicles of Aether - 01 [1080p].fr.vtt"
    sub1.write_text("WEBVTT\n\n00:00:01.000 --> 00:00:03.000\nBonjour\n", encoding="utf-8")

    # Add watch folder and scan read-only
    added = local_scanner.add_watch_folder(str(watch_root), label="NAS Anime")
    assert added["scan"]["seriesCount"] == 1
    assert added["scan"]["episodeCount"] == 1
    assert ep1.is_file() and ep1.read_bytes() == video_bytes  # Source untouched

    # Verify series is exposed in favorites under distinct source='local'
    with sqlite_connection() as conn:
        fav = conn.execute("SELECT url, title, source FROM favorites WHERE source='local'").fetchone()
    assert fav is not None
    assert fav["title"] == "Chronicles of Aether"
    assert fav["url"].startswith("local://")

    # Simulate cold restart by clearing in-memory local_media registry
    with local_media._lock:
        local_media._entries.clear()

    app = FastAPI()
    install_error_handlers(app)
    app.include_router(library_router.router)
    app.include_router(anime_router.router)
    app.include_router(media_router.router)

    with TestClient(app) as client:
        # 1. Offline anime detail resolves without network
        detail_res = client.get("/api/anime/detail", params={"url": fav["url"], "source": "local"})
        assert detail_res.status_code == 200
        detail = detail_res.json()
        assert detail["source"] == "local"
        assert detail["downloadedCount"] == 1
        assert len(detail["anime"]["episodes"]) == 1
        ep_info = detail["anime"]["episodes"][0]
        task_id = ep_info["downloadTaskId"]
        assert task_id.startswith("local-")
        assert ep_info["isDownloaded"] is True
        assert ep_info["hasSubtitles"] is True

        # 2. Stream with HTTP Range seeking
        stream_res = client.get(f"/api/media/stream/{task_id}", headers={"Range": "bytes=0-15"})
        assert stream_res.status_code == 206
        assert stream_res.content == video_bytes[:16]

        # 3. Sidecar subtitles discovery + serving
        subs_res = client.get(f"/api/media/subtitles/{task_id}")
        assert subs_res.status_code == 200
        subs = subs_res.json()
        assert len(subs) >= 1
        sub_file_res = client.get(subs[0]["src"])
        assert sub_file_res.status_code == 200
        assert "Bonjour" in sub_file_res.text

        # 4. Removing folder cleans up index without deleting files on disk
        del_res = client.delete(f"/api/system/local-folders/{added['folder']['id']}")
        assert del_res.status_code == 200
        assert ep1.is_file() and sub1.is_file()


def test_remote_client_cannot_manage_local_watch_folders(tmp_path: Path, monkeypatch) -> None:
    watch_root = tmp_path / "media"
    watch_root.mkdir()
    monkeypatch.setattr("animelab.security.request_origin.is_local", lambda _req: False)

    app = FastAPI()
    install_error_handlers(app)
    app.include_router(library_router.router)

    with TestClient(app) as client:
        assert client.post("/api/system/local-folders", json={"path": str(watch_root)}).status_code == 403
        assert client.post("/api/system/local-folders/scan").status_code == 403
        assert client.delete("/api/system/local-folders/abc123").status_code == 403
        listing = client.get("/api/system/local-folders")
        assert listing.status_code == 200
        assert listing.json()["editable"] is False


def test_local_source_exposed_and_browsable_in_sources_catalogue(tmp_path: Path) -> None:
    from animelab.routers import sources as sources_router

    watch_root = tmp_path / "nas_browse"
    series_dir = watch_root / "Solar Drift Zero"
    series_dir.mkdir(parents=True)
    (series_dir / "Solar.Drift.Zero.S01E01.mp4").write_bytes(b"mp4-sample-bytes")
    (series_dir / "Solar.Drift.Zero.S01E02.mp4").write_bytes(b"mp4-sample-bytes")

    local_scanner.add_watch_folder(str(watch_root), label="NAS")

    app = FastAPI()
    install_error_handlers(app)
    app.include_router(sources_router.router)

    with TestClient(app) as client:
        # 1. Local source is listed in /api/sources
        res_sources = client.get("/api/sources")
        assert res_sources.status_code == 200
        sources_list = res_sources.json()["sources"]
        local_entry = next((s for s in sources_list if s.get("id") == "local"), None)
        assert local_entry is not None
        assert local_entry["name"] == "Local"
        assert local_entry["isEnabled"] is True

        # 2. Filters endpoint works offline
        res_filters = client.get("/api/sources/local/filters")
        assert res_filters.status_code == 200
        assert len(res_filters.json()["orders"]) >= 2

        # 3. Catalogue & search endpoints return scanned series
        res_cat = client.get("/api/sources/local/catalogue", params={"mode": "latest"})
        assert res_cat.status_code == 200
        items = res_cat.json()["results"]
        assert len(items) == 1
        assert items[0]["title"] == "Solar Drift Zero"
        assert items[0]["source"] == "local"
        assert items[0]["url"].startswith("local://")

        res_search = client.get("/api/sources/local/catalogue", params={"mode": "search", "q": "drift"})
        assert res_search.status_code == 200
        assert len(res_search.json()["results"]) == 1

        res_miss = client.get("/api/sources/local/catalogue", params={"mode": "search", "q": "unmatched"})
        assert res_miss.status_code == 200
        assert res_miss.json()["results"] == []

        # 4. Streaming catalogue endpoint works too
        res_stream = client.get("/api/sources/local/catalogue/stream", params={"mode": "latest"})
        assert res_stream.status_code == 200
        assert "Solar Drift Zero" in res_stream.text
