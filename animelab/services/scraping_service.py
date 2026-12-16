"""Backward-compatible alias — canonical module is `animelab.services.sources.french_manga`."""
import sys
from animelab.services.sources import french_manga as _target

sys.modules[__name__] = _target
