"""Backward-compatible alias — canonical module is `animelab.services.app.updates`."""
import sys
from animelab.services.app import updates as _target

sys.modules[__name__] = _target
