"""Agent host: runs one agent in its OWN process, speaking JSON lines over stdin/stdout.

    python -m research.studio_world.agent_host <agent-name>

The host cannot import the world, the judge, the scenarios or the runner: a
meta-path blocker refuses those imports before the agent module loads. All
the agent ever receives is what the parent writes to its stdin:
    {"type": "init", "components": [...], "dependencies": {...}, "sources": [...], "memory": {...}?}
    {"type": "tick", "tick": n, "observations": [...], "results": [[action, component, text], ...]}
    {"type": "end"}                -> host replies {"memory": ...} (agents that keep memory)
and it replies to each tick with {"beliefs": {...}, "actions": [[action, component], ...]}.
"""

from __future__ import annotations

import importlib.abc
import json
import sys

BLOCKED = ("research.studio_world.world", "research.studio_world.judge",
           "research.studio_world.scenarios", "research.studio_world.run", "research.studio_world.proc")


class _Block(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name in BLOCKED:
            raise ImportError(f"{name} is not available to agents")
        return None


class SessionView:
    """What an agent may know: the public architecture and the clock. No world."""

    def __init__(self, init):
        self.components = sorted(init["components"])
        self.dependencies = init["dependencies"]
        self.sources = init["sources"]
        self.tick = 0


def main(argv=None) -> int:
    sys.meta_path.insert(0, _Block())
    for m in BLOCKED:
        sys.modules.pop(m, None)
    from research.studio_world.agents import AGENTS
    name = (argv or sys.argv[1:])[0]
    agent = None
    view = None
    for line in sys.stdin:
        msg = json.loads(line)
        if msg["type"] == "init":
            view = SessionView(msg)
            cls = AGENTS[name]
            agent = cls(memory=msg.get("memory")) if getattr(cls, "has_memory", False) else cls()
            print(json.dumps({"ok": True}), flush=True)
        elif msg["type"] == "tick":
            view.tick = msg["tick"]
            if msg.get("results"):
                agent.results([tuple(r) for r in msg["results"]], view)
            beliefs, actions = agent.step(msg["observations"], view)
            print(json.dumps({"beliefs": beliefs, "actions": [list(a) for a in actions]}), flush=True)
        elif msg["type"] == "end":
            mem = agent.export_memory() if hasattr(agent, "export_memory") else None
            print(json.dumps({"memory": mem}), flush=True)
            return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
