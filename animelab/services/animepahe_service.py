"""Backward-compatible alias — canonical module is `animelab.services.sources.animepahe`."""
import sys
from animelab.services.sources import animepahe as _target

sys.modules[__name__] = _target
