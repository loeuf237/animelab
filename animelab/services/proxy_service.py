"""Backward-compatible alias — canonical module is `animelab.services.network.proxy`."""
import sys
from animelab.services.network import proxy as _target

sys.modules[__name__] = _target
