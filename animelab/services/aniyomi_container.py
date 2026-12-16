"""Backward-compatible alias — canonical module is `animelab.services.extensions.aniyomi.container`."""
import sys
from animelab.services.extensions.aniyomi import container as _target

sys.modules[__name__] = _target
