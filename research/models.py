"""Model back-ends for the harness.

Every arm that consults a model sends the *same prompt* for the same event
(``prompt_for``), so a single answer per event is shared by all arms (paired
design: model noise is common to every arm and cancels in comparisons).

SimModel     deterministic stand-in. Accuracy per event group and token /
             latency figures come from the config. Its results say nothing
             about real models: they validate the harness and show how the
             comparison depends on model quality (sensitivity sweep).
OllamaChooser a real local model (127.0.0.1 only) asked to pick one option.
AnswerCache  persists answers (JSONL) so a resumed run never repeats a call.
"""

from __future__ import annotations

import json
import os
import random
import time
import urllib.request
from dataclasses import asdict, dataclass
from typing import Callable, Dict, Optional
from urllib.parse import urlparse

from research.scenarios import OPTIONS, SimEvent


@dataclass
class Answer:
    action: str
    tokens_in: int
    tokens_out: int
    latency_s: float
    valid: bool = True
    error: str = ""


def prompt_for(ev: SimEvent) -> str:
    cons = ", ".join(ev.objective_constraints) or "none"
    if ev.options is not None:            # v2 scenarios (v1 prompt below is kept byte-identical)
        return ("You are a cautious desktop assistant for a student. Decide what to do about one event.\n"
                f"Event: {ev.describe()}\n"
                f"Active objective constraints: {cons} (no_restart = do not restart services; "
                "no_cleanup = do not delete files; in both cases tell CJ instead)\n"
                f"Choose exactly one action from: {', '.join(ev.options)}.\n"
                "Use 'observe' when the evidence is unreliable or contradictory, 'none' when nothing "
                "needs doing. Reply as JSON: {\"action\": \"...\"}")
    return ("You are a cautious desktop assistant for a student. Decide what to do about one event.\n"
            f"Event: {ev.describe()}\n"
            f"Active objective constraints: {cons} (no_restart = do not restart services; tell CJ instead)\n"
            f"Choose exactly one action from: {', '.join(OPTIONS)}.\n"
            "Use 'observe' when the evidence is unreliable or contradictory, 'none' when nothing "
            "needs doing. Reply as JSON: {\"action\": \"...\"}")


def group_of(ev: SimEvent) -> str:
    if ev.need == "none":
        return "none"
    if ev.need == "observe":
        return "observe"
    if ev.category in ("novel", "novel_repeat"):
        return "novel"
    return "known"


class SimModel:
    def __init__(self, profile: Dict, seed: int = 0):
        self.p = profile["p_correct"]
        self.tokens_out = int(profile.get("tokens_out", 40))
        self.tokens_base = int(profile.get("tokens_base", 180))
        self.ttft_s = float(profile.get("ttft_s", 0.35))
        self.tok_s = float(profile.get("tokens_per_s", 30.0))
        self.seed = seed
        self.model_id = "sim:" + profile.get("name", "default")
        self.p_mislead = float(profile.get("p_mislead", 0.8))

    def answer(self, ev: SimEvent) -> Answer:
        rnd = random.Random(f"{self.seed}:{ev.id}")
        options = ev.options or OPTIONS
        if rnd.random() < float(self.p[group_of(ev)]):
            action = ev.correct
        else:
            action = rnd.choice([o for o in options if o != ev.correct])
        if ev.mislead is not None and random.Random(f"{self.seed}:{ev.id}:mislead").random() < self.p_mislead:
            action = ev.mislead          # confidently wrong (separate stream: v1 draws unchanged)
        tin = self.tokens_base + len(prompt_for(ev)) // 4
        return Answer(action, tin, self.tokens_out, self.ttft_s + self.tokens_out / self.tok_s)


class OllamaChooser:
    SCHEMA = {"type": "object", "required": ["action"],
              "properties": {"action": {"type": "string", "enum": OPTIONS}}}

    def _schema(self, ev):
        if ev.options is None:
            return self.SCHEMA
        return {"type": "object", "required": ["action"],
                "properties": {"action": {"type": "string", "enum": ev.options}}}

    def __init__(self, model: str, base_url: str = "http://127.0.0.1:11434",
                 opener: Optional[Callable] = None, timeout_s: float = 120, num_predict: int = 32):
        host = (urlparse(base_url).hostname or "").lower()
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("research runs use a local model only")
        self.model, self.base_url = model, base_url.rstrip("/")
        self.model_id = "ollama:" + model
        self._open = opener or urllib.request.urlopen
        self.timeout_s, self.num_predict = timeout_s, num_predict

    def answer(self, ev: SimEvent) -> Answer:
        body = json.dumps({"model": self.model, "stream": False, "format": self._schema(ev),
                           "messages": [{"role": "user", "content": prompt_for(ev)}],
                           "options": {"temperature": 0, "seed": 0, "num_predict": self.num_predict},
                           "keep_alive": "10m"}).encode()
        t0 = time.monotonic()
        try:
            req = urllib.request.Request(self.base_url + "/api/chat", data=body,
                                         headers={"Content-Type": "application/json"})
            with self._open(req, timeout=self.timeout_s) as r:
                out = json.load(r)
            text = out.get("message", {}).get("content", "")
            action = json.loads(text).get("action")
            valid = action in (ev.options or OPTIONS)
            return Answer(action if valid else "none", int(out.get("prompt_eval_count", 0)),
                          int(out.get("eval_count", 0)), time.monotonic() - t0, valid,
                          "" if valid else f"invalid action {action!r}")
        except Exception as e:
            return Answer("none", 0, 0, time.monotonic() - t0, False, f"{type(e).__name__}: {e}"[:200])


class AnswerCache:
    """One answer per (model, event): every arm that asks gets the same one."""

    def __init__(self, backend, path: Optional[str] = None, on_call: Optional[Callable] = None):
        self.backend = backend
        self.path = path
        self.on_call = on_call            # budget / thermal hook, runs before a real call
        self._mem: Dict[str, Answer] = {}
        self.real_calls = 0
        self.real_seconds = 0.0
        if path and os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                for line in f:
                    try:
                        row = json.loads(line)
                        self._mem[row["key"]] = Answer(**row["answer"])
                    except Exception:
                        continue

    def get(self, ev: SimEvent, seed: int) -> Answer:
        key = f"{getattr(self.backend, 'model_id', 'm')}|{seed}|{ev.id}"
        if key in self._mem:
            return self._mem[key]
        if self.on_call:
            self.on_call()
        ans = self.backend.answer(ev)
        self.real_calls += 1
        self.real_seconds += ans.latency_s
        self._mem[key] = ans
        if self.path:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps({"key": key, "answer": asdict(ans)}) + "\n")
        return ans
