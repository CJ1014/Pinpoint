"""Routine engine (part of K07): verified procedures that need no model call.

A routine is a trigger (event type + payload match), preconditions (world-model
conditions that must hold *with evidence*), and steps. Life cycle:

    candidate --k verified successes--> active --verified failure--> suspended

Only *verified* outcomes count: an outcome nobody checked neither promotes nor
suspends. Routines learned from model proposals start as candidates with
provenance "model" and are never active until k verified successes.

Prior art: Soar chunking, Voyager skill library, Agent Workflow Memory,
Agentic Plan Caching (research doc). This is engineering, not a novelty claim.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from pinpoint.kernel.cognition import Proposal
from pinpoint.kernel.world import EVIDENCE


@dataclass
class Routine:
    trigger_type: str
    steps: List[Dict[str, Any]]
    trigger_match: Dict[str, Any] = field(default_factory=dict)
    preconditions: List[Dict[str, Any]] = field(default_factory=list)
    status: str = "candidate"              # candidate | active | suspended
    provenance: str = "cj"                 # cj | learned | model
    n_success: int = 0
    n_fail: int = 0
    k_promote: int = 3
    summary: str = ""
    id: str = field(default_factory=lambda: "rt_" + uuid.uuid4().hex[:8])

    @property
    def reliability(self) -> float:
        n = self.n_success + self.n_fail
        # Laplace-smoothed; an untried routine is 0.5, not 1.0
        return (self.n_success + 1) / (n + 2)


class RoutineEngine:
    OWNER = "routines"

    def __init__(self, store, world, clock):
        self.store = store
        self.world = world
        self.clock = clock

    def save(self, r: Routine) -> Routine:
        self.store.upsert(self.OWNER, "routines", "id",
                          {"id": r.id, "data": json.dumps(asdict(r)), "updated": self.clock()})
        return r

    def get(self, rid: str) -> Optional[Routine]:
        row = self.store.query("SELECT data FROM routines WHERE id=?", (rid,))
        return Routine(**json.loads(row[0]["data"])) if row else None

    def all(self) -> List[Routine]:
        return [Routine(**json.loads(r["data"])) for r in self.store.query("SELECT data FROM routines")]

    def matching(self, event) -> List[Routine]:
        out = []
        for r in self.all():
            if r.status == "suspended" or r.trigger_type != event.type:
                continue
            if all(event.payload.get(k) == v for k, v in r.trigger_match.items()):
                out.append(r)
        return sorted(out, key=lambda r: (r.status != "active", -r.reliability))

    def preconditions_hold(self, r: Routine) -> bool:
        for c in r.preconditions:
            f = self.world.get(c["subject"], c["predicate"])
            if not f or f.provenance not in EVIDENCE or f.value != c["value"]:
                return False
        return True

    def propose(self, r: Routine, event) -> Proposal:
        return Proposal(kind="action", summary=r.summary or f"routine {r.id}",
                        confidence=r.reliability, steps=[dict(s) for s in r.steps],
                        source=f"routine:{r.id}", event_id=event.id)

    def record_outcome(self, rid: str, success: bool, verified: bool) -> Routine:
        r = self.get(rid)
        if r is None or not verified:
            return r
        if success:
            r.n_success += 1
            if r.status == "candidate" and r.n_success >= r.k_promote and r.n_fail == 0:
                r.status = "active"
        else:
            r.n_fail += 1
            r.status = "suspended"
        return self.save(r)

    def learn_from(self, proposal: Proposal, event, keys: Optional[List[str]] = None) -> Routine:
        match = {k: event.payload[k] for k in (keys or []) if k in event.payload}
        return self.save(Routine(trigger_type=event.type, trigger_match=match,
                                 steps=proposal.steps, provenance="model",
                                 summary=proposal.summary[:120]))
