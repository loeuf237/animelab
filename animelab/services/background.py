"""Backward-compatible alias — canonical module is `animelab.services.app.background`."""
import sys
from animelab.services.app import background as _target

sys.modules[__name__] = _target
