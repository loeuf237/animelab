"""Backward-compatible alias — canonical module is `animelab.services.extensions.android`."""
import sys
from animelab.services.extensions import android as _target

sys.modules[__name__] = _target
