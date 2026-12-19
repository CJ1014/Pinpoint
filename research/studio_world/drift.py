"""Outdated-lesson experiment: what happens to learned memory when the world's rules change?

A career of scenarios, run in the isolated agent process. For the first part the studio
works as usual. Then the rules change: a crash is no longer cured by a restart, it needs a
rollback (think: crashes are now caused by a bad deploy pipeline). Nothing tells the agent.

Arms (all carry memory across the career unless noted):
  count      Cognitive: every outcome counts forever
  recency    CognitiveRecency: older outcomes fade (DECAY 0.7 per new outcome for a finding)
  surprise   CognitiveSurprise: full counts, but a confident lesson that keeps failing is shrunk
  surprise_reset  v2: on surprise the failing fix keeps only its recent failures
  fresh      Cognitive with an empty memory in every scenario (no learning, no stale lessons)

Measured separately before and after the change: down_ticks (time components spend down)
and fix_wrong_kind (fixes that don't match the true cause under the CURRENT rules).

    python3 -m research.studio_world.drift [--careers 6] [--before 12] [--after 12]
"""

from __future__ import annotations

import argparse
import json
import random
import statistics

from research.studio_world.proc import run_isolated
from research.studio_world.scenarios import FAMILIES, make

KEYS = ["down_ticks", "fix_wrong_kind", "harmful"]
CHANGED = {"crash": "rollback"}
ARMS = {"count": ("cognitive", True), "recency": ("cognitive_recency", True),
        "surprise": ("cognitive_surprise", True), "surprise_reset": ("cognitive_surprise_reset", True),
        "fresh": ("cognitive", False)}


def career(seed: int, before: int, after: int, profile: str = "dev", tag: str = ""):
    rnd = random.Random(f"drift{tag}:{profile}:{seed}")
    return [(rnd.choice(FAMILIES), rnd.randrange(10_000), i >= before) for i in range(before + after)]


def run_career(steps, agent: str, carry: bool, profile: str = "dev", change=None):
    memory, rows = None, []
    for fam, s, changed in steps:
        sc = make(fam, s, profile)
        if changed:
            sc.fixes = dict(change or CHANGED)
        card, mem = run_isolated(agent, sc, s, memory if carry else None)
        if carry:
            memory = mem
        rows.append((changed, card))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--careers", type=int, default=6)
    ap.add_argument("--before", type=int, default=12)
    ap.add_argument("--after", type=int, default=12)
    ap.add_argument("--profile", default="dev")
    ap.add_argument("--change", default="crash=rollback", help="kind=new_fix")
    ap.add_argument("--out", default="STUDIO_WORLD_DRIFT.json")
    ap.add_argument("--tag", default="", help="changes the career seeds (fresh, unseen careers)")
    a = ap.parse_args(argv)
    change = dict([a.change.split("=")])
    per = {arm: {ph: {k: [] for k in KEYS} for ph in ("before", "after", "after_first4")} for arm in ARMS}
    for i in range(a.careers):
        steps = career(i, a.before, a.after, a.profile, a.tag)
        for arm, (agent, carry) in ARMS.items():
            rows = run_career(steps, agent, carry, a.profile, change)
            pre = [c for ch, c in rows if not ch]
            post = [c for ch, c in rows if ch]
            for k in KEYS:
                per[arm]["before"][k].append(statistics.mean(c[k] for c in pre))
                per[arm]["after"][k].append(statistics.mean(c[k] for c in post))
                per[arm]["after_first4"][k].append(statistics.mean(c[k] for c in post[:4]))
    out = {"setup": {"careers": a.careers, "before": a.before, "after": a.after, "change": change,
                     "profile": a.profile, "tag": a.tag},
           "per_career_means": per,
           "summary": {arm: {ph: {k: round(statistics.mean(v), 3) for k, v in d.items()} for ph, d in phs.items()}
                       for arm, phs in per.items()}}
    print(json.dumps(out["summary"], indent=1))
    out["out"] = a.out
    return out


if __name__ == "__main__":
    import os
    res = main()
    path = os.path.join(os.path.dirname(__file__), "..", "..", "docs", "halfspace", "results", res.pop("out"))
    with open(path, "w") as fh:
        json.dump(res, fh, indent=1)
