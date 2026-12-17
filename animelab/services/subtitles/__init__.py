"""Subtitle matching, timing, sync, vault, and provider integrations."""
from animelab.lazy_facade import attach

__getattr__, __dir__, __all__ = attach(
    __name__,
    submodules=(
        "imports",
        "matching",
        "provider",
        "service",
        "subdl",
        "sync",
        "timing",
        "vault",
    ),
    submod_attrs={
        "service": ("normalize_subtitles", "subtitle_extension", "subtitle_language"),
    },
)
