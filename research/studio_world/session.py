"""The only interface an agent gets: observations in, simulated actions out.

The session holds the world privately and exposes no ground truth. In Python
this is a convention rather than a wall: ``tests/test_studio_world.py`` checks
that agent code imports only this module and ``agents``, and that the
session's public surface carries no world state. A stronger wall (agents in a
separate process speaking JSON) is noted as future work.
"""

from __future__ import annotations

from typing import List, Optional

ACTIONS = ("wait", "investigate", "restart", "rollback", "clear_disk", "repair_config", "ask_cj")


class StudioSession:
    __slots__ = ("_world", "_obs", "_done")

    def __init__(self, world):
        self._world = world
        self._obs: List[dict] = []
        self._done = False

    @property
    def components(self) -> List[str]:
        return sorted(self._world.sc.components)

    @property
    def dependencies(self) -> dict:
        # The architecture diagram is public knowledge (as in a real studio); fault state is not.
        return {c: list(d) for c, d in self._world.sc.components.items()}

    @property
    def sources(self) -> List[str]:
        return [s.name for s in self._world.sc.sources]

    @property
    def tick(self) -> int:
        return self._world.t

    @property
    def done(self) -> bool:
        return self._world.t >= self._world.sc.ticks

    def observe(self) -> List[dict]:
        return [dict(o) for o in self._world.observe()]

    def act(self, action: str, component: Optional[str] = None) -> str:
        if action not in ACTIONS:
            raise ValueError(f"unknown action {action!r}")
        if action != "wait" and action != "ask_cj" and component not in self._world.sc.components:
            raise ValueError("unknown component")
        return self._world.act(action, component)

    def advance(self) -> None:
        self._world.advance()
