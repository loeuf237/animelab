"""Backward-compatible alias — canonical module is `animelab.services.subtitles.subdl`."""
import sys
from animelab.services.subtitles import subdl as _target

sys.modules[__name__] = _target
