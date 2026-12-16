"""Backward-compatible alias — canonical module is `animelab.services.extensions.media`."""
import sys
from animelab.services.extensions import media as _target

sys.modules[__name__] = _target
