"""Backward-compatible alias — canonical module is `animelab.services.downloads.backends`."""
import sys
from animelab.services.downloads import backends as _target

sys.modules[__name__] = _target
