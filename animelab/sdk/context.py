"""Isolated runtime context injected into AnimeLab SDK source and extractor plugins."""
from __future__ import annotations

from dataclasses import dataclass, field
import logging
from typing import Any

import httpx

from animelab.services.extractors.base import ExtractorResult
from animelab.services.network.http import USER_AGENT, source_http


class PluginHttpClient:
    """Thin wrapper around AnimeLab's proxy/cookie/WebView-aware `source_http` pool."""

    @property
    def user_agent(self) -> str:
        return USER_AGENT

    def async_client(
        self,
        *,
        headers: dict[str, str] | None = None,
        timeout: float = 20.0,
        follow_redirects: bool = True,
        verify: bool | None = None,
    ) -> httpx.AsyncClient:
        kwargs: dict[str, Any] = {
            "headers": headers,
            "timeout": timeout,
            "follow_redirects": follow_redirects,
        }
        if verify is not None:
            kwargs["verify"] = verify
        return source_http.async_client(**kwargs)

    async def get(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
        timeout: float = 20.0,
        follow_redirects: bool = True,
    ) -> httpx.Response:
        async with self.async_client(
            headers=headers, timeout=timeout, follow_redirects=follow_redirects
        ) as client:
            return await client.get(url, params=params)

    async def post(
        self,
        url: str,
        *,
        data: Any = None,
        json_body: Any = None,
        headers: dict[str, str] | None = None,
        timeout: float = 20.0,
        follow_redirects: bool = True,
    ) -> httpx.Response:
        async with self.async_client(
            headers=headers, timeout=timeout, follow_redirects=follow_redirects
        ) as client:
            return await client.post(url, data=data, json=json_body)


class PluginExtractors:
    """Safe gateway to AnimeLab's shared & hot-updated video host extractors."""

    def is_known_embed(self, url: str) -> bool:
        from animelab.services.extractors import extractor_registry

        return extractor_registry.is_known_embed(url)

    async def resolve(
        self,
        url: str,
        *,
        referer: str | None = None,
        preferred_quality: str | None = None,
    ) -> ExtractorResult | None:
        from animelab.services.extractors import extractor_registry

        return await extractor_registry.extract(
            url, referer=referer, preferred_quality=preferred_quality
        )

    def headers_for(self, url: str, server_type: str | None = None) -> dict[str, str]:
        from animelab.services.extractors import extractor_registry

        return extractor_registry.get_headers_for_url(url, server_type=server_type)


@dataclass
class PluginContext:
    """Context object passed to `SourcePlugin` / `ExtractorPlugin` instances."""

    plugin_id: str
    http: PluginHttpClient = field(default_factory=PluginHttpClient)
    extractors: PluginExtractors = field(default_factory=PluginExtractors)
    logger: logging.Logger = field(default_factory=lambda: logging.getLogger("animelab.sdk"))
    settings: dict[str, Any] = field(default_factory=dict)


def build_plugin_context(plugin_id: str, settings: dict[str, Any] | None = None) -> PluginContext:
    return PluginContext(
        plugin_id=plugin_id,
        logger=logging.getLogger(f"animelab.plugin.{plugin_id}"),
        settings=dict(settings or {}),
    )


__all__ = [
    "PluginContext",
    "PluginExtractors",
    "PluginHttpClient",
    "build_plugin_context",
]
