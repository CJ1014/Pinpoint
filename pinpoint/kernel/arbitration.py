"""K07 — baseline selective cognition: attention + arbitration.

For every event the kernel chooses exactly one of:

    REASON        call the reasoning service (a model)
    ROUTINE       run a verified routine (no model)
    OBSERVE_MORE  gather more evidence first (ambiguity, contradiction)
    NO_ACTION     absorb into state; nothing to do

Version 1 is a transparent, rule-based policy. Every decision is logged with
the features it used, so the research harness (E01) can measure unnecessary
reasoning (REASON when a cheaper mode would have been correct) and missed
reasoning (no REASON when one was needed). It is the *baseline* the research
track tries to beat, not a novelty claim.

Rules, in order:
 1. emergency stop engaged                 -> NO_ACTION
 2. attention below threshold              -> NO_ACTION
 3. contradiction / ambiguity / low-confidence source
                                           -> OBSERVE_MORE (bounded per subject), else REASON
 4. active, reliable routine whose preconditions hold AND nothing surprising
                                           -> ROUTINE
    (a routine that matches a *surprising* situation is not trusted: rule 6)
 5. CJ message                             -> REASON
 6. failure, surprise, novelty, or an objective condition that was met and
    is now unmet                           -> REASON
 7. otherwise                              -> NO_ACTION (state updated)
 If REASON is chosen but no model/budget is available -> OBSERVE_MORE when
 that is meaningful, else NO_ACTION with reason "deferred: ..." (counted).
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Dict, Optional

from pinpoint.kernel import events as E
from pinpoint.kernel.world import EVIDENCE

REASON = "REASON"
ROUTINE = "ROUTINE"
OBSERVE_MORE = "OBSERVE_MORE"
NO_ACTION = "NO_ACTION"
STRUCTURED = "STRUCTURED"      # v2: the answer follows from CJ's constraints/routines, no model
ASK_CJ = "ASK_CJ"              # v2: human clarification
MODES = (REASON, ROUTINE, OBSERVE_MORE, NO_ACTION, STRUCTURED, ASK_CJ)
POLICIES = ("v1", "v2", "v2.1", "v2.2", "v2.3")   # v2.1: escalation-loop fix; v2.2: source-weighed contradictions


@dataclass
class Features:
    attention: float = 0.0
    surprise: float = 0.0
    novelty: float = 0.0
    conflict: bool = False
    ambiguous: bool = False
    source_confidence: float = 1.0
    objective_related: bool = False
    objective_regressed: bool = False
    routine_id: Optional[str] = None
    routine_reliability: float = 0.0
    routine_preconditions: bool = False
    model_available: bool = False
    from_cj: bool = False
    failure: bool = False
    estop: bool = False
    observe_attempts: int = 0


@dataclass
class Decision:
    mode: str
    reason: str
    features: Features = field(default_factory=Features)
    routine_id: Optional[str] = None
    event_id: Optional[str] = None
    structured_action: Optional[str] = None     # v2 STRUCTURED: the action CJ's rules determine
    signature: Optional[str] = None             # v2


class Attention:
    SEVERITY = {"info": 0.2, "warning": 0.5, "critical": 0.9}

    def __init__(self, store, world, objectives, contradiction_window: float = 120.0):
        self.contradiction_window = contradiction_window
        self.store = store
        self.world = world
        self.objectives = objectives

    def assess(self, ev: E.KernelEvent, f: Features) -> Features:
        p = ev.payload
        score = self.SEVERITY.get(ev.severity, 0.2)
        f.from_cj = ev.type == E.CJ_MESSAGE
        f.failure = ev.type == E.FAILURE or ev.severity == "critical"
        if f.from_cj:
            score = 1.0
        if ev.type == E.TICK:
            score = 0.0
        seen = self.store.query("SELECT COUNT(*) AS n FROM events WHERE type=?", (ev.type,))[0]["n"]
        f.novelty = 1.0 if seen <= 1 else 0.0
        f.source_confidence = float(p.get("confidence", 1.0))
        f.ambiguous = bool(p.get("ambiguous"))
        subj, pred = p.get("subject"), p.get("predicate")
        if subj and pred:
            related = self.objectives.related_entities()
            f.objective_related = subj in related
            if self.world.violated_expectations(subj, pred, p.get("value")):
                f.surprise = 1.0
            # Contradiction: a recent piece of evidence from a *different* source
            # disagrees with this one (or a model claim competes with evidence).
            cur = self.world.get(subj, pred)
            f.conflict = bool(self.world.conflicts(subj, pred)) or bool(
                cur and cur.provenance in EVIDENCE and cur.value != p.get("value")
                and (ev.ts - cur.valid_from) < self.contradiction_window
                and cur.evidence not in (None, ev.source))
            for oid in related.get(subj, []):
                obj = self.objectives.get(oid)
                for c in obj.completion:
                    if c["subject"] == subj and c["predicate"] == pred \
                            and obj.progress > 0 and p.get("value") != c["value"]:
                        f.objective_regressed = True
        score += 0.4 * f.objective_related + 0.5 * f.surprise + 0.3 * f.novelty \
            + 0.3 * f.conflict + 0.3 * f.objective_regressed
        f.attention = round(min(1.0, score), 3)
        return f


class Arbiter:
    OWNER = "arbitration"

    def __init__(self, store, world, objectives, routines, reasoning, resources, *,
                 estop=lambda: False, threshold: float = 0.3, max_observe: int = 2,
                 min_routine_reliability: float = 0.75, policy: str = "v1",
                 constraints=None, observe_window_s: float = 600.0,
                 max_model_rejections: int = 2):
        if policy not in POLICIES:
            raise ValueError(f"unknown arbitration policy {policy!r}")
        self.policy = policy
        self.objectives = objectives
        self.constraints = constraints
        self.observe_window_s = observe_window_s
        self.max_model_rejections = max_model_rejections
        self._observe_times: Dict[str, list] = {}
        self._last_obs: Dict[str, tuple] = {}         # v2: key -> (value, source, ts) of the latest reading
        self._src_obs: Dict[str, dict] = {}           # v2.2: key -> {source: (value, ts)}, confident readings
        self.memory = None
        if policy in ("v2", "v2.1", "v2.2", "v2.3"):
            from pinpoint.kernel.policy_v2 import AssessmentMemory
            self.memory = AssessmentMemory(store, lambda: self._now)
        self._now = 0.0
        self.store = store
        self.attention = Attention(store, world, objectives)
        self.routines = routines
        self.reasoning = reasoning
        self.resources = resources
        self.estop = estop
        self.threshold = threshold
        self.max_observe = max_observe
        self.min_reliability = min_routine_reliability
        self._observe_count: Dict[str, int] = {}

    def decide(self, ev: E.KernelEvent) -> Decision:
        if self.policy in ("v2", "v2.1", "v2.2", "v2.3"):
            return self._decide_v2(ev)
        f = Features()
        f.estop = bool(self.estop())
        if f.estop:
            return self._log(ev, Decision(NO_ACTION, "emergency stop engaged", f))
        f = self.attention.assess(ev, f)
        f.model_available = self.reasoning.available()
        key = f"{ev.payload.get('subject')}|{ev.payload.get('predicate')}"
        f.observe_attempts = self._observe_count.get(key, 0)

        matches = self.routines.matching(ev)
        if any(r.status == "active" for r in matches):
            # CJ (or verified experience) set up a standing response to exactly
            # this kind of event: that makes it relevant by definition.
            f.attention = max(f.attention, self.threshold)
        if f.attention < self.threshold and not f.failure:
            return self._log(ev, Decision(NO_ACTION, f"attention {f.attention} below threshold", f))

        if f.conflict or f.ambiguous or f.source_confidence < 0.5:
            if f.observe_attempts < self.max_observe:
                self._observe_count[key] = f.observe_attempts + 1
                return self._log(ev, Decision(OBSERVE_MORE, "contradictory or ambiguous evidence", f))
            return self._reason_or_defer(ev, f, "evidence still unclear after observing")

        if matches:
            r = matches[0]
            f.routine_id, f.routine_reliability = r.id, round(r.reliability, 3)
            f.routine_preconditions = self.routines.preconditions_hold(r)
            if (r.status == "active" and f.routine_preconditions
                    and r.reliability >= self.min_reliability and f.surprise == 0
                    and not f.objective_regressed):
                return self._log(ev, Decision(ROUTINE, f"verified routine {r.id}", f, routine_id=r.id))

        if f.from_cj:
            return self._reason_or_defer(ev, f, "CJ asked")
        if f.failure or f.surprise or f.novelty or f.objective_regressed:
            why = ("failure" if f.failure else "unexpected" if f.surprise else
                   "novel event type" if f.novelty else "objective regressed")
            if f.routine_id and not f.routine_preconditions:
                why += "; routine preconditions not met"
            return self._reason_or_defer(ev, f, why)
        return self._log(ev, Decision(NO_ACTION, "state updated; nothing to do", f))

    # ── policy v2 ────────────────────────────────────────────────────────
    def active_constraints(self):
        out = []
        for o in self.objectives.all():
            if o.status not in ("completed", "abandoned"):
                out += [c for c in o.constraints if c not in out]
        return out

    def _decide_v2(self, ev: E.KernelEvent) -> Decision:
        from pinpoint.kernel.policy_v2 import signature
        self._now = ev.ts
        f = Features()
        f.estop = bool(self.estop())
        if f.estop:
            return self._log(ev, Decision(NO_ACTION, "emergency stop engaged", f))
        f = self.attention.assess(ev, f)
        f.model_available = self.reasoning.available()
        sig = signature(ev)
        sig_significant, sig_why = self.memory.significance(sig, ev.type)
        self.memory.seen(sig, ev.type)
        p = ev.payload
        key = f"{p.get('subject')}|{p.get('predicate')}"
        if p.get("subject") and p.get("predicate") and "value" in p:
            # The world model does not re-version a fact that is confirmed with the same
            # value, so "recent evidence from another source" is tracked here, per reading.
            last = self._last_obs.get(key)
            conf_now = float(p.get("confidence", 1.0))
            if self.policy in ("v2.2", "v2.3"):
                f.conflict = bool(self.attention.world.conflicts(p["subject"], p["predicate"])) \
                    or self._split_evidence(key, ev, p, conf_now, symmetric=self.policy == "v2.3")
            elif self.policy == "v2.1":
                # v2.1: a contradiction needs two *confident* readings that disagree.
                # A confident reading after a low-confidence one resolves it; it does not
                # contradict it. Model claims competing with evidence still count.
                f.conflict = bool(self.attention.world.conflicts(p["subject"], p["predicate"])) or bool(
                    last and last[0] != p.get("value") and last[1] != ev.source
                    and ev.ts - last[2] < self.attention.contradiction_window
                    and last[3] >= 0.5 and conf_now >= 0.5)
            elif last and last[0] != p.get("value") and last[1] != ev.source \
                    and ev.ts - last[2] < self.attention.contradiction_window:
                f.conflict = True
            self._last_obs[key] = (p.get("value"), ev.source, ev.ts, conf_now)
        unclear = f.conflict or f.ambiguous or f.source_confidence < 0.5
        times = [t for t in self._observe_times.get(key, []) if ev.ts - t < self.observe_window_s]
        if p.get("subject") and p.get("predicate") and not unclear:
            times = []                                    # a clear observation resets the budget
        self._observe_times[key] = times
        f.observe_attempts = len(times)

        def done(d: Decision) -> Decision:
            d.signature = sig
            return self._log(ev, d)

        matches = self.routines.matching(ev)
        active_match = any(r.status == "active" for r in matches)
        significant = (f.from_cj or f.failure or f.surprise or unclear or f.objective_regressed
                       or active_match or sig_significant or f.attention >= self.threshold)
        if not significant:
            return done(Decision(NO_ACTION, f"not significant: {sig_why}", f))

        if unclear:
            if f.observe_attempts < self.max_observe:
                self._observe_times[key] = times + [ev.ts]
                return done(Decision(OBSERVE_MORE, "contradictory or ambiguous evidence", f))
            return done(self._reason_or_escalate(ev, f, "evidence still unclear after observing"))

        if matches:
            r = matches[0]
            f.routine_id, f.routine_reliability = r.id, round(r.reliability, 3)
            f.routine_preconditions = self.routines.preconditions_hold(r)
            # a routine written for exactly this deviation (its trigger names the value)
            # is a contingency plan, so it stays trusted when the value is surprising
            targets = "value" in r.trigger_match and r.trigger_match["value"] == p.get("value")
            usable = (r.status == "active" and f.routine_preconditions
                      and r.reliability >= self.min_reliability and not f.objective_regressed)
            if usable and (f.surprise == 0 or targets):
                return done(Decision(ROUTINE, f"verified routine {r.id}", f, routine_id=r.id))
            if r.status == "active" and self.constraints is not None:
                ok, fallback, notes = self.constraints.check([s.get("tool") for s in r.steps],
                                                             self.active_constraints())
                if not ok and fallback:
                    return done(Decision(STRUCTURED, "routine forbidden by constraint: " + "; ".join(notes),
                                         f, routine_id=r.id, structured_action=fallback))

        if f.from_cj:
            return done(self._reason_or_escalate(ev, f, "CJ asked"))
        if f.failure or f.surprise or f.novelty or f.objective_regressed or sig_significant:
            why = ("failure" if f.failure else "unexpected" if f.surprise else
                   "novel event type" if f.novelty else "objective regressed"
                   if f.objective_regressed else sig_why)
            return done(self._reason_or_escalate(ev, f, why))
        return done(Decision(NO_ACTION, "state updated; nothing to do", f))

    def _split_evidence(self, key: str, ev, p: dict, conf_now: float, symmetric: bool = False) -> bool:
        """v2.2: weigh each source's latest confident reading inside the contradiction window.

        - A reading that moves AWAY from the expected state needs a strict majority
          of sources (counting itself); an even split is a contradiction.
        - A reading that RETURNS to the expected state is contradicted only when it is
          outvoted; an even split is not a contradiction.
        Tradeoffs (measured on dev, reported): a deviation backed by 2 of 3 sources is
        acted on rather than observed; on an even split a false "normal" reading is
        accepted. Requiring unanimity instead cost critical accuracy (real outages held
        back by a stale "up"), so it was rejected. Readings with confidence < 0.5 are not
        counted.
        """
        win = self.attention.contradiction_window
        by_src = self._src_obs.setdefault(key, {})
        if conf_now >= 0.5:
            by_src[ev.source] = (p.get("value"), ev.ts)
        live = {s: v for s, (v, t) in by_src.items() if ev.ts - t < win}
        self._src_obs[key] = {s: by_src[s] for s in live}
        if conf_now < 0.5:
            return False                            # "unclear" already covers a weak reading
        agree = sum(1 for v in live.values() if v == p.get("value"))
        against = len(live) - agree
        if against == 0:
            return False
        subj, pred = p.get("subject"), p.get("predicate")
        back_to_normal = (self.attention.world.has_expectation(subj, pred)
                          and not self.attention.world.violated_expectations(subj, pred, p.get("value")))
        if symmetric:
            # v2.3: an even split is a contradiction whichever value dissents; a strict majority
            # of independent sources settles it. (v2.2's "returning to normal wins ties" failed
            # under realistic contradictions, where the normal-looking reading is sometimes wrong.)
            return against >= agree
        return against > agree if back_to_normal else against >= agree

    def _reason_or_escalate(self, ev, f: Features, why: str) -> Decision:
        from pinpoint.kernel.policy_v2 import signature
        row = self.memory.get(signature(ev))
        if row and row["model_rejections"] >= self.max_model_rejections and not f.from_cj:
            # the model's answers for this kind of event were rejected repeatedly:
            # the current reasoning strategy is inadequate here, so ask the human
            if self.policy in ("v2.1", "v2.2", "v2.3"):
                # v2.1: escalating consumes one rejection, so the model gets another chance
                # next time instead of the signature going to CJ for ever (T-02)
                self.memory.model_rejection_consumed(signature(ev), ev.type)
            return Decision(ASK_CJ, f"{why}; reasoning strategy unreliable for this event "
                                    f"({row['model_rejections']} rejected model proposals)", f)
        if f.model_available:
            return Decision(REASON, why, f)
        critical = f.failure or f.surprise or ev.severity in ("warning", "critical")
        if critical and not f.from_cj:
            return Decision(ASK_CJ, f"no model available; escalating: {why}", f)
        self.store.upsert(self.OWNER, "pending", "event_id", {
            "event_id": ev.id, "ts": ev.ts, "priority": ev.priority,
            "event": json.dumps({**ev.to_row(), "features": asdict(f), "why": why}, default=str),
            "reason": why[:200]})
        return Decision(NO_ACTION, f"deferred: {why} (no model available; queued)", f)

    def _reason_or_defer(self, ev, f: Features, why: str) -> Decision:
        if f.model_available:
            return self._log(ev, Decision(REASON, why, f))
        return self._log(ev, Decision(NO_ACTION, f"deferred: {why} (no model available)", f))

    def _log(self, ev, d: Decision) -> Decision:
        d.event_id = ev.id
        self.store.write(self.OWNER, "decisions", {
            "ts": ev.ts, "event_id": ev.id, "mode": d.mode, "reason": d.reason[:300],
            "features": json.dumps(asdict(d.features))})
        return d
