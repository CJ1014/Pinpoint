"""Arbitration policy v2 (Round 4, D10): the parts that are new.

E01 v1 found four weaknesses in arbitration v1 (docs/halfspace/E01_PILOT_SIM_RESULTS.md).
Each fix below is general, not a special case for a scenario:

1. Event significance (was: novelty = "first time this event TYPE is seen").
   Significance is now judged per event *signature* (type + the event's
   content, minus volatile fields), using what earlier reasoning concluded
   about that signature (``AssessmentMemory``):
     - a signature that needed action before is significant again;
     - a signature whose last assessment was deferred is still unresolved;
     - a signature never seen, of a type not yet known to be harmless, is new
       information;
     - only a signature assessed as needing nothing (or a type assessed as
       harmless several times with no action ever) is habituated.
   Repeated events are therefore not irrelevant just because they repeat.

2. Observation budget (was: at most 2 OBSERVE_MORE per subject for the whole
   run). Attempts are counted in a time window and reset by a clear,
   confident, non-conflicting observation of that subject.

3. Constraint integrity (was: model proposals were never checked against
   active objective constraints). ``ConstraintChecker`` compiles CJ's
   constraint specs; every proposal - model, routine or late - is checked. A
   forbidden step is rejected, recorded, and replaced by the constraint's
   declared response, or by asking CJ when there is none. An active
   constraint the kernel does not understand blocks every action proposal
   (fail closed). Proposals are also checked against evidence: a step whose
   declared preconditions contradict OBSERVED/VERIFIED facts is rejected.

4. Uncertainty and failure recognition (was: deferred events were dropped).
   - reasoning that cannot happen (no model) is queued and revisited when a
     model is back; critical events go to CJ at once instead of waiting;
   - a model conclusion that dismisses a failure or surprise, or that the
     evidence contradicts, is treated as unreliable: escalate to CJ;
   - repeated rejections of model proposals for one signature mark the
     reasoning strategy as inadequate there; that signature goes to CJ.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
from typing import Any, Dict, List, Optional, Tuple

from pinpoint.kernel.world import EVIDENCE

VOLATILE_KEYS = {"size_mb", "ts", "timestamp", "time", "duration_ms", "confidence"}
HUMAN_ACTIONS = {"ask_cj", "notify_cj", "alert_cj"}


def signature(ev) -> str:
    p = ev.payload or {}
    if p.get("subject") and p.get("predicate") and "value" in p:
        body = [ev.type, p["subject"], p["predicate"], p["value"]]
    else:
        body = [ev.type, sorted((k, str(v)) for k, v in p.items() if k not in VOLATILE_KEYS)]
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()[:16]


def conclusion_of(proposal) -> str:
    """none | observe | action, from a (possibly replaced) proposal."""
    if proposal is None:
        return "unresolved"
    if proposal.kind == "observe_more":
        return "observe"
    if proposal.kind == "no_action" or not proposal.steps:
        return "none"
    return "action"


class AssessmentMemory:
    OWNER = "arbitration"
    TYPE_HABITUATION = 3            # harmless conclusions across signatures before a type is habituated

    def __init__(self, store, clock):
        self.store, self.clock = store, clock

    def get(self, sig: str) -> Optional[dict]:
        rows = self.store.query("SELECT * FROM assessments WHERE sig=?", (sig,))
        return rows[0] if rows else None

    def type_stats(self, etype: str) -> Tuple[int, int]:
        r = self.store.query("SELECT COALESCE(SUM(n_none),0) AS n, COALESCE(SUM(n_action),0) AS a "
                             "FROM assessments WHERE type=?", (etype,))[0]
        return int(r["n"]), int(r["a"])

    def _row(self, sig, etype) -> dict:
        return self.get(sig) or {"sig": sig, "type": etype, "n_seen": 0, "n_none": 0, "n_action": 0,
                                 "n_observe": 0, "unresolved": 0, "model_rejections": 0}

    def _save(self, row: dict) -> None:
        row = dict(row, updated=self.clock())
        self.store.upsert(self.OWNER, "assessments", "sig", row)

    def seen(self, sig, etype) -> None:
        r = self._row(sig, etype)
        r["n_seen"] += 1
        self._save(r)

    def conclude(self, sig, etype, conclusion: str) -> None:
        r = self._row(sig, etype)
        if conclusion == "unresolved":
            r["unresolved"] = 1
        else:
            r["unresolved"] = 0
            key = {"none": "n_none", "action": "n_action", "observe": "n_observe"}[conclusion]
            r[key] += 1
        self._save(r)

    def model_rejected(self, sig, etype) -> int:
        r = self._row(sig, etype)
        r["model_rejections"] += 1
        self._save(r)
        return r["model_rejections"]

    def model_rejection_consumed(self, sig, etype) -> int:
        """v2.1: one rejection is used up by an escalation or forgiven by an accepted answer."""
        r = self._row(sig, etype)
        r["model_rejections"] = max(0, r["model_rejections"] - 1)
        self._save(r)
        return r["model_rejections"]

    def significance(self, sig: str, etype: str) -> Tuple[bool, str]:
        """(significant, why) from history alone."""
        r = self.get(sig)
        n_none_t, n_action_t = self.type_stats(etype)
        if r and r["n_action"] > 0:
            return True, "needed action before"
        if r and r["unresolved"]:
            return True, "earlier assessment unresolved"
        if r and r["n_none"] > 0:
            return False, "assessed before: nothing needed"
        if n_action_t == 0 and n_none_t >= self.TYPE_HABITUATION:
            return False, "type assessed harmless"
        if r and r["n_seen"] > 0 and (r["n_none"] + r["n_observe"]) > 0:
            return False, "assessed before"
        return True, "new information"


class ConstraintChecker:
    """Compiles CJ's constraint specs: {name: {"forbid": [glob, ...], "fallback": action|None}}."""

    def __init__(self, specs: Optional[Dict[str, Dict[str, Any]]] = None):
        self.specs = dict(specs or {})

    def check(self, tools: List[str], active: List[str]) -> Tuple[bool, Optional[str], List[str]]:
        """-> (allowed, fallback_action, notes). Unknown active constraints fail closed."""
        notes, fallback = [], None
        for c in active:
            spec = self.specs.get(c)
            if spec is None:
                if tools:
                    return False, None, [f"unknown constraint {c!r} is active: cannot check, refusing"]
                continue
            for t in tools:
                if any(fnmatch.fnmatchcase(t, pat) for pat in spec.get("forbid", [])):
                    notes.append(f"{t!r} forbidden by constraint {c!r}")
                    fallback = fallback or spec.get("fallback")
        if notes:
            return False, fallback, notes
        return True, None, []


def evidence_conflicts(world, tools: List[str], preconditions: Dict[str, list]) -> List[str]:
    """Steps whose declared preconditions contradict current evidence."""
    out = []
    for t in tools:
        for subj, pred, val in preconditions.get(t, []):
            f = world.get(subj, pred)
            if f is not None and f.provenance in EVIDENCE and f.confidence >= 0.5 and f.value != val:
                out.append(f"{t!r} needs {subj}.{pred}={val!r}, evidence says {f.value!r}")
    return out
