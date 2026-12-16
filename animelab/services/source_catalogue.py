"""Backward-compatible alias — canonical module is `animelab.services.sources.catalogue`."""
import sys
from animelab.services.sources import catalogue as _target

sys.modules[__name__] = _target
