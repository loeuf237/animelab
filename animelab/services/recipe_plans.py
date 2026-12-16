"""Backward-compatible alias — canonical module is `animelab.services.extensions.recipes.plans`."""
import sys
from animelab.services.extensions.recipes import plans as _target

sys.modules[__name__] = _target
