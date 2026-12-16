"""Backward-compatible alias — canonical module is `animelab.services.extensions.references`."""
import sys
from animelab.services.extensions import references as _target

sys.modules[__name__] = _target
