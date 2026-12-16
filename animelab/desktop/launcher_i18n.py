"""Small native UI catalogue backed by shared `animelab/locales/*/desktop.json`."""
import locale

from animelab.i18n import SUPPORTED_LANGUAGES, match_supported_language, translator

TEXT = {
    lang: translator.get_namespace("desktop", lang)
    for lang in SUPPORTED_LANGUAGES
}


def language(value="auto"):
    matched = match_supported_language(value) if value and value != "auto" else None
    if matched:
        return matched
    matched_os = match_supported_language(locale.getlocale()[0] or "")
    return matched_os or "en"
