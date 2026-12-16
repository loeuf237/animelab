"""Backward-compatible alias — canonical module is `animelab.services.extensions.versions`."""
import sys
from animelab.services.extensions import versions as _target

sys.modules[__name__] = _target
