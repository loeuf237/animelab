"""Backward-compatible alias — canonical module is `animelab.services.sources.resolvers`."""
import sys
from animelab.services.sources import resolvers as _target

sys.modules[__name__] = _target
