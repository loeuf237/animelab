"""Backward-compatible alias — canonical module is `animelab.services.network.verification.browser`."""
import sys
from animelab.services.network.verification import browser as _target

sys.modules[__name__] = _target
