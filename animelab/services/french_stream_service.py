"""Backward-compatible alias — canonical module is `animelab.services.sources.french_stream`."""
import sys
from animelab.services.sources import french_stream as _target

sys.modules[__name__] = _target
