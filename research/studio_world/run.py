"""Run agents over studio-world scenarios and score them with the independent judge.

    python3 -m research.studio_world.run [--profile dev] [--seeds 20]
"""

from __future__ import annotations

import argparse
import json
import statistics

from research.studio_world.agents import AGENTS
from research.studio_world.judge import IdealObserver, Scorecard, score_step
from research.studio_world.scenarios import FAMILIES, make
from research.studio_world.session import StudioSession
from research.studio_world.world import World


def run_one(agent_cls, family: str, seed: int, profile: str) -> dict:
    world = World(make(family, seed, profile), seed)
    session = StudioSession(world)
    agent = agent_cls()
    ideal = IdealObserver(world)
    card = Scorecard()
    revealed = {}
    while not session.done:
        session.advance()
        obs = session.observe()
        p_star = ideal.update(obs)
        beliefs, actions = agent.step(obs, session)
        score_step(card, world, p_star, beliefs, actions, revealed)   # judged before acting
        results = []
        for action, c in actions:
            text = session.act(action, c)
            results.append((action, c, text))
            if action == "investigate":
                f = world.own_fault(c)
                if f and f.kind.replace("_", " ") in text:
                    revealed[c] = f.kind
        agent.results(results, session)
    return card.as_dict()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="dev")
    ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    out = {}
    for name, cls in AGENTS.items():
        for fam in FAMILIES:
            rows = [run_one(cls, fam, s, a.profile) for s in range(a.seeds)]
            out[(name, fam)] = {k: round(statistics.mean(r[k] for r in rows), 3) for k in rows[0]}
    if a.json:
        print(json.dumps({f"{k[0]}|{k[1]}": v for k, v in out.items()}, indent=1))
        return
    keys = ["down_ticks", "brier_vs_truth", "brier_vs_ideal", "fix_reasonable_rate", "fix_correct", "fix_on_up",
            "fix_wrong_kind", "harmful", "repeat_mistakes", "investigations"]
    for fam in FAMILIES:
        print(f"== {fam}")
        print("agent".ljust(16) + " ".join(k[:12].rjust(12) for k in keys))
        for name in AGENTS:
            r = out[(name, fam)]
            print(name.ljust(16) + " ".join(f"{r[k]:12.3f}" for k in keys))


if __name__ == "__main__":
    main()
