"""Locale mapping helpers across AnimeLab's 10 supported languages for metadata providers."""

from __future__ import annotations

SUPPORTED_METADATA_LOCALES = (
    "fr",
    "en",
    "es",
    "de",
    "it",
    "pt-BR",
    "ja",
    "ru",
    "ar",
    "zh-Hans",
)

_TMDB_LOCALE_MAP: dict[str, str] = {
    "fr": "fr-FR",
    "en": "en-US",
    "es": "es-ES",
    "de": "de-DE",
    "it": "it-IT",
    "pt-BR": "pt-BR",
    "ja": "ja-JP",
    "ru": "ru-RU",
    "ar": "ar-SA",
    "zh-Hans": "zh-CN",
}

_WIKI_LANG_MAP: dict[str, str] = {
    "fr": "fr",
    "en": "en",
    "es": "es",
    "de": "de",
    "it": "it",
    "pt-BR": "pt",
    "ja": "ja",
    "ru": "ru",
    "ar": "ar",
    "zh-Hans": "zh",
}

_ANIZIP_TITLE_KEYS: dict[str, tuple[str, ...]] = {
    "fr": ("fr", "en", "x-jat", "ja"),
    "en": ("en", "x-jat", "ja"),
    "es": ("es", "en", "x-jat", "ja"),
    "de": ("de", "en", "x-jat", "ja"),
    "it": ("it", "en", "x-jat", "ja"),
    "pt-BR": ("pt", "pt-BR", "en", "x-jat", "ja"),
    "ja": ("ja", "x-jat", "en"),
    "ru": ("ru", "en", "x-jat", "ja"),
    "ar": ("ar", "en", "x-jat", "ja"),
    "zh-Hans": ("zh-Hans", "zh", "zh-Hant", "en", "x-jat", "ja"),
}

_WIKI_EPISODE_LIST_QUERIES: dict[str, str] = {
    "fr": "Liste des épisodes de {title}",
    "en": "List of {title} episodes",
    "es": "Anexo:Episodios de {title}",
    "de": "Liste der Episoden von {title}",
    "it": "Episodi di {title}",
    "pt-BR": "Lista de episódios de {title}",
    "ja": "{title}のエピソード一覧",
    "ru": "Список серий {title}",
    "ar": "قائمة حلقات {title}",
    "zh-Hans": "{title}集数列表",
}


def normalize_metadata_locale(raw: str | None, *, default: str = "en") -> str:
    """Normalize any BCP-47 / language code to one of AnimeLab's 10 canonical locales."""
    val = (raw or "").strip().replace("_", "-")
    if not val or val.lower() == "auto":
        return default
    low = val.lower()
    if low.startswith("pt"):
        return "pt-BR"
    if low.startswith("zh"):
        return "zh-Hans"
    short = low.split("-", 1)[0]
    if short in _TMDB_LOCALE_MAP:
        return short
    return default


def tmdb_locale_for(locale: str) -> str:
    norm = normalize_metadata_locale(locale)
    return _TMDB_LOCALE_MAP.get(norm, "en-US")


def wikipedia_lang_for(locale: str) -> str:
    norm = normalize_metadata_locale(locale)
    return _WIKI_LANG_MAP.get(norm, "en")


def anizip_title_keys_for(locale: str) -> tuple[str, ...]:
    norm = normalize_metadata_locale(locale)
    return _ANIZIP_TITLE_KEYS.get(norm, ("en", "x-jat", "ja"))


def wikipedia_episode_list_query(locale: str, title: str) -> str:
    norm = normalize_metadata_locale(locale)
    template = _WIKI_EPISODE_LIST_QUERIES.get(norm, "List of {title} episodes")
    return template.format(title=(title or "").strip())
