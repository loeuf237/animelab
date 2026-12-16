"""Safe declarative JSON recipe adapter backed by AnimeLab's `AniyomiContainerSource` runtime."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from animelab.models.anime import AnimeDetail, AnimeResult
from animelab.sdk.base import SourcePlugin
from animelab.sdk.context import PluginContext
from animelab.sdk.models import PluginCapabilities, PluginManifest
from animelab.services.extensions.aniyomi.container import AniyomiContainerSource
from animelab.services.extensions.aniyomi.dex_parser import SourceRecipe

_ALIAS_FIELDS: dict[str, str] = {
    "baseUrl": "base_url",
    "searchPath": "search_request_path",
    "searchParam": "search_query_param",
    "searchMethod": "search_method",
    "searchSelector": "search_selector",
    "latestPath": "latest_request_path",
    "latestSelector": "latest_selector",
    "popularPath": "popular_request_path",
    "popularSelector": "popular_selector",
    "titleSelector": "item_title_selector",
    "linkSelector": "item_link_selector",
    "urlSelector": "item_link_selector",
    "imageSelector": "item_thumb_selector",
    "thumbSelector": "item_thumb_selector",
    "detailTitleSelector": "details_title_selector",
    "synopsisSelector": "details_synopsis_selector",
    "genreSelector": "details_genre_selector",
    "statusSelector": "details_status_selector",
    "detailImageSelector": "details_thumb_selector",
    "episodeListSelector": "episode_list_selector",
    "episodeUrlSelector": "episode_link_selector",
    "episodeLinkSelector": "episode_link_selector",
    "episodeTitleSelector": "episode_name_selector",
    "episodeNameSelector": "episode_name_selector",
    "iframeRegex": "video_iframe_regex",
    "supportsLatest": "supports_latest",
    "multiTags": "multi_tags",
    "tagPath": "tag_request_path",
    "tagParam": "tag_param",
    "orderParam": "order_param",
    "filterTags": "filter_tags",
    "filterOrders": "filter_orders",
    "filterGroups": "filter_groups",
    "customFeeds": "custom_feeds",
}


def compile_json_recipe(raw: dict[str, Any], manifest: PluginManifest) -> tuple[SourceRecipe, PluginCapabilities]:
    """Translate user-friendly camelCase/snake_case JSON recipe keys into a validated `SourceRecipe`."""
    normalized: dict[str, Any] = {
        "schema_version": 1,
        "pkg": manifest.id,
        "name": manifest.name,
        "base_url": manifest.baseUrl,
        "lang": manifest.lang,
    }
    recipe_section = raw.get("recipe") if isinstance(raw.get("recipe"), dict) else raw
    for key, value in recipe_section.items():
        mapped = _ALIAS_FIELDS.get(key, key)
        if mapped in SourceRecipe.__dataclass_fields__ and value is not None:
            normalized[mapped] = value

    if manifest.baseUrl and not normalized.get("base_url"):
        normalized["base_url"] = manifest.baseUrl

    recipe = SourceRecipe.from_dict(normalized)
    if not recipe.base_url:
        raise ValueError("JSON source recipe must define 'baseUrl' (or 'base_url')")

    has_latest = bool(recipe.supports_latest and (recipe.latest_selector or recipe.popular_selector or recipe.runtime.get("catalogue")))
    has_popular = bool((recipe.popular_request_path and recipe.popular_selector) or recipe.runtime.get("catalogue"))
    has_filters = bool(recipe.filter_tags or recipe.filter_orders or recipe.filter_groups)
    caps = PluginCapabilities(
        search=bool(recipe.search_selector or recipe.runtime.get("search") or recipe.runtime.get("catalogue")),
        detail=bool(recipe.episode_list_selector or recipe.runtime.get("episodes") or recipe.runtime.get("single_video") or recipe.runtime.get("catalogue")),
        latest=has_latest,
        popular=has_popular,
        catalogue=bool(has_popular or has_filters or recipe.runtime.get("catalogue")),
        featured=bool(recipe.custom_feeds),
        multi_tags=bool(recipe.multi_tags or recipe.runtime.get("catalogue")),
    )
    return recipe, caps


class JsonRecipeSourcePlugin(SourcePlugin):
    """Non-executable JSON recipe source plugin running safely inside AnimeLab's recipe engine."""

    runtime: str = "sdk-json"

    def __init__(
        self,
        recipe_data: dict[str, Any],
        manifest: PluginManifest,
        ctx: PluginContext | None = None,
    ) -> None:
        recipe, caps = compile_json_recipe(recipe_data, manifest)
        updated_manifest = manifest.model_copy(update={"capabilities": caps})
        super().__init__(ctx=ctx, manifest=updated_manifest)
        self.recipe = recipe
        self._container = AniyomiContainerSource(recipe)

    @property
    def data_runtime(self):
        return self._container.data_runtime

    async def search_anime(self, query: str) -> list[AnimeResult]:
        return await self._container.search_anime(query)

    async def get_anime_detail(self, url: str) -> AnimeDetail | None:
        return await self._container.get_anime_detail(url)

    async def get_latest_releases(self) -> list[AnimeResult]:
        return await self._container.get_latest_releases()

    async def get_popular_anime(self, page: int = 1) -> list[AnimeResult]:
        return await self._container.get_popular_anime(page=page)

    async def get_episode_sources(self, url: str) -> list[dict[str, Any]]:
        return await self._container.get_episode_sources(url)


def load_json_source_from_file(
    recipe_path: Path,
    manifest: PluginManifest,
    ctx: PluginContext | None = None,
) -> JsonRecipeSourcePlugin:
    raw = json.loads(recipe_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Expected JSON object in {recipe_path}")
    return JsonRecipeSourcePlugin(raw, manifest, ctx=ctx)


__all__ = ["JsonRecipeSourcePlugin", "compile_json_recipe", "load_json_source_from_file"]
