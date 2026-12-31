from __future__ import annotations

import json
from types import SimpleNamespace

import animelab.routers.media as media_router


def test_persistent_media_probe_cache_survives_memory_reset_and_invalidates_on_change(
    tmp_path, monkeypatch
):
    video = tmp_path / "episode01.mkv"
    video.write_bytes(b"fake-mkv-payload-v1")
    cache_file = tmp_path / "media_probes_v1.json"

    monkeypatch.setattr(media_router, "_LOCAL_TRACKS_DISK_FILE", cache_file)
    media_router._LOCAL_TRACKS_CACHE.clear()
    monkeypatch.setattr(media_router, "_LOCAL_TRACKS_DISK_LOADED", False)

    calls = []

    def fake_which(name: str):
        return "/usr/bin/ffprobe" if name == "ffprobe" else None

    def fake_run(cmd, **_kwargs):
        calls.append(cmd)
        payload = {
            "format": {"format_name": "matroska,webm"},
            "streams": [
                {
                    "index": 1,
                    "codec_type": "audio",
                    "codec_name": "aac",
                    "channels": 2,
                    "tags": {"language": "jpn", "title": "Japanese"},
                    "disposition": {"default": 1},
                },
                {
                    "index": 2,
                    "codec_type": "subtitle",
                    "codec_name": "subrip",
                    "tags": {"language": "fre", "title": "Français"},
                    "disposition": {"default": 1},
                },
            ],
            "chapters": [
                {"start_time": "89.500", "end_time": "179.500", "tags": {"title": "Opening"}},
                {"start_time": "1310.0", "end_time": "1400.0", "tags": {"title": "Ending"}},
            ],
        }
        return SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")

    monkeypatch.setattr(media_router.media_tools, "which", fake_which)
    monkeypatch.setattr(media_router.media_tools, "run", fake_run)

    first = media_router._probe_local_media_tracks(video)
    assert len(calls) == 1
    assert "-show_chapters" in calls[0]
    assert first["container"] == "mkv"
    assert len(first["audioTracks"]) == 1
    assert len(first["embeddedSubtitles"]) == 1
    assert first["chapters"] == [
        {"startSeconds": 89.5, "endSeconds": 179.5, "title": "Opening", "kind": "intro"},
        {"startSeconds": 1310.0, "endSeconds": 1400.0, "title": "Ending", "kind": "outro"},
    ]
    assert cache_file.is_file()

    # Simulate cold process restart by wiping in-memory cache and disk-loaded flag.
    media_router._LOCAL_TRACKS_CACHE.clear()
    monkeypatch.setattr(media_router, "_LOCAL_TRACKS_DISK_LOADED", False)

    second = media_router._probe_local_media_tracks(video)
    assert len(calls) == 1, "Expected persistent disk probe cache hit without spawning ffprobe"
    assert second == first

    # Modify file size -> cache key must invalidate and trigger a fresh ffprobe call.
    video.write_bytes(b"fake-mkv-payload-v2-modified-length")
    third = media_router._probe_local_media_tracks(video)
    assert len(calls) == 2
    assert third["chapters"][0]["title"] == "Opening"
    assert third["chapters"][0]["kind"] == "intro"


def test_classify_and_annotate_media_chapters():
    assert media_router._classify_media_chapter("OP") == "intro"
    assert media_router._classify_media_chapter("OP 1 - Theme") == "intro"
    assert media_router._classify_media_chapter("Opening") == "intro"
    assert media_router._classify_media_chapter("Générique de début") == "intro"
    assert media_router._classify_media_chapter("ED") == "outro"
    assert media_router._classify_media_chapter("Ending Credits") == "outro"
    assert media_router._classify_media_chapter("Générique de fin") == "outro"
    assert media_router._classify_media_chapter("Recap") == "recap"
    assert media_router._classify_media_chapter("Résumé") == "recap"
    assert media_router._classify_media_chapter("Next Episode Preview") == "preview"
    assert media_router._classify_media_chapter("Part A") == "chapter"
    assert media_router._classify_media_chapter("") == "chapter"

    # Legacy cached entries without "kind" are automatically enriched.
    annotated = media_router._annotate_media_chapters([
        {"startSeconds": 0, "endSeconds": 90, "title": "OP"},
        {"startSeconds": 90, "endSeconds": 1200, "title": "Episode"},
        {"startSeconds": 1200, "endSeconds": 1290, "title": "ED"},
        {"startSeconds": 50, "endSeconds": 40, "title": "Invalid"},
    ])
    assert annotated == [
        {"startSeconds": 0.0, "endSeconds": 90.0, "title": "OP", "kind": "intro"},
        {"startSeconds": 90.0, "endSeconds": 1200.0, "title": "Episode", "kind": "chapter"},
        {"startSeconds": 1200.0, "endSeconds": 1290.0, "title": "ED", "kind": "outro"},
    ]
