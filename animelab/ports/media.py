"""Structural protocol for platform FFmpeg/FFprobe execution adapters."""
from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class MediaPlatform(Protocol):
    def is_native(self) -> bool: ...

    def which(self, name: str) -> str | None: ...

    def capabilities(self) -> dict[str, Any]: ...

    def run(
        self,
        args: Sequence[str],
        *,
        capture_output: bool = True,
        text: bool = True,
        timeout: float = 30,
        check: bool = False,
        cwd: str | None = None,
        cancel: Callable[[], bool] | None = None,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> Any: ...
