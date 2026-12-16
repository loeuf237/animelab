"""Backward-compatible alias — canonical module is `animelab.services.media.output_profiles`."""
import sys
from animelab.services.media import output_profiles as _target

sys.modules[__name__] = _target
