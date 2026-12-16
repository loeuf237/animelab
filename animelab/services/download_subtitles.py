"""Backward-compatible alias — canonical module is `animelab.services.downloads.subtitles`."""
import sys
from animelab.services.downloads import subtitles as _target

sys.modules[__name__] = _target
