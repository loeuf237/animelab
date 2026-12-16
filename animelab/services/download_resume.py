"""Backward-compatible alias — canonical module is `animelab.services.downloads.resume`."""
import sys
from animelab.services.downloads import resume as _target

sys.modules[__name__] = _target
