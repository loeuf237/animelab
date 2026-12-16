"""Backward-compatible alias — canonical module is `animelab.services.subtitles.imports`."""
import sys
from animelab.services.subtitles import imports as _target

sys.modules[__name__] = _target
