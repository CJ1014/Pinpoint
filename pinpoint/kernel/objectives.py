"""K05 — objectives: dependencies, constraints, progress, interruptions, completion.

An objective is a record, not prose in a context window:

* ``depends_on``: other objective ids (a DAG; cycles are refused).
* ``constraints``: named limits the planner must respect, e.g.
  ``"no_network"``, ``"no_consequential_actions"``, ``"deadline:<ts>"``.
* ``completion``: a list of conditions ``{subject, predicate, value}`` that must
  hold in the world model **with evidence** (OBSERVED/VERIFIED/STATED_BY_CJ/
  INFERRED). A model *claiming* it is done does not complete it.
* ``status``: pending | active | blocked | interrupted | completed | abandoned.
* interruptions push onto a stack with a reason and resume restores the
  previous status, so a CJ message can pre-empt and the work resumes later.

Every change writes a new version row (the store keeps only the latest row per
id plus a monotonically increasing version, so concurrent stale writes are
rejected).
"""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from pinpoint.kernel.world import EVIDENCE

STATUSES = ("pending", "active", "blocked", "interrupted", "completed", "abandoned")


class ObjectiveError(Exception):
    pass


@dataclass
class Objective:
    statement: str
    origin: str = "cj"                         # cj | schedule | kernel
    priority: int = 50
    depends_on: List[str] = field(default_factory=list)
    constraints: List[str] = field(default_factory=list)
    completion: List[Dict[str, Any]] = field(default_factory=list)
    status: str = "pending"
    progress: float = 0.0
    interruptions: List[Dict[str, Any]] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    id: str = field(default_factory=lambda: "obj_" + uuid.uuid4().hex[:8])
    version: int = 0


class ObjectiveManager:
    OWNER = "objectives"

    def __init__(self, store, world, clock):
        self.store = store
        self.world = world
        self.clock = clock

    def _save(self, obj: Objective, expected_version: Optional[int]) -> Objective:
        row = self.store.query("SELECT version FROM objectives WHERE id=?", (obj.id,))
        current = row[0]["version"] if row else None
        if expected_version is not None and current != expected_version:
            raise ObjectiveError(f"stale write to {obj.id}: v{expected_version} != v{current}")
        obj.version = (current or 0) + 1
        self.store.upsert(self.OWNER, "objectives", "id", {
            "id": obj.id, "version": obj.version, "data": json.dumps(asdict(obj)),
            "updated": self.clock()})
        return obj

    def get(self, oid: str) -> Optional[Objective]:
        row = self.store.query("SELECT data FROM objectives WHERE id=?", (oid,))
        return Objective(**json.loads(row[0]["data"])) if row else None

    def all(self, status: Optional[str] = None) -> List[Objective]:
        objs = [Objective(**json.loads(r["data"])) for r in
                self.store.query("SELECT data FROM objectives ORDER BY updated")]
        return [o for o in objs if status is None or o.status == status]

    def add(self, obj: Objective) -> Objective:
        if self.get(obj.id):
            raise ObjectiveError(f"{obj.id} exists")
        for dep in obj.depends_on:
            if not self.get(dep):
                raise ObjectiveError(f"unknown dependency {dep}")
        if self._creates_cycle(obj.id, obj.depends_on):
            raise ObjectiveError("dependency cycle")
        obj.status = "blocked" if self._unmet(obj) else obj.status
        return self._save(obj, None)

    def _creates_cycle(self, oid: str, deps: List[str]) -> bool:
        stack, seen = list(deps), set()
        while stack:
            d = stack.pop()
            if d == oid:
                return True
            if d in seen:
                continue
            seen.add(d)
            o = self.get(d)
            if o:
                stack.extend(o.depends_on)
        return False

    def _unmet(self, obj: Objective) -> List[str]:
        out = []
        for d in obj.depends_on:
            dep = self.get(d)
            if not dep or dep.status != "completed":
                out.append(d)
        return out

    def ready(self) -> List[Objective]:
        """Objectives that can be worked on now, highest priority first."""
        objs = [o for o in self.all() if o.status in ("pending", "active", "blocked")
                and not self._unmet(o)]
        return sorted(objs, key=lambda o: -o.priority)

    def update(self, oid: str, **changes) -> Objective:
        obj = self.get(oid)
        if not obj:
            raise ObjectiveError(f"unknown objective {oid}")
        v = obj.version
        if "status" in changes and changes["status"] not in STATUSES:
            raise ObjectiveError(f"bad status {changes['status']}")
        if "depends_on" in changes and self._creates_cycle(oid, list(changes["depends_on"])):
            raise ObjectiveError("dependency cycle")
        if changes.get("status") == "completed" and not self.completion_met(obj):
            raise ObjectiveError("completion conditions are not met with evidence")
        for k, val in changes.items():
            setattr(obj, k, val)
        return self._save(obj, v)

    def interrupt(self, oid: str, reason: str) -> Objective:
        obj = self.get(oid)
        if obj.status in ("completed", "abandoned"):
            return obj
        obj.interruptions.append({"ts": self.clock(), "reason": reason, "prev": obj.status})
        return self.update(oid, status="interrupted", interruptions=obj.interruptions)

    def resume(self, oid: str) -> Objective:
        obj = self.get(oid)
        if obj.status != "interrupted" or not obj.interruptions:
            return obj
        prev = obj.interruptions[-1].get("prev", "active")
        obj.interruptions[-1]["resumed"] = self.clock()
        return self.update(oid, status=prev, interruptions=obj.interruptions)

    def condition_state(self, cond: Dict[str, Any]) -> str:
        """met | unmet | unknown | claimed_only (only a model says so)."""
        f = self.world.get(cond["subject"], cond["predicate"])
        if not f:
            return "unknown"
        if f.value != cond["value"]:
            return "unmet"
        return "met" if f.provenance in EVIDENCE else "claimed_only"

    def completion_met(self, obj: Objective) -> bool:
        return bool(obj.completion) and all(self.condition_state(c) == "met" for c in obj.completion)

    def refresh(self) -> List[Objective]:
        """Recompute progress, unblock, and complete objectives whose
        conditions now hold with evidence. Returns the objectives that changed."""
        changed = []
        for obj in self.all():
            if obj.status in ("completed", "abandoned"):
                continue
            states = [self.condition_state(c) for c in obj.completion]
            progress = (sum(s == "met" for s in states) / len(states)) if states else 0.0
            new_status = obj.status
            if obj.status == "blocked" and not self._unmet(obj):
                new_status = "pending"
            if states and all(s == "met" for s in states):
                new_status = "completed"
            if progress != obj.progress or new_status != obj.status:
                obj.progress, obj.status = progress, new_status
                changed.append(self._save(obj, obj.version))
        return changed

    def related_entities(self) -> Dict[str, List[str]]:
        """entity -> active objective ids (used by attention)."""
        out: Dict[str, List[str]] = {}
        for o in self.all():
            if o.status in ("completed", "abandoned"):
                continue
            for c in o.completion:
                out.setdefault(c["subject"], []).append(o.id)
        return out
