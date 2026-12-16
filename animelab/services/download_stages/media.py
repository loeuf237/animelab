"""Backward-compatible alias — canonical module is `animelab.services.downloads.stages.media`."""
import sys
from animelab.services.downloads.stages import media as _target

sys.modules[__name__] = _target
