"""Tests for Android series hierarchy + conditional subtitles folder, custom library covers,
worker-thread local cover enrichment, and player media info endpoint.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import shutil

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from animelab.core import platform_events
from animelab.core.config import settings
from animelab.db.database import init_db
from animelab.errors import install_error_handlers
from animelab.models.download_task import DownloadStatus, DownloadTask, DownloadTaskEntity
from animelab.routers import anime as anime_router
from animelab.routers import library as library_router
from animelab.routers import media as media_router
from animelab.services.downloads.manager import DownloadManagerService
from animelab.services.downloads.storage import (
    anime_subtitles_dir,
    numbered_subtitle_filename,
    publish_task_subtitles_folder,
)
from animelab.services.library import custom_covers, local_metadata, local_scanner
from animelab.services.library.service import library_service
from animelab.services.media.local import discover_sidecar_subtitles, local_media
from animelab.services.media.output_profiles import snapshot
from scripts.media_pipeline_fixtures import generate

# Minimal valid 1x1 PNG & JPEG magic payloads
VALID_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)
VALID_JPEG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"
SAMPLE_VTT = b"WEBVTT\n\n00:00:00.000 --> 00:00:01.500\nBonjour le monde\n"


@pytest.fixture(autouse=True)
def _isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "db" / "storage_covers_info.db"
    dl_dir = tmp_path / "downloads"
    db_file.parent.mkdir(parents=True, exist_ok=True)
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
    monkeypatch.setattr(local_metadata, "_enrichment_task", None)
    monkeypatch.setattr(local_metadata, "_main_loop", None)
    yield
    test_engine.dispose()


def _make_app() -> FastAPI:
    app = FastAPI()
    install_error_handlers(app)
    app.include_router(library_router.router)
    app.include_router(anime_router.router)
    app.include_router(media_router.router)
    return app


def _make_output_manager(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> DownloadManagerService:
    manager = DownloadManagerService()
    manager.download_dir = str(tmp_path)
    monkeypatch.setattr(library_service, "save_task", lambda task: None)
    monkeypatch.setattr(library_service, "mark_as_downloaded", lambda *args: None)
    monkeypatch.setattr(manager, "broadcast_update", lambda task: None)
    monkeypatch.setattr(manager, "_trigger_process_queue", lambda: None)
    monkeypatch.setattr(platform_events, "completed_handler", None)
    monkeypatch.setattr(
        manager,
        "_create_async_client",
        lambda **kwargs: httpx.AsyncClient(
            transport=httpx.MockTransport(lambda _req: httpx.Response(200, content=SAMPLE_VTT)),
            follow_redirects=True,
            headers=kwargs.get("headers"),
        ),
    )
    return manager


# ---------------------------------------------------------------------------
# Feature 1: Conditional subtitles/ folder & Android series hierarchy export
# ---------------------------------------------------------------------------


def test_no_subtitles_folder_created_when_no_subtitles(tmp_path: Path) -> None:
    series_dir = tmp_path / "downloads" / "Cloud Odyssey"
    series_dir.mkdir(parents=True)
    video = series_dir / "Cloud Odyssey - Episode 01 [VOSTFR].mp4"
    video.write_bytes(b"video-only-bytes")

    task = DownloadTask(
        animeName="Cloud Odyssey",
        episodeNumber=1,
        version="VOSTFR",
        savePath=str(video),
        fileName=video.name,
        downloadSubtitles=False,
    )

    # Empty list or missing files MUST NOT create an empty subtitles/ directory
    dl_root = str(tmp_path / "downloads")
    published = publish_task_subtitles_folder(task, [], dl_root)
    assert published == []
    assert not anime_subtitles_dir(video).exists()

    ghost = series_dir / "missing.srt"
    published_missing = publish_task_subtitles_folder(task, [(ghost, "fr")], dl_root)
    assert published_missing == []
    assert not anime_subtitles_dir(video).exists()

    # export_paths returns only the video file
    assert platform_events.export_paths(task) == [str(video)]


def test_numbered_subtitle_filename_and_conditional_publish(tmp_path: Path) -> None:
    series_dir = tmp_path / "downloads" / "Solar Winds"
    series_dir.mkdir(parents=True)
    video = series_dir / "Solar Winds - Episode 07 [VOSTFR].mkv"
    video.write_bytes(b"mkv-bytes")
    raw_sub = tmp_path / "temp_sub_1.vtt"
    raw_sub.write_bytes(SAMPLE_VTT)

    task = DownloadTask(
        animeName="Solar Winds",
        episodeNumber=7,
        version="VOSTFR",
        savePath=str(video),
        fileName=video.name,
        downloadSubtitles=True,
    )

    name = numbered_subtitle_filename(task, "fr", ".vtt", video_path=video)
    assert name == "Solar Winds - Episode 07 [VOSTFR].fra.vtt"

    published = publish_task_subtitles_folder(task, [(raw_sub, "fr")], str(tmp_path / "downloads"))
    assert len(published) == 1
    sub_path = Path(published[0])
    assert sub_path.is_file()
    assert sub_path.parent.name == "subtitles"
    assert sub_path.parent.parent == series_dir
    assert sub_path.name == "Solar Winds - Episode 07 [VOSTFR].fra.vtt"

    # export_paths includes BOTH the video AND the subtitles/ file (for Android SAF/MediaStore hierarchy)
    exported = platform_events.export_paths(task)
    assert str(video) in exported
    assert str(sub_path) in exported

    # Local sidecar discovery finds the subtitle inside <anime>/subtitles/
    discovered = discover_sidecar_subtitles(video, series_dir)
    assert len(discovered) == 1
    assert Path(discovered[0]).resolve() == sub_path.resolve()


@pytest.mark.asyncio
async def test_mkv_soft_and_sidecar_populate_numbered_subtitles_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("FFmpeg/FFprobe required")

    # 1. MKV_SOFT with subtitles: creates muxed MKV + <anime>/subtitles/<numbered>.vtt
    mkv_dir = tmp_path / "Starlight Saga"
    mkv_dir.mkdir(parents=True)
    mkv_files = generate(mkv_dir)
    manager = _make_output_manager(tmp_path, monkeypatch)
    source_mp4 = mkv_files["mp4"].with_name("Starlight Saga - Episode 03 [VOSTFR].mp4")
    mkv_files["mp4"].rename(source_mp4)

    task_mkv = DownloadTask(
        animeName="Starlight Saga",
        episodeNumber=3,
        version="VOSTFR",
        savePath=str(source_mp4),
        fileName=source_mp4.name,
        fileUrl="https://source.example/ep3",
        downloadSubtitles=True,
        subtitlesJson=[{"url": "https://cdn.example/fr.vtt", "label": "Français", "lang": "fr"}],
        outputProfileJson=snapshot({"mode": "MKV_SOFT", "keepOriginals": False}),
    )
    await manager._finalize_task(task_mkv)
    assert task_mkv.status == DownloadStatus.COMPLETED, task_mkv.error
    sub_dir_mkv = mkv_dir / "subtitles"
    assert sub_dir_mkv.is_dir()
    sub_files_mkv = list(sub_dir_mkv.iterdir())
    assert len(sub_files_mkv) == 1
    assert "Episode 03" in sub_files_mkv[0].name
    assert str(sub_files_mkv[0]) in platform_events.export_paths(task_mkv)
    # Retention contract preserved: completed_paths still lists just the MKV artifact
    assert platform_events.completed_paths(task_mkv) == [task_mkv.savePath]

    # 2. SIDECAR mode places numbered subtitle directly inside <anime>/subtitles/
    sc_dir = tmp_path / "Aurora Drift"
    sc_dir.mkdir(parents=True)
    sc_files = generate(sc_dir)
    sc_src = sc_files["mkv"].with_name("Aurora Drift - Episode 02 [VOSTFR].mkv")
    sc_files["mkv"].rename(sc_src)

    task_sc = DownloadTask(
        animeName="Aurora Drift",
        episodeNumber=2,
        version="VOSTFR",
        savePath=str(sc_src),
        fileName=sc_src.name,
        fileUrl="https://source.example/ep2",
        downloadSubtitles=True,
        outputProfileJson=snapshot({"mode": "SIDECAR", "keepOriginals": False}),
    )
    inv, _ = manager.media_pipeline.output_processor.inventory(task_sc)
    sub_track = next(t for t in inv if t.kind == "subtitle" and t.remote is None)
    task_sc.outputProfileJson = snapshot(
        {"mode": "SIDECAR", "selections": [{"trackId": sub_track.id}], "keepOriginals": False}
    )
    await manager._finalize_task(task_sc)
    assert task_sc.status == DownloadStatus.COMPLETED, task_sc.error
    sidecars = json.loads(task_sc.savePathSubtitle)
    assert len(sidecars) == 1
    assert Path(sidecars[0]).parent == sc_dir / "subtitles"
    assert "Episode 02" in Path(sidecars[0]).name
    assert len(platform_events.completed_paths(task_sc)) == 3


# ---------------------------------------------------------------------------
# Feature 2: User-customizable cover image for ALL library items
# ---------------------------------------------------------------------------


def test_custom_cover_upload_serve_protect_and_reset_for_local_and_remote(
    tmp_path: Path,
) -> None:
    watch_root = tmp_path / "watch"
    (watch_root / "Crystal Vale").mkdir(parents=True)
    (watch_root / "Crystal Vale" / "Crystal Vale - 01.mkv").write_bytes(b"video-data")
    local_scanner.add_watch_folder(str(watch_root), label="Local Disk")

    remote_url = "https://catalog.example/anime/ocean-song/"
    library_service.add_favorite(remote_url, "Ocean Song", "https://cdn.example/orig.jpg", "demo")

    with TestClient(_make_app()) as client:
        favs = client.get("/api/favorites").json()
        by_title = {f["title"]: f for f in favs}
        local_url = by_title["Crystal Vale"]["url"]

        # 1. Reject invalid non-image payload
        bad_res = client.post(
            "/api/favorites/cover",
            params={"url": local_url},
            content=b"plain text bytes here",
            headers={"Content-Type": "text/plain"},
        )
        assert bad_res.status_code == 400

        # 2. Upload valid PNG for local series
        up_local = client.post(
            "/api/favorites/cover",
            params={"url": local_url},
            content=VALID_PNG_BYTES,
            headers={"Content-Type": "image/png"},
        )
        assert up_local.status_code == 200
        local_cover_url = up_local.json()["coverUrl"]
        assert local_cover_url.startswith("/api/media/custom-cover/")
        assert up_local.json()["hasCustomCover"] is True

        # Served back cleanly with exact bytes & MIME
        served_local = client.get(local_cover_url)
        assert served_local.status_code == 200
        assert served_local.headers["content-type"].startswith("image/png")
        assert served_local.content == VALID_PNG_BYTES

        # 3. Upload valid JPEG for remote library item
        up_remote = client.post(
            "/api/favorites/cover",
            params={"url": remote_url},
            content=VALID_JPEG_BYTES,
            headers={"Content-Type": "image/jpeg"},
        )
        assert up_remote.status_code == 200
        remote_cover_url = up_remote.json()["coverUrl"]
        served_remote = client.get(remote_cover_url)
        assert served_remote.status_code == 200
        assert served_remote.headers["content-type"].startswith("image/jpeg")
        assert served_remote.content == VALID_JPEG_BYTES

        # Favorites & local detail reflect custom covers + hasCustomCover flag
        favs_after = {f["url"]: f for f in client.get("/api/favorites").json()}
        assert favs_after[local_url]["imageUrl"] == local_cover_url
        assert favs_after[local_url]["hasCustomCover"] is True
        assert favs_after[remote_url]["imageUrl"] == remote_cover_url
        assert favs_after[remote_url]["hasCustomCover"] is True

        detail_local = client.get(
            "/api/anime/detail", params={"url": local_url, "source": "local"}
        ).json()
        assert detail_local["anime"]["imageUrl"] == local_cover_url
        assert detail_local["anime"]["hasCustomCover"] is True

        # 4. Watch-folder rescan and manual metadata update MUST NOT overwrite custom cover
        local_scanner.scan_watch_folders()
        local_metadata._sync_metadata_into_library(
            local_url,
            {
                "rawTitle": "Crystal Vale",
                "canonicalTitle": "Crystal Vale Official",
                "synopsis": "Updated synopsis.",
                "coverUrl": "https://cdn.example/should-not-overwrite.jpg",
                "matchStatus": "matched",
            },
        )
        favs_protected = {f["url"]: f for f in client.get("/api/favorites").json()}
        assert favs_protected[local_url]["imageUrl"] == local_cover_url
        assert favs_protected[local_url]["title"] == "Crystal Vale Official"

        # 5. Delete custom cover restores underlying cover & cleans stored file
        del_res = client.delete("/api/favorites/cover", params={"url": local_url})
        assert del_res.status_code == 200
        assert del_res.json()["hasCustomCover"] is False
        assert del_res.json()["coverUrl"] == "https://cdn.example/should-not-overwrite.jpg"
        assert client.get(local_cover_url).status_code == 404

        # Oversized payload rejected directly by save_custom_cover
        with pytest.raises(ValueError, match="10 MB"):
            custom_covers.save_custom_cover(
                remote_url, VALID_PNG_BYTES + b"\x00" * custom_covers.MAX_CUSTOM_COVER_BYTES
            )


# ---------------------------------------------------------------------------
# Feature 3: Worker-thread auto-enrichment scheduling & SAF poster preservation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_schedule_local_enrichment_from_worker_thread_dispatches_to_main_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ran = asyncio.Event()

    async def fake_enrich(**_kwargs):
        ran.set()
        return {"running": False, "processed": 1, "total": 1}

    monkeypatch.setattr(local_metadata, "enrich_local_library", fake_enrich)
    local_metadata.register_enrichment_loop(asyncio.get_running_loop())

    # Simulate call from asyncio.to_thread(ensure_watch_folders_fresh)
    scheduled = await asyncio.to_thread(local_metadata.schedule_local_enrichment)
    assert scheduled is True
    await asyncio.wait_for(ran.wait(), timeout=2.0)


@pytest.mark.asyncio
async def test_has_pending_local_enrichment_and_saf_poster_preserved(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tree_uri = "content://com.android.externalstorage.documents/tree/primary%3AAnime"
    video_uri = f"{tree_uri}/document/primary%3AAnime%2FMoonlight%2FMoonlight%2001.mkv"
    poster_uri = f"{tree_uri}/document/primary%3AAnime%2FMoonlight%2Fposter.jpg"

    monkeypatch.setattr(
        platform_events,
        "scan_saf_folder_handler",
        lambda _u, _d, _m: {
            "ok": True,
            "label": "Anime",
            "files": [
                {
                    "uri": video_uri,
                    "name": "Moonlight 01.mkv",
                    "relativePath": "Moonlight/Moonlight 01.mkv",
                    "size": 1024,
                    "lastModified": 1700000000000,
                    "sidecars": [],
                    "posterUri": poster_uri,
                }
            ],
        },
    )
    monkeypatch.setattr(platform_events, "saf_folder_fingerprint_handler", lambda _u: "fp-saf-99")

    local_scanner.add_watch_folder(tree_uri, label="Anime")
    assert local_metadata.has_pending_local_enrichment() is True

    index = local_scanner._read_pref_json(local_scanner.SCAN_INDEX_PREF_KEY, {})
    series_url = next(iter(index["series"].keys()))

    # Simulate offline enrichment: MUST keep SAF posterUri intact instead of clearing it
    async def fake_find(*_args, **_kwargs):
        return [], [], False, False

    monkeypatch.setattr(local_metadata, "_find_best_online_candidates", fake_find)
    meta = await local_metadata.enrich_single_local_series(series_url)
    assert meta["localPosterPath"] == poster_uri
    assert meta["coverUrl"].startswith("/api/media/local-cover/")


# ---------------------------------------------------------------------------
# Feature 4: Discreet Player Media Info endpoint (/api/media/info/{task_id})
# ---------------------------------------------------------------------------


def test_media_info_endpoint_returns_real_disk_metadata_and_anonymizes_remote_clients(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("FFmpeg/FFprobe required")

    dl_dir = Path(settings.DOWNLOAD_DIR) / "Skyline"
    dl_dir.mkdir(parents=True)
    generated = generate(dl_dir)
    mkv_file = generated["mkv"]

    from animelab.db.database import SessionLocal, transaction

    with transaction(SessionLocal) as db:
        db.add(
            DownloadTaskEntity(
                id="task-info-disk-1",
                animeName="Skyline",
                animeUrl="https://catalog.example/anime/skyline/",
                episodeNumber=1,
                version="VOSTFR",
                fileName=mkv_file.name,
                savePath=str(mkv_file),
                status=DownloadStatus.COMPLETED.value,
                progress=100.0,
                source="demo",
            )
        )

    with TestClient(_make_app()) as client:
        # Localhost request receives exact path + probed technical details
        res = client.get("/api/media/info/task-info-disk-1")
        assert res.status_code == 200
        info = res.json()
        assert info["taskId"] == "task-info-disk-1"
        assert info["fileName"] == mkv_file.name
        assert info["location"] == str(mkv_file.resolve())
        assert info["sizeBytes"] == mkv_file.stat().st_size
        assert info["createdAt"]
        assert info["durationSeconds"] and info["durationSeconds"] > 0
        assert info["width"] and info["height"]
        assert info["resolution"] == f"{info['width']}×{info['height']}"
        assert info["videoCodec"]
        assert info["audioCodec"]
        assert info["container"] == "MKV"

        # Remote LAN client receives anonymized location instead of full host path
        monkeypatch.setattr(media_router, "is_local", lambda _req: False)
        remote_res = client.get("/api/media/info/task-info-disk-1")
        assert remote_res.status_code == 200
        assert remote_res.json()["location"] != str(mkv_file.resolve())


def test_media_info_endpoint_uses_android_saf_metadata_hook(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saf_uri = "content://com.android.externalstorage.documents/tree/primary%3AAnime/document/primary%3AAnime%2FFrieren%2FEp01.mkv"

    from animelab.db.database import SessionLocal, transaction

    with transaction(SessionLocal) as db:
        db.add(
            DownloadTaskEntity(
                id="task-info-saf-1",
                animeName="Frieren",
                animeUrl="https://catalog.example/anime/frieren/",
                episodeNumber=1,
                version="VOSTFR",
                fileName="Frieren - Episode 01 [VOSTFR].mkv",
                savePath="",
                exportUrisJson=json.dumps([saf_uri]),
                exportDestination="Downloads/AnimeLab/Frieren",
                status=DownloadStatus.COMPLETED.value,
                progress=100.0,
                source="demo",
            )
        )

    monkeypatch.setattr(platform_events, "exported_copy_exists_handler", lambda _u: True)
    monkeypatch.setattr(platform_events, "exported_copy_size_handler", lambda _u: 524_288_000)
    monkeypatch.setattr(
        platform_events,
        "exported_copy_metadata_handler",
        lambda uri: {
            "fileName": "Frieren - Episode 01 [VOSTFR].mkv",
            "sizeBytes": 524_288_000,
            "lastModifiedMs": 1_735_689_600_000,
            "location": "primary:Anime/Frieren/Frieren - Episode 01 [VOSTFR].mkv",
            "uri": uri,
        },
    )
    monkeypatch.setattr(
        media_router,
        "_probe_local_media_tracks",
        lambda _target: {
            "container": "mkv",
            "video": {"codec": "hevc", "width": 1920, "height": 1080, "fps": 23.98},
            "durationSeconds": 1440.0,
            "overallBitrate": 2_900_000,
            "audioTracks": [{"index": 0, "codec": "aac", "channels": 2, "srclang": "ja"}],
            "embeddedSubtitles": [
                {"streamIndex": 2, "srclang": "fr", "label": "Français", "codec": "subrip"}
            ],
        },
    )

    with TestClient(_make_app()) as client:
        res = client.get("/api/media/info/task-info-saf-1")
        assert res.status_code == 200
        info = res.json()
        assert info["fileName"] == "Frieren - Episode 01 [VOSTFR].mkv"
        assert info["location"] == "primary:Anime/Frieren/Frieren - Episode 01 [VOSTFR].mkv"
        assert info["sizeBytes"] == 524_288_000
        assert info["createdAt"].startswith("2025-01-01T00:00:00")
        assert info["resolution"] == "1920×1080"
        assert info["videoCodec"] == "HEVC (H.265)"
        assert info["audioCodec"] == "AAC"
        assert info["container"] == "MKV"
        assert info["durationSeconds"] == 1440.0
