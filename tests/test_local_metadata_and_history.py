"""Tests for hybrid local metadata enrichment, disk cover caching, directory browsing, and history autoplay fields."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from animelab.desktop import linux_gtk_window, window
from animelab.services.library import local_metadata, local_scanner


class _FakeResponse:
    def __init__(self, status_code: int, payload=None, content: bytes = b"", headers=None):
        self.status_code = status_code
        self._payload = payload
        self.content = content
        self.headers = headers or {}

    def json(self):
        return self._payload


class _FakeAsyncClient:
    def __init__(self, *, anilist_resp=None, jikan_resp=None, image_resp=None, raise_network=False):
        self.anilist_resp = anilist_resp
        self.jikan_resp = jikan_resp
        self.image_resp = image_resp
        self.raise_network = raise_network
        self.calls: list[tuple[str, str]] = []

    async def request(self, method: str, url: str, **_kwargs):
        self.calls.append((method, url))
        if self.raise_network:
            raise OSError("Network unreachable")
        if "anilist" in url:
            return self.anilist_resp or _FakeResponse(200, {"data": {"Page": {"media": []}}})
        return _FakeResponse(404, {})

    async def get(self, url: str, **_kwargs):
        self.calls.append(("GET", url))
        if self.raise_network:
            raise OSError("Network unreachable")
        if "jikan" in url:
            return self.jikan_resp or _FakeResponse(200, {"data": []})
        if self.image_resp is not None:
            return self.image_resp
        return _FakeResponse(404, {})


def test_parse_local_search_query_handles_seasons_noise_typos_and_numeric_junk():
    fn = local_metadata.parse_local_search_query("Fool Night - Saison 1")
    assert fn["query"] == "Fool Night"
    assert fn["season"] == 1
    assert fn["skipReason"] is None

    clannad = local_metadata.parse_local_search_query("Clannad - Saison 2 After Story")
    assert clannad["season"] == 2
    assert "Clannad" in clannad["query"]
    assert "After Story" in clannad["query"]

    apothecary = local_metadata.parse_local_search_query("Apothecary Diaries Op/Eng")
    assert apothecary["query"] == "Apothecary Diaries"

    junk = local_metadata.parse_local_search_query("2 5449398030639867866")
    assert junk["skipReason"] == "non_title"
    assert junk["query"] == ""


def test_fuzzy_similarity_matches_minor_typos_and_rejects_unrelated_titles():
    q_typo = local_metadata.parse_local_search_query("Bersek")
    berserk = {"title": "Berserk", "titles": ["Berserk", "Kenpuu Denki Berserk"]}
    unrelated = {"title": "Naruto Shippuden", "titles": ["Naruto Shippuden"]}

    assert local_metadata.score_candidate_for_query(q_typo, berserk) >= 0.85
    assert local_metadata.score_candidate_for_query(q_typo, unrelated) < 0.45

    q_s2 = local_metadata.parse_local_search_query("Food Wars! Shokugeki no Soma - Saison 2")
    s1 = {"title": "Food Wars! Shokugeki no Soma", "titles": ["Shokugeki no Souma"]}
    s2 = {
        "title": "Food Wars! The Second Plate",
        "titles": ["Shokugeki no Souma: Ni no Sara", "Food Wars! Season 2"],
    }
    assert local_metadata.score_candidate_for_query(q_s2, s2) >= local_metadata.score_candidate_for_query(q_s2, s1)


def test_local_folder_poster_discovery_and_metadata_enrichment_cascade(tmp_path, monkeypatch):
    # Isolate SQLite + disk caches in tmp_path
    from animelab.db import database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.sqlite3", raising=False)
    monkeypatch.setattr(local_metadata, "LOCAL_THUMBS_DIR", tmp_path / "thumbs")

    # Create two local series:
    # 1) "Grand Blue" (no local poster -> should match AniList online & cache cover)
    # 2) "Fate Zero" with a local poster.jpg (100% offline cover priority!)
    root = tmp_path / "MyAnime"
    gb_dir = root / "Grand Blue"
    gb_dir.mkdir(parents=True)
    (gb_dir / "Grand Blue - 01.mkv").write_bytes(b"\x00" * 2048)

    fz_dir = root / "Fate Zero"
    fz_dir.mkdir(parents=True)
    (fz_dir / "01.mp4").write_bytes(b"\x00" * 2048)
    (fz_dir / "poster.jpg").write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 128)

    # Mock preference store & sqlite favorites updates cleanly in memory
    prefs: dict[str, object] = {}
    monkeypatch.setattr(local_scanner, "_read_pref_json", lambda k, d=None: prefs.get(k, d))
    monkeypatch.setattr(local_scanner, "_write_pref_json", lambda k, v: prefs.__setitem__(k, v))

    # Minimal in-memory SQLite connection stub for favorites/watch_progress
    import sqlite3

    mem_db = tmp_path / "favs.sqlite3"
    init_conn = sqlite3.connect(mem_db)
    init_conn.execute(
        "CREATE TABLE favorites (id INTEGER PRIMARY KEY, url TEXT UNIQUE, title TEXT, imageUrl TEXT, source TEXT, lastKnownEpisode INTEGER, autoDownload INTEGER, addedAt TEXT)"
    )
    init_conn.execute(
        "CREATE TABLE watch_progress (animeUrl TEXT, episodeNumber INTEGER, watched INTEGER)"
    )
    init_conn.commit()
    init_conn.close()

    from contextlib import contextmanager

    @contextmanager
    def _fake_conn():
        c = sqlite3.connect(mem_db)
        c.row_factory = sqlite3.Row
        try:
            yield c
            c.commit()
        finally:
            c.close()

    monkeypatch.setattr(local_scanner, "sqlite_connection", _fake_conn)
    monkeypatch.setattr(local_metadata, "sqlite_connection", _fake_conn)

    res = local_scanner.add_watch_folder(str(root))
    assert res["scan"]["seriesCount"] == 2

    series_map = prefs[local_scanner.SCAN_INDEX_PREF_KEY]["series"]
    gb_url = next(u for u, s in series_map.items() if s["rawTitle"] == "Grand Blue")
    fz_url = next(u for u, s in series_map.items() if s["rawTitle"] == "Fate Zero")

    # Local poster.jpg should be discovered immediately even without internet!
    fz_detail = local_scanner.get_local_series_detail(fz_url)
    assert fz_detail is not None
    assert fz_detail["anime"]["imageUrl"].startswith("/api/media/local-cover/")
    resolved_poster = local_metadata.resolve_local_cover_file(local_metadata.series_cover_hash(fz_url))
    assert resolved_poster == (fz_dir / "poster.jpg").resolve()

    # Offline lookup for Grand Blue -> stays pending with empty cover (UI shows generic cover)
    offline_client = _FakeAsyncClient(raise_network=True)
    offline_meta = asyncio.run(local_metadata.enrich_single_local_series(gb_url, client=offline_client))
    assert offline_meta["matchStatus"] == "pending"
    assert offline_meta["coverUrl"] == ""

    # Online lookup for Grand Blue -> matches AniList, pins cover, populates detail & favorites
    pinned_urls: list[str] = []

    async def _fake_pin(url: str, _client):
        pinned_urls.append(url)
        return True

    monkeypatch.setattr(local_metadata, "pin_remote_cover_to_disk", _fake_pin)
    online_client = _FakeAsyncClient(
        anilist_resp=_FakeResponse(
            200,
            {
                "data": {
                    "Page": {
                        "media": [
                            {
                                "id": 100922,
                                "idMal": 37105,
                                "title": {"romaji": "Grand Blue", "english": "Grand Blue Dreaming"},
                                "synonyms": [],
                                "description": "Iori Kitahara moves to a coastal town.<br>Comedy diving!",
                                "coverImage": {"extraLarge": "https://cdn.example/gb.jpg"},
                                "bannerImage": "https://cdn.example/gb-banner.jpg",
                                "genres": ["Comedy", "Slice of Life"],
                                "seasonYear": 2018,
                                "averageScore": 84,
                                "status": "FINISHED",
                            }
                        ]
                    }
                }
            },
        )
    )
    matched = asyncio.run(local_metadata.enrich_single_local_series(gb_url, client=online_client))
    assert matched["matchStatus"] == "matched"
    assert matched["canonicalTitle"] == "Grand Blue Dreaming"
    assert "Comedy diving!" in matched["synopsis"]
    assert "<br>" not in matched["synopsis"]
    assert pinned_urls == ["https://cdn.example/gb.jpg"]

    # Re-scanning watch folders must preserve enriched title and cover!
    local_scanner.scan_watch_folders()
    gb_detail = local_scanner.get_local_series_detail(gb_url)
    assert gb_detail is not None
    assert gb_detail["anime"]["title"] == "Grand Blue Dreaming"
    assert gb_detail["anime"]["originalTitle"] == "Grand Blue"
    assert gb_detail["anime"]["imageUrl"] == "https://cdn.example/gb.jpg"
    assert gb_detail["anime"]["genres"] == ["Comedy", "Slice of Life"]

    # Manual reset reverts to folder name + empty cover + prevents auto-overwrite
    reset_meta = asyncio.run(local_metadata.apply_manual_local_metadata(gb_url, action="reset"))
    assert reset_meta["matchStatus"] == "disabled"
    assert reset_meta["manualOverride"] is True
    gb_after_reset = local_scanner.get_local_series_detail(gb_url)
    assert gb_after_reset["anime"]["title"] == "Grand Blue"
    assert gb_after_reset["anime"]["imageUrl"] == ""


def test_browse_local_directories_and_desktop_folder_bridge(tmp_path):
    sub_a = tmp_path / "AnimeA"
    sub_b = tmp_path / ".hidden"
    sub_a.mkdir()
    sub_b.mkdir()
    (tmp_path / "file.txt").write_text("x", encoding="utf-8")

    browsed = local_scanner.browse_local_directories(str(tmp_path))
    assert browsed["currentPath"] == str(tmp_path.resolve())
    assert [d["name"] for d in browsed["directories"]] == ["AnimeA"]

    with pytest.raises(ValueError):
        local_scanner.browse_local_directories("../etc")

    script = linux_gtk_window.build_bridge_script("http://127.0.0.1:8080")
    assert "choose_local_folder" in script

    bridge = window.DesktopBridge("http://127.0.0.1:8080/spa/")
    bridge.choose_download_directory = lambda: "/media/anime"  # type: ignore[method-assign]
    assert bridge.choose_local_folder() == "/media/anime"
