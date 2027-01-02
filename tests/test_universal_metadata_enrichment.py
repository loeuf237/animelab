"""Unit & integration tests for universal multilingual series & episode metadata enrichment."""

from __future__ import annotations

import asyncio
import sqlite3
from contextlib import contextmanager

import pytest

from animelab.services.metadata import episodes, locales, service, store


class _FakeResponse:
    def __init__(self, status_code: int, payload=None):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


def _setup_isolated_store(tmp_path, monkeypatch):
    db_file = tmp_path / "metadata_test.sqlite3"

    @contextmanager
    def _conn():
        c = sqlite3.connect(db_file)
        c.row_factory = sqlite3.Row
        try:
            yield c
            c.commit()
        finally:
            c.close()

    monkeypatch.setattr(store, "sqlite_connection", _conn)
    return db_file


def test_10_language_locale_mapping():
    expected = {
        "fr": ("fr-FR", "fr", "fr"),
        "en": ("en-US", "en", "en"),
        "es": ("es-ES", "es", "es"),
        "de": ("de-DE", "de", "de"),
        "it": ("it-IT", "it", "it"),
        "pt-BR": ("pt-BR", "pt", "pt"),
        "ja": ("ja-JP", "ja", "ja"),
        "ru": ("ru-RU", "ru", "ru"),
        "ar": ("ar-SA", "ar", "ar"),
        "zh-Hans": ("zh-CN", "zh", "zh-Hans"),
    }
    for code, (tmdb_loc, wiki_lang, az_first) in expected.items():
        assert locales.normalize_metadata_locale(code) == code
        assert locales.tmdb_locale_for(code) == tmdb_loc
        assert locales.wikipedia_lang_for(code) == wiki_lang
        assert locales.anizip_title_keys_for(code)[0] == az_first
        assert locales.wikipedia_episode_list_query(code, "Test")


def test_wikipedia_episode_template_parser_filters_chapter_stubs():
    wt = """
    {{Épisode anime
     |NumeroEpisode = 01
     |TitreFrançais = Mort aux ténèbres
     |DateSortie = {{date|6 juillet 2014|en animation asiatique}}
     |CourtResume = [Chapitre 1]
    }}
    {{Épisode anime
     |NumeroEpisode = 02
     |TitreFrançais = Mort au pouvoir
     |DateSortie = {{date|13 juillet 2014}}
     |CourtResume = Tatsumi découvre le repaire secret du Night Raid et rencontre ses membres dans la capitale impériale.
    }}
    """
    parsed = episodes.parse_wikipedia_episode_wikitext(wt, locale="fr")
    assert parsed[1]["title"] == "Mort aux ténèbres"
    assert parsed[1]["synopsis"] == ""  # "[Chapitre 1]" stub rejected
    assert parsed[2]["title"] == "Mort au pouvoir"
    assert "Night Raid" in parsed[2]["synopsis"]
    assert parsed[2]["synopsisLocale"] == "fr"


def test_merge_episode_metadata_handles_relative_absolute_duplicates_and_non_destructive_rules():
    cached = episodes.serialize_episode_maps(
        by_rel={
            1: {
                "episodeNumber": 1,
                "title": "Mort aux ténèbres",
                "synopsis": "Tatsumi arrive dans la capitale impériale pour sauver son village.",
                "thumbnailUrl": "https://artworks.thetvdb.com/banners/ep1.jpg",
                "releaseDate": "2014-07-07",
                "duration": 25,
            },
            2: {
                "episodeNumber": 2,
                "title": "Mort au pouvoir",
                "synopsis": "Tatsumi rejoint le Night Raid.",
                "thumbnailUrl": "https://artworks.thetvdb.com/banners/ep2.jpg",
                "releaseDate": "2014-07-14",
                "duration": 24,
            },
        },
        by_abs={
            26: {
                "episodeNumber": 1,
                "absoluteEpisodeNumber": 26,
                "title": "Beast Titan",
                "synopsis": "A mysterious Titan appears near Wall Rose.",
                "thumbnailUrl": "https://artworks.thetvdb.com/banners/ep26.jpg",
                "releaseDate": "2017-04-01",
                "duration": 24,
            }
        },
    )

    # Duplicate VF + VOSTFR rows for Episode 1, custom source title on Episode 2
    ep_rows = [
        {"number": 1, "title": "Episode 1", "version": "VOSTFR", "thumbnailUrl": "https://cdn/poster.jpg"},
        {"number": 1, "title": "Épisode 1", "version": "VF", "thumbnailUrl": ""},
        {"number": 2, "title": "Custom Director Cut", "version": "VOSTFR", "synopsis": ""},
    ]
    changed = episodes.merge_episode_metadata_into_list(
        ep_rows, cached, series_cover_url="https://cdn/poster.jpg"
    )
    assert changed is True
    # Both VOSTFR and VF ep1 get enriched title, synopsis, still (replacing repeated poster), date & duration
    assert ep_rows[0]["title"] == "Mort aux ténèbres"
    assert ep_rows[0]["thumbnailUrl"] == "https://artworks.thetvdb.com/banners/ep1.jpg"
    assert ep_rows[0]["duration"] == 25
    assert ep_rows[1]["title"] == "Mort aux ténèbres"
    assert "capitale" in ep_rows[1]["synopsis"]
    # Non-destructive: custom source title on ep2 is preserved while missing synopsis/thumb are filled
    assert ep_rows[2]["title"] == "Custom Director Cut"
    assert "Night Raid" in ep_rows[2]["synopsis"]

    # Absolute numbering source (e.g. Ep 26) resolves via absolute map automatically
    abs_rows = [{"number": 26, "title": "Episode 26"}]
    episodes.merge_episode_metadata_into_list(abs_rows, cached)
    assert abs_rows[0]["title"] == "Beast Titan"
    assert "Wall Rose" in abs_rows[0]["synopsis"]


def test_universal_enrichment_free_mode_tmdb_override_and_cross_source_cache(tmp_path, monkeypatch):
    _setup_isolated_store(tmp_path, monkeypatch)

    class _MockUniversalClient:
        def __init__(self):
            self.calls: list[str] = []

        async def request(self, method: str, url: str, **kwargs):
            self.calls.append(f"{method} {url}")
            if "anilist" in url:
                return _FakeResponse(200, {"data": {"Page": {"media": [{
                    "id": 20613,
                    "idMal": 22199,
                    "format": "TV",
                    "title": {"english": "Akame ga Kill!", "romaji": "Akame ga Kill!"},
                    "synonyms": ["Red Eyes Sword"],
                    "description": "Night Raid fights corruption in the Empire.",
                    "coverImage": {"extraLarge": "https://s4.anilist.co/akame.jpg"},
                    "bannerImage": "https://s4.anilist.co/akame-banner.jpg",
                    "genres": ["Action", "Fantasy"],
                    "seasonYear": 2014,
                    "averageScore": 72,
                    "status": "FINISHED",
                }]}}})
            return _FakeResponse(404, {})

        async def get(self, url: str, **_kwargs):
            self.calls.append(f"GET {url}")
            if "api.ani.zip/mappings" in url:
                return _FakeResponse(200, {
                    "mappings": {"anilist_id": 20613, "mal_id": 22199, "themoviedb_id": "61223", "kitsu_id": 8270},
                    "episodes": {
                        "1": {
                            "seasonNumber": 1,
                            "episodeNumber": 1,
                            "absoluteEpisodeNumber": 1,
                            "title": {"en": "Kill the Darkness", "fr": "Mort aux ténèbres", "es": "Matar la oscuridad"},
                            "overview": "Tatsumi heads for the capital to raise money for his village.",
                            "image": "https://artworks.thetvdb.com/banners/episodes/280329/4889060.jpg",
                            "airDate": "2014-07-07",
                            "runtime": 25,
                        }
                    },
                })
            if "api.themoviedb.org/3/tv/61223/season/1" in url and "language=fr-FR" in url:
                return _FakeResponse(200, {
                    "episodes": [{
                        "episode_number": 1,
                        "name": "Mort aux ténèbres",
                        "overview": "Tatsumi se rend dans la capitale impériale pour aider son village natal.",
                        "still_path": "/akame_ep1.jpg",
                        "air_date": "2014-07-07",
                        "runtime": 25,
                    }]
                })
            if "api.themoviedb.org/3/tv/61223?" in url and "language=fr-FR" in url:
                return _FakeResponse(200, {
                    "overview": "Synopsis officiel TMDB en français pour Akame ga Kill!",
                    "backdrop_path": "/akame_bg.jpg",
                })
            if "wikipedia.org" in url:
                return _FakeResponse(200, {"query": {"pages": {}, "search": []}})
            return _FakeResponse(404, {})

    # 1. Free mode (no TMDB key): Spanish user gets Spanish AniZip title + EN summary + 16:9 still
    client_es = _MockUniversalClient()
    res_es = asyncio.run(
        service.enrich_series_and_episodes(
            "https://seanime.example/akame",
            source="seanime:demo",
            raw_title="Akame ga Kill!",
            requested_lang="es",
            client=client_es,
        )
    )
    assert res_es["status"] == "ready"
    assert res_es["locale"] == "es"
    ep1_es = res_es["episodes"]["relative"]["1"]
    assert ep1_es["title"] == "Matar la oscuridad"
    assert "Tatsumi heads for the capital" in ep1_es["synopsis"]
    assert ep1_es["thumbnailUrl"].startswith("https://artworks.thetvdb.com/")
    assert ep1_es["duration"] == 25

    # 2. Configure optional TMDB key in Settings -> French user immediately gets native FR TMDB summary!
    saved_cfg = store.update_metadata_settings({"tmdbApiKey": "test_tmdb_key_9876", "antiSpoiler": True})
    assert saved_cfg["hasTmdbApiKey"] is True
    assert saved_cfg["tmdbKeyPreview"] == "••••9876"
    assert "test_tmdb_key_9876" not in str(saved_cfg)  # Secret is never exposed back to client!
    assert saved_cfg["antiSpoiler"] is True

    client_fr = _MockUniversalClient()
    res_fr = asyncio.run(
        service.enrich_series_and_episodes(
            "local://akame-local-1234",
            source="local",
            raw_title="Akame ga Kill!",
            requested_lang="fr",
            client=client_fr,
        )
    )
    assert res_fr["status"] == "ready"
    assert res_fr["locale"] == "fr"
    assert "Synopsis officiel TMDB en français" in res_fr["series"]["synopsis"]
    assert "capitale impériale" in res_fr["episodes"]["relative"]["1"]["synopsis"]

    # 3. Instant 0-network cache hydration for GET /api/anime/detail (offline-safe!)
    raw_detail = {
        "anime": {
            "title": "Akame ga Kill!",
            "url": "local://akame-local-1234",
            "imageUrl": "",
            "synopsis": "",
            "episodes": [{"number": 1, "title": "Episode 1"}],
        }
    }
    hydrated = service.hydrate_detail_payload_from_cache(
        raw_detail,
        series_url="local://akame-local-1234",
        source="local",
        requested_lang="fr",
    )
    assert hydrated["metadataEnrichmentStatus"] == "ready"
    assert hydrated["metadataAntiSpoiler"] is True
    assert hydrated["anime"]["episodes"][0]["title"] == "Mort aux ténèbres"
    assert "capitale impériale" in hydrated["anime"]["episodes"][0]["synopsis"]

    # 4. Reset/disable override stops further automatic enrichment for that series
    disabled = asyncio.run(
        service.apply_universal_metadata_override(
            "https://seanime.example/akame",
            source="seanime:demo",
            action="reset",
            requested_lang="fr",
        )
    )
    assert disabled["status"] == "disabled"
    hydrated_disabled = service.hydrate_detail_payload_from_cache(
        {"anime": {"title": "Akame ga Kill!", "episodes": [{"number": 1, "title": "Episode 1"}]}},
        series_url="https://seanime.example/akame",
        source="seanime:demo",
        requested_lang="fr",
    )
    assert hydrated_disabled["metadataEnrichmentStatus"] == "disabled"


def test_openings_and_music_compilations_skip_tv_episode_enrichment(tmp_path, monkeypatch):
    _setup_isolated_store(tmp_path, monkeypatch)
    from animelab.services.metadata import episodes as ep_mod
    from animelab.services.metadata import service

    assert ep_mod.is_non_narrative_playlist("My Hero Academia All Openings") is True
    assert ep_mod.is_non_narrative_playlist("Naruto Endings Collection") is True
    assert ep_mod.is_non_narrative_playlist(
        "My Hero Academia",
        [
            {"number": 4, "title": "My Hero Academia Opening 4 | ODD FUTURE by UVERworld"},
            {"number": 5, "title": "My Hero Academia Opening 5 | Make My Story"},
        ],
    ) is True
    # Regular series (including folder names with stray Op/Eng tag) remain eligible
    assert ep_mod.is_non_narrative_playlist(
        "Apothecary Diaries Op/Eng",
        [{"number": 1, "title": "Episode 1"}, {"number": 2, "title": "Episode 2"}],
    ) is False

    raw_payload = {
        "anime": {
            "title": "My Hero Academia All Openings",
            "url": "https://demo.example/playlist/mha-openings",
            "episodes": [
                {"number": 3, "title": "My Hero Academia Opening 3 | Sora ni Utaeba"},
                {"number": 4, "title": "My Hero Academia Opening 4 | ODD FUTURE by UVERworld"},
            ],
        }
    }
    hydrated = service.hydrate_detail_payload_from_cache(
        raw_payload,
        series_url="https://demo.example/playlist/mha-openings",
        source="demo",
        requested_lang="fr",
    )
    assert hydrated["metadataEnrichmentStatus"] == "disabled"
    assert not hydrated["anime"]["episodes"][0].get("synopsis")
    assert not hydrated["anime"]["episodes"][0].get("duration")

    enriched = asyncio.run(
        service.enrich_series_and_episodes(
            "https://demo.example/playlist/mha-openings",
            source="demo",
            raw_title="My Hero Academia All Openings",
            requested_lang="fr",
        )
    )
    assert enriched["status"] == "disabled"
