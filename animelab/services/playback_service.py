"""Backward-compatible alias — canonical module is `animelab.services.media.playback`."""
import sys
from animelab.services.media import playback as _target

sys.modules[__name__] = _target
