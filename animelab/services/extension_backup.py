"""Backward-compatible alias — canonical module is `animelab.services.extensions.backup`."""
import sys
from animelab.services.extensions import backup as _target

sys.modules[__name__] = _target
