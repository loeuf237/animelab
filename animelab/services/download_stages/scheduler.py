"""Backward-compatible alias — canonical module is `animelab.services.downloads.stages.scheduler`."""
import sys
from animelab.services.downloads.stages import scheduler as _target

sys.modules[__name__] = _target
