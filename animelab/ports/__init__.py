"""Architectural port interfaces (Protocols) decoupling services from concrete adapters."""
from __future__ import annotations

from animelab.ports.events import TelemetryPort
from animelab.ports.media import MediaPlatform
from animelab.ports.source import SourceProvider

__all__ = [
    "MediaPlatform",
    "SourceProvider",
    "TelemetryPort",
]
