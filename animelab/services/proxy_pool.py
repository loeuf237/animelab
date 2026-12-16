"""Backward-compatible alias — canonical module is `animelab.services.network.proxy_pool`."""
import sys
from animelab.services.network import proxy_pool as _target

sys.modules[__name__] = _target
