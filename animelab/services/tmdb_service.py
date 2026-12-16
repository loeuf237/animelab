"""Backward-compatible alias — canonical module is `animelab.services.sources.tmdb`."""
import sys
from animelab.services.sources import tmdb as _target

sys.modules[__name__] = _target
