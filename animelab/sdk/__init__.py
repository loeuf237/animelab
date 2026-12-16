"""Public AnimeLab Plugin SDK (`apiVersion = 1`) for sources and video extractors."""
from __future__ import annotations

from animelab.sdk.base import ExtractorPlugin, SourcePlugin
from animelab.sdk.context import (
    PluginContext,
    PluginExtractors,
    PluginHttpClient,
    build_plugin_context,
)
from animelab.sdk.json_source import JsonRecipeSourcePlugin, compile_json_recipe
from animelab.sdk.models import (
    AnimeDetail,
    AnimeResult,
    Episode,
    ExtractorResult,
    MAX_SDK_API_VERSION,
    MIN_SDK_API_VERSION,
    PluginCapabilities,
    PluginFormat,
    PluginKind,
    PluginManifest,
    SDK_API_VERSION,
    is_newer_version,
    parse_version_tuple,
)
from animelab.services.network.http import (
    RateLimited,
    SourceNetworkError,
    VerificationRequired,
)

__all__ = [
    "AnimeDetail",
    "AnimeResult",
    "Episode",
    "ExtractorPlugin",
    "ExtractorResult",
    "JsonRecipeSourcePlugin",
    "MAX_SDK_API_VERSION",
    "MIN_SDK_API_VERSION",
    "PluginCapabilities",
    "PluginContext",
    "PluginExtractors",
    "PluginFormat",
    "PluginHttpClient",
    "PluginKind",
    "PluginManifest",
    "RateLimited",
    "SDK_API_VERSION",
    "SourceNetworkError",
    "SourcePlugin",
    "VerificationRequired",
    "build_plugin_context",
    "compile_json_recipe",
    "is_newer_version",
    "parse_version_tuple",
]
