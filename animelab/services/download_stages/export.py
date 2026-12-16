"""Backward-compatible alias — canonical module is `animelab.services.downloads.stages.export`."""
import sys
from animelab.services.downloads.stages import export as _target

sys.modules[__name__] = _target
