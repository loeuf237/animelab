"""Backward-compatible alias — canonical module is `animelab.services.extensions.seanime.catalog`."""
import sys
from animelab.services.extensions.seanime import catalog as _target

sys.modules[__name__] = _target
