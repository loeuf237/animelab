"""Backward-compatible facade re-exporting `SubtitleError` from `animelab.errors`."""
from animelab.errors import SubtitleError

__all__ = ["SubtitleError"]
