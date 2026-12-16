"""Backward-compatible alias — canonical module is `animelab.services.extensions.service`."""
import sys
from animelab.services.extensions import service as _target

sys.modules[__name__] = _target
