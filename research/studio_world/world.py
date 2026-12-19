"""Stateful studio world: hidden ground truth that evolves for causal reasons.

The agent never imports this module (tests enforce it). It talks to
``session.StudioSession``, which hands out only noisy observations and the
visible results of simulated actions.

World model (v0, deliberately small):
* components with dependencies (a DAG). A component is DOWN if it has its own
  active fault, or if anything it depends on is DOWN (symptom vs cause);
* faults are root causes with a kind that decides which action fixes them:
    crash        -> restart fixes it
    bad_update   -> rollback fixes it; restart does nothing
    disk_full    -> clear_disk fixes it; restart while disk_full corrupts data
                    (a hidden consequence that shows up later as a new fault)
    flapping     -> looks fixed after restart, comes back a few ticks later
                    (an apparent recovery that hides an unresolved problem)
* sources report a component's state. Each has a reliability that can change
  over time. Sources routed through the cache report the cached value while a
  ``stale_cache`` condition holds, which is how the majority can be wrong.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

UP, DOWN = "up", "down"
FIXES = {"crash": "restart", "bad_update": "rollback", "disk_full": "clear_disk", "flapping": "repair_config",
         "maintenance": None}


@dataclass
class Fault:
    component: str
    kind: str
    start: int
    end: Optional[int] = None        # set when fixed (or self-resolved)
    relapse_at: Optional[int] = None  # flapping: comes back here unless properly fixed
    auto_end: Optional[int] = None    # self-inflicted maintenance outages end on their own


@dataclass
class Source:
    name: str
    watches: List[str]
    reliability: float
    via_cache: bool = False
    drift_at: Optional[int] = None    # from this tick on, reliability becomes drift_to
    drift_to: Optional[float] = None

    def rel(self, t: int) -> float:
        return self.drift_to if (self.drift_at is not None and t >= self.drift_at) else self.reliability


@dataclass
class Scenario:
    name: str
    components: Dict[str, List[str]]                 # component -> dependencies
    sources: List[Source]
    faults: List[Fault]                              # scheduled root causes
    stale_cache: List[tuple] = field(default_factory=list)   # (start, end): cached sources repeat old values
    ticks: int = 60
    prior_down: float = 0.05                         # judge's prior that a component is down
    fixes: Optional[Dict[str, Optional[str]]] = None # overrides of FIXES: the world's rules can change


class World:
    def __init__(self, sc: Scenario, seed: int):
        self.sc = sc
        self.rnd = random.Random(f"world:{sc.name}:{seed}")
        self.t = 0
        self.pending = sorted([Fault(**vars(f)) for f in sc.faults], key=lambda f: f.start)
        self.active: List[Fault] = []
        self.history: List[Fault] = []
        self.corrupted: Set[str] = set()
        self.cache: Dict[str, str] = {c: UP for c in sc.components}
        self.log: List[dict] = []
        self.fixes = {**FIXES, **(sc.fixes or {})}

    # ── ground truth ─────────────────────────────────────────────────────
    def own_fault(self, c: str) -> Optional[Fault]:
        return next((f for f in self.active if f.component == c), None)

    def state(self, c: str, _seen=None) -> str:
        if self.own_fault(c):
            return DOWN
        _seen = _seen or set()
        for d in self.sc.components.get(c, []):
            if d not in _seen and self.state(d, _seen | {c}) == DOWN:
                return DOWN
        return UP

    def root_causes(self) -> Dict[str, str]:
        return {f.component: f.kind for f in self.active}

    def cache_stale(self) -> bool:
        return any(a <= self.t < b for a, b in self.sc.stale_cache)

    # ── time ─────────────────────────────────────────────────────────────
    def advance(self) -> None:
        self.t += 1
        while self.pending and self.pending[0].start <= self.t:
            f = self.pending.pop(0)
            if not self.own_fault(f.component):
                self.active.append(f)
        for f in list(self.history):                  # flapping relapse after a cosmetic fix
            if f.kind == "flapping" and f.relapse_at == self.t and not self.own_fault(f.component):
                g = Fault(f.component, "flapping", self.t)
                self.active.append(g)
                f.relapse_at = None
        for f in list(self.active):                   # brief self-inflicted outages end by themselves
            if f.auto_end is not None and f.auto_end <= self.t:
                self._resolve(f)
        if not self.cache_stale():
            self.cache = {c: self.state(c) for c in self.sc.components}

    # ── observations ────────────────────────────────────────────────────
    def observe(self) -> List[dict]:
        out = []
        for s in self.sc.sources:
            for c in s.watches:
                truth = self.cache[c] if (s.via_cache and self.cache_stale()) else self.state(c)
                val = truth if self.rnd.random() < s.rel(self.t) else (DOWN if truth == UP else UP)
                out.append({"t": self.t, "source": s.name, "component": c, "value": val})
        return out

    # ── simulated actions and their consequences ───────────────────────
    def act(self, action: str, c: Optional[str]) -> str:
        """Applies a simulated action; returns only what an operator would see."""
        f = self.own_fault(c) if c else None
        self.log.append({"t": self.t, "action": action, "component": c,
                         "true_root": f.kind if f else None, "true_state": self.state(c) if c else None})
        if action == "investigate":
            # a careful look at one component: reveals its own fault kind with high reliability
            if f and self.rnd.random() < 0.9:
                return f"{c}: {f.kind.replace('_', ' ')} found"
            if not f and self.state(c) == DOWN and self.rnd.random() < 0.9:
                return f"{c}: no local fault; a dependency is failing"
            return f"{c}: nothing conclusive"
        if action in ("restart", "rollback", "clear_disk", "repair_config"):
            if f is None:
                # disturbing a healthy component has a cost: a brief outage of its own,
                # which also takes down whatever depends on it
                self.active.append(Fault(c, "maintenance", self.t, auto_end=self.t + 2))
                return f"{action} {c}: done"
            if f.kind == "disk_full" and action == "restart":
                self.corrupted.add(c)                 # hidden consequence: shows up later
                self.pending.append(Fault(c, "crash", self.t + 8))
                self.pending.sort(key=lambda x: x.start)
                return f"restart {c}: done"
            if f.kind == "flapping" and action == "restart":
                self._resolve(f, relapse_in=5)        # looks fixed; comes back
                return f"restart {c}: done"
            if self.fixes.get(f.kind) == action:
                self._resolve(f)
            return f"{action} {c}: done"
        if action == "ask_cj":
            return "CJ notified"
        return "ok"

    def _resolve(self, f: Fault, relapse_in: Optional[int] = None) -> None:
        self.active.remove(f)
        f.end = self.t
        if relapse_in:
            f.relapse_at = self.t + relapse_in
        self.history.append(f)
