import asyncio
import json
from unittest.mock import AsyncMock

import pytest

from animelab.models.anime import AnimeDetail, AnimeResult
from animelab.models.download_task import DownloadStatus, DownloadTask
from animelab.routers.startup import Preferences
from animelab.services.app import preferences as app_preferences
from animelab.services.downloads.manager import DownloadManagerService
from animelab.services.extensions.android import AndroidAPKSource


def _make_task(tid: str, anime: str, ep: int, status: DownloadStatus, source: str = "franime") -> DownloadTask:
    return DownloadTask(
        id=tid,
        animeName=anime,
        episodeNumber=ep,
        fileName=f"{anime} - Ep {ep}.mp4",
        downloadPageUrl=f"https://example.test/{anime}/{ep}",
        source=source,
        status=status,
    )


def test_queue_reordering_only_affects_queued_tasks():
    mgr = DownloadManagerService()
    mgr.scheduler.closing = True  # avoid spawning real download workers
    mgr.broadcast_update = lambda task: None  # type: ignore[method-assign]

    tasks = [
        _make_task("active-1", "Dark Machine", 11, DownloadStatus.DOWNLOADING, "franime"),
        _make_task("q-dm-10", "Dark Machine", 10, DownloadStatus.PENDING, "franime"),
        _make_task("q-ch-24", "Chitose", 24, DownloadStatus.PENDING, "franime"),
        _make_task("q-ch-23", "Chitose", 23, DownloadStatus.PENDING, "franime"),
        _make_task("q-bc-12", "Black Clover", 12, DownloadStatus.PENDING, "anipm"),
    ]
    for t in tasks:
        mgr.tasks[t.id] = t
        mgr.task_order.append(t.id)

    # Moving an active task must be a no-op
    assert mgr.move_task_to_top("active-1") is False
    assert mgr.move_task_to_bottom("active-1") is False
    assert mgr.task_order[0] == "active-1"

    # Moving a series to top puts all its queued episodes right after active-1
    moved = mgr.move_series_to_top("Chitose", source="franime")
    assert moved == ["q-ch-24", "q-ch-23"]
    assert mgr.task_order == ["active-1", "q-ch-24", "q-ch-23", "q-dm-10", "q-bc-12"]

    # Moving a single queued task to bottom
    assert mgr.move_task_to_bottom("q-ch-24") is True
    assert mgr.task_order == ["active-1", "q-ch-23", "q-dm-10", "q-bc-12", "q-ch-24"]

    # Moving series to bottom moves all queued episodes of Chitose to end
    moved_bottom = mgr.move_series_to_bottom("Chitose")
    assert moved_bottom == ["q-ch-23", "q-ch-24"]
    assert mgr.task_order == ["active-1", "q-dm-10", "q-bc-12", "q-ch-23", "q-ch-24"]

    # Moving source group 'anipm' up ahead of 'franime' queued tasks
    assert mgr.move_source_group("anipm", "up") is True
    assert mgr.task_order[0] == "active-1"
    assert mgr.task_order[1] == "q-bc-12"


def test_anikku_palette_and_long_press_preference_accepted():
    prefs = Preferences(palette="anikku", longPressLibrary=False)
    assert prefs.palette == "anikku"
    assert prefs.longPressLibrary is False
    assert "longPressLibrary" in app_preferences.DEFAULTS
    assert app_preferences.DEFAULTS["longPressLibrary"] is True


def test_android_apk_source_decodes_related_anime_and_seasons():
    pkg = {"pkg": "fr.franime"}
    meta = {
        "id": "12345",
        "name": "FRAnime",
        "lang": "fr",
        "baseUrl": "https://franime.fr",
        "supportsLatest": True,
        "supportsRelatedAnime": True,
    }
    src = AndroidAPKSource(pkg, meta)

    async def fake_call(operation, payload=None):
        if operation == "detail":
            if (payload or {}).get("url") == "/s1":
                return {
                    "anime": {"url": "/s1", "title": "Chitose S1", "thumbnail_url": "https://img/s1.jpg"},
                    "episodes": [{"url": "/s1/ep1", "name": "Ep 1", "episode_number": 1}],
                }
            return {
                "anime": {
                    "url": "/chitose",
                    "title": "Chitose Is in the Ramune Bottle",
                    "thumbnail_url": "https://img/c.jpg",
                    "fetch_type": "SEASONS",
                },
                "episodes": [],
                "seasons": [
                    {"url": "/s1", "title": "Chitose S1", "thumbnail_url": "https://img/s1.jpg", "season_number": 1},
                ],
            }
        if operation == "related":
            return [
                {
                    "name": "Suggestions",
                    "animes": [
                        {"url": "/grand-blue", "title": "Grand Blue Dreaming", "thumbnail_url": "https://img/gb.jpg"},
                        {"url": "/conan", "title": "Detective Conan", "thumbnail_url": "https://img/dc.jpg"},
                    ],
                }
            ]
        return {}

    src.call = AsyncMock(side_effect=fake_call)  # type: ignore[method-assign]
    detail = asyncio.run(src.get_anime_detail("https://franime.fr/chitose"))
    assert isinstance(detail, AnimeDetail)
    assert len(detail.relatedSeasons) == 1
    assert detail.relatedSeasons[0].title == "Chitose S1"
    assert len(detail.relatedAnime) == 2
    assert {a.title for a in detail.relatedAnime} == {"Grand Blue Dreaming", "Detective Conan"}
    assert all(isinstance(a, AnimeResult) for a in detail.relatedAnime)
