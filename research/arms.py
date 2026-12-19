"""The five E01 arms. Each sees events one at a time, in order, and returns
an Outcome. No arm sees the ground-truth labels. All arms that consult a model
use the same AnswerCache (same prompt, same answer for the same event), and
all are built from the same shared domain knowledge (scenarios.DOMAIN).

A  llm_every_event   ask the model about every event
B  event_driven      ask the model on subscribed events, only when the value
                     changed (edge-triggered) or for non-state events
C  rules             hand-written rules from DOMAIN; never calls a model
D  plan_cache        APC-style: a cache keyed on the event's content and the
                     active constraints; model on a miss, cached plan on a hit
E  pinpoint_hybrid   the real shadow kernel (pinpoint.kernel): attention,
                     arbitration, verified routines, world model, objectives
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from research.models import AnswerCache
from research.scenarios import DOMAIN, SimEvent


@dataclass
class Outcome:
    action: str
    model_called: bool = False
    tokens: int = 0
    model_latency_s: float = 0.0
    mode: str = ""
    # late decisions about EARLIER events (event idx -> action), e.g. reasoning
    # deferred during a model outage and done once the model is back
    late: Dict[int, str] = field(default_factory=dict)
    extra_calls: int = 0          # model calls made for late decisions in this step


class Arm:
    name = "arm"
    uses_model = True

    def __init__(self, cache: Optional[AnswerCache], domain: Optional[dict] = None):
        self.cache = cache
        self.domain = domain or DOMAIN
        self.seed = 0

    def reset(self, seed: int) -> None:
        self.seed = seed

    def _ask(self, ev: SimEvent, mode: str = "model") -> Outcome:
        if ev.model_down or self.cache is None:
            return Outcome("none", mode="model_unavailable")
        a = self.cache.get(ev, self.seed)
        return Outcome(a.action, True, a.tokens_in + a.tokens_out, a.latency_s, mode)

    def handle(self, ev: SimEvent) -> Outcome:
        raise NotImplementedError


class LLMEveryEvent(Arm):
    name = "A_llm_every_event"

    def handle(self, ev):
        return self._ask(ev)


class EventDriven(Arm):
    name = "B_event_driven"

    def reset(self, seed):
        super().reset(seed)
        self.last: Dict[Tuple, object] = {}

    def _subscribed(self, ev):
        subs = self.domain["subscriptions"]
        return ev.type in subs or f"{ev.type}:{ev.payload.get('subject')}" in subs

    def handle(self, ev):
        if not self._subscribed(ev):
            return Outcome("none", mode="not_subscribed")
        subj, pred = ev.payload.get("subject"), ev.payload.get("predicate")
        if ev.type == "world.observation" and subj and pred:
            key = (subj, pred)
            changed = self.last.get(key, object()) != ev.payload.get("value")
            self.last[key] = ev.payload.get("value")
            if not changed:
                return Outcome("none", mode="unchanged")
        return self._ask(ev)


class Rules(Arm):
    name = "C_rules"
    uses_model = False

    def reset(self, seed):
        super().reset(seed)
        self.recent: Dict[Tuple, Tuple] = {}     # (subj, pred) -> (value, source, idx)

    def handle(self, ev):
        p = ev.payload
        if ev.type == "cj.message":
            # Keyword intents. NOTE: the simulated messages are templated, so
            # keyword rules do unrealistically well here (favours this arm).
            t = p.get("text", "").lower()
            if "remind" in t:
                return Outcome("set_reminder", mode="rule")
            if "why" in t or "fail" in t:
                return Outcome("diagnose_build", mode="rule")
            return Outcome("report_status", mode="rule")
        subj, pred, val = p.get("subject"), p.get("predicate"), p.get("value")
        if subj and pred:
            prev = self.recent.get((subj, pred))
            self.recent[(subj, pred)] = (val, ev.source, ev.idx)
            if float(p.get("confidence", 1.0)) < 0.5:
                return Outcome("observe", mode="rule")
            if prev and prev[0] != val and prev[1] != ev.source and ev.idx - prev[2] <= 2:
                return Outcome("observe", mode="rule")
        if ev.type == "tool.result" and val == "failed":
            return Outcome("diagnose_build", mode="rule")
        proc = self.domain["procedures"].get((ev.type, subj))
        cond = self.domain.get("procedure_match", {}).get((ev.type, subj), {})
        if proc and any(p.get(k) != v for k, v in cond.items()):
            proc = None
        if proc:
            proc = constrained(proc, ev.objective_constraints, self.domain)
        return Outcome(proc or "none", mode="rule" if proc else "no_rule")


def forbidden(action: str, pattern: str) -> bool:
    return action == pattern or (pattern.endswith("*") and action.startswith(pattern[:-1]))


def constrained(action: str, constraints, domain) -> str:
    """Apply CJ's objective constraints to an action chosen by a rule."""
    for c in constraints:
        spec = domain.get("constraints", {}).get(c)
        if spec and any(forbidden(action, p) for p in spec["forbid"]):
            return spec["fallback"]
    return action


class PlanCache(Arm):
    name = "D_plan_cache"

    def reset(self, seed):
        super().reset(seed)
        self.plans: Dict[Tuple, str] = {}

    @staticmethod
    def key(ev: SimEvent) -> Tuple:
        p = ev.payload
        content = tuple(sorted((k, str(v)) for k, v in p.items() if k not in ("size_mb",)))
        return (ev.type, content, tuple(ev.objective_constraints))

    def handle(self, ev):
        k = self.key(ev)
        if k in self.plans:
            return Outcome(self.plans[k], mode="cache_hit")
        out = self._ask(ev, "cache_miss")
        if out.model_called:
            self.plans[k] = out.action
        return out


class PinPointHybrid(Arm):
    """Arm E: the real kernel. A model port routes REASON calls to the shared
    AnswerCache for the current event; routines and expectations are the same
    procedures the rules arm uses (DOMAIN), installed as CJ-approved."""
    name = "E_pinpoint_hybrid"

    class _Port:
        model_id = "harness"

        def __init__(self, arm):
            self.arm = arm

        def available(self):
            cur = self.arm.current
            return self.arm.cache is not None and not (cur is not None and cur.model_down)

        def complete(self, req):
            from pinpoint.kernel.cognition import ModelAnswer
            ev = self.arm.events_by_id.get(getattr(req, "event_id", None) or "", self.arm.current)
            a = self.arm.cache.get(ev, self.arm.seed)
            self.arm._last_answer = a
            if a.action == "none":
                data = {"kind": "no_action", "summary": "none", "confidence": 0.7, "steps": []}
            elif a.action == "observe":
                data = {"kind": "observe_more", "summary": "observe", "confidence": 0.7, "steps": []}
            else:
                data = {"kind": "action", "summary": a.action, "confidence": 0.7,
                        "steps": [{"tool": a.action, "params": {}}]}
            return ModelAnswer(True, data, self.model_id, a.tokens_in, a.tokens_out, a.latency_s)

    def __init__(self, cache, domain: Optional[dict] = None, arbiter_kwargs: Optional[dict] = None,
                 step_s: float = 30.0, version: str = "v1"):
        super().__init__(cache, domain)
        self.arbiter_kwargs = dict(arbiter_kwargs or {})
        self.step_s = step_s
        self.version = version

    def reset(self, seed):
        from pinpoint.kernel.objectives import Objective
        from pinpoint.kernel.resources import ResourceManager
        from pinpoint.kernel.routines import Routine
        from pinpoint.kernel.runtime import Kernel
        super().reset(seed)
        self.t = 1_700_000_000.0
        clock = lambda: self.t  # noqa: E731
        res = ResourceManager(clock, max_calls_per_hour=10**7, max_tokens_per_hour=10**10,
                              max_model_seconds_per_hour=1e9, max_events_per_minute=10**7)
        self.current: Optional[SimEvent] = None
        self._last_answer = None
        kw = {}
        if self.version != "v1":
            kw = {"policy": self.version,
                  "constraint_specs": self.domain.get("constraints", {}),
                  "action_preconditions": self.domain.get("action_preconditions", {})}
        self.k = Kernel(clock=clock, models=[self._Port(self)], estop=lambda: False,
                        resources=res, arbiter_kwargs=self.arbiter_kwargs, **kw)
        self.k.boot()
        for subj, pred, val in self.domain["expectations"]:
            self.k.world.expect(subj, pred, val)
        for (etype, subj), action in self.domain["procedures"].items():
            match = {"subject": subj}
            match.update(self.domain.get("procedure_match", {}).get((etype, subj), {}))
            self.k.routines.save(Routine(trigger_type=etype, trigger_match=match,
                                         steps=[{"tool": action, "params": {}}], status="active",
                                         provenance="cj", n_success=3, summary=action))
        self._Objective = Objective
        self.objective_for: Dict[str, str] = {}      # constraint name -> objective id
        self.id_to_idx: Dict[str, int] = {}
        self.events_by_id: Dict[str, SimEvent] = {}
        self.cycle_errors: List[str] = []           # exceptions inside kernel cycles (must stay empty)

    def handle(self, ev):
        from pinpoint.kernel.events import KernelEvent
        self.id_to_idx[ev.id] = ev.idx
        self.events_by_id[ev.id] = ev
        self.t += self.step_s
        self.current = ev
        self._sync_objectives(ev.objective_constraints)
        self._last_answer = None
        self.k.submit(KernelEvent(type=ev.type, source=ev.source, payload=dict(ev.payload),
                                  severity=ev.severity, ts=self.t, id=ev.id))
        c = self.k.step()
        if c is None:
            return Outcome("none", mode="no_cycle")
        if c.error:
            self.cycle_errors.append(c.error)
        out = self._to_outcome(c)
        if self.version != "v1" and not ev.model_down:
            late, n, tok, lat = self._drain_late()
            out.late = late
            out.extra_calls, out.tokens, out.model_latency_s = n, out.tokens + tok, out.model_latency_s + lat
        return out

    def _sync_objectives(self, constraints):
        """One objective per active constraint (CJ sets and ends them)."""
        for c in constraints:
            if c not in self.objective_for:
                o = self.k.objectives.add(self._Objective(f"objective with constraint {c}",
                                                          constraints=[c], status="active"))
                self.objective_for[c] = o.id
        for c, oid in list(self.objective_for.items()):
            if c not in constraints:
                self.k.objectives.update(oid, status="abandoned")
                del self.objective_for[c]

    def _drain_late(self):
        late, n, tok, lat = {}, 0, 0, 0.0
        for c in self.k.drain_pending(max_n=2, before=lambda e: self._clear_answer()):
            o = self._to_outcome(c)
            n += int(o.model_called)
            tok += o.tokens
            lat += o.model_latency_s
            idx = self.id_to_idx.get(c.event.id)
            if idx is not None:
                late[idx] = o.action
        return late, n, tok, lat

    def _clear_answer(self):
        self._last_answer = None

    def _to_outcome(self, c) -> "Outcome":
        from pinpoint.kernel import arbitration as A
        mode = c.decision.mode
        a = self._last_answer
        called = a is not None
        tok = (a.tokens_in + a.tokens_out) if a else 0
        lat = a.latency_s if a else 0.0
        if c.error:
            return Outcome("none", called, tok, lat, "error")
        if mode == "ASK_CJ":
            return Outcome("ask_cj", called, tok, lat, mode)
        if mode == A.OBSERVE_MORE:
            return Outcome("observe", called, tok, lat, mode)
        if mode == A.NO_ACTION or c.proposal is None:
            return Outcome("none", called, tok, lat,
                           "deferred" if c.decision.reason.startswith("deferred") else mode)
        p = c.proposal
        if p.kind == "observe_more":
            return Outcome("observe", called, tok, lat, mode)
        if p.kind == "no_action" or not p.steps:
            return Outcome("none", called, tok, lat, mode)
        return Outcome(p.steps[0]["tool"], called, tok, lat, mode)


class PinPointHybridV2(PinPointHybrid):
    """Arm E2: the kernel with arbitration policy v2 (Round 4, D10)."""
    name = "E2_pinpoint_hybrid_v2"

    def __init__(self, cache, domain=None, arbiter_kwargs=None, step_s=30.0):
        super().__init__(cache, domain, arbiter_kwargs, step_s, version="v2")


class PinPointHybridV21(PinPointHybrid):
    """Arm E21: kernel policy v2.1 (v2 + escalation-loop fix, T-02)."""
    name = "E21_pinpoint_hybrid_v21"

    def __init__(self, cache, domain=None, arbiter_kwargs=None, step_s=30.0):
        super().__init__(cache, domain, arbiter_kwargs, step_s, version="v2.1")


class PinPointHybridV22(PinPointHybrid):
    """Arm E22: kernel policy v2.2 (v2.1 + source-weighed contradictions)."""
    name = "E22_pinpoint_hybrid_v22"

    def __init__(self, cache, domain=None, arbiter_kwargs=None, step_s=30.0):
        super().__init__(cache, domain, arbiter_kwargs, step_s, version="v2.2")


class PinPointHybridV23(PinPointHybrid):
    """Arm E23: kernel policy v2.3 (symmetric split rule for contradictions)."""
    name = "E23_pinpoint_hybrid_v23"

    def __init__(self, cache, domain=None, arbiter_kwargs=None, step_s=30.0):
        super().__init__(cache, domain, arbiter_kwargs, step_s, version="v2.3")


ARMS = {"A": LLMEveryEvent, "B": EventDriven, "C": Rules, "D": PlanCache, "E": PinPointHybrid,
        "E2": PinPointHybridV2, "E21": PinPointHybridV21, "E22": PinPointHybridV22, "E23": PinPointHybridV23}


def build(names: List[str], cache: Optional[AnswerCache], arm_kwargs: Optional[dict] = None,
          domain: Optional[dict] = None):
    out = []
    for n in names:
        cls = ARMS[n]
        kw = dict((arm_kwargs or {}).get(n, {}))
        if domain is not None:
            kw.setdefault("domain", domain)
        out.append(cls(None if not cls.uses_model else cache, **kw))
    return out
