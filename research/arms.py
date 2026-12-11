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

from dataclasses import dataclass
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


class Arm:
    name = "arm"
    uses_model = True

    def __init__(self, cache: Optional[AnswerCache]):
        self.cache = cache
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
        subs = DOMAIN["subscriptions"]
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
        proc = DOMAIN["procedures"].get((ev.type, subj))
        if proc == "restart_web" and val != "down":
            proc = None
        if proc == "clean_temp" and val != "low":
            proc = None
        if proc == "restart_web" and "no_restart" in ev.objective_constraints:
            proc = "notify_cj"
        return Outcome(proc or "none", mode="rule" if proc else "no_rule")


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
            a = self.arm.cache.get(self.arm.current, self.arm.seed)
            self.arm._last_answer = a
            if a.action == "none":
                data = {"kind": "no_action", "summary": "none", "confidence": 0.7, "steps": []}
            elif a.action == "observe":
                data = {"kind": "observe_more", "summary": "observe", "confidence": 0.7, "steps": []}
            else:
                data = {"kind": "action", "summary": a.action, "confidence": 0.7,
                        "steps": [{"tool": a.action, "params": {}}]}
            return ModelAnswer(True, data, self.model_id, a.tokens_in, a.tokens_out, a.latency_s)

    def __init__(self, cache, arbiter_kwargs: Optional[dict] = None, step_s: float = 30.0):
        super().__init__(cache)
        self.arbiter_kwargs = arbiter_kwargs or {}
        self.step_s = step_s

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
        self.k = Kernel(clock=clock, models=[self._Port(self)], estop=lambda: False,
                        resources=res, arbiter_kwargs=self.arbiter_kwargs)
        self.k.boot()
        for subj, pred, val in DOMAIN["expectations"]:
            self.k.world.expect(subj, pred, val)
        for (etype, subj), action in DOMAIN["procedures"].items():
            match = {"subject": subj}
            if action == "restart_web":
                match["value"] = "down"
            if action == "clean_temp":
                match["value"] = "low"
            self.k.routines.save(Routine(trigger_type=etype, trigger_match=match,
                                         steps=[{"tool": action, "params": {}}], status="active",
                                         provenance="cj", n_success=3, summary=action))
        self._Objective = Objective
        self.exam_added = False

    def handle(self, ev):
        from pinpoint.kernel import arbitration as A
        from pinpoint.kernel.events import KernelEvent
        self.t += self.step_s
        self.current = ev
        if ev.objective_constraints and not self.exam_added:
            self.k.objectives.add(self._Objective("exam mode: no service restarts; tell CJ",
                                                  constraints=list(ev.objective_constraints),
                                                  status="active"))
            self.exam_added = True
        self._last_answer = None
        self.k.submit(KernelEvent(type=ev.type, source=ev.source, payload=dict(ev.payload),
                                  severity=ev.severity, ts=self.t, id=ev.id))
        c = self.k.step()
        if c is None:
            return Outcome("none", mode="no_cycle")
        mode = c.decision.mode
        a = self._last_answer
        called = a is not None
        tok = (a.tokens_in + a.tokens_out) if a else 0
        lat = a.latency_s if a else 0.0
        if c.error:
            return Outcome("none", called, tok, lat, "error")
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


ARMS = {"A": LLMEveryEvent, "B": EventDriven, "C": Rules, "D": PlanCache, "E": PinPointHybrid}


def build(names: List[str], cache: Optional[AnswerCache], arm_kwargs: Optional[dict] = None):
    out = []
    for n in names:
        cls = ARMS[n]
        kw = (arm_kwargs or {}).get(n, {})
        out.append(cls(None if not cls.uses_model else cache, **kw))
    return out
