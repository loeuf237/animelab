"""Dedicated shared i18n interface for AnimeLab backend and desktop UI."""
from __future__ import annotations

from animelab.i18n.catalog import JsonTranslationCatalog, resolve_locales_dir
from animelab.i18n.locale import (
    CONTRIBUTE_URL,
    DEFAULT_LANGUAGE,
    LOCALE_METADATA,
    OFFICIAL_LANGUAGES,
    SOURCE_LANGUAGE,
    SUPPORTED_LANGUAGES,
    LocaleMetadata,
    current_lang,
    current_request_lang,
    detect_client_language,
    locale_context,
    match_supported_language,
    resolve_language,
)
from animelab.i18n.protocol import (
    MissingTranslationKeyError,
    TranslationCatalog,
    Translator,
)

translator = JsonTranslationCatalog()


def t(
    key: str,
    lang: str | None = None,
    *,
    count: int | None = None,
    strict: bool = False,
    **kwargs: object,
) -> str:
    """Translate *key* via the shared application `Translator` singleton."""
    return translator.t(key, lang, count=count, strict=strict, **kwargs)


__all__ = [
    "CONTRIBUTE_URL",
    "DEFAULT_LANGUAGE",
    "JsonTranslationCatalog",
    "LOCALE_METADATA",
    "LocaleMetadata",
    "MissingTranslationKeyError",
    "OFFICIAL_LANGUAGES",
    "SOURCE_LANGUAGE",
    "SUPPORTED_LANGUAGES",
    "TranslationCatalog",
    "Translator",
    "current_lang",
    "current_request_lang",
    "detect_client_language",
    "locale_context",
    "match_supported_language",
    "resolve_language",
    "resolve_locales_dir",
    "t",
    "translator",
]
