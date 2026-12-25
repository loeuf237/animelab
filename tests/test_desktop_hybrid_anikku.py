"""Tests for the Hybrid Desktop Anikku engine (Phase A JSON/GraphQL + Phase C JVM worker)."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from animelab.services.extensions.aniyomi import desktop_jvm
from animelab.services.extensions.aniyomi.api_interpreter import (
    ApiRecipeInterpreter,
    build_graphql_variables,
    evaluate_json_path,
    extract_serial_descriptor_schemas,
    normalize_graphql_query,
)
from animelab.services.extensions.aniyomi.container import AniyomiContainerSource
from animelab.services.extensions.aniyomi.dex_parser import SourceRecipe


def test_json_path_evaluator_expressions():
    payload = {
        "data": {
            "Page": {
                "media": [
                    {"id": 10, "title": {"romaji": "First Anime"}, "cover": {"large": "https://img.example/1.jpg"}},
                    {"id": 20, "title": {"english": "Second Anime"}, "cover": {"large": "https://img.example/2.jpg"}},
                ]
            }
        }
    }
    assert evaluate_json_path(payload, "$.data.Page.media[0].id") == 10
    assert evaluate_json_path(payload, "data.Page.media[*].id") == [10, 20]
    assert evaluate_json_path(payload, "data.missing | data.Page.media[1].title.english") == "Second Anime"
    assert len(evaluate_json_path(payload, "..media")) == 2


def test_graphql_normalization_and_variable_binding():
    kotlin_gql = """
        query (
            %page: Int,
            %perPage: Int,
            %search: String,
            %type: MediaType,
            %sort: [MediaSort],
            %isAdult: Boolean
        ) {
            Page(page: %page, perPage: %perPage) {
                media(search: %search, type: %type, sort: %sort, isAdult: %isAdult) {
                    id
                    title { romaji english }
                }
            }
        }
    """
    norm = normalize_graphql_query(kotlin_gql)
    assert norm.startswith("query (")
    assert "$page: Int" in norm
    assert "%page" not in norm

    vars_pop = build_graphql_variables(norm, operation="popular", page=2)
    assert vars_pop["page"] == 2
    assert vars_pop["perPage"] == 24
    assert vars_pop["type"] == "ANIME"
    assert vars_pop["sort"] == ["POPULARITY_DESC"]
    assert vars_pop["isAdult"] is False
    assert "search" not in vars_pop

    vars_search = build_graphql_variables(norm, operation="search", page=1, search="naruto")
    assert vars_search["search"] == "naruto"
    assert vars_search["sort"] == ["SEARCH_MATCH"]


def test_extract_serial_descriptor_schemas_from_dalvik_events():
    events = {
        ("La/b;", "<clinit>"): [
            (
                "V",
                [
                    ("str", "a.b.MediaDto"),
                    ("call", ("Lkotlinx/serialization/internal/PluginGeneratedSerialDescriptor;", "<init>", "V")),
                    ("str", "id"),
                    ("call", ("Lkotlinx/serialization/internal/PluginGeneratedSerialDescriptor;", "addElement", "V")),
                    ("str", "title"),
                    ("call", ("Lkotlinx/serialization/internal/PluginGeneratedSerialDescriptor;", "addElement", "V")),
                    ("str", "poster_url"),
                    ("call", ("Lkotlinx/serialization/internal/PluginGeneratedSerialDescriptor;", "addElement", "V")),
                    ("str", "synopsis"),
                    ("call", ("Lkotlinx/serialization/internal/PluginGeneratedSerialDescriptor;", "addElement", "V")),
                    ("str", "episodes"),
                    ("call", ("Lkotlinx/serialization/internal/PluginGeneratedSerialDescriptor;", "addElement", "V")),
                ],
            )
        ]
    }
    schema = extract_serial_descriptor_schemas(events)
    assert "id" in schema["id_keys"]
    assert "title" in schema["title_keys"]
    assert "poster_url" in schema["image_keys"]
    assert "synopsis" in schema["synopsis_keys"]
    assert "episodes" in schema["episode_keys"]


@pytest.mark.asyncio
async def test_phase_a_graphql_interpreter_end_to_end():
    recipe = SourceRecipe(
        pkg="eu.kanade.tachiyomi.animeextension.en.mockgql",
        name="MockGQL",
        base_url="https://api.example",
        runtime={
            "api_plan": {
                "kind": "graphql",
                "api_base_url": "https://api.example",
                "graphql_endpoint": "https://api.example/graphql",
                "graphql_queries": {
                    "popular": "query ($page: Int, $perPage: Int) { Page(page: $page, perPage: $perPage) { media { id title { english } coverImage { large } } } }",
                    "detail": "query ($id: Int) { Media(id: $id) { id title { english } description genres streamingEpisodes { title url thumbnail } } }",
                },
                "detail_path": "/anime/{id}",
                "schema_fields": {},
            }
        },
    )
    container = AniyomiContainerSource(recipe)
    assert container.api_interpreter is not None

    async def fake_request_json(url, *, method="GET", json_body=None, timeout=15.0):
        assert url == "https://api.example/graphql"
        assert method == "POST"
        if "Page(" in (json_body or {}).get("query", ""):
            return {
                "data": {
                    "Page": {
                        "media": [
                            {
                                "id": 101,
                                "title": {"english": "Starlight Odyssey"},
                                "coverImage": {"large": "https://cdn.example/101.jpg"},
                            },
                            {
                                "id": 102,
                                "title": {"english": "Blade Chronicles"},
                                "coverImage": {"large": "https://cdn.example/102.jpg"},
                            },
                        ]
                    }
                }
            }
        return {
            "data": {
                "Media": {
                    "id": 101,
                    "title": {"english": "Starlight Odyssey"},
                    "description": "Sci-fi adventure",
                    "genres": ["Sci-Fi", "Action"],
                    "streamingEpisodes": [
                        {"title": "Episode 1", "url": "https://cdn.example/video/ep1.m3u8", "thumbnail": "https://cdn.example/ep1.jpg"}
                    ],
                }
            }
        }

    with patch.object(container.api_interpreter, "_request_json", side_effect=fake_request_json):
        items = await container.get_popular_anime(1)
        assert len(items) == 2
        assert items[0].title == "Starlight Odyssey"
        assert items[0].url == "https://api.example/anime/101"

        detail = await container.get_anime_detail(items[0].url)
        assert detail is not None
        assert detail.synopsis == "Sci-fi adventure"
        assert detail.genres == ["Sci-Fi", "Action"]
        assert len(detail.episodes) == 1
        assert detail.episodes[0].playerUrl == "https://cdn.example/video/ep1.m3u8"

        sources = await container.get_episode_sources(detail.episodes[0].playerUrl)
        assert len(sources) == 1
        assert sources[0]["url"] == "https://cdn.example/video/ep1.m3u8"
        assert sources[0]["is_hls"] is True


@pytest.mark.asyncio
async def test_phase_a_rest_json_unique_urls_when_detail_path_has_no_placeholder():
    recipe = SourceRecipe(
        pkg="eu.kanade.tachiyomi.animeextension.en.mockrest",
        name="MockREST",
        base_url="https://rest.example",
        runtime={
            "api_plan": {
                "kind": "rest_json",
                "api_base_url": "https://rest.example",
                "popular_path": "/api/top?page=",
                "detail_path": "/api/anime/",
                "schema_fields": {},
            }
        },
    )
    container = AniyomiContainerSource(recipe)
    assert container.api_interpreter is not None

    async def fake_request_json(url, *, method="GET", json_body=None, timeout=15.0):
        assert url == "https://rest.example/api/top?page=1"
        return {
            "records": [
                {"id": 1, "title": "Alpha", "slug": "alpha", "poster": "/img/a.jpg"},
                {"id": 2, "title": "Beta", "slug": "beta", "poster": "/img/b.jpg"},
            ]
        }

    with patch.object(container.api_interpreter, "_request_json", side_effect=fake_request_json):
        items = await container.get_popular_anime(1)
        assert len(items) == 2
        assert {it.url for it in items} == {
            "https://rest.example/api/anime/alpha",
            "https://rest.example/api/anime/beta",
        }


def test_desktop_jvm_disable_env_forces_python_fallback(monkeypatch):
    monkeypatch.setenv("ANIMELAB_DISABLE_DESKTOP_JVM", "1")
    assert desktop_jvm.available(force_refresh=True) is False
    status = desktop_jvm.runtime_status(force_refresh=True)
    assert status["available"] is False
    assert status["disabled"] is True
    assert desktop_jvm.desktop_jvm_runtime.is_running is False


@pytest.mark.asyncio
async def test_hybrid_container_prefers_jvm_when_available_and_falls_back_when_disabled(tmp_path, monkeypatch):
    fake_apk = tmp_path / "demo.apk"
    fake_apk.write_bytes(b"PK\x03\x04fake")

    recipe = SourceRecipe(
        pkg="eu.kanade.tachiyomi.animeextension.en.hybrid",
        name="HybridDemo",
        base_url="https://hybrid.example",
        runtime={
            "api_plan": {
                "kind": "rest_json",
                "api_base_url": "https://hybrid.example",
                "popular_path": "/api/list",
                "schema_fields": {},
            }
        },
    )
    container = AniyomiContainerSource(recipe, apk_path=fake_apk)

    # 1. With Desktop JVM enabled, container delegates to DesktopJvmSource first
    monkeypatch.delenv("ANIMELAB_DISABLE_DESKTOP_JVM", raising=False)
    fake_jvm_delegate = AsyncMock()
    fake_jvm_delegate.get_popular_anime.return_value = ["from-jvm"]
    with patch.object(desktop_jvm, "available", return_value=True), patch.object(
        desktop_jvm, "DesktopJvmSource", return_value=fake_jvm_delegate
    ):
        res = await container.get_popular_anime(1)
        assert res == ["from-jvm"]
        fake_jvm_delegate.get_popular_anime.assert_awaited_once_with(page=1)

    # 2. With Desktop JVM disabled, container falls back seamlessly to Phase A ApiRecipeInterpreter
    container2 = AniyomiContainerSource(recipe, apk_path=fake_apk)
    monkeypatch.setenv("ANIMELAB_DISABLE_DESKTOP_JVM", "1")
    with patch.object(container2.api_interpreter, "fetch_listing", new=AsyncMock(return_value=["from-phase-a"])) as mock_a:
        res2 = await container2.get_popular_anime(1)
        assert res2 == ["from-phase-a"]
        mock_a.assert_awaited_once_with("popular", page=1)
