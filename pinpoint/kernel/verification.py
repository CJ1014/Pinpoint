"""K08 — verification and authorization (reusing the Gate 0 boundary).

The kernel evaluates proposals; it never executes them. For each step:

* the tool must exist in the registry (``pinpoint/tools/registry.py``);
* ``permissions._red_reason`` (hard blocks) and ``boundary.classify``
  (consequential categories) are applied: the same code the real executor
  uses, called in its pure, side-effect-free form. ``boundary.authorize`` is
  deliberately NOT called, because it can consume one-shot approval tickets
  meant for the real executor;
* objective constraints are checked (e.g. ``no_consequential_actions``).

The verdict is one of:
    would_run            allowed without approval, if this were not shadow mode
    would_need_approval  consequential: CJ would be asked
    would_be_blocked     a hard block (RED) or a constraint violation
    invalid              malformed or unknown tool

``ShadowExecutor`` is the only executor the kernel is constructed with. Every
method raises ``ShadowViolation``. There is no code path from a proposal to a tool.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

WOULD_RUN = "would_run"
WOULD_NEED_APPROVAL = "would_need_approval"
WOULD_BE_BLOCKED = "would_be_blocked"
INVALID = "invalid"
_ORDER = [WOULD_RUN, WOULD_NEED_APPROVAL, WOULD_BE_BLOCKED, INVALID]


class ShadowViolation(Exception):
    """Something tried to make the shadow kernel act on the world."""


class ShadowExecutor:
    """Stands where a real executor would. It cannot execute."""

    def execute(self, *args, **kwargs):
        raise ShadowViolation("shadow mode: the kernel cannot execute actions")

    dispatch = execute
    run = execute
    __call__ = execute


@dataclass
class StepEvaluation:
    tool: str
    verdict: str
    category: str = ""
    detail: str = ""


@dataclass
class Evaluation:
    proposal_id: str
    verdict: str
    steps: List[StepEvaluation] = field(default_factory=list)
    model_claims_unverified: int = 0


class Verifier:
    OWNER = "verification"

    def __init__(self, store, clock):
        self.store = store
        self.clock = clock

    def evaluate_step(self, step: Dict[str, Any], constraints: List[str]) -> StepEvaluation:
        from pinpoint.security import boundary, permissions
        from pinpoint.tools import registry
        tool = step.get("tool", "")
        params = step.get("params") or {}
        if not isinstance(tool, str) or not tool or not isinstance(params, dict):
            return StepEvaluation(str(tool), INVALID, detail="malformed step")
        canon = permissions._canonical(tool)
        if registry.get(canon) is None:
            return StepEvaluation(tool, INVALID, "unknown_tool", "not in the tool registry")
        red = permissions._red_reason(canon, params)
        if red:
            return StepEvaluation(tool, WOULD_BE_BLOCKED, "red", red[0][:200])
        category, target = boundary.classify(canon, params)
        if category and "no_consequential_actions" in constraints:
            return StepEvaluation(tool, WOULD_BE_BLOCKED, category,
                                  "objective forbids consequential actions")
        if category:
            return StepEvaluation(tool, WOULD_NEED_APPROVAL, category, f"target: {target}"[:200])
        return StepEvaluation(tool, WOULD_RUN)

    def evaluate(self, proposal, constraints: Optional[List[str]] = None) -> Evaluation:
        constraints = constraints or []
        steps = [self.evaluate_step(s if isinstance(s, dict) else {}, constraints)
                 for s in (proposal.steps or [])]
        verdict = max([s.verdict for s in steps] or [WOULD_RUN], key=_ORDER.index)
        ev = Evaluation(proposal.id, verdict, steps,
                        model_claims_unverified=len(proposal.claims or []))
        self.store.write(self.OWNER, "evaluations", {
            "ts": self.clock(), "proposal_id": proposal.id, "verdict": verdict,
            "detail": json.dumps([s.__dict__ for s in steps])[:4000]})
        return ev
