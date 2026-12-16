"""Backward-compatible alias — canonical module is `animelab.services.downloads.preferences`."""
import sys
from animelab.services.downloads import preferences as _target

sys.modules[__name__] = _target
