"""Backward-compatible alias — canonical module is `animelab.services.extensions.seanime.service`."""
import sys
from animelab.services.extensions.seanime import service as _target

sys.modules[__name__] = _target
