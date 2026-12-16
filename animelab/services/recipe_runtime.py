"""Backward-compatible alias — canonical module is `animelab.services.extensions.recipes.runtime`."""
import sys
from animelab.services.extensions.recipes import runtime as _target

sys.modules[__name__] = _target
