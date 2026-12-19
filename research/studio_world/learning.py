"""Learning-from-experience experiment (isolated agent process).

A sequence of scenarios across families, run with the Cognitive agent. Two arms:
  carried  memory exported at the end of each scenario and given to the next session
  fresh    a new, empty memory for every scenario (no learning across sessions)
Then transfer: memory learned on the dev profile, tested on the held-out profile
(different component names and parameters).

    python3 -m research.studio_world.learning [--sequences 6] [--length 16]
"""

from __future__ import annotations

import argparse
import json
import random
import statistics

from research.studio_world.proc import run_isolated
from research.studio_world.scenarios import FAMILIES, make

KEYS = ["down_ticks", "fix_wrong_kind", "harmful", "fix_on_up"]


def sequence(seed: int, length: int, profile: str):
    rnd = random.Random(f"seq:{profile}:{seed}")
    return [(rnd.choice(FAMILIES), rnd.randrange(10_000)) for _ in range(length)]


def run_sequence(seq, profile, carry: bool, memory=None):
    rows = []
    for fam, s in seq:
        card, mem = run_isolated("cognitive", make(fam, s, profile), s, memory if carry else None)
        if carry:
            memory = mem
        rows.append(card)
    return rows, memory


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--sequences", type=int, default=6)
    ap.add_argument("--length", type=int, default=16)
    a = ap.parse_args(argv)
    half = a.length // 2
    res = {"carried": {k: [[], []] for k in KEYS}, "fresh": {k: [[], []] for k in KEYS}, "transfer": {}}
    learned = None
    for i in range(a.sequences):
        seq = sequence(i, a.length, "dev")
        for arm, carry in (("carried", True), ("fresh", False)):
            rows, mem = run_sequence(seq, "dev", carry)
            for k in KEYS:
                res[arm][k][0].append(statistics.mean(r[k] for r in rows[:half]))
                res[arm][k][1].append(statistics.mean(r[k] for r in rows[half:]))
            if carry:
                learned = mem
    test = sequence(999, a.length, "heldout")
    with_mem, _ = run_sequence(test, "heldout", True, learned)
    without, _ = run_sequence(test, "heldout", False)
    res["transfer"] = {"with_dev_memory": {k: round(statistics.mean(r[k] for r in with_mem), 3) for k in KEYS},
                       "no_memory": {k: round(statistics.mean(r[k] for r in without), 3) for k in KEYS},
                       "memory_used": learned}
    summary = {arm: {k: {"first_half": round(statistics.mean(v[0]), 3), "second_half": round(statistics.mean(v[1]), 3)}
                     for k, v in res[arm].items()} for arm in ("carried", "fresh")}
    print(json.dumps({"learning": summary, "transfer": {k: v for k, v in res["transfer"].items() if k != "memory_used"},
                      "lessons_learned": learned["lessons"] if learned else {}}, indent=1))


if __name__ == "__main__":
    main()
