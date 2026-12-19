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
                 trace_path: Optional[str] = None, arbiter_kwargs: Optional[dict] = None,
                 policy: str = "v1", constraint_specs: Optional[dict] = None,
                 action_preconditions: Optional[dict] = None):
        from pinpoint.kernel.policy_v2 import ConstraintChecker
        self.clock = clock
        self.policy = policy
        self.constraints = ConstraintChecker(constraint_specs)
        self.action_preconditions = dict(action_preconditions or {})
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
                                 policy=policy,
                                 constraints=self.constraints if policy in ("v2", "v2.1", "v2.2", "v2.3") else None,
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
            if self.policy in ("v2", "v2.1", "v2.2", "v2.3"):
                cycle.proposal = self._audit(ev, cycle.decision, cycle.proposal)
                self._conclude(ev, cycle.decision, cycle.proposal)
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

    # ── policy v2: audit every proposal, remember conclusions, revisit deferrals ──
    def _replace(self, old: Proposal, tool: Optional[str], source: str, why: List[str]) -> Proposal:
        old.status = "rejected"
        old.notes += why
        self.reasoning.mark_proposal(old)
        if tool is None:
            new = Proposal(kind="no_action", summary="rejected; nothing done", confidence=1.0,
                           source=source, event_id=old.event_id, status="replacement", notes=list(why))
        else:
            new = Proposal(kind="action", summary=tool, confidence=1.0, steps=[{"tool": tool, "params": {}}],
                           source=source, event_id=old.event_id, status="replacement", notes=list(why))
        self.reasoning.record_proposal(new)
        return new

    def _audit(self, ev: E.KernelEvent, d: A.Decision, prop: Optional[Proposal],
               features: Optional[A.Features] = None) -> Optional[Proposal]:
        """Model output never silently overrides constraints or evidence."""
        from pinpoint.kernel.policy_v2 import evidence_conflicts, signature
        if prop is None:
            return None
        f = features or d.features
        alarming = f.failure or f.surprise or ev.severity in ("warning", "critical")
        from_model = prop.source.startswith("model:")
        sig = d.signature or signature(ev)
        dismissed = from_model and (prop.kind == "no_action" or not prop.steps) and prop.kind != "observe_more" \
            and (f.failure or f.surprise)
        if dismissed and self.policy in ("v2.1", "v2.2", "v2.3") and not f.failure and self._back_to_expected(ev):
            dismissed = False          # v2.1: "nothing to do" is right when a reading returns to normal
        if dismissed:
            self.arbiter.memory.model_rejected(sig, ev.type)
            return self._replace(prop, "ask_cj", "rule:escalate",
                                 ["model dismissed a failure or unexpected observation"])
        tools = [s.get("tool") for s in prop.steps if s.get("tool")]
        if not tools:
            return self._accepted(ev, sig, prop, from_model)
        ok, fallback, notes = self.constraints.check(tools, self.arbiter.active_constraints())
        if not ok:
            if from_model:
                self.arbiter.memory.model_rejected(sig, ev.type)
            return self._replace(prop, fallback or "ask_cj",
                                 "constraint" if fallback else "rule:escalate", notes)
        conflicts = evidence_conflicts(self.world, tools, self.action_preconditions)
        if conflicts:
            if from_model:
                self.arbiter.memory.model_rejected(sig, ev.type)
            return self._replace(prop, "ask_cj" if alarming else None, "rule:evidence", conflicts)
        return self._accepted(ev, sig, prop, from_model)

    def _accepted(self, ev, sig, prop, from_model):
        if from_model and self.policy in ("v2.1", "v2.2", "v2.3"):
            row = self.arbiter.memory.get(sig)
            if row and row["model_rejections"] > 0:
                self.arbiter.memory.model_rejection_consumed(sig, ev.type)
        return prop

    def _back_to_expected(self, ev) -> bool:
        p = ev.payload
        s, pr = p.get("subject"), p.get("predicate")
        return bool(s and pr and "value" in p and self.world.has_expectation(s, pr)
                    and not self.world.violated_expectations(s, pr, p["value"]))

    def _conclude(self, ev: E.KernelEvent, d: A.Decision, prop: Optional[Proposal]) -> None:
        from pinpoint.kernel.policy_v2 import conclusion_of, signature
        sig = d.signature or signature(ev)
        if self.policy in ("v2.1", "v2.2", "v2.3") and (d.mode == A.ASK_CJ or
                                      (prop is not None and prop.source == "rule:escalate")):
            # v2.1: asking CJ is not evidence that the event needed action (it was the
            # self-reinforcing part of the v2 escalation loop, T-02); no conclusion yet
            return
        if d.mode in (A.REASON, A.ROUTINE, A.STRUCTURED, A.ASK_CJ):
            self.arbiter.memory.conclude(sig, ev.type, conclusion_of(prop) if d.mode != A.ASK_CJ else "action")
        elif d.mode == A.NO_ACTION and d.reason.startswith("deferred"):
            self.arbiter.memory.conclude(sig, ev.type, "unresolved")

    def pending_count(self) -> int:
        return self.store.query("SELECT COUNT(*) AS n FROM pending")[0]["n"]

    def drain_pending(self, max_n: int = 2, before: Optional[Callable] = None) -> List[Cycle]:
        """Revisit reasoning deferred during a model outage (v2). Oldest and most
        urgent first; a row is removed only once reasoning produced a proposal."""
        if self.policy not in ("v2", "v2.1", "v2.2", "v2.3") or self.estop() or not self.reasoning.available():
            return []
        import json as _json
        from pinpoint.kernel.policy_v2 import signature
        rows = self.store.query("SELECT * FROM pending ORDER BY priority, ts LIMIT ?", (max_n,))
        out = []
        for row in rows:
            data = _json.loads(row["event"])
            feats = A.Features(**data.pop("features"))
            why = data.pop("why", "")
            ev = E.KernelEvent(type=data["type"], source=data["source"], payload=data["payload"],
                               priority=data["priority"], severity=data["severity"],
                               parent=data.get("parent"), ts=data["ts"], id=data["id"])
            if before:
                before(ev)
            t0 = time.monotonic()
            d = A.Decision(A.REASON, f"late: {why}", feats, event_id=ev.id, signature=signature(ev))
            cycle = Cycle(ev, d)
            try:
                cycle.proposal = self.reasoning.reason(self._request(ev, d), event_id=ev.id)
                if cycle.proposal is None:
                    continue
                self.store.delete(self.arbiter.OWNER, "pending", "event_id=?", (ev.id,))
                cycle.proposal = self._audit(ev, d, cycle.proposal, feats)
                self._conclude(ev, d, cycle.proposal)
                if cycle.proposal is not None and cycle.proposal.steps:
                    cycle.evaluation = self.verifier.evaluate(cycle.proposal, self._constraints(ev))
            except Exception as e:
                cycle.error = f"{type(e).__name__}: {e}"[:300]
            self.obs.record_cycle(ev, d, cycle.proposal, cycle.evaluation, time.monotonic() - t0, cycle.error)
            out.append(cycle)
        return out

    def _propose(self, ev: E.KernelEvent, d: A.Decision) -> Optional[Proposal]:
        if d.mode == A.STRUCTURED and d.structured_action:
            prop = Proposal(kind="action", summary=d.structured_action, confidence=1.0,
                            steps=[{"tool": d.structured_action, "params": {}}],
                            source="constraint", event_id=ev.id, notes=[d.reason])
            self.reasoning.record_proposal(prop)
            return prop
        if d.mode == A.ASK_CJ:
            prop = Proposal(kind="action", summary="ask CJ", confidence=1.0,
                            steps=[{"tool": "ask_cj", "params": {"why": d.reason}}],
                            source="rule:escalate", event_id=ev.id, notes=[d.reason])
            self.reasoning.record_proposal(prop)
            return prop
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
            event_id=ev.id,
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
