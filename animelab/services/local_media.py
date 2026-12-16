"""Backward-compatible alias — canonical module is `animelab.services.media.local`."""
import sys
from animelab.services.media import local as _target

sys.modules[__name__] = _target
