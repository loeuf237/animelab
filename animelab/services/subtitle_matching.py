"""Backward-compatible alias — canonical module is `animelab.services.subtitles.matching`."""
import sys
from animelab.services.subtitles import matching as _target

sys.modules[__name__] = _target
