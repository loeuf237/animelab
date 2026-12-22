"""Subtitle matching, timing, sync, vault, and provider integrations (PEP 810 lazy)."""
lazy from . import (
    imports,
    matching,
    provider,
    service,
    subdl,
    sync,
    timing,
    vault,
)
lazy from .service import normalize_subtitles, subtitle_extension, subtitle_language

__all__ = [
    "imports",
    "matching",
    "provider",
    "service",
    "subdl",
    "sync",
    "timing",
    "vault",
    "normalize_subtitles",
    "subtitle_extension",
    "subtitle_language",
]
