"""Backward-compatible alias — canonical module is `animelab.services.subtitles.vault`."""
import sys
from animelab.services.subtitles import vault as _target

sys.modules[__name__] = _target
