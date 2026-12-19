"""Parent side of the process boundary: drives an agent host subprocess through one scenario."""

from __future__ import annotations

import json
import os
import subprocess
import sys

from research.studio_world.judge import IdealObserver, Scorecard, score_step
from research.studio_world.session import StudioSession
from research.studio_world.world import World

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class IsolatedAgent:
    def __init__(self, name: str):
        self.p = subprocess.Popen([sys.executable, "-m", "research.studio_world.agent_host", name], cwd=ROOT,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)

    def call(self, msg: dict) -> dict:
        self.p.stdin.write(json.dumps(msg) + "\n")
        self.p.stdin.flush()
        line = self.p.stdout.readline()
        if not line:
            raise RuntimeError("agent process ended unexpectedly")
        return json.loads(line)

    def close(self):
        try:
            self.p.stdin.close()
        finally:
            self.p.wait(timeout=10)


def run_isolated(name: str, scenario, seed: int, memory=None):
    world = World(scenario, seed)
    session = StudioSession(world)
    ideal = IdealObserver(world)
    card = Scorecard()
    revealed = {}
    agent = IsolatedAgent(name)
    try:
        agent.call({"type": "init", "components": session.components, "dependencies": session.dependencies,
                    "sources": session.sources, "memory": memory})
        results = []
        while not session.done:
            session.advance()
            obs = session.observe()
            p_star = ideal.update(obs)
            reply = agent.call({"type": "tick", "tick": session.tick, "observations": obs, "results": results})
            actions = [tuple(a) for a in reply["actions"]]
            score_step(card, world, p_star, reply["beliefs"], actions, revealed)
            results = []
            for action, c in actions:
                text = session.act(action, c)
                results.append([action, c, text])
                if action == "investigate":
                    f = world.own_fault(c)
                    if f and f.kind.replace("_", " ") in text:
                        revealed[c] = f.kind
        out = agent.call({"type": "end"})
    finally:
        agent.close()
    return card.as_dict(), out.get("memory")
