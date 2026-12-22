"""Bounded structured telemetry. Export accepts only an explicit field allowlist."""
from collections import deque, OrderedDict
from contextvars import ContextVar
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import re
import threading
import time
lazy import traceback
from typing import Any
from urllib.parse import urlsplit

lazy import structlog

_LOCK = threading.RLock()
_STRUCTLOG_CONFIGURED = False
_SECRETS = deque(maxlen=256)
_SAFE = re.compile(r'^[A-Za-z0-9_.:-]{1,255}$')
_ROUTE = re.compile(r'^/[A-Za-z0-9_./-]{0,119}$')
_URL = re.compile(r'https?://[^\s<>\"\']+')


current_trace_id: ContextVar[str] = ContextVar("current_trace_id", default="")


def get_trace_id() -> str:
    return current_trace_id.get()


def _ensure_structlog(force: bool = False):
    global _STRUCTLOG_CONFIGURED

    with _LOCK:
        if _STRUCTLOG_CONFIGURED and not force:
            return structlog
        structlog.configure(
            processors=[
                structlog.contextvars.merge_contextvars,
                structlog.stdlib.add_logger_name,
                structlog.stdlib.add_log_level,
                structlog.stdlib.PositionalArgumentsFormatter(),
                structlog.processors.StackInfoRenderer(),
                structlog.processors.format_exc_info,
                structlog.processors.KeyValueRenderer(sort_keys=True),
            ],
            wrapper_class=structlog.stdlib.BoundLogger,
            logger_factory=structlog.stdlib.LoggerFactory(),
            cache_logger_on_first_use=True,
        )
        _STRUCTLOG_CONFIGURED = True
        return structlog


def is_structlog_configured() -> bool:
    return _STRUCTLOG_CONFIGURED


def bind_log_context(**kwargs: Any) -> None:
    cleaned = {k: v for k, v in kwargs.items() if v is not None and v != ""}
    if cleaned:
        _ensure_structlog().contextvars.bind_contextvars(**cleaned)


def clear_log_context() -> None:
    _ensure_structlog().contextvars.clear_contextvars()


def unbind_log_context(*keys: str) -> None:
    if keys:
        _ensure_structlog().contextvars.unbind_contextvars(*keys)


def get_logger(name: str = "animelab"):
    return _ensure_structlog().stdlib.get_logger(name)


def remember_secret(value):
    if isinstance(value, str) and len(value) >= 4:
        with _LOCK:
            if value not in _SECRETS: _SECRETS.append(value)


def redact_text(value):
    text = str(value)
    # Header dumps and key/value credential lines are deliberately discarded.
    if re.search(r'(?i)(?:cookie|authorization|password|passwd|secret|access[_-]?token|animan[_-]?session)\s*[\"\']?\s*[:=]', text):
        return '[redacted sensitive log]'
    def origin(match):
        try: return urlsplit(match.group()).scheme + '://' + (urlsplit(match.group()).hostname or '[host]') + '/[resource]'
        except ValueError: return '[url]'
    text = _URL.sub(origin, text)
    with _LOCK:
        for secret in _SECRETS: text = text.replace(secret, '[redacted]')
    text = re.sub(r'(?i)([?&](?:token|key|signature|auth|session)[^=\s]*=)[^\s&]+', r'\1[redacted]', text)
    text = re.sub(r'(?i)Bearer\s+\S+', 'Bearer [redacted]', text)
    return text


def install_logging():
    previous = logging.getLogRecordFactory()
    if getattr(previous, '_animan_safe', False): return
    def factory(*args, **kwargs):
        record = previous(*args, **kwargs)
        if record.name == 'uvicorn.access' and isinstance(record.args, tuple) and len(record.args) == 5:
            client, method, path, version, status = record.args
            record.args = (client, method, str(path).split('?')[0], version, status)
        else:
            record.msg, record.args = redact_text(record.getMessage()), ()
        if record.exc_info:
            record.exc_text = redact_text(''.join(traceback.format_exception(*record.exc_info)))
            record.exc_info = None
        return record
    factory._animan_safe = True
    logging.setLogRecordFactory(factory)
    if _STRUCTLOG_CONFIGURED:
        _ensure_structlog(force=True)


def domain(url):
    if not isinstance(url,str): return ''
    try: return urlsplit(url or '').hostname or ''
    except ValueError: return ''


class Telemetry:
    def __init__(self, capacity=2000):
        self.events = deque(maxlen=capacity)
        self.phases = OrderedDict()
        self.lock = threading.RLock()

    def event(self, event, **fields):
        row = {'time': datetime.now(timezone.utc).isoformat(), 'event': event if _SAFE.fullmatch(event) else 'event'}
        for key in ('taskId','source','domain','phase','status','code','operation','errorType','traceId'):
            value = fields.get(key)
            if isinstance(value, str) and _SAFE.fullmatch(value):
                with _LOCK:
                    row[key] = 'redacted' if any(secret in value for secret in _SECRETS) else value
        route = fields.get('route')
        if isinstance(route, str):
            clean_route = route.split('?', 1)[0].split('#', 1)[0].strip()[:120]
            if _ROUTE.fullmatch(clean_route) and '..' not in clean_route:
                with _LOCK:
                    row['route'] = 'redacted' if any(secret in clean_route for secret in _SECRETS) else clean_route
        for key in ('durationMs','waitMs','count','attempt'):
            value = fields.get(key)
            if isinstance(value, (int,float)) and 0 <= value < 1e12: row[key] = round(value, 2)
        with self.lock: self.events.append(row)
        logging.getLogger('animelab.events').info(json.dumps(row, ensure_ascii=False))
        return row

    def task_phase(self, task):
        phase = task.phase or task.status.value.lower()
        current = (phase, task.status.value)
        context = {'taskId':task.id, 'source':task.source or 'unknown',
                   'domain':domain(task.verificationUrl or task.directDownloadUrl or task.fileUrl)}
        now = time.monotonic()
        with self.lock:
            old = self.phases.get(task.id)
            if old and old[:2] == current: return
            if old: self.event('phase_finished', **context, phase=old[0],status=old[1],durationMs=(now-old[2])*1000)
            self.event('phase_started', **context, phase=phase,status=task.status.value)
            self.phases[task.id] = (*current, now)
            self.phases.move_to_end(task.id)
            if len(self.phases) > 1000: self.phases.popitem(last=False)

    def snapshot(self):
        with self.lock: return [dict(row) for row in self.events]


def read_android_crash(data_dir):
    """Read and redact the bounded Android crash summary file if present."""
    if not data_dir:
        return None
    crash_file = Path(data_dir) / 'last_crash.json'
    try:
        if not crash_file.is_file() or crash_file.stat().st_size > 8192:
            return None
        raw = json.loads(crash_file.read_text(encoding='utf-8'))
        if not isinstance(raw, dict):
            return None
        out = {}
        for key in ('time', 'kind', 'thread', 'exception'):
            val = raw.get(key)
            if isinstance(val, str) and val.strip():
                out[key] = redact_text(val.strip())[:300]
        frames = raw.get('frames')
        if isinstance(frames, list):
            out['frames'] = [redact_text(str(f))[:240] for f in frames[:12]]
        return out or None
    except (OSError, ValueError, TypeError):
        return None


telemetry = Telemetry()
