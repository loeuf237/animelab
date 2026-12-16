"""Backward-compatible alias — canonical module is `animelab.services.downloads.manager`."""
import sys
from animelab.services.downloads import manager as _target

sys.modules[__name__] = _target
