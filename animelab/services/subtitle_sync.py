"""Backward-compatible alias — canonical module is `animelab.services.subtitles.sync`."""
import sys
from animelab.services.subtitles import sync as _target

sys.modules[__name__] = _target
