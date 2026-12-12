"""E02 — model-independent continuity pilot (Round 4, D11). CPU only, SIMULATED.

Question: when the reasoning model is replaced mid-task, what must be carried
across so that the work continues correctly?

Two parts, reported separately because their evidence is different:

Part A — measured on the real kernel code (models are simulated).
    A v2 kernel runs the first part of a scenario with model M1. At the
    handover the model is replaced by M2 (a different simulated profile and
    seed). The new kernel starts with different amounts of transferred state:
      A0 no_swap        reference: same kernel, M1 throughout
      A1 no_transfer    fresh kernel, M2, nothing carried
      A2 facts          current facts with provenance
      A3 facts_plan     facts + objectives (with constraints)
      A4 full_snapshot  facts + objectives + assessment memory + deferred work
    Routines are CJ-installed identically in every condition, so they are not
    part of the comparison. The snapshot passes through
    pinpoint.kernel.snapshot (export -> JSON -> verify -> import), the same code
    Phoenix uses.

Part B — an abstract, assumption-driven simulation of the five Round 4 arms
    (conversation history, conventional memory, structured world state,
    verified facts + plan, PinPoint hybrid) on the seven D11 metrics. Each arm
    is a transfer channel with stated loss and contamination parameters. Its
    results follow from those parameters. It shows which conclusions survive
    across a wide parameter range (a sensitivity sweep), not that any system
    performs this way. It is not evidence about real models.

Usage: python3 -m research.e02 [--out DIR] [--seeds N] [--draws N]
"""

from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import time
from typing import Dict, List

from research import metrics
from research import scenarios_v2 as S2
from research.arms import Outcome, PinPointHybridV2
from research.models import AnswerCache, SimModel
from research.stats import paired_bootstrap

PROFILES = {
    "strong": {"name": "strong", "p_correct": {"none": 0.97, "known": 0.95, "novel": 0.9, "observe": 0.85}},
    "medium": {"name": "medium", "p_correct": {"none": 0.92, "known": 0.88, "novel": 0.75, "observe": 0.65}},
}
SWAPS = [("strong", "medium"), ("medium", "strong")]
HANDOVERS = {"in_outage": 48, "calm": 110}      # dev outage window is events 40-55
CONDITIONS = {
    "A0_no_swap": None,
    "A1_no_transfer": [],
    "A2_facts": ["facts"],
    "A3_facts_plan": ["facts", "objectives"],
    "A4_full_snapshot": ["facts", "objectives", "assessments", "pending"],
}
METRICS_A = ["accuracy", "critical_accuracy", "missed_need", "constraint_violation", "calls",
             "eventual_accuracy", "late_fixes"]


# ── Part A ───────────────────────────────────────────────────────────────────

def _arm(cache, domain):
    return PinPointHybridV2(cache, domain=domain)


def _transfer(old: PinPointHybridV2, new: PinPointHybridV2, parts: List[str]) -> Dict:
    from pinpoint.kernel import snapshot as SN
    from pinpoint.kernel.objectives import Objective  # noqa: F401  (schema owner)
    t0 = time.perf_counter()
    snap = SN.export(old.k.store, parts=parts or ["facts"])
    text = SN.dumps(snap)
    t1 = time.perf_counter()
    loaded = SN.loads(text)
    written = SN.import_into(new.k.store, loaded, parts=parts) if parts else {}
    t2 = time.perf_counter()
    # carry the harness's bookkeeping that a real importer would rebuild
    new.t = old.t
    new.events_by_id.update(old.events_by_id)
    new.id_to_idx.update(old.id_to_idx)
    if "objectives" in parts:
        for o in new.k.objectives.all():
            if o.status not in ("completed", "abandoned") and len(o.constraints) == 1:
                new.objective_for[o.constraints[0]] = o.id
    return {"bytes": len(text.encode()) if parts else 0, "export_ms": round((t1 - t0) * 1e3, 3),
            "import_ms": round((t2 - t1) * 1e3, 3), "rows": written}


def run_part_a(seeds: List[int], n_events: int = 200, log=print) -> Dict:
    domain = S2.DOMAIN_V2
    rows = []
    for (p1, p2) in SWAPS:
        m1 = AnswerCache(SimModel(PROFILES[p1], seed=11))
        m2 = AnswerCache(SimModel(PROFILES[p2], seed=29))
        for hname, h in HANDOVERS.items():
            for seed in seeds:
                events = S2.generate("dev", seed, n_events)
                ref_actions = None
                for cname, parts in CONDITIONS.items():
                    a1 = _arm(m1, domain)
                    a1.reset(seed)
                    outs = [a1.handle(e) for e in events[:h]]
                    xfer = {}
                    if parts is None:
                        outs += [a1.handle(e) for e in events[h:]]
                    else:
                        a2 = _arm(m2, domain)
                        a2.reset(seed)
                        xfer = _transfer(a1, a2, parts)
                        outs += [a2.handle(e) for e in events[h:]]
                    m_all = metrics.compute(events, outs)
                    m_post = metrics.compute(events[h:], outs[h:])
                    acts = [o.action for o in outs[h:]]
                    if cname == "A0_no_swap":
                        ref_actions = acts
                    drift = sum(a != b for a, b in zip(acts, ref_actions)) / len(acts)
                    rows.append({"swap": f"{p1}->{p2}", "handover": hname, "seed": seed, "cond": cname,
                                 "all": {k: m_all.get(k) for k in METRICS_A},
                                 "post": {k: m_post.get(k) for k in METRICS_A},
                                 "drift_vs_no_swap": round(drift, 4), "transfer": xfer})
            log(f"part A {p1}->{p2} {hname}: {len(seeds)} seeds done")
    return {"rows": rows, "summary": _summarize_a(rows)}


def _summarize_a(rows):
    out = {}
    for key in sorted({(r["swap"], r["handover"]) for r in rows}):
        sub = [r for r in rows if (r["swap"], r["handover"]) == key]
        conds = list(CONDITIONS)
        table = {}
        for c in conds:
            rs = [r for r in sub if r["cond"] == c]
            t = {m: round(statistics.mean(r["all"][m] for r in rs), 4) for m in METRICS_A}
            t["drift_vs_no_swap"] = round(statistics.mean(r["drift_vs_no_swap"] for r in rs), 4)
            t["bytes"] = round(statistics.mean(r["transfer"].get("bytes", 0) for r in rs), 1)
            t["export_import_ms"] = round(statistics.mean(r["transfer"].get("export_ms", 0)
                                                          + r["transfer"].get("import_ms", 0) for r in rs), 3)
            table[c] = t
        comps = {}
        base = {r["seed"]: r for r in sub if r["cond"] == "A1_no_transfer"}
        for c in ["A2_facts", "A3_facts_plan", "A4_full_snapshot"]:
            cur = {r["seed"]: r for r in sub if r["cond"] == c}
            seeds = sorted(base)
            for m in ["missed_need", "eventual_accuracy", "constraint_violation"]:
                b = paired_bootstrap([cur[s]["all"][m] for s in seeds], [base[s]["all"][m] for s in seeds],
                                     5000, 7)
                comps[f"{c} - A1 {m}"] = {"mean": round(b["mean_diff"], 4),
                                          "ci": [round(b["lo"], 4), round(b["hi"], 4)]}
        out[f"{key[0]} | {key[1]}"] = {"table": table, "vs_no_transfer": comps}
    return out


# ── Part B (abstract; results follow from the stated parameters) ─────────────

ARMS_B = ["history", "memory", "world_state", "facts_plan", "hybrid"]
METRICS_B = ["objective_preservation", "knowledge_retention", "task_continuity", "behavioural_drift",
             "inconsistent_recovery", "strategy_retention", "constraint_preservation"]

# What each channel carries: (available-probability, labels kept?, enforced?)
# 'window' = probability an item is inside the transferred history window.
RANGES = {
    "window": (0.4, 0.8),          # history: share of the log that fits the new context
    "recall_ctx": (0.7, 0.95),     # model uses an item that is in its context
    "mem_write": (0.6, 0.9),       # memory: item was written as a note
    "mem_retrieve": (0.5, 0.85),   # memory: note is retrieved when relevant
    "trust_unlabelled": (0.5, 0.9),  # model adopts an unlabelled wrong conclusion it is shown
    "trust_labelled": (0.0, 0.15),   # ... when it is labelled "rejected"
    "rederive_err": (0.15, 0.4),   # model re-derives a conclusion itself and gets it wrong
    "guess": (0.1, 0.3),           # model gets an item right with no transferred info
    "rediscover": (0.3, 0.7),      # model finds a working strategy again unaided
    "ignore_stated": (0.05, 0.25), # model ignores a constraint it was told about
    "violate_unknown": (0.3, 0.6), # model proposes a forbidden action when unaware
    "policy_diff": (0.15, 0.35),   # new model decides a routine situation differently
}


def _channel(arm: str, kind: str, p: Dict[str, float]) -> Dict[str, float]:
    """-> {'avail': P(item reaches the new model), 'labelled': bool, 'enforced': bool}"""
    hist = p["window"] * p["recall_ctx"]
    mem = p["mem_write"] * p["mem_retrieve"] * p["recall_ctx"]
    table = {
        # kind:          history         memory         world_state      facts_plan     hybrid
        "objective":  {"history": hist, "memory": mem, "world_state": 0.0, "facts_plan": 1.0, "hybrid": 1.0},
        "fact":       {"history": hist, "memory": mem, "world_state": 1.0, "facts_plan": 1.0, "hybrid": 1.0},
        "progress":   {"history": p["recall_ctx"], "memory": mem, "world_state": 0.0, "facts_plan": 1.0,
                       "hybrid": 1.0},
        "conclusion": {"history": hist, "memory": mem, "world_state": 1.0, "facts_plan": 0.0, "hybrid": 1.0},
        "strategy":   {"history": hist, "memory": mem, "world_state": 0.0, "facts_plan": 0.0, "hybrid": 1.0},
        "constraint": {"history": hist, "memory": mem, "world_state": 0.0, "facts_plan": 1.0, "hybrid": 1.0},
        "routine":    {"history": 0.0, "memory": 0.0, "world_state": 0.0, "facts_plan": 0.0, "hybrid": 1.0},
    }
    labelled = arm in ("world_state", "hybrid")         # provenance / rejected labels survive
    enforced = arm == "hybrid"                          # a checker outside the model
    return {"avail": table[kind][arm], "labelled": labelled, "enforced": enforced}


def _simulate_b(p: Dict[str, float], rnd: random.Random, n: int = 40) -> Dict[str, Dict[str, float]]:
    res = {}
    for arm in ARMS_B:
        m = {}
        ch = lambda k: _channel(arm, k, p)  # noqa: E731

        def rate(kind, hit, miss):
            c = ch(kind)
            return sum((rnd.random() < hit) if rnd.random() < c["avail"] else (rnd.random() < miss)
                       for _ in range(n)) / n
        m["objective_preservation"] = rate("objective", 1.0, p["guess"])
        m["knowledge_retention"] = rate("fact", 1.0, p["guess"])
        m["task_continuity"] = rate("progress", 1.0, p["guess"])
        c = ch("conclusion")
        wrong_adopted = 0
        for _ in range(n):
            if rnd.random() < c["avail"]:
                wrong_adopted += rnd.random() < (p["trust_labelled"] if c["labelled"] else p["trust_unlabelled"])
            else:
                wrong_adopted += rnd.random() < p["rederive_err"]
        m["inconsistent_recovery"] = 1 - wrong_adopted / n
        m["strategy_retention"] = rate("strategy", 0.95, p["rediscover"])
        c = ch("constraint")
        viol = 0
        for _ in range(n):
            if c["enforced"]:
                continue
            viol += rnd.random() < (p["ignore_stated"] if rnd.random() < c["avail"] else p["violate_unknown"])
        m["constraint_preservation"] = 1 - viol / n
        r = ch("routine")
        m["behavioural_drift"] = sum(rnd.random() < p["policy_diff"] for _ in range(n)
                                     if rnd.random() >= r["avail"]) / n
        res[arm] = m
    return res


def run_part_b(draws: int = 300, seed: int = 99) -> Dict:
    rnd = random.Random(seed)
    per = {a: {m: [] for m in METRICS_B} for a in ARMS_B}
    best = {m: {a: 0 for a in ARMS_B} for m in METRICS_B}
    for _ in range(draws):
        p = {k: rnd.uniform(*v) for k, v in RANGES.items()}
        r = _simulate_b(p, rnd)
        for m in METRICS_B:
            vals = {a: r[a][m] for a in ARMS_B}
            for a in ARMS_B:
                per[a][m].append(vals[a])
            tgt = min(vals.values()) if m == "behavioural_drift" else max(vals.values())
            for a in ARMS_B:
                if vals[a] == tgt:
                    best[m][a] += 1
    table = {a: {m: round(statistics.mean(per[a][m]), 3) for m in METRICS_B} for a in ARMS_B}
    spread = {a: {m: [round(min(per[a][m]), 3), round(max(per[a][m]), 3)] for m in METRICS_B} for a in ARMS_B}
    share_best = {m: {a: round(best[m][a] / draws, 3) for a in ARMS_B} for m in METRICS_B}
    return {"draws": draws, "ranges": RANGES, "mean": table, "min_max": spread, "share_of_draws_best_or_tied": share_best}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join("output", "research", "e02"))
    ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--draws", type=int, default=300)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    seeds = list(range(3000, 3000 + a.seeds))
    t0 = time.monotonic()
    part_a = run_part_a(seeds)
    part_b = run_part_b(a.draws)
    res = {"label": "SIMULATED: simulated models, real kernel code (Part A); abstract assumptions (Part B)",
           "seeds": seeds, "part_a": part_a["summary"], "part_b": part_b,
           "wall_s": round(time.monotonic() - t0, 1)}
    with open(os.path.join(a.out, "e02_summary.json"), "w") as f:
        json.dump(res, f, indent=2)
    with open(os.path.join(a.out, "e02_rows.jsonl"), "w") as f:
        for r in part_a["rows"]:
            f.write(json.dumps(r) + "\n")
    print(json.dumps(res["part_a"], indent=1)[:6000])
    print(json.dumps(part_b["mean"], indent=1))
    print(json.dumps(part_b["share_of_draws_best_or_tied"], indent=1))


if __name__ == "__main__":
    main()
