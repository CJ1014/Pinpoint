"""K09 — observability.

Every cycle is recorded: in the store (decisions, proposals, evaluations,
reasoning_calls, all queryable) and, optionally, as one JSON line per cycle
in ``<state dir>/trace.jsonl``. ``snapshot()`` summarises the kernel's
behaviour, and ``compare()`` records whether the shadow kernel's choice
matched what the real assistant did. That comparison is the evidence a
future Gate 2B review needs.
"""

from __future__ import annotations

import collections
import json
import statistics
from typing import Any, Dict, Optional


class Observability:
    OWNER = "observability"

    def __init__(self, store, clock, trace_path: Optional[str] = None):
        self.store = store
        self.clock = clock
        self.trace_path = trace_path
        self.counts = collections.Counter()
        self.latencies = []

    def record_cycle(self, ev, decision, proposal=None, evaluation=None,
                     latency_s: float = 0.0, error: str = "") -> None:
        self.counts["events"] += 1
        self.counts[f"mode:{decision.mode}"] += 1
        if proposal is not None:
            self.counts["proposals"] += 1
        if evaluation is not None:
            self.counts[f"verdict:{evaluation.verdict}"] += 1
        if error:
            self.counts["errors"] += 1
        self.latencies.append(latency_s)
        if self.trace_path:
            line = {"ts": ev.ts, "event": ev.id, "type": ev.type, "source": ev.source,
                    "mode": decision.mode, "reason": decision.reason,
                    "attention": decision.features.attention,
                    "proposal": getattr(proposal, "id", None),
                    "proposal_source": getattr(proposal, "source", None),
                    "verdict": getattr(evaluation, "verdict", None),
                    "latency_ms": round(latency_s * 1000, 2), "error": error}
            with open(self.trace_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(line) + "\n")

    def compare(self, event_id: str, kernel_mode: str, assistant_action: str) -> bool:
        agree = (kernel_mode == "NO_ACTION") == (assistant_action in ("", "none", "no_action"))
        self.store.write(self.OWNER, "comparisons", {
            "ts": self.clock(), "event_id": event_id, "kernel": kernel_mode,
            "assistant": assistant_action, "agree": int(agree)})
        return agree

    def snapshot(self, resources=None) -> Dict[str, Any]:
        q = self.store.query
        modes = {r["mode"]: r["n"] for r in q("SELECT mode, COUNT(*) AS n FROM decisions GROUP BY mode")}
        calls = q("SELECT COUNT(*) AS n, COALESCE(SUM(tokens_in+tokens_out),0) AS tok, "
                  "SUM(outcome='ok') AS ok FROM reasoning_calls")[0]
        verdicts = {r["verdict"]: r["n"] for r in
                    q("SELECT verdict, COUNT(*) AS n FROM evaluations GROUP BY verdict")}
        cmp_ = q("SELECT COUNT(*) AS n, COALESCE(SUM(agree),0) AS a FROM comparisons")[0]
        lat = self.latencies
        out = {
            "events": q("SELECT COUNT(*) AS n FROM events")[0]["n"],
            "decisions": modes,
            "model_calls": calls["n"], "model_calls_ok": calls["ok"] or 0, "tokens": calls["tok"],
            "verdicts": verdicts,
            "facts_current": q("SELECT COUNT(*) AS n FROM facts WHERE valid_to IS NULL")[0]["n"],
            "comparisons": {"n": cmp_["n"], "agree": cmp_["a"]},
            "cycle_latency_ms": {
                "p50": round(statistics.median(lat) * 1000, 2) if lat else None,
                "max": round(max(lat) * 1000, 2) if lat else None},
            "event_chain": "intact" if self.store.verify_chain() is None else self.store.verify_chain(),
        }
        if resources is not None:
            out["resources"] = resources.snapshot()
        return out
