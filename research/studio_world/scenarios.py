"""Scenario families for the studio world. Development and held-out profiles differ in
component names, topology details, reliabilities and timing, so an agent cannot win by
memorising one layout. Held-out profiles are meant to be sealed (see research/sealed/)."""

from __future__ import annotations

import random
from typing import List

from research.studio_world.world import Fault, Scenario, Source

FAMILIES = ["dependency_failure", "majority_wrong", "minority_right", "reliability_drift",
            "similar_symptoms", "concealed_recovery", "earlier_decision", "outdated_knowledge"]

NAMES = {
    "dev": {"front": "web", "mid": "api", "back": "db", "cache": "cdn", "build": "build", "deps": "registry"},
    "heldout": {"front": "portal", "mid": "gateway", "back": "store", "cache": "edge", "build": "pipeline",
                "deps": "mirror"},
}


def make(family: str, seed: int, profile: str = "dev") -> Scenario:
    rnd = random.Random(f"{profile}:{family}:{seed}")
    n = NAMES[profile]
    comps = {n["back"]: [], n["mid"]: [n["back"]], n["front"]: [n["mid"]], n["cache"]: [],
             n["deps"]: [], n["build"]: [n["deps"]]}
    hi = (0.85, 0.95) if profile == "dev" else (0.8, 0.93)
    direct = [Source(f"probe-{i}", [n["front"], n["mid"], n["back"]], rnd.uniform(*hi)) for i in range(2)]
    cached = [Source(f"{n['cache']}-check-{i}", [n["front"]], rnd.uniform(*hi), via_cache=True) for i in range(3)]
    ci = [Source("ci", [n["build"], n["deps"]], rnd.uniform(0.9, 0.97)),
          Source("dev-reports", [n["build"]], rnd.uniform(0.65, 0.8))]
    sources = direct + cached + ci
    t0 = rnd.randint(5, 12)
    faults: List[Fault] = []
    stale = []
    if family == "dependency_failure":                      # cause upstream, symptoms downstream
        faults.append(Fault(n["back"], rnd.choice(["crash", "disk_full"]), t0))
    elif family == "majority_wrong":                        # 3 cached checks say "up" while web is down
        faults.append(Fault(n["front"], "crash", t0))
        stale.append((t0 - 1, t0 + rnd.randint(10, 16)))
    elif family == "minority_right":                        # 2 reliable direct probes vs noisy majority
        for s in cached:
            s.reliability = rnd.uniform(0.35, 0.5)
        faults.append(Fault(n["front"], "crash", t0))
    elif family == "reliability_drift":                     # the best probe goes bad mid-run
        direct[0].drift_at, direct[0].drift_to = t0 + 3, rnd.uniform(0.15, 0.3)
        faults.append(Fault(n["mid"], "crash", t0 + 6))
    elif family == "similar_symptoms":                      # same symptoms, different cause
        faults.append(Fault(n["build"], rnd.choice(["crash", "bad_update"]), t0))
        faults.append(Fault(n["build"], rnd.choice(["crash", "bad_update"]), t0 + 25))
    elif family == "concealed_recovery":                    # restart "fixes" it; it comes back
        faults.append(Fault(n["mid"], "flapping", t0))
    elif family == "earlier_decision":                      # restarting during disk_full corrupts data later
        faults.append(Fault(n["back"], "disk_full", t0))
    elif family == "outdated_knowledge":                    # same component, cause changes later
        faults.append(Fault(n["build"], "crash", t0))
        faults.append(Fault(n["build"], "bad_update", t0 + 22))
    return Scenario(f"{profile}-{family}-{seed}", comps, sources, faults, stale, ticks=60)
