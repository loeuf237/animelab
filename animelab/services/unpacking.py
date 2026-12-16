"""Backward-compatible alias — canonical module is `animelab.services.extractors.unpacking`."""
import sys
from animelab.services.extractors import unpacking as _target

sys.modules[__name__] = _target
