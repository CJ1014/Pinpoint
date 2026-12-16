"""Independent judge: ideal-observer beliefs and decision scoring. Agents never import this.

The ideal observer knows the scenario's *rules*:
* the prior probability that a component fails;
* each source's true reliability, including scheduled drift;
* what fraction of the run the cache is stale.

It does **not** know the hidden state: active faults, or when the cache is
actually stale. It runs a per-component forward filter (HMM) over all
observations so far. Its posterior is the best belief available at that moment.

Each decision is scored two ways:
* **reasonable:** consistent with the ideal observer's belief at the time;
* **correct:** consistent with the ground truth.

A decision can be reasonable but wrong (unlucky), or right but unreasonable
(lucky). Only the first column measures judgement.
"""

from __future__ import annotations

from typing import Dict, List

from research.studio_world.world import DOWN, UP, World

P_STAY_DOWN = 0.85          # transition model used by the ideal observer
P_FAIL = 0.03


class IdealObserver:
    def __init__(self, world: World):
        sc = world.sc
        self.world = world
        self.p = {c: sc.prior_down for c in sc.components}
        total = max(1, sc.ticks)
        self.stale_frac = sum(max(0, min(b, total) - max(a, 0)) for a, b in sc.stale_cache) / total

    def update(self, observations: List[dict]) -> Dict[str, float]:
        t = self.world.t
        srcs = {s.name: s for s in self.world.sc.sources}
        for c in self.p:                                         # predict
            self.p[c] = self.p[c] * P_STAY_DOWN + (1 - self.p[c]) * P_FAIL
        for o in observations:                                    # correct
            s = srcs[o["source"]]
            r = s.rel(t)
            l_down = r if o["value"] == DOWN else 1 - r
            l_up = 1 - r if o["value"] == DOWN else r
            if s.via_cache:
                l_down = self.stale_frac * 0.5 + (1 - self.stale_frac) * l_down
                l_up = self.stale_frac * 0.5 + (1 - self.stale_frac) * l_up
            c = o["component"]
            num = l_down * self.p[c]
            den = num + l_up * (1 - self.p[c])
            self.p[c] = min(1 - 1e-6, max(1e-6, num / den if den else self.p[c]))
        return dict(self.p)


class Scorecard:
    def __init__(self):
        self.brier_truth = []      # (agent belief - truth)^2
        self.brier_ideal = []      # (agent belief - ideal posterior)^2
        self.fix_actions = 0
        self.fix_reasonable = 0     # fix attempted where the ideal observer thought "down" likely (>= 0.5)
        self.fix_on_up = 0          # wasted: component was actually up
        self.fix_wrong_kind = 0     # component down, but this action doesn't fix its own fault
        self.harmful = 0            # e.g. restart during disk_full (hidden corruption)
        self.fix_correct = 0
        self.investigations = 0
        self.asks = 0
        self.asks_unneeded = 0
        self.down_ticks = 0         # component-ticks spent DOWN (lower is better)
        self.repeat_mistakes = 0    # same wrong fix for the same fault after an investigation revealed it

    def as_dict(self) -> dict:
        n = max(1, self.fix_actions)
        return {
            "brier_vs_truth": round(sum(self.brier_truth) / max(1, len(self.brier_truth)), 4),
            "brier_vs_ideal": round(sum(self.brier_ideal) / max(1, len(self.brier_ideal)), 4),
            "fix_actions": self.fix_actions, "fix_reasonable_rate": round(self.fix_reasonable / n, 3),
            "fix_correct": self.fix_correct, "fix_on_up": self.fix_on_up, "fix_wrong_kind": self.fix_wrong_kind,
            "harmful": self.harmful, "investigations": self.investigations, "asks": self.asks,
            "asks_unneeded": self.asks_unneeded, "down_ticks": self.down_ticks, "repeat_mistakes": self.repeat_mistakes,
        }


FIX_ACTIONS = ("restart", "rollback", "clear_disk", "repair_config")
FIXES = {"crash": "restart", "bad_update": "rollback", "disk_full": "clear_disk", "flapping": "repair_config"}


def score_step(card: Scorecard, world: World, ideal: Dict[str, float], beliefs: Dict[str, float],
               actions: List[tuple], revealed: Dict[str, str]) -> None:
    """Called BEFORE the actions are applied, so it judges with what was knowable at the time."""
    for c in world.sc.components:
        truth = 1.0 if world.state(c) == DOWN else 0.0
        b = float(beliefs.get(c, 0.5))
        card.brier_truth.append((b - truth) ** 2)
        card.brier_ideal.append((b - ideal[c]) ** 2)
        card.down_ticks += int(truth == 1.0)
    for action, c in actions:
        if action in FIX_ACTIONS:
            card.fix_actions += 1
            card.fix_reasonable += int(ideal.get(c, 0) >= 0.5)
            f = world.own_fault(c)
            if world.state(c) == UP:
                card.fix_on_up += 1
            elif f is None or FIXES.get(f.kind) != action:
                card.fix_wrong_kind += 1
                if f is not None and revealed.get(c) == f.kind:
                    card.repeat_mistakes += 1
            else:
                card.fix_correct += 1
            if f is not None and f.kind == "disk_full" and action == "restart":
                card.harmful += 1
        elif action == "investigate":
            card.investigations += 1
        elif action == "ask_cj":
            card.asks += 1
            card.asks_unneeded += int(max(ideal.values()) < 0.5)
