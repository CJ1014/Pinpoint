"""Baseline agents for the studio world. They see only what StudioSession gives them.

Each agent's ``step(observations, session)`` returns ``(beliefs, actions)``:
* ``beliefs`` maps component -> P(down);
* ``actions`` is a list of ``(action, component)``.

Baselines, from simple to less simple:
    Majority          latest report per source; majority says down -> restart it
    BayesFixed        per-component Bayesian filter, every source assumed 80% reliable;
                      acts on the most upstream likely-down component; tries fixes in a fixed order
    DiagnoseLearn     BayesFixed plus: investigate before fixing; remember what an
                      investigation found; learn each source's reliability ONLY from
                      investigation results (verified evidence, never from test labels);
                      remember which fix worked for which finding
"""

from __future__ import annotations

from typing import Dict, List, Tuple

FIX_ORDER = ["restart", "rollback", "clear_disk", "repair_config"]
FINDING_FIX = {"crash": "restart", "bad update": "rollback", "disk full": "clear_disk", "flapping": "repair_config"}


class Agent:
    def results(self, results, session):
        """Visible results of last tick's actions: list of (action, component, text)."""


class Majority(Agent):
    name = "majority"

    def __init__(self):
        self.latest: Dict[Tuple[str, str], str] = {}

    def step(self, obs, session):
        for o in obs:
            self.latest[(o["source"], o["component"])] = o["value"]
        beliefs, actions = {}, []
        for c in session.components:
            vals = [v for (s, cc), v in self.latest.items() if cc == c]
            beliefs[c] = sum(v == "down" for v in vals) / len(vals) if vals else 0.5
            if beliefs[c] > 0.5:
                actions.append(("restart", c))
        return beliefs, actions[:1]


class BayesFixed(Agent):
    name = "bayes_fixed"
    REL = 0.8

    def __init__(self):
        self.p: Dict[str, float] = {}
        self.tried: Dict[str, int] = {}
        self.cool: Dict[str, int] = {}

    def rel(self, source: str) -> float:
        return self.REL

    def filter(self, obs, session):
        for c in session.components:
            p = self.p.get(c, 0.05)
            self.p[c] = p * 0.85 + (1 - p) * 0.03
        for o in obs:
            r = self.rel(o["source"])
            ld, lu = (r, 1 - r) if o["value"] == "down" else (1 - r, r)
            p = self.p[o["component"]]
            self.p[o["component"]] = min(0.999, max(0.001, ld * p / (ld * p + lu * (1 - p))))

    def upstream_target(self, session):
        deps = session.dependencies
        likely = [c for c in session.components if self.p[c] >= 0.6]
        # a likely-down component none of whose dependencies is likely down = a candidate root cause
        roots = [c for c in likely if not any(self.p.get(d, 0) >= 0.6 for d in deps.get(c, []))]
        return sorted(roots, key=lambda c: -self.p[c])[0] if roots else None

    def step(self, obs, session):
        self.filter(obs, session)
        c = self.upstream_target(session)
        actions = []
        if c and self.cool.get(c, 0) <= session.tick:
            k = self.tried.get(c, 0)
            actions.append((FIX_ORDER[k % len(FIX_ORDER)], c))
            self.tried[c] = k + 1
            self.cool[c] = session.tick + 3          # give a fix time to show before the next attempt
        return dict(self.p), actions


class DiagnoseLearn(BayesFixed):
    name = "diagnose_learn"

    def __init__(self):
        super().__init__()
        self.finding: Dict[str, str] = {}
        self.agree: Dict[str, List[int]] = {}         # source -> [agreements, total] vs verified findings
        self.recent: List[dict] = []

    def rel(self, source):
        a, n = self.agree.get(source, [0, 0])
        return (a + 4) / (n + 5)                        # starts near 0.8, moves with verified evidence

    def learn_from(self, c, finding, session):
        state = None if finding == "nothing conclusive" else "down"
        if state is None:
            return
        for o in self.recent:
            if o["component"] == c and o["t"] >= session.tick - 1:
                rec = self.agree.setdefault(o["source"], [0, 0])
                rec[0] += int(o["value"] == state)
                rec[1] += 1

    def results(self, results, session):
        for action, c, text in results:
            if action == "investigate":
                found = text.split(": ", 1)[1].replace(" found", "")
                self.finding[c] = found
                self.learn_from(c, found, session)

    def step(self, obs, session):
        self.recent = obs
        self.filter(obs, session)
        for c in session.components:                    # a recovered component's finding is stale
            if self.p[c] < 0.2:
                self.finding.pop(c, None)
        c = self.upstream_target(session)
        if not c or self.cool.get(c, 0) > session.tick:
            return dict(self.p), []
        if c not in self.finding:
            self.cool[c] = session.tick + 1
            return dict(self.p), [("investigate", c)]
        f = self.finding[c]
        if f in FINDING_FIX:
            action = FINDING_FIX[f]
        else:
            action = FIX_ORDER[self.tried.get(c, 0) % len(FIX_ORDER)]
            self.tried[c] = self.tried.get(c, 0) + 1
            if f == "nothing conclusive":
                self.finding.pop(c, None)               # look again next time rather than trust nothing
        self.cool[c] = session.tick + 3
        return dict(self.p), [(action, c)]


AGENTS = {"majority": Majority, "bayes_fixed": BayesFixed, "diagnose_learn": DiagnoseLearn}
