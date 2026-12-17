"""Video extractor registry and host adapters loaded lazily via SPEC-1 facade."""
from typing import TYPE_CHECKING

from animelab.lazy_facade import attach

if TYPE_CHECKING:
    from animelab.services.extractors.base import BaseVideoExtractor, ExtractorResult
    from animelab.services.extractors.registry import ExtractorRegistry, extractor_registry

__getattr__, __dir__, __all__ = attach(
    __name__,
    submodules=(
        "base",
        "doodstream",
        "filemoon",
        "kwik",
        "lulustream",
        "mailru",
        "mp4upload",
        "registry",
        "sendvid",
        "sibnet",
        "streamtape",
        "unpacking",
        "uqload",
        "vidmoly",
        "voe",
        "ytdlp_fallback",
    ),
    submod_attrs={
        "base": ("BaseVideoExtractor", "ExtractorResult", "resolve_effective_user_agent"),
        "registry": ("ExtractorRegistry", "extractor_registry"),
    },
)
