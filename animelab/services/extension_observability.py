"""Backward-compatible alias — canonical module is `animelab.services.extensions.observability`."""
import sys
from animelab.services.extensions import observability as _target

sys.modules[__name__] = _target
