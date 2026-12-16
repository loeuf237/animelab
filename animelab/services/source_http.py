"""Backward-compatible alias — canonical module is `animelab.services.network.http`."""
import sys
from animelab.services.network import http as _target

sys.modules[__name__] = _target
