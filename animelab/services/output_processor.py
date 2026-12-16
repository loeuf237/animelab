"""Backward-compatible alias — canonical module is `animelab.services.media.output_processor`."""
import sys
from animelab.services.media import output_processor as _target

sys.modules[__name__] = _target
