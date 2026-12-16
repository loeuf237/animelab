"""Backward-compatible alias — canonical module is `animelab.services.library.watchdog`."""
import sys
from animelab.services.library import watchdog as _target

sys.modules[__name__] = _target
