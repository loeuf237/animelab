"""Structural protocol for anime source providers."""
from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from animelab.models.anime import AnimeDetail, AnimeResult


@runtime_checkable
class SourceProvider(Protocol):
    base_url: str

    async def search_anime(self, query: str) -> list[AnimeResult]: ...

    async def get_anime_detail(self, url: str) -> AnimeDetail | None: ...

    async def get_latest_releases(self) -> list[AnimeResult]: ...
