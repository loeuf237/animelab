"""DownloadScheduler: extracted stage with a compatibility coordinator context."""
from __future__ import annotations
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from animelab.services.downloads.manager import DownloadManagerService

from animelab.services.downloads.stages.state import transition
import asyncio
from contextlib import asynccontextmanager
from animelab.services.app.background import spawn
import logging
from datetime import datetime, timezone
from typing import List


from animelab.models.download_task import DownloadStatus, ensure_utc
from animelab.services.library.service import library_service

logger = logging.getLogger("animelab.download.scheduler")


class DownloadScheduler:
    def __init__(self, manager: DownloadManagerService):
        self.manager = manager
        self.lock = asyncio.Lock()
        self.workers = {}
        self.network_tasks = set()
        self.closing = False
        self.resource_waiters = []

    def active_network(self):
        return self.network_tasks | {task.id for task in self.manager.tasks.values()
            if task.status in (DownloadStatus.DOWNLOADING, DownloadStatus.RETRYING)
            and task.phase not in ('verifying', 'muxing', 'exporting', 'preparing_output', 'waiting_resources')}

    @asynccontextmanager
    async def resource_network(self, task):
        from animelab.services.media.execution import MediaInterrupted
        self.resource_waiters.append(task.id)
        task.phase = 'waiting_resources'
        try:
            while True:
                if self.closing or task.paused or task.cancelled:
                    raise MediaInterrupted('Récupération de piste interrompue')
                async with self.lock:
                    if self.resource_waiters[0] == task.id and len(self.active_network()) < self.manager.max_concurrent_downloads:
                        self.resource_waiters.remove(task.id)
                        self.network_tasks.add(task.id)
                        break
                await asyncio.sleep(.05)
            yield
        finally:
            if task.id in self.resource_waiters:
                self.resource_waiters.remove(task.id)
            task.phase = 'preparing_output'
            self.release_network(task.id)

    _QUEUED_STATUSES = (DownloadStatus.PENDING, DownloadStatus.PAUSED, DownloadStatus.SCHEDULED)

    def _is_queued(self, task_id: str) -> bool:
        task = self.manager.tasks.get(task_id)
        return task is not None and task.status in self._QUEUED_STATUSES

    def _broadcast_order_snapshot(self, task_ids: List[str]):
        ctx = self.manager
        for tid in task_ids:
            task = ctx.tasks.get(tid)
            if task:
                ctx.broadcast_update(task)

    def _partition_order(self) -> tuple[List[str], List[str], List[str]]:
        """Split task_order into (active_ids, queued_ids, other_ids) preserving relative order."""
        ctx = self.manager
        active, queued, other = [], [], []
        for tid in ctx.task_order:
            task = ctx.tasks.get(tid)
            if task is None:
                continue
            if task.status in (DownloadStatus.DOWNLOADING, DownloadStatus.RETRYING, DownloadStatus.MUXING):
                active.append(tid)
            elif task.status in self._QUEUED_STATUSES:
                queued.append(tid)
            else:
                other.append(tid)
        return active, queued, other

    def move_task_to_top(self, task_id: str) -> bool:
        ctx = self.manager
        if not self._is_queued(task_id):
            return False
        active, queued, other = self._partition_order()
        if task_id not in queued:
            return False
        queued.remove(task_id)
        queued.insert(0, task_id)
        ctx.task_order = active + queued + other
        ctx._trigger_process_queue()
        self._broadcast_order_snapshot([task_id])
        return True

    def move_task_to_bottom(self, task_id: str) -> bool:
        ctx = self.manager
        if not self._is_queued(task_id):
            return False
        active, queued, other = self._partition_order()
        if task_id not in queued:
            return False
        queued.remove(task_id)
        queued.append(task_id)
        ctx.task_order = active + queued + other
        ctx._trigger_process_queue()
        self._broadcast_order_snapshot([task_id])
        return True

    def _matches_series(self, task_id: str, anime_name: str, source: str | None = None) -> bool:
        task = self.manager.tasks.get(task_id)
        if task is None:
            return False
        if (task.animeName or "").strip().lower() != anime_name.strip().lower():
            return False
        if source and (task.source or "").strip().lower() != source.strip().lower():
            return False
        return True

    def move_series_to_top(self, anime_name: str, source: str | None = None) -> List[str]:
        ctx = self.manager
        if not anime_name:
            return []
        active, queued, other = self._partition_order()
        series_ids = [tid for tid in queued if self._matches_series(tid, anime_name, source)]
        if not series_ids:
            return []
        remaining = [tid for tid in queued if tid not in series_ids]
        ctx.task_order = active + series_ids + remaining + other
        ctx._trigger_process_queue()
        self._broadcast_order_snapshot(series_ids)
        return series_ids

    def move_series_to_bottom(self, anime_name: str, source: str | None = None) -> List[str]:
        ctx = self.manager
        if not anime_name:
            return []
        active, queued, other = self._partition_order()
        series_ids = [tid for tid in queued if self._matches_series(tid, anime_name, source)]
        if not series_ids:
            return []
        remaining = [tid for tid in queued if tid not in series_ids]
        ctx.task_order = active + remaining + series_ids + other
        ctx._trigger_process_queue()
        self._broadcast_order_snapshot(series_ids)
        return series_ids

    def move_source_group(self, source: str, direction: str) -> bool:
        ctx = self.manager
        target_src = (source or "").strip().lower()
        if not target_src or direction not in ("up", "down"):
            return False
        active, queued, other = self._partition_order()
        if not queued:
            return False
        groups: List[tuple[str, List[str]]] = []
        index_by_source: dict[str, int] = {}
        for tid in queued:
            src = (ctx.tasks[tid].source or "unknown").strip().lower()
            if src not in index_by_source:
                index_by_source[src] = len(groups)
                groups.append((src, []))
            groups[index_by_source[src]][1].append(tid)
        if target_src not in index_by_source:
            return False
        idx = index_by_source[target_src]
        swap_idx = idx - 1 if direction == "up" else idx + 1
        if swap_idx < 0 or swap_idx >= len(groups):
            return False
        groups[idx], groups[swap_idx] = groups[swap_idx], groups[idx]
        reordered_queued = [tid for _, tids in groups for tid in tids]
        ctx.task_order = active + reordered_queued + other
        ctx._trigger_process_queue()
        self._broadcast_order_snapshot(groups[swap_idx][1])
        return True

    def cancel_series(self, anime_name: str, source: str | None = None) -> int:
        ctx = self.manager
        if not anime_name:
            return 0
        cancellable = [
            tid for tid in list(ctx.task_order)
            if self._matches_series(tid, anime_name, source)
            and ctx.tasks[tid].status in (
                DownloadStatus.PENDING,
                DownloadStatus.PAUSED,
                DownloadStatus.SCHEDULED,
                DownloadStatus.DOWNLOADING,
                DownloadStatus.RETRYING,
                DownloadStatus.VERIFICATION_REQUIRED,
            )
        ]
        cancelled = 0
        for tid in cancellable:
            if ctx.cancel_download(tid):
                cancelled += 1
        return cancelled

    def reorder_tasks(self, ordered_ids: List[str]):
        ctx = self.manager
        active, queued, other = self._partition_order()
        queued_set = set(queued)
        new_queued = [tid for tid in ordered_ids if tid in queued_set]
        for tid in queued:
            if tid not in new_queued:
                new_queued.append(tid)
        ctx.task_order = active + new_queued + other
        ctx._trigger_process_queue()


    def release_network(self, task_id):
        self.network_tasks.discard(task_id)
        self.manager._trigger_process_queue()

    async def process_queue(self):
        ctx = self.manager
        if self.closing:
            return
        async with self.lock:
            active = self.active_network()
            slots = max(0, ctx.max_concurrent_downloads - len(active) - len(self.resource_waiters))
            for task_id in list(ctx.task_order):
                if slots <= 0:
                    break
                task = ctx.tasks.get(task_id)
                if task is None or task.status != DownloadStatus.PENDING or task_id in self.workers:
                    continue
                if ctx._has_destination_conflict(task):
                    ctx._pause_destination_conflict(task)
                    continue
                from animelab.services.downloads.stages.state import transition
                transition(task, DownloadStatus.DOWNLOADING)
                task.phase = 'resolving'
                library_service.save_task(task)
                ctx.broadcast_update(task)
                self.network_tasks.add(task_id)
                slots -= 1
                job = spawn(ctx._execute_download(task), name=f'download-{task.id}')
                self.workers[task_id] = job
                def finished(result, identity=task_id):
                    if self.workers.get(identity) is result:
                        self.workers.pop(identity, None)
                    self.release_network(identity)
                job.add_done_callback(finished)

    async def close(self):
        self.closing = True
        jobs = list(self.workers.values())
        for job in jobs:
            job.cancel()
        await asyncio.gather(*jobs, return_exceptions=True)
        # Native jobs retain their permits until actual completion. Their tasks
        # have been marked paused so they cannot publish after cancellation.
        remaining = list(self.manager._media_jobs.values()) + list(self.manager._native_exports.values())
        await asyncio.gather(*remaining, return_exceptions=True)


    async def check_scheduled_tasks(self):
        ctx = self.manager
        now = datetime.now(timezone.utc)
        for t in ctx.tasks.values():
            if t.status == DownloadStatus.SCHEDULED and t.scheduledStartTime:
                if ensure_utc(t.scheduledStartTime) <= now:
                    transition(t, DownloadStatus.PENDING)
                    library_service.save_task(t)
                    ctx.broadcast_update(t)
        await ctx.process_queue()
