"""K10 — resource limits.

Sliding one-hour windows for model calls, tokens and model-seconds; at most
``max_concurrent`` model calls in flight (VRAM: one by default); an event rate
limit; a process-memory ceiling; and a GPU temperature back-off when a probe
is supplied.

The GPU probe is injected. In shadow mode the kernel process may not spawn
programs, so the default is "no probe". scripts/kernel_shadow.py passes an
``nvidia-smi`` probe, and the shadow guard allows exactly that argv and
nothing else.
"""

from __future__ import annotations

import collections
import shutil
import subprocess
import threading
from typing import Callable, Optional, Tuple

NVIDIA_SMI_ARGV = ("nvidia-smi", "--query-gpu=temperature.gpu,memory.used,memory.total,power.draw",
                   "--format=csv,noheader,nounits")


def nvidia_smi_probe() -> Optional[dict]:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        out = subprocess.run([exe] + list(NVIDIA_SMI_ARGV[1:]), capture_output=True,
                             text=True, timeout=5).stdout.strip().splitlines()[0]
        t, used, total, power = [x.strip() for x in out.split(",")]
        return {"temp_c": float(t), "mem_used_mb": float(used), "mem_total_mb": float(total),
                "power_w": float(power) if power not in ("[N/A]", "") else None}
    except Exception:
        return None


def _rss_mb() -> Optional[float]:
    try:
        import resource
        import sys
        r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return r / 1024 / 1024 if sys.platform == "darwin" else r / 1024
    except Exception:
        try:
            import psutil
            return psutil.Process().memory_info().rss / 2**20
        except Exception:
            return None


class ResourceManager:
    def __init__(self, clock, *, max_calls_per_hour: int = 60,
                 max_tokens_per_hour: int = 60_000, max_model_seconds_per_hour: float = 900,
                 max_concurrent: int = 1, max_events_per_minute: int = 600,
                 max_rss_mb: float = 1024, max_gpu_temp_c: float = 85,
                 gpu_probe: Optional[Callable[[], Optional[dict]]] = None):
        self.clock = clock
        self.max_calls = max_calls_per_hour
        self.max_tokens = max_tokens_per_hour
        self.max_model_s = max_model_seconds_per_hour
        self.max_concurrent = max_concurrent
        self.max_events = max_events_per_minute
        self.max_rss = max_rss_mb
        self.max_gpu_temp = max_gpu_temp_c
        self.gpu_probe = gpu_probe
        self._calls = collections.deque()       # (ts,)
        self._usage = collections.deque()       # (ts, tokens, seconds)
        self._events = collections.deque()
        self._in_flight = 0
        self._lock = threading.Lock()
        self.refusals = collections.Counter()

    def _trim(self, dq, window: float) -> None:
        now = self.clock()
        while dq and now - dq[0][0] > window:
            dq.popleft()

    def admit_model_call(self, est_tokens: int = 0) -> Tuple[bool, str]:
        with self._lock:
            self._trim(self._calls, 3600)
            self._trim(self._usage, 3600)
            tokens = sum(u[1] for u in self._usage)
            secs = sum(u[2] for u in self._usage)
            reason = ""
            if self._in_flight >= self.max_concurrent:
                reason = "a model call is already in flight"
            elif len(self._calls) >= self.max_calls:
                reason = f"hourly call budget ({self.max_calls}) spent"
            elif tokens + est_tokens > self.max_tokens:
                reason = f"hourly token budget ({self.max_tokens}) spent"
            elif secs >= self.max_model_s:
                reason = f"hourly model-time budget ({self.max_model_s}s) spent"
            else:
                gpu = self.gpu_probe() if self.gpu_probe else None
                if gpu and gpu.get("temp_c") is not None and gpu["temp_c"] >= self.max_gpu_temp:
                    reason = f"GPU at {gpu['temp_c']:.0f}C (limit {self.max_gpu_temp:.0f}C)"
            if reason:
                self.refusals[reason.split(" (")[0]] += 1
                return False, reason
            self._in_flight += 1
            self._calls.append((self.clock(),))
            return True, ""

    def release_model_call(self) -> None:
        with self._lock:
            self._in_flight = max(0, self._in_flight - 1)

    def charge(self, tokens: int, seconds: float) -> None:
        with self._lock:
            self._usage.append((self.clock(), int(tokens), float(seconds)))

    def admit_event(self) -> Tuple[bool, str]:
        with self._lock:
            self._trim(self._events, 60)
            if len(self._events) >= self.max_events:
                self.refusals["event rate"] += 1
                return False, f"event rate above {self.max_events}/min"
            self._events.append((self.clock(),))
        rss = _rss_mb()
        if rss is not None and rss > self.max_rss:
            self.refusals["memory"] += 1
            return False, f"kernel memory {rss:.0f}MB above {self.max_rss:.0f}MB"
        return True, ""

    def snapshot(self) -> dict:
        with self._lock:
            self._trim(self._calls, 3600)
            self._trim(self._usage, 3600)
            return {"calls_last_hour": len(self._calls),
                    "tokens_last_hour": sum(u[1] for u in self._usage),
                    "model_seconds_last_hour": round(sum(u[2] for u in self._usage), 2),
                    "in_flight": self._in_flight, "rss_mb": _rss_mb(),
                    "refusals": dict(self.refusals)}
