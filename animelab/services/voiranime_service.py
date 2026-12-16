"""Backward-compatible alias — canonical module is `animelab.services.sources.voiranime`."""
import sys
from animelab.services.sources import voiranime as _target

sys.modules[__name__] = _target
