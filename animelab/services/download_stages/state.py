"""Backward-compatible alias — canonical module is `animelab.services.downloads.stages.state`."""
import sys
from animelab.services.downloads.stages import state as _target

sys.modules[__name__] = _target
