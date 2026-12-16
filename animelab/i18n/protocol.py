"""Dedicated i18n protocol interfaces and strict-lookup errors."""
from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


class MissingTranslationKeyError(KeyError):
    """Raised when strict translation lookup fails for a key."""

    def __init__(self, key: str, lang: str) -> None:
        self.key = key
        self.lang = lang
        super().__init__(f"Missing translation key '{key}' for language '{lang}'")


@runtime_checkable
class Translator(Protocol):
    """Minimal translation interface consumed by services, API handlers, and desktop UI."""

    def t(
        self,
        key: str,
        lang: str | None = None,
        *,
        count: int | None = None,
        strict: bool = False,
        **kwargs: object,
    ) -> str: ...

    def has_key(self, key: str, lang: str | None = None) -> bool: ...


@runtime_checkable
class TranslationCatalog(Translator, Protocol):
    """Extended catalog interface for exporting namespaces and checking key parity."""

    def get_namespace(self, namespace: str, lang: str | None = None) -> dict[str, Any]: ...

    def get_catalog(self, lang: str | None = None) -> dict[str, str]: ...

    def get_all_catalogs(self) -> dict[str, dict[str, str]]: ...

    def parity_errors(self) -> list[str]: ...
