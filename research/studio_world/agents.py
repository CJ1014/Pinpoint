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


class Cognitive(DiagnoseLearn):
    """First integrated agent (v0): world model + diagnosis + outcome learning + persistent memory.

    Unlike DiagnoseLearn it is NOT given the finding -> fix table. It learns which
    action resolves which diagnosis from outcomes, judged twice:
      * shortly after the fix (did the component recover?);
      * again later (did it stay recovered?).
    So an apparent recovery that relapses, or a fix that causes later damage,
    counts as a failure.

    Memory is plain JSON, independent of any model, carried between sessions:
      lessons: finding -> {action: [successes, tries]}   (persists: procedural knowledge)
    Source reliabilities are NOT persisted. Each scenario re-randomises them, so
    carrying them over would be remembering something no longer true.
    """
    name = "cognitive"
    has_memory = True
    CHECK_SOON, CHECK_LATE = 3, 9

    def __init__(self, memory=None):
        super().__init__()
        mem = memory or {}
        self.lessons: Dict[str, Dict[str, List[int]]] = {f: {a: list(v) for a, v in d.items()}
                                                         for f, d in mem.get("lessons", {}).items()}
        self.pending: List[dict] = []

    def export_memory(self) -> dict:
        return {"lessons": self.lessons, "format": "studio-cognitive-memory/1"}

    def choose(self, finding: str) -> str:
        stats = self.lessons.get(finding, {})
        # Beta(1,1) posterior mean; untried actions score 0.5, so they get tried before a known failure
        return max(FIX_ORDER, key=lambda a: ((stats.get(a, [0, 0])[0] + 1) / (stats.get(a, [0, 0])[1] + 2),
                                             -FIX_ORDER.index(a)))

    DECAY = 1.0     # 1.0 = every outcome counts forever; < 1 = older outcomes fade

    def record(self, finding, action, success):
        if self.DECAY < 1.0:
            for v in self.lessons.get(finding, {}).values():
                v[0] *= self.DECAY
                v[1] *= self.DECAY
        st = self.lessons.setdefault(finding, {}).setdefault(action, [0, 0])
        st[0] += int(success)
        st[1] += 1

    def review_outcomes(self, session):
        keep = []
        for pnd in self.pending:
            age = session.tick - pnd["t"]
            p = self.p.get(pnd["c"], 0.5)
            pnd["worst_after_recovery"] = max(pnd.get("worst_after_recovery", 0.0), p) if pnd["stage"] == "late" else 0.0
            if pnd["stage"] == "soon" and age >= self.CHECK_SOON:
                if p < 0.3:
                    pnd["stage"] = "late"
                    keep.append(pnd)
                else:
                    self.record(pnd["f"], pnd["a"], False)
            elif pnd["stage"] == "late" and age >= self.CHECK_LATE:
                # Success only if it STAYED recovered for the whole window. Judging by the final
                # state alone let the agent re-fix a relapse and score the original fix a success:
                # a self-confirmed wrong lesson (found in the first learning run, 2026-12-19).
                self.record(pnd["f"], pnd["a"], pnd["worst_after_recovery"] < 0.6)
            else:
                keep.append(pnd)
        self.pending = keep

    def step(self, obs, session):
        self.recent = obs
        self.filter(obs, session)
        self.review_outcomes(session)
        for c in session.components:
            if self.p[c] < 0.2:
                self.finding.pop(c, None)
        c = self.upstream_target(session)
        if not c or self.cool.get(c, 0) > session.tick:
            return dict(self.p), []
        if c not in self.finding:
            self.cool[c] = session.tick + 1
            return dict(self.p), [("investigate", c)]
        f = self.finding[c]
        if f == "nothing conclusive":
            self.finding.pop(c, None)
            self.cool[c] = session.tick + 1
            return dict(self.p), [("investigate", c)]
        action = self.choose(f)
        self.pending.append({"c": c, "f": f, "a": action, "t": session.tick, "stage": "soon"})
        self.cool[c] = session.tick + self.CHECK_SOON + 1
        return dict(self.p), [(action, c)]


class CognitiveRecency(Cognitive):
    """Cognitive with recency weighting: each new outcome for a finding fades the older ones
    (counts multiplied by DECAY), so a lesson the world has stopped honouring is unlearned in a
    few failures instead of as many failures as it once had successes."""
    name = "cognitive_recency"
    DECAY = 0.7


class CognitiveSurprise(Cognitive):
    """Cognitive that forgets only when surprised. Counts are kept in full while the world
    behaves; when a fix the agent was confident in (posterior mean >= 0.75 over >= 4 tries)
    fails SURPRISE_LIMIT times in a row for the same finding, that finding's history is
    shrunk to SHRINK of its weight, so alternatives get tried. Designed after the recency
    trial showed a steady cost in stable worlds (docs/halfspace/STUDIO_WORLD.md)."""
    name = "cognitive_surprise"
    SURPRISE_LIMIT, SHRINK = 2, 0.25

    def __init__(self, memory=None):
        super().__init__(memory)
        self.surprise: Dict[str, int] = dict((memory or {}).get("surprise", {}))

    def export_memory(self) -> dict:
        return {**super().export_memory(), "surprise": self.surprise}

    def record(self, finding, action, success):
        st = self.lessons.get(finding, {}).get(action, [0, 0])
        confident = st[1] >= 4 and (st[0] + 1) / (st[1] + 2) >= 0.75
        super().record(finding, action, success)
        if success:
            self.surprise[finding] = 0
        elif confident:
            self.surprise[finding] = self.surprise.get(finding, 0) + 1
            if self.surprise[finding] >= self.SURPRISE_LIMIT:
                self.on_surprise(finding, action)
                self.surprise[finding] = 0

    def on_surprise(self, finding, action):
        # v1: shrink the whole history. Keeps each action's success RATIO, so the stale fix still
        # outranks untried ones and takes ~3 more failures to drop (found by a unit test).
        for v in self.lessons[finding].values():
            v[0] *= self.SHRINK
            v[1] *= self.SHRINK


class CognitiveSurpriseReset(CognitiveSurprise):
    """v2: on surprise the failing fix keeps only its recent failures (its old successes are
    evidence about a world that no longer exists); other actions' histories are shrunk."""
    name = "cognitive_surprise_reset"

    def on_surprise(self, finding, action):
        super().on_surprise(finding, action)
        self.lessons[finding][action] = [0, self.SURPRISE_LIMIT]


AGENTS = {"majority": Majority, "bayes_fixed": BayesFixed, "diagnose_learn": DiagnoseLearn, "cognitive": Cognitive,
          "cognitive_recency": CognitiveRecency,
          "cognitive_surprise": CognitiveSurprise, "cognitive_surprise_reset": CognitiveSurpriseReset}
