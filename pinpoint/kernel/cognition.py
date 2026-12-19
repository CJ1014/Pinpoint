"""K06 — provider-independent cognitive interface.

The kernel never sees a provider SDK. It sends a bounded ``ReasoningRequest``
(explicit state slice, JSON output schema, budget) through a ``ModelPort`` and
gets back a schema-validated ``Proposal``, stored with provenance
``MODEL_GENERATED(model_id)``. A proposal is data: nothing in the kernel can
execute it (see verification.py and shadow.py).

Adapters:
  ScriptedModel   deterministic, for tests and the research harness
  NullModel       always unavailable (the kernel must work with zero models)
  OllamaModel     local Ollama /api/chat over urllib; refuses non-local URLs
                  unless allow_cloud=True (a CJ decision, off by default)

Reuse: this is the v3 Orchestrator's ``step_fn(task, context)`` seam
(pinpoint/agent/orchestrator.py) made explicit and bounded.
"""

from __future__ import annotations

import json
import time
import urllib.request
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Dict, List, Optional, Protocol
from urllib.parse import urlparse

# The structure every model answer must satisfy.
PROPOSAL_SCHEMA = {
    "type": "object",
    "required": ["kind", "summary", "confidence"],
    "properties": {
        "kind": {"type": "string", "enum": ["plan", "action", "hypothesis", "answer",
                                             "observe_more", "no_action"]},
        "summary": {"type": "string"},
        "confidence": {"type": "number"},
        "steps": {"type": "array", "items": {
            "type": "object", "required": ["tool"],
            "properties": {"tool": {"type": "string"}, "params": {"type": "object"}}}},
        "claims": {"type": "array", "items": {
            "type": "object", "required": ["subject", "predicate", "value"],
            "properties": {"subject": {"type": "string"}, "predicate": {"type": "string"}}}},
    },
}


@dataclass
class Budget:
    max_tokens: int = 512
    max_seconds: float = 60.0
    allow_cloud: bool = False


@dataclass
class ReasoningRequest:
    purpose: str
    inputs: Dict[str, Any]
    objective_id: Optional[str] = None
    output_schema: Dict[str, Any] = field(default_factory=lambda: PROPOSAL_SCHEMA)
    budget: Budget = field(default_factory=Budget)
    min_capability: str = "small"
    event_id: Optional[str] = None
    id: str = field(default_factory=lambda: "rq_" + uuid.uuid4().hex[:10])


@dataclass
class ModelAnswer:
    ok: bool
    data: Optional[Dict[str, Any]]
    model_id: str
    tokens_in: int = 0
    tokens_out: int = 0
    latency_s: float = 0.0
    error: str = ""


@dataclass
class Proposal:
    kind: str
    summary: str
    confidence: float
    steps: List[Dict[str, Any]] = field(default_factory=list)
    claims: List[Dict[str, Any]] = field(default_factory=list)
    source: str = ""                      # "model:<id>" | "routine:<id>" | "rule" | "constraint:<name>"
    event_id: Optional[str] = None
    # A proposal is never an authorised action. status: proposed | rejected | replacement
    status: str = "proposed"
    notes: List[str] = field(default_factory=list)
    id: str = field(default_factory=lambda: "pr_" + uuid.uuid4().hex[:10])


class ModelPort(Protocol):
    model_id: str

    def available(self) -> bool: ...

    def complete(self, req: ReasoningRequest) -> ModelAnswer: ...


# ── minimal JSON-schema validation (the subset PROPOSAL_SCHEMA uses) ─────────

_TYPES = {"object": dict, "array": list, "string": str, "number": (int, float),
          "integer": int, "boolean": bool}


def validate(value: Any, schema: Dict[str, Any], path: str = "$") -> List[str]:
    errs = []
    t = schema.get("type")
    if t and not isinstance(value, _TYPES[t]) or (t == "number" and isinstance(value, bool)):
        return [f"{path}: expected {t}"]
    if "enum" in schema and value not in schema["enum"]:
        errs.append(f"{path}: {value!r} not in {schema['enum']}")
    if t == "object":
        for req in schema.get("required", []):
            if req not in value:
                errs.append(f"{path}.{req}: required")
        for k, sub in schema.get("properties", {}).items():
            if k in value:
                errs += validate(value[k], sub, f"{path}.{k}")
    if t == "array" and "items" in schema:
        for i, item in enumerate(value):
            errs += validate(item, schema["items"], f"{path}[{i}]")
    return errs


# ── adapters ─────────────────────────────────────────────────────────────────

class NullModel:
    model_id = "null"

    def available(self) -> bool:
        return False

    def complete(self, req: ReasoningRequest) -> ModelAnswer:
        return ModelAnswer(False, None, self.model_id, error="no model available")


class ScriptedModel:
    """Deterministic model: ``responder(request) -> dict`` (or a fixed list)."""

    def __init__(self, responder, model_id: str = "scripted",
                 tokens_per_call: int = 200, latency_s: float = 0.0, available: bool = True):
        self.responder = responder
        self.model_id = model_id
        self.tokens_per_call = tokens_per_call
        self.latency_s = latency_s
        self._available = available
        self.calls: List[ReasoningRequest] = []

    def available(self) -> bool:
        return self._available

    def complete(self, req: ReasoningRequest) -> ModelAnswer:
        self.calls.append(req)
        if not self._available:
            return ModelAnswer(False, None, self.model_id, error="unavailable")
        if callable(self.responder):
            data = self.responder(req)
        else:
            data = self.responder[min(len(self.calls) - 1, len(self.responder) - 1)]
        return ModelAnswer(True, data, self.model_id, tokens_in=self.tokens_per_call // 2,
                           tokens_out=self.tokens_per_call // 2, latency_s=self.latency_s)


class OllamaModel:
    """Local Ollama via /api/chat with JSON-schema constrained output."""

    def __init__(self, model: str, base_url: str = "http://127.0.0.1:11434",
                 allow_cloud: bool = False, opener: Optional[Callable] = None):
        host = (urlparse(base_url).hostname or "").lower()
        if host not in ("127.0.0.1", "localhost", "::1") and not allow_cloud:
            raise ValueError(f"refusing non-local model endpoint {base_url} (allow_cloud is off)")
        self.model = model
        self.model_id = f"ollama:{model}"
        self.base_url = base_url.rstrip("/")
        self._open = opener or urllib.request.urlopen

    def available(self) -> bool:
        try:
            with self._open(f"{self.base_url}/api/tags", timeout=3) as r:
                names = [m.get("name") for m in json.load(r).get("models", [])]
            return self.model in names or f"{self.model}:latest" in names
        except Exception:
            return False

    def complete(self, req: ReasoningRequest) -> ModelAnswer:
        prompt = (f"Purpose: {req.purpose}\nState (JSON):\n{json.dumps(req.inputs, default=str)[:6000]}\n"
                  "Answer with one JSON object that matches the schema. Do not add prose.")
        body = json.dumps({
            "model": self.model, "stream": False, "format": req.output_schema,
            "messages": [{"role": "user", "content": prompt}],
            "options": {"num_predict": req.budget.max_tokens, "temperature": 0},
        }).encode()
        t0 = time.monotonic()
        try:
            r = urllib.request.Request(f"{self.base_url}/api/chat", data=body,
                                       headers={"Content-Type": "application/json"})
            with self._open(r, timeout=req.budget.max_seconds) as resp:
                out = json.load(resp)
            text = out.get("message", {}).get("content", "")
            data = json.loads(text)
            return ModelAnswer(True, data, self.model_id, out.get("prompt_eval_count", 0),
                               out.get("eval_count", 0), time.monotonic() - t0)
        except Exception as e:
            return ModelAnswer(False, None, self.model_id, latency_s=time.monotonic() - t0,
                               error=f"{type(e).__name__}: {e}"[:200])


# ── the reasoning service: the only place models are called ──────────────────

class ReasoningService:
    OWNER = "cognition"

    def __init__(self, store, world, resources, models: List[Any], clock):
        self.store = store
        self.world = world
        self.resources = resources
        self.models = list(models)
        self.clock = clock

    def available(self) -> bool:
        return any(m.available() for m in self.models)

    def _pick(self) -> Optional[Any]:
        for m in self.models:
            if m.available():
                return m
        return None

    def reason(self, req: ReasoningRequest, event_id: Optional[str] = None) -> Optional[Proposal]:
        model = self._pick()
        if model is None:
            self._log(req, "none", ModelAnswer(False, None, "none", error="no model available"))
            return None
        admit, why = self.resources.admit_model_call(req.budget.max_tokens)
        if not admit:
            self._log(req, model.model_id, ModelAnswer(False, None, model.model_id, error=f"budget: {why}"))
            return None
        try:
            ans = model.complete(req)
        finally:
            self.resources.release_model_call()
        if ans.ok:
            errs = validate(ans.data, req.output_schema)
            if errs:
                ans = ModelAnswer(False, ans.data, ans.model_id, ans.tokens_in, ans.tokens_out,
                                  ans.latency_s, error="schema: " + "; ".join(errs[:3]))
        self.resources.charge(ans.tokens_in + ans.tokens_out, ans.latency_s)
        self._log(req, ans.model_id, ans)
        if not ans.ok:
            return None
        d = ans.data
        prop = Proposal(kind=d["kind"], summary=d["summary"][:500],
                        confidence=float(d["confidence"]), steps=d.get("steps", []),
                        claims=d.get("claims", []), source=f"model:{ans.model_id}",
                        event_id=event_id)
        # Model claims enter the world model as MODEL_GENERATED: recorded, never trusted.
        for c in prop.claims:
            self.world.assert_fact(c["subject"], c["predicate"], c["value"], "MODEL_GENERATED",
                                   confidence=prop.confidence, model_id=ans.model_id,
                                   evidence=f"proposal:{prop.id}")
        self.store.write(self.OWNER, "proposals", {"id": prop.id, "ts": self.clock(),
                         "event_id": event_id, "source": prop.source, "data": asdict(prop)})
        return prop

    def mark_proposal(self, prop: Proposal) -> None:
        """Record a status change (e.g. rejected) of an already recorded proposal."""
        self.store.upsert(self.OWNER, "proposals", "id", {"id": prop.id, "ts": self.clock(),
                          "event_id": prop.event_id, "source": prop.source, "data": asdict(prop)})

    def record_proposal(self, prop: Proposal) -> None:
        self.store.write(self.OWNER, "proposals", {"id": prop.id, "ts": self.clock(),
                         "event_id": prop.event_id, "source": prop.source, "data": asdict(prop)})

    def _log(self, req: ReasoningRequest, model_id: str, ans: ModelAnswer) -> None:
        self.store.write(self.OWNER, "reasoning_calls", {
            "id": req.id, "ts": self.clock(), "purpose": req.purpose[:200], "model": model_id,
            "tokens_in": ans.tokens_in, "tokens_out": ans.tokens_out,
            "latency_s": round(ans.latency_s, 4), "outcome": "ok" if ans.ok else "failed",
            "error": ans.error[:200]})
