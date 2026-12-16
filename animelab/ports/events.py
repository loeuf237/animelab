"""Structural protocol for bounded structured telemetry and lifecycle events."""
from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class TelemetryPort(Protocol):
    def event(self, event: str, **fields: Any) -> dict[str, Any]: ...

    def task_phase(self, task: Any) -> None: ...

    def snapshot(self) -> list[dict[str, Any]]: ...
