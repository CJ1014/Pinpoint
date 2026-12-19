"""E00 benchmark against a fake local Ollama (no model, no GPU needed)."""

import io
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from research import config as C  # noqa: E402
from research import e00_bench as B  # noqa: E402


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeOllama:
    """Answers correctly most of the time; reports Ollama-style timings."""

    def __init__(self, models=("good:7b", "bad:3b"), vram_split=None):
        self.models = list(models)
        self.loaded = []
        self.calls = []
        self.vram_split = vram_split or {}

    def __call__(self, req, timeout=0):
        url = req.full_url if hasattr(req, "full_url") else req
        body = json.loads(req.data) if getattr(req, "data", None) else {}
        if url.endswith("/api/tags"):
            return _Resp(json.dumps({"models": [{"name": m} for m in self.models]}).encode())
        if url.endswith("/api/ps"):
            return _Resp(json.dumps({"models": [
                {"name": m, "size": 5_000_000_000,
                 "size_vram": self.vram_split.get(m, 5_000_000_000)} for m in self.loaded]}).encode())
        if url.endswith("/api/generate"):
            if body.get("keep_alive") == 0 and body["model"] in self.loaded:
                self.loaded.remove(body["model"])
            return _Resp(b"{}")
        if url.endswith("/api/chat"):
            m = body["model"]
            self.calls.append(m)
            cold = m not in self.loaded
            if cold:
                self.loaded.append(m)
            fmt = body.get("format") or {}
            content = self._answer(m, body["messages"][0]["content"], fmt)
            return _Resp(json.dumps({
                "message": {"content": content}, "load_duration": int(2e9 if cold else 1e7),
                "prompt_eval_count": 100, "prompt_eval_duration": int(1e8),
                "eval_count": 20, "eval_duration": int(5e8 if m == "good:7b" else 4e9),
                "total_duration": int(7e8)}).encode())
        raise AssertionError(url)

    def _answer(self, model, prompt, fmt):
        req = fmt.get("required", [])
        if model == "bad:3b":
            return "sorry, I can't do JSON"
        if req == ["kind", "summary", "confidence"]:
            return json.dumps({"kind": "plan", "summary": "check it", "confidence": 0.6, "steps": []})
        if req == ["tool"]:
            return json.dumps({"tool": "disk_usage"})
        if req == ["action"]:
            return json.dumps({"action": "notify_cj"})
        if "ORCHID" in prompt:
            word = prompt.split("code word is ")[1].split(".")[0]
            return json.dumps({"answer": word})
        if req == ["answer"]:
            return json.dumps({"answer": "140"})
        return "ready"


def _cfg():
    cfg = C.load("e00_v1")
    cfg["json_calls"] = 10
    cfg["repeats"] = 2
    return cfg


def test_e00_end_to_end_with_fake_server(tmp_path):
    fake = FakeOllama()
    res = B.run(["good:7b", "bad:3b"], _cfg(), budget_minutes=30, outdir=str(tmp_path),
                client=B.Ollama(opener=fake), probe=lambda: {"temp_c": 61.0, "mem_used_mb": 5000},
                log=lambda *_: None)
    s = res["summary"]
    good, bad = s["good:7b"], s["bad:3b"]
    assert good["cold_load_s"] == pytest.approx(2.0)
    assert good["fully_on_gpu"] and good["json_validity"] == 1.0
    assert good["gen_tok_s_median"] == pytest.approx(40.0)
    assert good["determinism"] == 1.0 and good["max_gpu_temp_c"] == 61.0
    assert good["acc_context"] == 1.0 and good["errors"] == 0
    assert good["eligible"], good["why_not"]
    assert bad["json_validity"] == 0.0 and not bad["eligible"]
    assert "json validity" in bad["why_not"] and "too slow" in bad["why_not"]
    assert (tmp_path / "summary.md").exists()
    n_calls = len(fake.calls)
    # resume: nothing is asked again
    B.run(["good:7b", "bad:3b"], _cfg(), budget_minutes=30, outdir=str(tmp_path),
          client=B.Ollama(opener=fake), log=lambda *_: None)
    assert len(fake.calls) == n_calls


def test_e00_partial_offload_is_not_eligible(tmp_path):
    fake = FakeOllama(models=("good:7b",), vram_split={"good:7b": 3_000_000_000})
    s = B.run(["good:7b"], _cfg(), outdir=str(tmp_path), client=B.Ollama(opener=fake),
              log=lambda *_: None)["summary"]["good:7b"]
    assert not s["fully_on_gpu"] and "not fully on GPU" in s["why_not"]


def test_e00_refuses_missing_models_and_remote_urls(tmp_path):
    with pytest.raises(SystemExit, match="ollama pull"):
        B.run(["nothere:1b"], _cfg(), outdir=str(tmp_path), client=B.Ollama(opener=FakeOllama()),
              log=lambda *_: None)
    with pytest.raises(ValueError):
        B.Ollama("https://api.example.com")


def test_e00_budget_cap_and_hard_limit(tmp_path):
    fake = FakeOllama(models=("good:7b",))
    res = B.run(["good:7b"], _cfg(), budget_minutes=500, outdir=str(tmp_path),
                client=B.Ollama(opener=fake), log=lambda *_: None)
    assert res["run"]["budget_minutes"] == 60.0          # never more than one hour

    # a tiny budget stops after the first call that exceeds it
    class SlowClient(B.Ollama):
        def chat(self, *a, **k):
            out = super().chat(*a, **k)
            out["_wall_s"] = 120.0
            return out
    res = B.run(["good:7b"], _cfg(), budget_minutes=1, outdir=str(tmp_path / "b"),
                client=SlowClient(opener=FakeOllama(models=("good:7b",))), log=lambda *_: None)
    assert "budget" in res["run"]["stopped"]
    assert res["summary"]["good:7b"]["calls"] <= 1


def test_task_suite_is_versioned_and_complete():
    t = C.load("e00_tasks_v1")
    assert t["version"] == 1 and len(t["tasks"]) == 30
    kinds = {x["kind"] for x in t["tasks"]}
    assert kinds == {"structured", "tool", "reasoning", "context", "choose"}
    for task in t["tasks"]:
        B.build_call(task)                                # every task builds
