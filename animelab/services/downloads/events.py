"""Download task SSE subscription and lifecycle broadcast bus."""
from __future__ import annotations

import asyncio
from collections.abc import Iterable
import logging
from typing import List

from animelab.core import platform_events
from animelab.core.diagnostics import telemetry
from animelab.models.download_task import DownloadTask

logger = logging.getLogger("animelab.download_manager")


class DownloadEventBus:
    """Manages SSE subscriber queues and dispatches task progress/telemetry updates."""

    def __init__(self) -> None:
        self.subscribers: List[asyncio.Queue] = []

    def subscribe(self, initial_tasks: Iterable[DownloadTask] = ()) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        self.subscribers.append(q)
        for task in initial_tasks:
            q.put_nowait(task.to_dict())
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        if q in self.subscribers:
            self.subscribers.remove(q)

    def broadcast(self, task: DownloadTask) -> None:
        telemetry.task_phase(task)
        try:
            platform_events.progress(task)
        except Exception:
            logger.exception("Native download notification update failed")
        data = task.to_dict()
        for q in list(self.subscribers):
            try:
                q.put_nowait(data)
            except Exception:
                if q in self.subscribers:
                    self.subscribers.remove(q)
