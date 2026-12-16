"""Backward-compatible alias — canonical module is `animelab.services.media.execution`."""
import sys
from animelab.services.media import execution as _target

sys.modules[__name__] = _target
