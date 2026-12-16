"""Backward-compatible alias — canonical module is `animelab.services.app.preferences`."""
import sys
from animelab.services.app import preferences as _target

sys.modules[__name__] = _target
