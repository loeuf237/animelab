"""Backward-compatible alias — canonical module is `animelab.services.extensions.seanime.runtime`."""
import sys
from animelab.services.extensions.seanime import runtime as _target

sys.modules[__name__] = _target
