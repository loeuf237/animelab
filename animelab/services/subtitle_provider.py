"""Backward-compatible alias — canonical module is `animelab.services.subtitles.provider`."""
import sys
from animelab.services.subtitles import provider as _target

sys.modules[__name__] = _target
