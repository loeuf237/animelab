"""Generic video extractor registry and base abstractions (plugins loaded dynamically)."""
lazy from . import base, registry, unpacking, ytdlp_fallback
lazy from .base import BaseVideoExtractor, ExtractorResult, resolve_effective_user_agent
lazy from .registry import ExtractorRegistry, extractor_registry

__all__ = [
    "base",
    "registry",
    "unpacking",
    "ytdlp_fallback",
    "BaseVideoExtractor",
    "ExtractorResult",
    "resolve_effective_user_agent",
    "ExtractorRegistry",
    "extractor_registry",
]
