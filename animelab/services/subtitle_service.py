"""Backward-compatible alias — canonical module is `animelab.services.subtitles.service`."""
import sys
from animelab.services.subtitles import service as _target

sys.modules[__name__] = _target
