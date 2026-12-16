"""Backward-compatible alias — canonical module is `animelab.services.media.external_player`."""
import sys
from animelab.services.media import external_player as _target

sys.modules[__name__] = _target
