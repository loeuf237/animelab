"""Request-scoped locale detection, resolution, and ContextVar management."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
import locale
import os
from typing import Iterator

SUPPORTED_LANGUAGES: tuple[str, ...] = ("fr", "en")
DEFAULT_LANGUAGE: str = "fr"

current_request_lang: ContextVar[str] = ContextVar("current_request_lang", default="")


def current_lang(default: str = DEFAULT_LANGUAGE) -> str:
    """Return the active request language, or *default* when outside a request."""
    ctx = current_request_lang.get()
    return ctx if ctx in SUPPORTED_LANGUAGES else default


@contextmanager
def locale_context(lang: str) -> Iterator[str]:
    """Temporarily bind *lang* to the current async/thread execution context."""
    resolved = lang if lang in SUPPORTED_LANGUAGES else DEFAULT_LANGUAGE
    token = current_request_lang.set(resolved)
    try:
        yield resolved
    finally:
        current_request_lang.reset(token)


def detect_client_language(accept_language: str | None = None) -> str:
    """Detect whether the caller prefers French or English from headers or OS locale."""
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
                    if q == top_q and tag.startswith("fr"):
                        return "fr"
                if langs_with_weights[0][0].startswith("fr"):
                    return "fr"
                return "en"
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
        if sys_lang.lower().startswith("fr"):
            return "fr"
    except Exception:
        pass

    return "en"


def resolve_language(
    query_param: str | None = None,
    cookie_lang: str | None = None,
    accept_language: str | None = None,
) -> str:
    """Resolve effective language: query param > cookie > Accept-Language/OS locale."""
    if query_param and query_param in SUPPORTED_LANGUAGES:
        return query_param
    if cookie_lang and cookie_lang in SUPPORTED_LANGUAGES:
        return cookie_lang
    return detect_client_language(accept_language)
