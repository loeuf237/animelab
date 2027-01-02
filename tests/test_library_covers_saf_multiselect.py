"""Tests for multi-folder SAF scanning, auto-refresh, standalone video detection & safe bulk library actions."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from animelab.core import platform_events
from animelab.core.config import settings
from animelab.db.database import init_db
from animelab.errors import install_error_handlers
from animelab.models.download_task import DownloadStatus, DownloadTaskEntity
from animelab.routers import anime as anime_router
from animelab.routers import library as library_router
from animelab.routers import media as media_router
from animelab.services.library import local_scanner
from animelab.services.library.service import library_service
from animelab.services.media.local import local_media
from animelab.services.metadata.episodes import (
    classify_remote_episodes,
    merge_episode_metadata_into_list,
)


@pytest.fixture(autouse=True)
def _isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "library_v2_test.db"
    dl_dir = tmp_path / "downloads"
    dl_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "DATABASE_PATH", str(db_file))
    monkeypatch.setattr(settings, "DOWNLOAD_DIR", str(dl_dir))

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    import animelab.db.database as db_mod
    import animelab.services.library.service as library_service_mod

    test_engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    test_session_local = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    monkeypatch.setattr(db_mod, "engine", test_engine)
    monkeypatch.setattr(db_mod, "SessionLocal", test_session_local)
    monkeypatch.setattr(library_service_mod, "SessionLocal", test_session_local)
    init_db()
    with local_media._lock:
        local_media._entries.clear()
    local_scanner._last_fresh_check_mono = 0.0
    yield
    test_engine.dispose()


def _make_app() -> FastAPI:
    app = FastAPI()
    install_error_handlers(app)
    app.include_router(library_router.router)
    app.include_router(anime_router.router)
    app.include_router(media_router.router)
    return app


def test_numbered_episodes_vs_standalone_and_unnumbered_videos(tmp_path: Path) -> None:
    root = tmp_path / "collection"

    # 1. Clean numbered series
    numbered_dir = root / "Starlight Express"
    numbered_dir.mkdir(parents=True)
    (numbered_dir / "Starlight Express - 01 [1080p].mkv").write_bytes(b"ep1-data")
    (numbered_dir / "Starlight Express - 02 [1080p].mkv").write_bytes(b"ep2-data")
    (numbered_dir / "Starlight Express - 03 [1080p].mkv").write_bytes(b"ep3-data")

    # 2. Unnumbered / standalone music & opening clips (with years, resolutions, ranges, clip words)
    clips_dir = root / "Theme Songs"
    clips_dir.mkdir(parents=True)
    (clips_dir / "Hero Opening 4 - ODD FUTURE by Band.mp4").write_bytes(b"clip1")
    (clips_dir / "All Openings 1-12 1080p Variants.mp4").write_bytes(b"clip2")
    (clips_dir / "Acoustic Live Performance 2026.mkv").write_bytes(b"clip3")

    # 3. Single movie with no episode pattern
    movie_dir = root / "Sky Castle Feature"
    movie_dir.mkdir(parents=True)
    (movie_dir / "Sky Castle Feature 2025 1080p.mkv").write_bytes(b"movie-data")

    # 4. Mediocre / colliding numbering (all unnumbered clips without clean progression)
    misc_dir = root / "Random Clips"
    misc_dir.mkdir(parents=True)
    (misc_dir / "Vacation Tokyo.mp4").write_bytes(b"v1")
    (misc_dir / "Blender Demo Reel.mp4").write_bytes(b"v2")

    added = local_scanner.add_watch_folder(str(root), label="Main Disk")
    assert added["scan"]["seriesCount"] == 4

    with TestClient(_make_app()) as client:
        favs = client.get("/api/favorites").json()
        by_title = {f["title"]: f["url"] for f in favs}

        # Numbered series keeps standard episodes (isStandalone=False)
        d_num = client.get("/api/anime/detail", params={"url": by_title["Starlight Express"], "source": "local"}).json()
        eps_num = d_num["anime"]["episodes"]
        assert [e["number"] for e in eps_num] == [1, 2, 3]
        assert all(not e["isStandalone"] and not e["preserveTitle"] for e in eps_num)

        # Clips collection preserves real track titles and marks standalone
        d_clips = client.get("/api/anime/detail", params={"url": by_title["Theme Songs"], "source": "local"}).json()
        eps_clips = d_clips["anime"]["episodes"]
        assert len(eps_clips) == 3
        assert all(e["isStandalone"] and e["preserveTitle"] for e in eps_clips)
        clip_titles = {e["title"] for e in eps_clips}
        assert "Hero Opening 4 - ODD FUTURE by Band" in clip_titles
        assert "All Openings 1-12 1080p Variants" in clip_titles
        assert "Acoustic Live Performance 2026" in clip_titles

        # Single movie is standalone with real filename preserved
        d_mov = client.get("/api/anime/detail", params={"url": by_title["Sky Castle Feature"], "source": "local"}).json()
        assert len(d_mov["anime"]["episodes"]) == 1
        assert d_mov["anime"]["episodes"][0]["isStandalone"] is True
        assert d_mov["anime"]["episodes"][0]["title"] == "Sky Castle Feature 2025 1080p"

        # Random unnumbered clips preserve real names
        d_misc = client.get("/api/anime/detail", params={"url": by_title["Random Clips"], "source": "local"}).json()
        assert {e["title"] for e in d_misc["anime"]["episodes"]} == {
            "Vacation Tokyo",
            "Blender Demo Reel",
        }
        assert all(e["isStandalone"] for e in d_misc["anime"]["episodes"])

        # Metadata merge MUST NEVER overwrite standalone track titles or attach TV synopses
        changed = merge_episode_metadata_into_list(
            eps_clips,
            {
                "relative": {
                    "1": {"title": "Wrong TV Ep 1", "synopsis": "Wrong TV episode 1 summary text here."},
                    "2": {"title": "Wrong TV Ep 2", "synopsis": "Wrong TV episode 2 summary text here."},
                },
                "absolute": {},
            },
        )
        assert changed is False
        assert all("Wrong TV" not in e["title"] for e in eps_clips)


def test_remote_standalone_and_mediocre_numbering_classification() -> None:
    # Opening compilation from a download source keeps source titles intact
    remote_ops = [
        {"number": 1, "title": "Opening 1 | Ignition by Artist A"},
        {"number": 2, "title": "Opening 2 | Horizon by Artist B"},
        {"number": 3, "title": "Ending 1 | Sunset by Artist C"},
    ]
    classify_remote_episodes("Demo Show", remote_ops)
    assert all(ep.get("isStandalone") and ep.get("preserveTitle") for ep in remote_ops)

    # Mediocre/colliding numbering with distinct real source titles preserves them
    mediocre = [
        {"number": 1, "title": "Special Director Cut"},
        {"number": 1, "title": "Behind The Scenes Featurette"},
        {"number": 1, "title": "Character Interview"},
    ]
    classify_remote_episodes("Bonus Collection", mediocre)
    assert all(ep.get("preserveTitle") for ep in mediocre)

    # Regular numbered series is NOT flagged standalone
    normal = [
        {"number": 1, "title": "Episode 1"},
        {"number": 2, "title": "Episode 2"},
        {"number": 3, "title": "Episode 3"},
    ]
    classify_remote_episodes("Normal Adventure", normal)
    assert all(not ep.get("isStandalone") for ep in normal)


def test_auto_refresh_detects_new_series_and_multi_folder_scan(tmp_path: Path) -> None:
    disk_a = tmp_path / "disk_a"
    disk_b = tmp_path / "disk_b"
    (disk_a / "Alpha Series").mkdir(parents=True)
    (disk_a / "Alpha Series" / "Alpha Series S01E01.mkv").write_bytes(b"a1")
    (disk_b / "Beta Series").mkdir(parents=True)
    (disk_b / "Beta Series" / "Beta Series S01E01.mkv").write_bytes(b"b1")

    local_scanner.add_watch_folder(str(disk_a), label="Disk A")
    local_scanner.add_watch_folder(str(disk_b), label="Disk B")

    with TestClient(_make_app()) as client:
        titles = {f["title"] for f in client.get("/api/favorites").json()}
        assert titles == {"Alpha Series", "Beta Series"}

        # User drops a new series into Disk B externally (without clicking manual scan)
        gamma_dir = disk_b / "Gamma Chronicles"
        gamma_dir.mkdir(parents=True)
        ep_gamma = gamma_dir / "Gamma Chronicles - 01.mp4"
        ep_gamma.write_bytes(b"g1-new")
        # Bump mtime slightly to guarantee distinct mtime_ns on fast filesystems
        future = ep_gamma.stat().st_mtime + 2.0
        os.utime(ep_gamma, (future, future))
        local_scanner._last_fresh_check_mono = 0.0

        # GET /api/favorites automatically refreshes via fingerprint check!
        titles_after = {f["title"] for f in client.get("/api/favorites").json()}
        assert titles_after == {"Alpha Series", "Beta Series", "Gamma Chronicles"}


def test_android_saf_multi_folder_scan_stream_and_poster(monkeypatch: pytest.MonkeyPatch) -> None:
    tree_uri = "content://com.android.externalstorage.documents/tree/primary%3AAnime"
    video_uri = f"{tree_uri}/document/primary%3AAnime%2FFrieren%2FFrieren%20S01E01.mkv"
    sub_uri = f"{tree_uri}/document/primary%3AAnime%2FFrieren%2FFrieren%20S01E01.fr.vtt"
    poster_uri = f"{tree_uri}/document/primary%3AAnime%2FFrieren%2Fposter.jpg"

    blobs = {
        video_uri: b"SAF-VIDEO-BYTES-0123456789ABCDEF",
        sub_uri: b"WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nSalut SAF\n",
        poster_uri: b"\xff\xd8\xff\xe0FAKEJPEGDATA",
    }
    released: list[str] = []

    monkeypatch.setattr(
        platform_events,
        "scan_saf_folder_handler",
        lambda uri, _d, _m: {
            "ok": True,
            "label": "Anime SD",
            "files": [
                {
                    "uri": video_uri,
                    "name": "Frieren S01E01.mkv",
                    "relativePath": "Frieren/Frieren S01E01.mkv",
                    "size": len(blobs[video_uri]),
                    "lastModified": 1700000000000,
                    "sidecars": [{"uri": sub_uri, "name": "Frieren S01E01.fr.vtt"}],
                    "posterUri": poster_uri,
                }
            ],
        },
    )
    monkeypatch.setattr(platform_events, "saf_folder_fingerprint_handler", lambda _u: "fp-saf-1")
    monkeypatch.setattr(platform_events, "release_saf_folder_handler", lambda u: released.append(u))
    monkeypatch.setattr(platform_events, "exported_copy_exists_handler", lambda u: u in blobs)
    monkeypatch.setattr(platform_events, "exported_copy_size_handler", lambda u: len(blobs.get(u, b"")))
    monkeypatch.setattr(
        platform_events,
        "read_exported_copy_handler",
        lambda u, off, ln: blobs.get(u, b"")[off : off + ln],
    )

    with TestClient(_make_app()) as client:
        add_res = client.post(
            "/api/system/local-folders",
            json={"path": tree_uri, "label": "Anime SD"},
        )
        assert add_res.status_code == 200
        body = add_res.json()
        assert body["folder"]["kind"] == "saf"
        assert body["scan"]["seriesCount"] == 1
        assert body["scan"]["episodeCount"] == 1

        favs = client.get("/api/favorites").json()
        assert len(favs) == 1
        s_url = favs[0]["url"]
        assert favs[0]["imageUrl"].startswith("/api/media/local-cover/")

        # Poster served via SAF zero-copy
        cover_res = client.get(favs[0]["imageUrl"])
        assert cover_res.status_code == 200
        assert cover_res.content == blobs[poster_uri]

        # Cold restart re-hydration + range streaming + SAF sidecar subtitle
        with local_media._lock:
            local_media._entries.clear()
        detail = client.get("/api/anime/detail", params={"url": s_url, "source": "local"}).json()
        ep = detail["anime"]["episodes"][0]
        tid = ep["downloadTaskId"]

        stream_res = client.get(f"/api/media/stream/{tid}", headers={"Range": "bytes=0-14"})
        assert stream_res.status_code == 206
        assert stream_res.content == blobs[video_uri][:15]

        subs = client.get(f"/api/media/subtitles/{tid}").json()
        assert len(subs) == 1
        sub_res = client.get(subs[0]["src"])
        assert sub_res.status_code == 200
        assert "Salut SAF" in sub_res.text

        # Removing SAF folder releases persistable permission
        del_res = client.delete(f"/api/system/local-folders/{body['folder']['id']}")
        assert del_res.status_code == 200
        assert released == [tree_uri]


def test_bulk_remove_preserves_disk_files_by_default_and_hides_local_across_rescans(tmp_path: Path) -> None:
    watch_root = tmp_path / "local_media"
    (watch_root / "Keep Show").mkdir(parents=True)
    keep_file = watch_root / "Keep Show" / "Keep Show S01E01.mkv"
    keep_file.write_bytes(b"keep-bytes")

    (watch_root / "Drop Show").mkdir(parents=True)
    drop_file = watch_root / "Drop Show" / "Drop Show S01E01.mkv"
    drop_file.write_bytes(b"drop-bytes")

    local_scanner.add_watch_folder(str(watch_root), label="Videos")

    # Add a remote favorite + a completed downloaded file inside DOWNLOAD_DIR
    remote_url = "https://demo.example/anime/sample-remote/"
    library_service.add_favorite(remote_url, "Sample Remote", "", "demo-src")
    dl_file = Path(settings.DOWNLOAD_DIR) / "Sample Remote" / "Ep 01.mp4"
    dl_file.parent.mkdir(parents=True, exist_ok=True)
    dl_file.write_bytes(b"remote-downloaded-bytes")

    from animelab.db.database import SessionLocal, transaction

    with transaction(SessionLocal) as db:
        db.add(
            DownloadTaskEntity(
                id="task-remote-1",
                animeName="Sample Remote",
                animeUrl=remote_url,
                episodeNumber=1,
                version="VOSTFR",
                fileName="Ep 01.mp4",
                savePath=str(dl_file),
                status=DownloadStatus.COMPLETED.value,
                progress=100.0,
                source="demo-src",
            )
        )

    with TestClient(_make_app()) as client:
        favs = client.get("/api/favorites").json()
        by_title = {f["title"]: f["url"] for f in favs}
        drop_local_url = by_title["Drop Show"]

        # 1. Default bulk-remove (deleteDiskFiles=False): removes library entries ONLY
        res = client.post(
            "/api/favorites/bulk-remove",
            json={"urls": [drop_local_url, remote_url]},
        )
        assert res.status_code == 200
        payload = res.json()
        assert payload["removedCount"] == 2
        assert payload["deletedFilesCount"] == 0
        assert drop_file.is_file()  # Local watch-folder file untouched!
        assert dl_file.is_file()    # Remote downloaded file untouched by default!

        # 2. Rescanning local folders MUST NOT resurrect hidden Drop Show
        local_scanner.scan_watch_folders()
        titles_after = {f["title"] for f in client.get("/api/favorites").json()}
        assert titles_after == {"Keep Show"}

        # 3. Restore hidden brings Drop Show back cleanly
        rest = client.post("/api/system/local-folders/restore-hidden")
        assert rest.status_code == 200
        assert rest.json()["remainingHiddenCount"] == 0
        titles_restored = {f["title"] for f in client.get("/api/favorites").json()}
        assert titles_restored == {"Keep Show", "Drop Show"}

        # 4. Bulk watched / unwatched works across selected series
        bw = client.post("/api/favorites/bulk-watched", json={"urls": [drop_local_url], "watched": True})
        assert bw.status_code == 200
        assert bw.json()["updatedEpisodes"] >= 1
        d = client.get("/api/anime/detail", params={"url": drop_local_url, "source": "local"}).json()
        assert d["watchedCount"] == 1

        # 5. Even if deleteDiskFiles=True is explicitly requested, watch-folder files stay untouched
        # while remote downloaded files ARE deleted
        library_service.add_favorite(remote_url, "Sample Remote", "", "demo-src")
        res_del = client.post(
            "/api/favorites/bulk-remove",
            json={"urls": [drop_local_url, remote_url], "deleteDiskFiles": True},
        )
        assert res_del.status_code == 200
        assert drop_file.is_file()          # NEVER delete read-only local watch folder files
        assert not dl_file.exists()         # Remote downloaded file explicitly deleted
