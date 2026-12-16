"""Backward-compatible alias — canonical module is `animelab.services.sources.settings`."""
import sys
from animelab.services.sources import settings as _target

sys.modules[__name__] = _target
