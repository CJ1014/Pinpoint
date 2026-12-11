"""K04 — world model: entities, relationships, observations, changes, uncertainty.

Everything is a versioned fact ``(subject, predicate, value)`` with provenance
and confidence. Relationships are facts whose value is another entity
(``rel:`` predicates). A new value for the same subject+predicate supersedes
the old one (``valid_to`` and ``superseded_by`` are set), so the change history
is kept and can be queried.

Verified versus model-generated is a type distinction, not a convention:

    trusted_for_action(fact)  -> False for MODEL_GENERATED and UNKNOWN

A model-generated fact can never supersede an OBSERVED/VERIFIED/STATED_BY_CJ
fact; it is stored *alongside* it as a competing claim, which ``conflicts()``
reports. Only evidence (observation, verification, CJ) replaces evidence.

Expectations ("port 8080 should be up while objective X is active") let the
attention stage measure surprise.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

OBSERVED = "OBSERVED"
VERIFIED = "VERIFIED"
STATED_BY_CJ = "STATED_BY_CJ"
INFERRED = "INFERRED"
MODEL_GENERATED = "MODEL_GENERATED"
UNKNOWN = "UNKNOWN"

PROVENANCES = (OBSERVED, VERIFIED, STATED_BY_CJ, INFERRED, MODEL_GENERATED, UNKNOWN)
EVIDENCE = {OBSERVED, VERIFIED, STATED_BY_CJ, INFERRED}
_RANK = {VERIFIED: 5, OBSERVED: 4, STATED_BY_CJ: 4, INFERRED: 3, MODEL_GENERATED: 1, UNKNOWN: 0}


@dataclass
class Fact:
    id: int
    subject: str
    predicate: str
    value: Any
    provenance: str
    model_id: Optional[str]
    confidence: float
    valid_from: float
    valid_to: Optional[float]
    version: int
    evidence: Optional[str] = None

    @property
    def current(self) -> bool:
        return self.valid_to is None


def trusted_for_action(fact: Optional[Fact]) -> bool:
    return bool(fact) and fact.provenance in EVIDENCE and fact.confidence >= 0.5


def _decode(v: str) -> Any:
    try:
        return json.loads(v)
    except (TypeError, ValueError):
        return v


class WorldModel:
    OWNER = "world"

    def __init__(self, store, clock):
        self.store = store
        self.clock = clock

    def _row_to_fact(self, r: dict) -> Fact:
        return Fact(r["id"], r["subject"], r["predicate"], _decode(r["value"]), r["provenance"],
                    r["model_id"], r["confidence"], r["valid_from"], r["valid_to"],
                    r["version"], r["evidence"])

    def current(self, subject: str, predicate: str, *, evidence_only: bool = False) -> List[Fact]:
        rows = self.store.query(
            "SELECT * FROM facts WHERE subject=? AND predicate=? AND valid_to IS NULL "
            "ORDER BY id", (subject, predicate))
        facts = [self._row_to_fact(r) for r in rows]
        if evidence_only:
            facts = [f for f in facts if f.provenance in EVIDENCE]
        return facts

    def get(self, subject: str, predicate: str) -> Optional[Fact]:
        """The best current fact: evidence beats model claims, then recency."""
        facts = self.current(subject, predicate)
        if not facts:
            return None
        return max(facts, key=lambda f: (_RANK.get(f.provenance, 0), f.valid_from, f.id))

    def assert_fact(self, subject: str, predicate: str, value: Any, provenance: str, *,
                    confidence: float = 1.0, model_id: Optional[str] = None,
                    evidence: Optional[str] = None) -> Fact:
        if provenance not in PROVENANCES:
            raise ValueError(f"unknown provenance {provenance!r}")
        if provenance == MODEL_GENERATED and not model_id:
            raise ValueError("MODEL_GENERATED facts must name the model")
        if provenance == MODEL_GENERATED:
            confidence = min(confidence, 0.49)      # never trusted for action on its own
        now = self.clock()
        enc = json.dumps(value, sort_keys=True, default=str)
        existing = self.current(subject, predicate)
        # Which current rows does this new fact replace?
        if provenance in EVIDENCE:
            replace = existing                       # evidence replaces everything
        else:
            # model/unknown claims replace only earlier model/unknown claims
            replace = [f for f in existing if f.provenance not in EVIDENCE]
        same = [f for f in existing if json.dumps(f.value, sort_keys=True, default=str) == enc
                and f.provenance == provenance]
        if same and len(existing) == 1:
            return same[0]                           # no change: nothing to record
        version = 1 + max([f.version for f in existing] or [0])
        new_id = self.store.write(self.OWNER, "facts", {
            "subject": subject, "predicate": predicate, "value": enc,
            "provenance": provenance, "model_id": model_id, "confidence": confidence,
            "valid_from": now, "valid_to": None, "superseded_by": None,
            "evidence": evidence, "version": version})
        for f in replace:
            self.store.update(self.OWNER, "facts", "id=?", (f.id,), valid_to=now, superseded_by=new_id)
        return self.get_by_id(new_id)

    def get_by_id(self, fid: int) -> Fact:
        return self._row_to_fact(self.store.query("SELECT * FROM facts WHERE id=?", (fid,))[0])

    def history(self, subject: str, predicate: str) -> List[Fact]:
        rows = self.store.query("SELECT * FROM facts WHERE subject=? AND predicate=? ORDER BY id",
                                (subject, predicate))
        return [self._row_to_fact(r) for r in rows]

    def changes_since(self, ts: float) -> List[Fact]:
        rows = self.store.query("SELECT * FROM facts WHERE valid_from>=? ORDER BY id", (ts,))
        return [self._row_to_fact(r) for r in rows]

    def conflicts(self, subject: str, predicate: str) -> List[Fact]:
        """Current claims that disagree with each other (e.g. a model claim
        versus an observation, or two observations from different sources)."""
        cur = self.current(subject, predicate)
        values = {json.dumps(f.value, sort_keys=True, default=str) for f in cur}
        return cur if len(values) > 1 else []

    def uncertainty(self, subject: str, predicate: str) -> float:
        """0 = certain, 1 = nothing trustworthy known."""
        f = self.get(subject, predicate)
        if not f or not trusted_for_action(f):
            return 1.0
        u = 1.0 - f.confidence
        return min(1.0, u + (0.3 if self.conflicts(subject, predicate) else 0.0))

    # Entities and relationships
    def relate(self, a: str, rel: str, b: str, provenance: str, **kw) -> Fact:
        return self.assert_fact(a, f"rel:{rel}", b, provenance, **kw)

    def related(self, a: str, rel: str) -> List[str]:
        return [f.value for f in self.current(a, f"rel:{rel}", evidence_only=True)]

    def entities(self) -> List[str]:
        return [r["subject"] for r in self.store.query(
            "SELECT DISTINCT subject FROM facts WHERE valid_to IS NULL ORDER BY subject")]

    # Expectations (for surprise)
    def expect(self, subject: str, predicate: str, value: Any, objective_id: Optional[str] = None) -> int:
        return self.store.write(self.OWNER, "expectations", {
            "subject": subject, "predicate": predicate,
            "value": json.dumps(value, sort_keys=True, default=str),
            "objective_id": objective_id, "active": 1})

    def violated_expectations(self, subject: str, predicate: str, value: Any) -> List[dict]:
        enc = json.dumps(value, sort_keys=True, default=str)
        rows = self.store.query("SELECT * FROM expectations WHERE subject=? AND predicate=? AND active=1",
                                (subject, predicate))
        return [r for r in rows if r["value"] != enc]

    def has_expectation(self, subject: str, predicate: str) -> bool:
        return bool(self.store.query(
            "SELECT 1 FROM expectations WHERE subject=? AND predicate=? AND active=1",
            (subject, predicate)))
