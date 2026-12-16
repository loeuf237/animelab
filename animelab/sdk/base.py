"""Base classes for AnimeLab SDK v1 source and video-extractor plugins."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from animelab.models.anime import AnimeDetail, AnimeResult
from animelab.sdk.context import PluginContext, build_plugin_context
from animelab.sdk.models import PluginCapabilities, PluginManifest
from animelab.services.extractors.base import BaseVideoExtractor, ExtractorResult


class SourcePlugin:
    """Base class for Python or declarative JSON anime source plugins (`SourceProvider`)."""

    id: str = ""
    name: str = ""
    lang: str = "fr"
    base_url: str = ""
    version: str = "1.0.0"
    runtime: str = "sdk-python"
    domains: tuple[str, ...] = ()
    capabilities: PluginCapabilities = PluginCapabilities()

    def __init__(
        self,
        ctx: PluginContext | None = None,
        manifest: PluginManifest | None = None,
    ) -> None:
        if manifest is not None:
            self.id = manifest.id
            self.name = manifest.name
            self.lang = manifest.lang or self.lang
            self.base_url = manifest.baseUrl or self.base_url
            self.version = manifest.version
            self.domains = tuple(manifest.domains or self.domains)
            if manifest.capabilities is not None:
                self.capabilities = manifest.capabilities
        self.source_id = self.id
        self.ctx = ctx or build_plugin_context(self.id or "source")

    async def search_anime(self, query: str) -> list[AnimeResult]:
        raise NotImplementedError(f"{self.__class__.__name__} must implement search_anime()")

    async def get_anime_detail(self, url: str) -> AnimeDetail | None:
        raise NotImplementedError(f"{self.__class__.__name__} must implement get_anime_detail()")

    async def get_latest_releases(self) -> list[AnimeResult]:
        return []

    async def get_popular_anime(self, page: int = 1) -> list[AnimeResult]:
        return []

    async def get_episode_sources(self, url: str) -> list[dict[str, Any]]:
        """Optional hook returning candidate stream dicts `[{'url': ..., 'server': ..., 'quality': ...}]`."""
        return []

    async def resolve_stream(
        self,
        url: str,
        *,
        referer: str | None = None,
        preferred_quality: str | None = None,
    ) -> ExtractorResult | None:
        """Optional hook to resolve a video URL directly before falling back to extractors."""
        return await self.ctx.extractors.resolve(
            url, referer=referer or self.base_url, preferred_quality=preferred_quality
        )


class ExtractorPlugin(BaseVideoExtractor, ABC):
    """Base class for versioned video host extractor plugins."""

    id: str = ""
    version: str = "1.0.0"
    domains: list[str] = []

    def __init__(
        self,
        ctx: PluginContext | None = None,
        manifest: PluginManifest | None = None,
    ) -> None:
        if manifest is not None:
            self.id = manifest.id
            self.name = manifest.name
            self.version = manifest.version
            if manifest.domains:
                self.domains = list(manifest.domains)
        self.ctx = ctx or build_plugin_context(self.id or self.name or "extractor")

    @abstractmethod
    async def extract(
        self,
        url: str,
        referer: str | None = None,
        preferred_quality: str | None = None,
    ) -> ExtractorResult | None:
        """Resolve an embed URL into a playable `ExtractorResult`."""
        raise NotImplementedError


__all__ = ["ExtractorPlugin", "SourcePlugin"]
