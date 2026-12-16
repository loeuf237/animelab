"""Backward-compatible alias — canonical module is `animelab.services.subtitles.timing`."""
import sys
from animelab.services.subtitles import timing as _target

sys.modules[__name__] = _target
