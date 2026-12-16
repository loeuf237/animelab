"""Backward-compatible alias — canonical module is `animelab.services.extensions.aniyomi.dex_parser`."""
import sys
from animelab.services.extensions.aniyomi import dex_parser as _target

sys.modules[__name__] = _target
