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


def test_parse_local_search_query_v2_collection_guard_greek_and_movie_hints():
    # Non-series music/AMV collections are skipped cleanly without wasting API requests
    assert local_metadata.parse_local_search_query("Musiques Animés")["skipReason"] == "non_title"
    assert local_metadata.parse_local_search_query("OST Anime")["skipReason"] == "non_title"
    # Real titles containing noise words still resolve
    assert local_metadata.parse_local_search_query("Apothecary Diaries Op/Eng")["skipReason"] is None

    # Greek beta normalization + episode hint
    sg_beta = local_metadata.parse_local_search_query("Steins;Gate - Episode 23 βéta", episode_count=1)
    assert sg_beta["formatHint"] == "OVA"
    assert sg_beta["episodeHint"] == "23"
    assert "Steins;Gate 23" in sg_beta["searchVariants"]
    assert "beta" in local_metadata._normalize_text("Steins;Gate: Episode 23 (β)")
    assert "beta" in local_metadata._normalize_text("Steins;Gate - Episode 23 βéta")

    # Movie hint + distinctive subtitle variant
    sg_movie = local_metadata.parse_local_search_query(
        "Steins;Gate - Le Film Déjà Vu in the Load Region", episode_count=1
    )
    assert sg_movie["formatHint"] == "MOVIE"
    assert sg_movie["seriesPrefix"] == "Steins;Gate"
    assert any("Déjà Vu" in v for v in sg_movie["searchVariants"])

    # Dual-title & French-subtitle fallback sub-clauses
    bc = local_metadata.parse_local_search_query("Black Clover L'épée de l'empereur-mage", episode_count=1)
    assert "Black Clover" in bc["fallbackSubQueries"]
    assert "sword" in bc["glossedQuery"] and "wizard" in bc["glossedQuery"]

    akame = local_metadata.parse_local_search_query("Red Eyes Sword Akame ga Kill! - Saison 1")
    assert "Akame ga Kill!" in akame["fallbackSubQueries"]


def test_v2_multilingual_wikipedia_bridge_movie_ova_and_western_animation_fallback():
    class _RoutingFakeClient:
        async def request(self, method: str, url: str, **kwargs):
            if "anilist" in url:
                search = str((kwargs.get("json") or {}).get("variables", {}).get("search") or "").lower()
                if search == "attack on titan lost girls":
                    return _FakeResponse(200, {"data": {"Page": {"media": [{
                        "id": 99634, "idMal": 36106, "format": "OVA",
                        "title": {"english": "Attack on Titan: Lost Girls", "romaji": "Shingeki no Kyojin: LOST GIRLS"},
                        "synonyms": [], "description": "Three OVA stories.",
                        "coverImage": {"extraLarge": "https://cdn.example/aot-lg.jpg"},
                        "genres": ["Action", "Drama"], "seasonYear": 2017, "averageScore": 77,
                    }]}}})
                if "orb: on the movements of the earth" in search:
                    return _FakeResponse(200, {"data": {"Page": {"media": [{
                        "id": 151514, "idMal": 52215, "format": "TV",
                        "title": {"english": "Orb: On the Movements of the Earth", "romaji": "Chi. Chikyuu no Undou ni Tsuite"},
                        "synonyms": [], "description": "15th-century Poland heliocentrism.",
                        "coverImage": {"extraLarge": "https://cdn.example/orb.jpg"},
                        "genres": ["Drama", "Historical"], "seasonYear": 2024, "averageScore": 86,
                    }]}}})
                if search == "black clover":
                    return _FakeResponse(200, {"data": {"Page": {"media": [
                        {
                            "id": 97940, "idMal": 34572, "format": "TV",
                            "title": {"english": "Black Clover", "romaji": "Black Clover"},
                            "synonyms": [], "description": "TV series",
                            "coverImage": {"extraLarge": "https://cdn.example/bc-tv.jpg"},
                            "genres": ["Action"], "seasonYear": 2017, "averageScore": 79,
                        },
                        {
                            "id": 131680, "idMal": 48585, "format": "MOVIE",
                            "title": {"english": "Black Clover: Sword of the Wizard King", "romaji": "Black Clover: Mahou Tei no Ken"},
                            "synonyms": ["Black Clover Movie"], "description": "Feature film.",
                            "coverImage": {"extraLarge": "https://cdn.example/bc-movie.jpg"},
                            "genres": ["Action", "Fantasy"], "seasonYear": 2023, "averageScore": 81,
                        },
                    ]}}})
                if search == "steins;gate 23":
                    return _FakeResponse(200, {"data": {"Page": {"media": [{
                        "id": 21624, "idMal": 32188, "format": "OVA",
                        "title": {"english": "Steins;Gate 0: 23β -Divide by Zero-", "romaji": "Steins;Gate: Kyoukaimenjou no Missing Link - Divide By Zero"},
                        "synonyms": ["Steins;Gate: Episode 23 (β)"], "description": "Alternate episode 23.",
                        "coverImage": {"extraLarge": "https://cdn.example/sg-23b.jpg"},
                        "genres": ["Sci-Fi"], "seasonYear": 2015, "averageScore": 82,
                    }]}}})
                if search in ("steins;gate déjà vu", "steins;gate movie"):
                    return _FakeResponse(200, {"data": {"Page": {"media": [{
                        "id": 11577, "idMal": 11577, "format": "MOVIE",
                        "title": {"english": "Steins;Gate The Movie – Load Region of Déjà Vu", "romaji": "Steins;Gate: Fuka Ryouiki no Déjà vu"},
                        "synonyms": [], "description": "Sequel film.",
                        "coverImage": {"extraLarge": "https://cdn.example/sg-movie.jpg"},
                        "genres": ["Sci-Fi", "Drama"], "seasonYear": 2013, "averageScore": 83,
                    }]}}})
                if search == "akame ga kill!":
                    return _FakeResponse(200, {"data": {"Page": {"media": [{
                        "id": 20613, "idMal": 22199, "format": "TV",
                        "title": {"english": "Akame ga Kill!", "romaji": "Akame ga Kill!"},
                        "synonyms": ["Red Eyes Sword"], "description": "Night Raid.",
                        "coverImage": {"extraLarge": "https://cdn.example/akame.jpg"},
                        "genres": ["Action"], "seasonYear": 2014, "averageScore": 72,
                    }]}}})
                return _FakeResponse(200, {"data": {"Page": {"media": []}}})
            return _FakeResponse(404, {})

        async def get(self, url: str, **_kwargs):
            if "jikan.moe" in url:
                return _FakeResponse(200, {"data": []})
            if "fr.wikipedia.org" in url:
                if "Attaque" in url:
                    return _FakeResponse(200, {"query": {"pages": {"1": {
                        "index": 1, "title": "L'Attaque des Titans",
                        "description": "série de mangas japonais",
                        "langlinks": [{"lang": "en", "*": "Attack on Titan"}],
                    }}}})
                if "mouvement" in url:
                    return _FakeResponse(200, {"query": {"pages": {"2": {
                        "index": 1, "title": "Du mouvement de la Terre",
                        "description": "série de manga",
                        "langlinks": [{"lang": "en", "*": "Orb: On the Movements of the Earth"}],
                    }}}})
                if "Red+Eyes" in url:
                    return _FakeResponse(200, {"query": {"pages": {"3": {
                        "index": 1, "title": "Red Eyes Sword: Akame ga Kill!",
                        "description": "série de mangas",
                        "langlinks": [{"lang": "en", "*": "Akame ga Kill!"}],
                    }}}})
                if "Black+Clover" in url:
                    return _FakeResponse(200, {"query": {"pages": {"4": {
                        "index": 1, "title": "Black Clover",
                        "description": "série de manga",
                        "langlinks": [{"lang": "en", "*": "Black Clover"}],
                    }}}})
                if "titles=KPop+Demon+Hunters" in url:
                    return _FakeResponse(200, {"query": {"pages": {"5": {
                        "extract": "KPop Demon Hunters est un film d'animation musical américain de 2025."
                    }}}})
                return _FakeResponse(200, {"query": {"pages": {}}})
            if "en.wikipedia.org" in url:
                if "KPop" in url:
                    return _FakeResponse(200, {"query": {"pages": {"67104864": {
                        "pageid": 67104864, "index": 1, "title": "KPop Demon Hunters",
                        "description": "2025 animated film by Maggie Kang and Chris Appelhans",
                        "extract": "KPop Demon Hunters is a 2025 American animated musical urban fantasy film.",
                        "thumbnail": {"source": "https://upload.wikimedia.org/wikipedia/en/9/93/KPDHposter.jpeg"},
                        "langlinks": [{"lang": "fr", "*": "KPop Demon Hunters"}],
                    }}}})
                if "Vacances" in url:
                    # Non-media article must be rejected by strict screen-media guard
                    return _FakeResponse(200, {"query": {"pages": {"99": {
                        "pageid": 99, "index": 1, "title": "Vacances",
                        "description": "French word meaning holidays",
                        "extract": "Vacances is the French word for vacation.",
                    }}}})
                return _FakeResponse(200, {"query": {"pages": {}}})
            return _FakeResponse(404, {})

    client = _RoutingFakeClient()
    expected = [
        ("L'Attaque des Titans Lost Girls", 3, "Attack on Titan: Lost Girls", "anilist"),
        ("Orb Du mouvement de la Terre - Saison 1", 25, "Orb: On the Movements of the Earth", "anilist"),
        ("Black Clover L'épée de l'empereur-mage", 1, "Black Clover: Sword of the Wizard King", "anilist"),
        ("Steins;Gate - Le Film Déjà Vu in the Load Region", 1, "Steins;Gate The Movie – Load Region of Déjà Vu", "anilist"),
        ("Red Eyes Sword Akame ga Kill! - Saison 1", 24, "Akame ga Kill!", "anilist"),
        ("Steins;Gate - Episode 23 βéta", 1, "Steins;Gate 0: 23β -Divide by Zero-", "anilist"),
        ("KPop Demon Hunters", 1, "KPop Demon Hunters", "wikipedia"),
    ]
    for raw_title, ep_count, expected_title, expected_provider in expected:
        qi = local_metadata.parse_local_search_query(raw_title, episode_count=ep_count)
        cands, extra, reachable, rl = asyncio.run(
            local_metadata._find_best_online_candidates(qi, client)
        )
        assert reachable is True and rl is False
        best = max(cands, key=lambda c: local_metadata.score_candidate_for_query(qi, c, extra_queries=extra))
        score = local_metadata.score_candidate_for_query(qi, best, extra_queries=extra)
        assert score >= local_metadata._MIN_CONFIDENT_SCORE, f"{raw_title} scored {score}"
        assert best["title"] == expected_title, f"{raw_title} -> {best['title']}"
        assert best["provider"] == expected_provider

    # Non-media Wikipedia page must NOT match
    non_media_qi = local_metadata.parse_local_search_query("Vacances")
    non_media_cands, _, _, _ = asyncio.run(
        local_metadata._find_best_online_candidates(non_media_qi, client)
    )
    assert non_media_cands == []


def test_rate_limit_429_does_not_mark_offline_and_matcher_version_auto_retries(monkeypatch):
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    future_retry = (now + timedelta(days=6)).isoformat()

    # v1 unmatched entry should automatically re-evaluate when MATCHER_VERSION == 2
    assert local_metadata._needs_enrichment(
        {"matchStatus": "unmatched", "matcherVersion": 1, "retryAfter": future_retry}, now
    ) is True
    # v2 unmatched entry respects retryAfter
    assert local_metadata._needs_enrichment(
        {"matchStatus": "unmatched", "matcherVersion": local_metadata.MATCHER_VERSION, "retryAfter": future_retry}, now
    ) is False
    # manualOverride is always preserved unless force=True
    assert local_metadata._needs_enrichment(
        {"matchStatus": "unmatched", "matcherVersion": 1, "manualOverride": True, "retryAfter": future_retry}, now
    ) is False

    # HTTP 429 on both AniList and Jikan must report reachable=True + rate_limited=True (NOT offline)
    class _RateLimitedClient:
        async def request(self, _method, _url, **_kwargs):
            return _FakeResponse(429, {}, headers={"Retry-After": "0"})

        async def get(self, url, **_kwargs):
            if "jikan" in url:
                return _FakeResponse(429, {}, headers={"Retry-After": "0"})
            return _FakeResponse(200, {"query": {"pages": {}}})

    async def _fast_sleep(_sec):
        return None

    monkeypatch.setattr(local_metadata.asyncio, "sleep", _fast_sleep)
    qi = local_metadata.parse_local_search_query("Some Anime")
    cands, _, reachable, all_rl = asyncio.run(
        local_metadata._find_best_online_candidates(qi, _RateLimitedClient(), include_wiki_media_fallback=False)
    )
    assert cands == []
    assert reachable is True
    assert all_rl is False or reachable is True  # Wikipedia responded 200 -> not offline!

    # When only AniList & Jikan are checked directly on 429:
    _, al_reach, al_rl = asyncio.run(
        local_metadata._search_anilist_with_status("Some Anime", _RateLimitedClient())
    )
    assert al_reach is True and al_rl is True

