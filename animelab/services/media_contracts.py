"""Backward-compatible alias — canonical module is `animelab.services.media.contracts`."""
import sys
from animelab.services.media import contracts as _target

sys.modules[__name__] = _target
