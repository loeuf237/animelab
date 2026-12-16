"""Backward-compatible alias — canonical module is `animelab.services.library.service`."""
import sys
from animelab.services.library import service as _target

sys.modules[__name__] = _target
