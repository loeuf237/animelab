"""Stable public SDK models & manifest contract (`apiVersion = 1`) for AnimeLab source & extractor plugins."""
from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from animelab.models.anime import AnimeDetail, AnimeResult, Episode
from animelab.services.extractors.base import ExtractorResult

SDK_API_VERSION: int = 1
MIN_SDK_API_VERSION: int = 1
MAX_SDK_API_VERSION: int = 1

PluginKind = Literal["source", "extractor"]
PluginFormat = Literal["json", "python"]

_PLUGIN_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")


class PluginCapabilities(BaseModel):
    """Capabilities declared by an AnimeLab source plugin."""

    model_config = ConfigDict(extra="ignore")

    search: bool = True
    detail: bool = True
    latest: bool = True
    popular: bool = False
    catalogue: bool = False
    featured: bool = False
    multi_tags: bool = False


class PluginManifest(BaseModel):
    """Versioned manifest describing an AnimeLab source or extractor plugin."""

    model_config = ConfigDict(extra="allow")

    id: str
    name: str
    version: str = "1.0.0"
    apiVersion: int = SDK_API_VERSION
    kind: PluginKind = "source"
    format: PluginFormat = "python"
    lang: str = "fr"
    baseUrl: str = ""
    entry: str = ""
    domains: list[str] = Field(default_factory=list)
    mediaDomains: list[str] = Field(default_factory=list)
    description: str = ""
    author: str = ""
    homepage: str = ""
    icon: str = ""
    iconUrl: str = ""
    proxyImages: bool = False
    supportedVoices: list[str] = Field(default_factory=list)
    supportedServers: list[str] = Field(default_factory=list)
    supportedQualities: list[str] = Field(default_factory=list)
    supportsCustomBaseUrl: bool = False
    companions: list[str] = Field(default_factory=list)
    requiresAuthVerification: bool = False
    verificationAuthCookies: list[str] = Field(default_factory=list)
    sha256: str = ""
    signature: str = ""
    capabilities: PluginCapabilities = Field(default_factory=PluginCapabilities)

    @field_validator("id")
    @classmethod
    def _validate_id(cls, value: str) -> str:
        clean = value.strip().lower()
        if not _PLUGIN_ID_RE.fullmatch(clean):
            raise ValueError(
                "Plugin id must be 2..64 lowercase ASCII letters, digits, '-' or '_'"
            )
        return clean

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        clean = value.strip()
        if not clean:
            raise ValueError("Plugin name cannot be empty")
        return clean

    def resolved_entry(self) -> str:
        if self.entry.strip():
            return self.entry.strip()
        if self.format == "json":
            return "recipe.json"
        return "extractor.py" if self.kind == "extractor" else "source.py"


def parse_version_tuple(version: str) -> tuple[int, ...]:
    """Parse a semantic/dotted version string cleanly for comparisons."""
    parts: list[int] = []
    for chunk in re.findall(r"\d+", str(version or "0")):
        parts.append(int(chunk))
    return tuple(parts) if parts else (0,)


def is_newer_version(candidate: str, current: str) -> bool:
    """Return True if *candidate* version is strictly greater than *current*."""
    c_parts = parse_version_tuple(candidate)
    cur_parts = parse_version_tuple(current)
    width = max(len(c_parts), len(cur_parts))
    return c_parts + (0,) * (width - len(c_parts)) > cur_parts + (0,) * (width - len(cur_parts))


__all__ = [
    "AnimeDetail",
    "AnimeResult",
    "Episode",
    "ExtractorResult",
    "MAX_SDK_API_VERSION",
    "MIN_SDK_API_VERSION",
    "PluginCapabilities",
    "PluginFormat",
    "PluginKind",
    "PluginManifest",
    "SDK_API_VERSION",
    "is_newer_version",
    "parse_version_tuple",
]
