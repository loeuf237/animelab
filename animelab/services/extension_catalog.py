"""Backward-compatible alias — canonical module is `animelab.services.extensions.catalog`."""
import sys
from animelab.services.extensions import catalog as _target

sys.modules[__name__] = _target
