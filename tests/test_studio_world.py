"""Stateful studio world: hidden truth, consequences, agent isolation, independent judge."""

import ast
import os

from research.studio_world import agents as AG
from research.studio_world.judge import IdealObserver
from research.studio_world.run import run_one
from research.studio_world.scenarios import FAMILIES, make
from research.studio_world.session import StudioSession
from research.studio_world.world import DOWN, UP, Fault, World

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_agents_cannot_import_truth_or_judge():
    tree = ast.parse(open(os.path.join(ROOT, "research", "studio_world", "agents.py"), encoding="utf-8").read())
    mods = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | \
           {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert not any(m and ("world" in m or "judge" in m or "scenarios" in m) for m in mods)


def test_session_exposes_no_ground_truth():
    s = StudioSession(World(make("dependency_failure", 1), 1))
    public = {n for n in dir(s) if not n.startswith("_")}
    assert public == {"components", "dependencies", "sources", "tick", "done", "observe", "act", "advance"}
    assert not hasattr(s, "__dict__")                       # __slots__: no stray attributes


def test_symptoms_propagate_from_root_cause():
    w = World(make("dependency_failure", 3), 3)
    for _ in range(15):
        w.advance()
    root = next(iter(w.root_causes()))
    assert w.state(root) == DOWN
    downstream = [c for c, deps in w.sc.components.items() if root in deps]
    assert downstream and all(w.state(c) == DOWN for c in downstream)
    assert all(c == root for c in w.root_causes())           # symptoms are not faults


def test_consequences():
    sc = make("earlier_decision", 2)
    w = World(sc, 2)
    w.t = sc.faults[0].start - 1
    w.advance()
    back = sc.faults[0].component
    w.act("restart", back)                                    # wrong fix for disk_full
    assert back in w.corrupted and any(f.kind == "crash" for f in w.pending)
    w2 = World(make("concealed_recovery", 1), 1)
    while not w2.active:
        w2.advance()
    c = w2.active[0].component
    w2.act("restart", c)
    assert w2.state(c) == UP                                  # looks fixed...
    for _ in range(6):
        w2.advance()
    assert w2.state(c) == DOWN                                # ...comes back
    w3 = World(make("outdated_knowledge", 1), 1)
    healthy = "registry"
    w3.act("restart", healthy)
    assert w3.state(healthy) == DOWN and w3.state("build") == DOWN   # disturbing healthy things costs
    w3.advance(); w3.advance()
    assert w3.state(healthy) == UP


def test_majority_can_be_wrong_and_the_judge_knows_only_rules():
    sc = make("majority_wrong", 4)
    w = World(sc, 4)
    ideal = IdealObserver(w)
    wrong = 0
    for _ in range(sc.faults[0].start + 4):
        w.advance()
        obs = w.observe()
        p = ideal.update(obs)
        front = sc.faults[0].component
        if w.state(front) == DOWN:
            votes = [o["value"] for o in obs if o["component"] == front]
            wrong += votes.count(UP) > votes.count(DOWN)
    assert wrong >= 1                                         # the majority said "up" while it was down
    assert not hasattr(ideal, "active") and "own_fault" not in IdealObserver.update.__code__.co_names


def test_deterministic_and_profiles_differ():
    assert run_one(AG.DiagnoseLearn, "similar_symptoms", 5, "dev") == run_one(AG.DiagnoseLearn, "similar_symptoms", 5, "dev")
    assert set(make("dependency_failure", 1, "dev").components) != set(make("dependency_failure", 1, "heldout").components)
    assert len(FAMILIES) == 8


def test_baseline_ordering_on_dev():
    tot = {}
    for name, cls in AG.AGENTS.items():
        tot[name] = sum(run_one(cls, f, s, "dev")["down_ticks"] for f in FAMILIES for s in range(4))
    assert tot["diagnose_learn"] < tot["bayes_fixed"] < tot["majority"]
