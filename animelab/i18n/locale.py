"""Manifest-backed locale metadata, request-scoped detection, and ContextVar management."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
import json
import locale
import os
from pathlib import Path
import sys
from typing import Iterator

_FALLBACK_MANIFEST: dict[str, object] = {
    "sourceLanguage": "en",
    "defaultLanguage": "fr",
    "contributeUrl": "https://github.com/loeuf237/animelab/blob/main/docs/TRANSLATING.md",
    "languages": [
        {
            "code": "fr",
            "nativeName": "Français",
            "dir": "ltr",
            "fallback": ["en"],
            "tier": "official",
            "aliases": ["fr-FR", "fr-CA", "fr-BE", "fr-CH"],
        },
        {
            "code": "en",
            "nativeName": "English",
            "dir": "ltr",
            "fallback": ["fr"],
            "tier": "official",
            "aliases": ["en-US", "en-GB", "en-CA", "en-AU"],
        },
    ],
}


@dataclass(frozen=True, slots=True)
class LocaleMetadata:
    """Metadata describing a supported UI locale declared in `manifest.json`."""

    code: str
    native_name: str
    dir: str = "ltr"
    fallback: tuple[str, ...] = ("en",)
    tier: str = "community"
    aliases: tuple[str, ...] = ()

    def to_api_dict(self, completion: int | None = None) -> dict[str, object]:
        payload: dict[str, object] = {
            "code": self.code,
            "nativeName": self.native_name,
            "dir": self.dir,
            "fallback": list(self.fallback),
            "tier": self.tier,
        }
        if completion is not None:
            payload["completion"] = completion
        return payload


def resolve_locales_dir() -> Path:
    """Locate the bundled `animelab/locales` directory in source or PyInstaller builds."""
    direct = Path(__file__).resolve().parents[1] / "locales"
    if direct.is_dir():
        return direct
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bundled = Path(meipass) / "animelab" / "locales"
        if bundled.is_dir():
            return bundled
    return direct


def _load_manifest(locales_dir: Path | None = None) -> dict[str, object]:
    manifest_path = (locales_dir or resolve_locales_dir()) / "manifest.json"
    if manifest_path.is_file():
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and isinstance(raw.get("languages"), list):
            return raw
    return _FALLBACK_MANIFEST


def _build_registry() -> tuple[
    frozendict[str, LocaleMetadata],
    tuple[str, ...],
    tuple[str, ...],
    str,
    str,
    str,
    frozendict[str, str],
    frozendict[str, str],
]:
    raw = _load_manifest()
    source_language = str(raw.get("sourceLanguage") or "en")
    default_language = str(raw.get("defaultLanguage") or "fr")
    contribute_url = str(
        raw.get("contributeUrl")
        or "https://github.com/loeuf237/animelab/blob/main/docs/TRANSLATING.md"
    )
    entries = raw.get("languages")
    metadata: dict[str, LocaleMetadata] = {}
    exact_lookup: dict[str, str] = {}
    primary_lookup: dict[str, str] = {}
    if isinstance(entries, list):
        for item in entries:
            if not isinstance(item, dict) or not item.get("code"):
                continue
            code = str(item["code"]).strip()
            direction = "rtl" if str(item.get("dir", "ltr")).lower() == "rtl" else "ltr"
            tier = "official" if str(item.get("tier", "community")).lower() == "official" else "community"
            fallback_raw = item.get("fallback") or ["en"]
            fallback = tuple(str(f).strip() for f in fallback_raw if str(f).strip())
            aliases_raw = item.get("aliases") or []
            aliases = tuple(str(a).strip() for a in aliases_raw if str(a).strip())
            meta = LocaleMetadata(
                code=code,
                native_name=str(item.get("nativeName") or code),
                dir=direction,
                fallback=fallback,
                tier=tier,
                aliases=aliases,
            )
            metadata[code] = meta
            exact_lookup[code.lower()] = code
            primary_lookup.setdefault(code.lower().split("-")[0], code)
            for alias in aliases:
                lowered = alias.lower().replace("_", "-")
                exact_lookup.setdefault(lowered, code)
                primary_lookup.setdefault(lowered.split("-")[0], code)
    supported = tuple(metadata.keys())
    official = tuple(code for code, meta in metadata.items() if meta.tier == "official")
    if default_language not in metadata and supported:
        default_language = supported[0]
    if source_language not in metadata and supported:
        source_language = supported[0]
    return (
        frozendict(metadata),
        supported,
        official,
        source_language,
        default_language,
        contribute_url,
        frozendict(exact_lookup),
        frozendict(primary_lookup),
    )


(
    LOCALE_METADATA,
    SUPPORTED_LANGUAGES,
    OFFICIAL_LANGUAGES,
    SOURCE_LANGUAGE,
    DEFAULT_LANGUAGE,
    CONTRIBUTE_URL,
    _EXACT_LOOKUP,
    _PRIMARY_LOOKUP,
) = _build_registry()

current_request_lang: ContextVar[str] = ContextVar("current_request_lang", default="")


def match_supported_language(tag: str | None) -> str | None:
    """Resolve a BCP-47/POSIX locale tag (e.g. `pt-br`, `zh_CN.UTF-8`, `es-MX`) to its canonical code."""
    if not tag or not isinstance(tag, str):
        return None
    cleaned = tag.strip().split(".")[0].split("@")[0].replace("_", "-").lower()
    if not cleaned or cleaned in ("*", "c", "posix"):
        return None
    if cleaned in _EXACT_LOOKUP:
        return _EXACT_LOOKUP[cleaned]
    primary = cleaned.split("-")[0]
    return _PRIMARY_LOOKUP.get(primary)


def current_lang(default: str = DEFAULT_LANGUAGE) -> str:
    """Return the active request language, or *default* when outside a request."""
    matched = match_supported_language(current_request_lang.get())
    return matched if matched else default


@contextmanager
def locale_context(lang: str) -> Iterator[str]:
    """Temporarily bind *lang* to the current async/thread execution context."""
    resolved = match_supported_language(lang) or DEFAULT_LANGUAGE
    token = current_request_lang.set(resolved)
    try:
        yield resolved
    finally:
        current_request_lang.reset(token)


def detect_client_language(accept_language: str | None = None) -> str:
    """Detect the best matching supported language from HTTP Accept-Language or OS locale."""
    if accept_language and accept_language.strip():
        try:
            langs_with_weights: list[tuple[str, float]] = []
            for item in accept_language.split(","):
                parts = item.strip().split(";")
                tag = parts[0].strip().lower()
                q = 1.0
                for param in parts[1:]:
                    cleaned = param.strip()
                    if cleaned.startswith("q="):
                        try:
                            q = float(cleaned[2:])
                        except ValueError:
                            pass
                if tag:
                    langs_with_weights.append((tag, q))

            if langs_with_weights:
                langs_with_weights.sort(key=lambda pair: pair[1], reverse=True)
                top_q = langs_with_weights[0][1]
                for tag, q in langs_with_weights:
                    if q == top_q and match_supported_language(tag) == "fr":
                        return "fr"
                for tag, _q in langs_with_weights:
                    matched = match_supported_language(tag)
                    if matched:
                        return matched
                return "en" if "en" in LOCALE_METADATA else DEFAULT_LANGUAGE
        except Exception:
            pass

    try:
        sys_lang = (
            os.environ.get("LC_ALL")
            or os.environ.get("LC_MESSAGES")
            or os.environ.get("LANG")
            or ""
        )
        if not sys_lang:
            loc = locale.getlocale()[0]
            sys_lang = loc or ""
        matched_sys = match_supported_language(sys_lang)
        if matched_sys:
            return matched_sys
    except Exception:
        pass

    return "en" if "en" in LOCALE_METADATA else DEFAULT_LANGUAGE


def resolve_language(
    query_param: str | None = None,
    cookie_lang: str | None = None,
    accept_language: str | None = None,
) -> str:
    """Resolve effective language: query param > cookie > Accept-Language/OS locale."""
    matched_query = match_supported_language(query_param)
    if matched_query:
        return matched_query
    matched_cookie = match_supported_language(cookie_lang)
    if matched_cookie:
        return matched_cookie
    return detect_client_language(accept_language)
