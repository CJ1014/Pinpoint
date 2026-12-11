"""K01 — kernel runtime and lifecycle.

    BOOT -> RUN <-> IDLE -> STOPPED
              \\-> BLOCKED (emergency stop) -> RUN when a human clears it

Boot reads the emergency stop before anything else. The loop is
single-threaded over the bus's priority queue, so a CJ message (priority 10)
is handled before routine events. While CJ's message is processed, active
objectives are interrupted, then resumed. The emergency stop is re-read before
every cycle: if it is engaged, nothing is processed and events wait.

One cycle (Round 1 cognitive cycle):
  1 observe (bus)  2 attend + arbitrate on the pre-update state  3 update the
  world model (observations are OBSERVED, CJ statements are STATED_BY_CJ)
  4 refresh objectives  5 produce a proposal: routine (no model) or reasoning
  (model)  6 verify it hypothetically (Gate 0 classification)  7 record.
  Step 8 (execute) does not exist in shadow mode: the executor is a
  ShadowExecutor.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any, Callable, Iterable, List, Optional

from pinpoint.kernel import arbitration as A
from pinpoint.kernel import events as E
from pinpoint.kernel.cognition import (NullModel, Proposal, ReasoningRequest,
                                       ReasoningService)
from pinpoint.kernel.objectives import ObjectiveManager
from pinpoint.kernel.observability import Observability
from pinpoint.kernel.resources import ResourceManager
from pinpoint.kernel.routines import RoutineEngine
from pinpoint.kernel.store import Store
from pinpoint.kernel.verification import ShadowExecutor, Verifier
from pinpoint.kernel.world import OBSERVED, STATED_BY_CJ, WorldModel

BOOT, RUN, IDLE, BLOCKED, STOPPED = "BOOT", "RUN", "IDLE", "BLOCKED", "STOPPED"


def _default_estop() -> bool:
    """Fail closed: if the stop state cannot be read, treat it as engaged."""
    try:
        from pinpoint.security import emergency_stop
        return emergency_stop.is_engaged_strict()
    except Exception:
        return True


@dataclass
class Cycle:
    event: E.KernelEvent
    decision: A.Decision
    proposal: Optional[Proposal] = None
    evaluation: Any = None
    error: str = ""


class Kernel:
    def __init__(self, *, store: Optional[Store] = None, clock: Callable[[], float] = time.time,
                 models: Iterable[Any] = (), estop: Callable[[], bool] = _default_estop,
                 resources: Optional[ResourceManager] = None,
                 trace_path: Optional[str] = None, arbiter_kwargs: Optional[dict] = None):
        self.clock = clock
        self.estop = estop
        self.state = BOOT
        self.store = store or Store(":memory:", clock=clock)
        self.resources = resources or ResourceManager(clock)
        self.world = WorldModel(self.store, clock)
        self.objectives = ObjectiveManager(self.store, self.world, clock)
        self.routines = RoutineEngine(self.store, self.world, clock)
        self.reasoning = ReasoningService(self.store, self.world, self.resources,
                                          list(models) or [NullModel()], clock)
        self.verifier = Verifier(self.store, clock)
        self.bus = E.EventBus(self.store, clock)
        self.arbiter = A.Arbiter(self.store, self.world, self.objectives, self.routines,
                                 self.reasoning, self.resources, estop=estop,
                                 **(arbiter_kwargs or {}))
        self.obs = Observability(self.store, clock, trace_path)
        self.executor = ShadowExecutor()        # the only executor: it cannot execute
        self.boot_report: dict = {}

    # ── lifecycle ────────────────────────────────────────────────────────
    def boot(self) -> dict:
        engaged = self.estop()                  # first thing, before anything else
        self.boot_report = {
            "estop_engaged": engaged,
            "schema_version": self.store.schema_version(),
            "recovered_from": self.store.recovered_from,
            "event_chain": self.store.verify_chain() or "intact",
            "models_available": [m.model_id for m in self.reasoning.models if m.available()],
            "objectives_open": len([o for o in self.objectives.all()
                                    if o.status not in ("completed", "abandoned")]),
        }
        self.state = BLOCKED if engaged else IDLE
        return self.boot_report

    def shutdown(self) -> None:
        self.state = STOPPED
        self.store.close()

    # ── input ────────────────────────────────────────────────────────────
    def submit(self, ev: E.KernelEvent) -> Optional[E.KernelEvent]:
        if self.state == STOPPED:
            raise RuntimeError("kernel stopped")
        if ev.type != E.CJ_MESSAGE:
            ok, why = self.resources.admit_event()
            if not ok:
                return None
        return self.bus.publish(ev)

    # ── the cycle ────────────────────────────────────────────────────────
    def step(self) -> Optional[Cycle]:
        if self.state == STOPPED:
            return None
        if self.estop():
            self.state = BLOCKED
            return None
        ev = self.bus.pop()
        if ev is None:
            self.state = IDLE
            return None
        self.state = RUN
        t0 = time.monotonic()
        interrupted: List[str] = []
        if ev.type == E.CJ_MESSAGE:
            for o in self.objectives.all("active"):
                self.objectives.interrupt(o.id, "CJ message")
                interrupted.append(o.id)
        cycle = Cycle(ev, A.Decision(A.NO_ACTION, "not decided"))
        try:
            self.bus.route(ev)
            cycle.decision = self.arbiter.decide(ev)          # on the pre-update state
            self._update_world(ev)
            self.objectives.refresh()
            cycle.proposal = self._propose(ev, cycle.decision)
            if cycle.proposal is not None and cycle.proposal.steps:
                cycle.evaluation = self.verifier.evaluate(cycle.proposal, self._constraints(ev))
        except Exception as e:                  # a bad event must not kill the loop
            cycle.error = f"{type(e).__name__}: {e}"[:300]
        finally:
            for oid in interrupted:
                self.objectives.resume(oid)
        self.obs.record_cycle(ev, cycle.decision, cycle.proposal, cycle.evaluation,
                              time.monotonic() - t0, cycle.error)
        return cycle

    def run(self, max_events: Optional[int] = None, max_seconds: Optional[float] = None) -> List[Cycle]:
        out, start = [], time.monotonic()
        while True:
            if max_events is not None and len(out) >= max_events:
                break
            if max_seconds is not None and time.monotonic() - start > max_seconds:
                break
            c = self.step()
            if c is None:
                break
            out.append(c)
        return out

    # ── helpers ──────────────────────────────────────────────────────────
    def _update_world(self, ev: E.KernelEvent) -> None:
        p = ev.payload
        if not (p.get("subject") and p.get("predicate") and "value" in p):
            return
        if ev.type == E.CJ_MESSAGE:
            prov = STATED_BY_CJ
        elif ev.type in (E.OBSERVATION, E.TOOL_RESULT, E.FAILURE, E.SCREEN) or ev.type.startswith("monitor."):
            prov = OBSERVED
        else:
            return
        self.world.assert_fact(p["subject"], p["predicate"], p["value"], prov,
                               confidence=float(p.get("confidence", 1.0)), evidence=ev.source)

    def _constraints(self, ev: E.KernelEvent) -> List[str]:
        subj = ev.payload.get("subject")
        # Shadow mode itself is enforced by the ShadowExecutor and the guard,
        # not by a constraint here, so verdicts show what production would do.
        cons: List[str] = []
        for oid in self.objectives.related_entities().get(subj, []):
            cons += self.objectives.get(oid).constraints
        return cons

    def _propose(self, ev: E.KernelEvent, d: A.Decision) -> Optional[Proposal]:
        if d.mode == A.ROUTINE and d.routine_id:
            r = self.routines.get(d.routine_id)
            prop = self.routines.propose(r, ev)
            self.reasoning.record_proposal(prop)
            return prop
        if d.mode == A.OBSERVE_MORE:
            prop = Proposal(kind="observe_more", summary=f"re-check {ev.payload.get('subject')}",
                            confidence=1.0, source="rule", event_id=ev.id)
            self.reasoning.record_proposal(prop)
            return prop
        if d.mode == A.REASON:
            return self.reasoning.reason(self._request(ev, d), event_id=ev.id)
        return None

    def _request(self, ev: E.KernelEvent, d: A.Decision) -> ReasoningRequest:
        subj, pred = ev.payload.get("subject"), ev.payload.get("predicate")
        facts = []
        if subj:
            for f in self.world.current(subj, pred) if pred else []:
                facts.append({"subject": f.subject, "predicate": f.predicate, "value": f.value,
                              "provenance": f.provenance, "confidence": f.confidence})
        objectives = [{"id": o.id, "statement": o.statement, "status": o.status,
                       "progress": o.progress, "constraints": o.constraints}
                      for o in self.objectives.ready()[:5]]
        return ReasoningRequest(
            purpose=f"{d.reason}: {ev.type} from {ev.source}",
            inputs={"event": {"type": ev.type, "source": ev.source, "payload": ev.payload},
                    "facts": facts, "objectives": objectives,
                    "mode": "shadow: propose only, nothing will be executed"})

    def status(self) -> dict:
        return {"state": self.state, "queue": len(self.bus), "boot": self.boot_report,
                **self.obs.snapshot(self.resources)}


def open_kernel(home: Optional[str] = None, **kw) -> Kernel:
    """A kernel backed by <home>/kernel/state.db with a trace file beside it."""
    from pinpoint import paths
    base = os.path.join(home or paths.home(), "kernel")
    os.makedirs(base, exist_ok=True)
    clock = kw.pop("clock", time.time)
    return Kernel(store=Store(os.path.join(base, "state.db"), clock=clock), clock=clock,
                  trace_path=os.path.join(base, "trace.jsonl"), **kw)
