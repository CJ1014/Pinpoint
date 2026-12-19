"""K02 — typed events with priority, routing and recording.

Events are immutable records. The bus keeps a priority queue (lower number =
more urgent; ties broken by arrival order), records every event in the store's
hash-chained log *before* anyone handles it, and routes to subscribers by type.

Reuse: ``from_monitoring(Event)`` adapts the existing
``pinpoint.monitoring.events.Event`` so the existing watchers' output can feed
the kernel without changing them.
"""

from __future__ import annotations

import heapq
import itertools
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

# Priorities
P_EMERGENCY = 0     # emergency stop, safety
P_CJ = 10           # CJ is talking: pre-empts everything else
P_FAILURE = 20      # something CJ cares about broke
P_CHANGE = 40       # ordinary environment change
P_ROUTINE = 60      # periodic, expected
P_BACKGROUND = 90   # housekeeping

SEVERITIES = ("info", "warning", "critical")

# Event types the kernel understands. Unknown types are accepted (and attended
# to as novel), never dropped.
CJ_MESSAGE = "cj.message"
OBSERVATION = "world.observation"       # payload: subject, predicate, value
TOOL_RESULT = "tool.result"
FAILURE = "world.failure"
SCREEN = "perception.screen"            # opt-in screen awareness
TICK = "clock.tick"
MODEL_STATUS = "model.status"

_DEFAULT_PRIORITY = {CJ_MESSAGE: P_CJ, FAILURE: P_FAILURE, OBSERVATION: P_CHANGE,
                     TOOL_RESULT: P_CHANGE, SCREEN: P_CHANGE, TICK: P_BACKGROUND,
                     MODEL_STATUS: P_CHANGE}


@dataclass(frozen=True)
class KernelEvent:
    type: str
    source: str
    payload: Dict[str, Any] = field(default_factory=dict)
    priority: int = -1
    severity: str = "info"
    parent: Optional[str] = None
    ts: float = 0.0
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])

    def with_defaults(self, now: float) -> "KernelEvent":
        pri = self.priority if self.priority >= 0 else _DEFAULT_PRIORITY.get(self.type, P_CHANGE)
        sev = self.severity if self.severity in SEVERITIES else "info"
        return KernelEvent(self.type, self.source, dict(self.payload), pri, sev,
                           self.parent, self.ts or now, self.id)

    def to_row(self) -> Dict[str, Any]:
        return {"id": self.id, "ts": self.ts, "type": self.type, "source": self.source,
                "priority": self.priority, "severity": self.severity,
                "parent": self.parent, "payload": self.payload}


def from_monitoring(ev) -> KernelEvent:
    """Adapt a pinpoint.monitoring.events.Event (reuse, unchanged)."""
    sev = {"critical": "critical", "warning": "warning"}.get(str(ev.severity).lower(), "info")
    pri = P_FAILURE if sev != "info" else P_CHANGE
    return KernelEvent(type=f"monitor.{ev.type}", source=ev.source or "monitor",
                       payload={"detail": ev.detail, **(ev.data or {})},
                       priority=pri, severity=sev)


class EventBus:
    def __init__(self, store, clock, max_queue: int = 10_000):
        self.store = store
        self.clock = clock
        self.max_queue = max_queue
        self._q: List = []
        self._seq = itertools.count()
        self._subs: Dict[str, List[Callable[[KernelEvent], None]]] = {}
        self.dropped = 0

    def publish(self, ev: KernelEvent) -> Optional[KernelEvent]:
        """Record, then enqueue. Returns the stored event, or None if the
        queue is full (the drop is counted; CJ and emergency events are never
        dropped)."""
        ev = ev.with_defaults(self.clock())
        if len(self._q) >= self.max_queue and ev.priority > P_CJ:
            self.dropped += 1
            return None
        self.store.append_event("bus", ev.to_row())
        heapq.heappush(self._q, (ev.priority, next(self._seq), ev))
        return ev

    def pop(self) -> Optional[KernelEvent]:
        if not self._q:
            return None
        return heapq.heappop(self._q)[2]

    def peek_priority(self) -> Optional[int]:
        return self._q[0][0] if self._q else None

    def __len__(self) -> int:
        return len(self._q)

    def subscribe(self, event_type: str, handler: Callable[[KernelEvent], None]) -> None:
        self._subs.setdefault(event_type, []).append(handler)

    def route(self, ev: KernelEvent) -> int:
        """Deliver to subscribers of the exact type and of '*'. A failing
        subscriber is isolated (it cannot stop the loop)."""
        n = 0
        for h in self._subs.get(ev.type, []) + self._subs.get("*", []):
            try:
                h(ev)
                n += 1
            except Exception:
                pass
        return n
