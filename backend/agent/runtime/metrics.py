"""阶段 3 · 轻量进程内指标（零新增依赖，重启后重置）。"""
from __future__ import annotations

import time
from collections import defaultdict, deque
from threading import Lock

_LOCK = Lock()
_COUNTERS: dict[str, int] = defaultdict(int)
_TIMINGS: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=500))
_STARTED: dict[str, float] = {}


def inc(name: str, value: int = 1) -> None:
    with _LOCK:
        _COUNTERS[name] += value


def observe(name: str, seconds: float) -> None:
    with _LOCK:
        _TIMINGS[name].append(round(seconds * 1000, 3))


def timer_start(key: str) -> None:
    _STARTED[key] = time.monotonic()


def timer_end(key: str, metric_name: str) -> None:
    started = _STARTED.pop(key, None)
    if started is not None:
        observe(metric_name, time.monotonic() - started)


def snapshot() -> dict:
    with _LOCK:
        counters = dict(_COUNTERS)
        timings = {}
        for name, values in _TIMINGS.items():
            items = list(values)
            timings[name] = {
                "count": len(items),
                "avg_ms": round(sum(items) / len(items), 3) if items else 0,
                "max_ms": max(items) if items else 0,
            }
    return {"counters": counters, "timings": timings, "generated_at": int(time.time())}
