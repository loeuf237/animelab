"""Backward-compatible alias — canonical module is `animelab.services.sources.registry`."""
import sys
from animelab.services.sources import registry as _target

sys.modules[__name__] = _target
