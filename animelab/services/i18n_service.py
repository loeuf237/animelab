"""
Service d'internationalisation (i18n) pour AnimeLab.
Façade rétrocompatible déléguant vers l'interface dédiée `animelab.i18n`
et les catalogues JSON partagés (`animelab/locales/`).
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Dict, Optional

from animelab.i18n import (
    DEFAULT_LANGUAGE,
    SUPPORTED_LANGUAGES,
    current_lang,
    current_request_lang,
    detect_client_language,
    match_supported_language,
    resolve_language,
    translator,
)

if TYPE_CHECKING:
    TRANSLATIONS: Dict[str, Dict[str, str]]

_TRANSLATIONS_CACHE: Optional[Dict[str, Dict[str, str]]] = None


def __getattr__(name: str):
    global _TRANSLATIONS_CACHE
    if name == "TRANSLATIONS":
        if _TRANSLATIONS_CACHE is None:
            _TRANSLATIONS_CACHE = translator.get_all_catalogs()
        return _TRANSLATIONS_CACHE
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


class I18nService:
    """Façade historique conservée pour rétrocompatibilité des routeurs et tests."""

    def __init__(self) -> None:
        self.default_language = DEFAULT_LANGUAGE

    def translate(self, key: str, lang: Optional[str] = None, **kwargs) -> str:
        resolved = match_supported_language(lang) or current_lang(self.default_language)
        text = translator.t(key, resolved, **kwargs)
        if text == key and "_" in key:
            alt = key.replace("_", ".")
            if translator.has_key(alt, resolved) or translator.has_key(alt, self.default_language):
                return translator.t(alt, resolved, **kwargs)
        return text

    def get_catalog(self, lang: Optional[str] = None) -> Dict[str, str]:
        resolved = match_supported_language(lang) or current_lang(self.default_language)
        return translator.get_catalog(resolved)

    def get_translations(self, lang: Optional[str] = None) -> Dict[str, str]:
        return self.get_catalog(lang)

    def get_all_catalogs(self) -> Dict[str, Dict[str, str]]:
        return translator.get_all_catalogs()


i18n_service = I18nService()


def t(key: str, lang: Optional[str] = None, **kwargs) -> str:
    return i18n_service.translate(key, lang, **kwargs)


__all__ = [
    "DEFAULT_LANGUAGE",
    "I18nService",
    "SUPPORTED_LANGUAGES",
    "TRANSLATIONS",
    "current_lang",
    "current_request_lang",
    "detect_client_language",
    "i18n_service",
    "resolve_language",
    "t",
]
