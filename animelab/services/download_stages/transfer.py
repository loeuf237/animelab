"""Backward-compatible alias — canonical module is `animelab.services.downloads.stages.transfer`."""
import sys
from animelab.services.downloads.stages import transfer as _target

sys.modules[__name__] = _target
