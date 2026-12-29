"""Tests for portable full-state backup/restore and .tachibk/.proto.gz migration (#46)."""

from __future__ import annotations

import gzip
import json
import struct

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from animelab.core.config import settings
from animelab.db.database import init_db
from animelab.db.sqlite_conn import sqlite_connection
from animelab.errors import install_error_handlers
from animelab.routers import library as library_router
from animelab.services.app import preferences as app_preferences
from animelab.services.app.backup import (
    BACKUP_FORMAT,
    BACKUP_VERSION,
    export_full_backup,
    import_full_backup,
)


def _clear_tables() -> None:
    with sqlite_connection() as conn:
        for table in (
            "extension_sources",
            "extension_offers",
            "extension_health",
            "extension_recipe_versions",
            "imported_extensions",
            "extension_repos",
            "seanime_extensions",
            "seanime_repos",
            "favorites",
            "watch_progress",
            "playback_progress",
            "source_settings",
            "network_proxy_settings",
        ):
            try:
                conn.execute(f"DELETE FROM {table}")
            except Exception:
                pass


@pytest.fixture(autouse=True)
def _isolated_backup_db(tmp_path, monkeypatch):
    db_file = tmp_path / "backup_test.db"
    monkeypatch.setattr(settings, "DATABASE_PATH", str(db_file))
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    import animelab.db.database as db_mod

    test_engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    monkeypatch.setattr(db_mod, "engine", test_engine)
    monkeypatch.setattr(db_mod, "SessionLocal", sessionmaker(bind=test_engine, autoflush=False, autocommit=False))
    init_db()
    yield
    test_engine.dispose()


def _varint(value: int) -> bytes:
    if value < 0:
        value += 1 << 64
    out = bytearray()
    while True:
        chunk = value & 0x7F
        value >>= 7
        if value:
            out.append(chunk | 0x80)
        else:
            out.append(chunk)
            break
    return bytes(out)


def _proto_varint(field_num: int, value: int) -> bytes:
    return _varint((field_num << 3) | 0) + _varint(value)


def _proto_bytes(field_num: int, payload: bytes) -> bytes:
    return _varint((field_num << 3) | 2) + _varint(len(payload)) + payload


def _proto_str(field_num: int, text: str) -> bytes:
    return _proto_bytes(field_num, text.encode("utf-8"))


def _proto_float(field_num: int, value: float) -> bytes:
    return _varint((field_num << 3) | 5) + struct.pack("<f", value)


def _build_sample_tachibk() -> bytes:
    """Build a valid gzip-compressed Aniyomi/Anikku protobuf Backup."""
    ep1 = (
        _proto_str(1, "/watch/aether-ep-1")
        + _proto_str(2, "Episode 1")
        + _proto_varint(5, 1)  # seen = True
        + _proto_varint(7, 1_420_000)  # lastSecondSeen (ms)
        + _proto_varint(8, 1_440_000)  # totalSeconds (ms)
        + _proto_float(9, 1.0)
    )
    ep2 = (
        _proto_str(1, "/watch/aether-ep-2")
        + _proto_str(2, "Episode 2")
        + _proto_varint(5, 0)  # seen = False
        + _proto_varint(7, 325_000)  # 325.0s resume checkpoint
        + _proto_varint(8, 1_440_000)
        + _proto_float(9, 2.0)
    )
    anime = (
        _proto_varint(1, 777123)
        + _proto_str(2, "/anime/chronicles-of-aether")
        + _proto_str(3, "Chronicles of Aether")
        + _proto_str(7, "https://example.invalid/posters/aether.png")
        + _proto_bytes(16, ep1)
        + _proto_bytes(16, ep2)
    )
    source = _proto_str(1, "Demo Anime Source") + _proto_varint(2, 777123)
    repo = _proto_str(1, "https://example.invalid/extensions") + _proto_str(2, "Example Repo")
    root = (
        _proto_bytes(500, anime)
        + _proto_bytes(502, source)
        + _proto_bytes(504, repo)
    )
    return gzip.compress(root)


def _seed_sample_state() -> None:
    init_db()
    _clear_tables()
    app_preferences.save({
        "theme": "dark",
        "palette": "indigo",
        "downloadDirectory": "/private/secret/local/downloads",
        "onboardingCompleted": True,
    })
    with sqlite_connection() as conn:
        conn.execute(
            "INSERT INTO favorites(url, title, imageUrl, source, lastKnownEpisode, autoDownload, autoDownloadVersion) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("https://example.invalid/series/aether", "Chronicles of Aether", "https://example.invalid/a.jpg", "demo-src", 12, 1, "VOSTFR"),
        )
        conn.execute(
            "INSERT INTO watch_progress(animeUrl, animeName, episodeNumber, version, downloaded, watched, watchedAt) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("https://example.invalid/series/aether", "Chronicles of Aether", 1, "VOSTFR", 1, 1, "2026-12-01T10:00:00+00:00"),
        )
        conn.execute(
            "INSERT INTO playback_progress(source, animeUrl, episodeNumber, version, positionSeconds, durationSeconds, selectionJson, sessionId, lastSequence, updatedAt) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?)",
            (
                "demo-src",
                "https://example.invalid/series/aether",
                2,
                "VOSTFR",
                412.5,
                1440.0,
                json.dumps({"quality": "1080p", "cookie": "should-never-leak"}),
                "a" * 32,
                "2026-12-02T12:00:00+00:00",
            ),
        )
        conn.execute(
            "INSERT INTO extension_repos(url, name, is_active) VALUES (?, ?, 1)",
            ("https://example.invalid/aniyomi/index.min.json", "Demo Aniyomi Repo"),
        )
        conn.execute(
            "INSERT INTO seanime_repos(url, name, kind, is_active) VALUES (?, ?, 'marketplace', 1)",
            ("https://example.invalid/seanime/marketplace.json", "Demo Seanime Repo"),
        )
        conn.execute(
            "INSERT INTO source_settings(source_id, settings_json) VALUES (?, ?)",
            (
                "demo-src",
                json.dumps({
                    "preferredQuality": "1080p",
                    "session_token": "top-secret-token",
                    "authCookie": "secret-cookie",
                }),
            ),
        )
        conn.execute(
            "INSERT INTO network_proxy_settings(id, enabled, proxy_type, host, port, username, password) "
            "VALUES (1, 1, 'http', 'proxy.internal', 8080, 'admin', 'super-secret-pass')"
        )


def test_export_excludes_secrets_and_local_paths() -> None:
    _seed_sample_state()
    doc = export_full_backup()

    assert doc["format"] == BACKUP_FORMAT
    assert doc["version"] == BACKUP_VERSION
    assert doc["includesCredentials"] is False
    assert doc["includesLocalPaths"] is False
    assert doc["includesTrust"] is False

    serialized = json.dumps(doc)
    assert "/private/secret/local/downloads" not in serialized
    assert "top-secret-token" not in serialized
    assert "secret-cookie" not in serialized
    assert "should-never-leak" not in serialized
    assert "super-secret-pass" not in serialized
    assert "proxy.internal" not in serialized

    assert doc["preferences"]["appearance"]["palette"] == "indigo"
    assert "downloadDirectory" not in doc["preferences"]["appearance"]
    assert doc["preferences"]["sourceSettings"]["demo-src"] == {"preferredQuality": "1080p"}
    assert len(doc["library"]["favorites"]) == 1
    assert len(doc["library"]["watchProgress"]) == 1
    assert len(doc["library"]["playbackProgress"]) == 1
    assert len(doc["repositories"]["aniyomi"]) == 1
    assert len(doc["repositories"]["seanime"]) == 1


def test_roundtrip_export_and_import_merge_and_replace() -> None:
    _seed_sample_state()
    exported_bytes = json.dumps(export_full_backup()).encode("utf-8")

    # Wipe portable tables and add a distinct local favorite to test merge vs replace
    with sqlite_connection() as conn:
        conn.execute("DELETE FROM favorites")
        conn.execute("DELETE FROM watch_progress")
        conn.execute("DELETE FROM playback_progress")
        conn.execute("DELETE FROM extension_repos")
        conn.execute("DELETE FROM seanime_repos")
        conn.execute(
            "INSERT INTO favorites(url, title, source) VALUES (?, ?, ?)",
            ("https://example.invalid/series/existing", "Existing Local Series", "local"),
        )

    merge_res = import_full_backup(exported_bytes, mode="merge")
    assert merge_res["success"] is True
    assert merge_res["format"] == BACKUP_FORMAT
    assert merge_res["favoritesImported"] == 1
    assert merge_res["watchProgressImported"] == 1
    assert merge_res["playbackProgressImported"] == 1
    assert merge_res["repositoriesImported"] == 2

    with sqlite_connection() as conn:
        fav_titles = {r["title"] for r in conn.execute("SELECT title FROM favorites").fetchall()}
        assert fav_titles == {"Existing Local Series", "Chronicles of Aether"}
        pb = conn.execute("SELECT positionSeconds FROM playback_progress").fetchone()
        assert pb is not None and abs(float(pb["positionSeconds"]) - 412.5) < 0.01

    # Replace mode removes the pre-existing favorite not present in the backup
    replace_res = import_full_backup(gzip.compress(exported_bytes), mode="replace")
    assert replace_res["success"] is True
    assert replace_res["favoritesImported"] == 1
    with sqlite_connection() as conn:
        fav_titles = [r["title"] for r in conn.execute("SELECT title FROM favorites").fetchall()]
        assert fav_titles == ["Chronicles of Aether"]


def test_import_tachibk_protobuf_restores_anime_progress_and_repos() -> None:
    init_db()
    _clear_tables()

    tachibk_raw = _build_sample_tachibk()
    res = import_full_backup(tachibk_raw, mode="merge")
    assert res["success"] is True
    assert res["format"] == "tachibk"
    assert res["favoritesImported"] == 1
    assert res["watchProgressImported"] == 1
    assert res["playbackProgressImported"] == 2
    assert res["repositoriesImported"] == 1

    with sqlite_connection() as conn:
        fav = conn.execute("SELECT url, title, source, imageUrl FROM favorites").fetchone()
        assert fav is not None
        assert fav["title"] == "Chronicles of Aether"
        assert fav["source"] == "Demo Anime Source"
        assert fav["url"] == "tachibk://demo-anime-source/anime/chronicles-of-aether"
        assert fav["imageUrl"] == "https://example.invalid/posters/aether.png"

        watched = conn.execute(
            "SELECT episodeNumber, watched FROM watch_progress WHERE animeUrl=?",
            (fav["url"],),
        ).fetchone()
        assert watched is not None and watched["episodeNumber"] == 1 and watched["watched"] == 1

        pb2 = conn.execute(
            "SELECT positionSeconds, durationSeconds FROM playback_progress WHERE animeUrl=? AND episodeNumber=2",
            (fav["url"],),
        ).fetchone()
        assert pb2 is not None and abs(float(pb2["positionSeconds"]) - 325.0) < 0.01

        repo = conn.execute("SELECT url, is_active FROM extension_repos").fetchone()
        assert repo is not None
        assert repo["url"] == "https://example.invalid/extensions/index.min.json"
        assert repo["is_active"] == 0  # Imported disabled for explicit user review


def test_invalid_backups_are_rejected_without_corrupting_database() -> None:
    _seed_sample_state()

    bad_payloads = [
        b"",
        b"{truncated-json",
        json.dumps({"format": "wrong", "version": 99}).encode("utf-8"),
        json.dumps({
            "format": BACKUP_FORMAT,
            "version": BACKUP_VERSION,
            "library": {"favorites": [{"url": "javascript:alert(1)", "title": "XSS"}]},
            "repositories": {},
            "preferences": {},
        }).encode("utf-8"),
        b"\x1f\x8b\x08\x00corrupted-gzip",
    ]
    for bad in bad_payloads:
        with pytest.raises(ValueError):
            import_full_backup(bad, mode="replace")

    # Original database contents must remain 100% intact
    with sqlite_connection() as conn:
        fav = conn.execute("SELECT title FROM favorites").fetchone()
        assert fav is not None and fav["title"] == "Chronicles of Aether"


def test_backup_http_endpoints_roundtrip() -> None:
    _seed_sample_state()
    app = FastAPI()
    install_error_handlers(app)
    app.include_router(library_router.router)
    with TestClient(app) as client:
        exp = client.get("/api/system/backup/export")
        assert exp.status_code == 200
        assert "attachment;" in exp.headers.get("content-disposition", "")
        assert exp.headers.get("cache-control") == "no-store"
        body = exp.content

        bad = client.post("/api/system/backup/import?mode=merge", content=b"{invalid")
        assert bad.status_code == 400

        imp = client.post(
            "/api/system/backup/import?mode=merge",
            content=body,
            headers={"Content-Type": "application/octet-stream"},
        )
        assert imp.status_code == 200
        data = imp.json()
        assert data["success"] is True
        assert data["format"] == BACKUP_FORMAT
