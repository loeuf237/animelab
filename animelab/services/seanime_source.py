"""Backward-compatible alias — canonical module is `animelab.services.extensions.seanime.source`."""
import sys
from animelab.services.extensions.seanime import source as _target

sys.modules[__name__] = _target
