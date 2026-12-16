"""Backward-compatible alias — canonical module is `animelab.services.media.integrity`."""
import sys
from animelab.services.media import integrity as _target

sys.modules[__name__] = _target
