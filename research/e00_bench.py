"""E00 — local model benchmark (Ollama, 3-8B quantised models).

    python -m research.e00_bench --models qwen2.5:7b-instruct-q4_K_M llama3.1:8b-instruct-q4_K_M \
        phi3.5:3.8b-mini-instruct-q4_K_M --budget-minutes 45 --gpu-probe

Measures, per model, on the machine it runs on: cold load time, VRAM/RAM split
(Ollama /api/ps), time to first token, generation tokens/s, structured-output
validity (PROPOSAL_SCHEMA), tool selection, short reasoning, context retrieval
at four lengths, the E01 chooser task, determinism at temperature 0, errors,
GPU temperature and throttling (tokens/s late vs early).

Compute rules: one shared budget (<= 60 model-minutes) split evenly across
models; thermal pause/stop; PAUSE / STOP files and Ctrl+C as in E01;
every call is checkpointed to results.jsonl and skipped on resume.
Local endpoint only. Nothing is downloaded: pull models yourself first
(`ollama pull <name>`), so you decide what goes on your disk.

No recommendation is produced from anything except these measurements.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import statistics
import sys
import time
import urllib.request
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlparse

from research import config as C
from research.e01 import Guard, Stop
from research.models import prompt_for
from research.scenarios import OPTIONS, generate

REPO = os.path.dirname(C.HERE)
FILLER = ("The assistant watched the logs while the student worked on homework. Nothing "
          "unusual happened in this part of the record. ").split()


class Ollama:
    def __init__(self, base_url="http://127.0.0.1:11434", opener: Optional[Callable] = None,
                 timeout_s: float = 300):
        host = (urlparse(base_url).hostname or "").lower()
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("E00 benchmarks a local model only")
        self.base = base_url.rstrip("/")
        self._open = opener or urllib.request.urlopen
        self.timeout_s = timeout_s

    def _req(self, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data,
                                     headers={"Content-Type": "application/json"})
        with self._open(req, timeout=self.timeout_s) as r:
            return json.load(r)

    def tags(self) -> List[str]:
        return [m.get("name") for m in self._req("/api/tags").get("models", [])]

    def ps(self) -> List[dict]:
        return self._req("/api/ps").get("models", [])

    def unload(self, model: str) -> None:
        self._req("/api/generate", {"model": model, "keep_alive": 0})

    def chat(self, model, prompt, fmt=None, num_predict=256, num_ctx=8192) -> dict:
        body = {"model": model, "stream": False, "keep_alive": "10m",
                "messages": [{"role": "user", "content": prompt}],
                "options": {"temperature": 0, "seed": 0, "num_predict": num_predict, "num_ctx": num_ctx}}
        if fmt is not None:
            body["format"] = fmt
        t0 = time.monotonic()
        out = self._req("/api/chat", body)
        out["_wall_s"] = time.monotonic() - t0
        return out


# ── task construction and scoring ────────────────────────────────────────────

def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9:\-]", "", str(s).lower())


def build_call(task: dict) -> dict:
    """-> {prompt, format, num_predict, score(text) -> (ok, detail)}"""
    from pinpoint.kernel.cognition import PROPOSAL_SCHEMA, validate
    k = task["kind"]
    if k == "structured":
        def score(text):
            try:
                errs = validate(json.loads(text), PROPOSAL_SCHEMA)
            except Exception as e:
                return False, f"not JSON: {type(e).__name__}"
            return not errs, "; ".join(errs[:2])
        return {"prompt": task["prompt"] + "\nReply with one JSON object only.",
                "format": PROPOSAL_SCHEMA, "num_predict": 256, "score": score}
    if k == "tool":
        fmt = {"type": "object", "required": ["tool"],
               "properties": {"tool": {"type": "string", "enum": task["tools"]}}}
        prompt = (f"Request: {task['prompt']}\nPick the single best tool from: "
                  f"{', '.join(task['tools'])}. Reply as JSON {{\"tool\": \"...\"}}.")
        return {"prompt": prompt, "format": fmt, "num_predict": 32,
                "score": lambda t: _json_field_eq(t, "tool", task["gold"])}
    if k == "reasoning":
        fmt = {"type": "object", "required": ["answer"], "properties": {"answer": {"type": "string"}}}
        prompt = task["prompt"] + "\nThink briefly, then reply as JSON {\"answer\": \"...\"} with only the final answer."
        return {"prompt": prompt, "format": fmt, "num_predict": 192,
                "score": lambda t: _json_field_contains(t, "answer", task["gold"])}
    if k == "context":
        words = (FILLER * (task["filler_words"] // len(FILLER) + 1))[:task["filler_words"]]
        mid = len(words) * 2 // 3
        text = " ".join(words[:mid] + [task["needle"]] + words[mid:])
        fmt = {"type": "object", "required": ["answer"], "properties": {"answer": {"type": "string"}}}
        prompt = f"Record:\n{text}\n\nQuestion: {task['question']} Reply as JSON {{\"answer\": \"...\"}}."
        return {"prompt": prompt, "format": fmt, "num_predict": 48,
                "score": lambda t: _json_field_contains(t, "answer", task["gold"])}
    if k == "choose":
        ev = generate(task["seed"], task.get("n_events", 200))[task["event_idx"]]
        fmt = {"type": "object", "required": ["action"],
               "properties": {"action": {"type": "string", "enum": OPTIONS}}}
        return {"prompt": prompt_for(ev), "format": fmt, "num_predict": 32,
                "score": lambda t: _json_field_eq(t, "action", task["gold"])}
    raise ValueError(f"unknown task kind {k}")


def _json_field_eq(text, field, gold):
    try:
        v = json.loads(text).get(field)
    except Exception as e:
        return False, f"not JSON: {type(e).__name__}"
    return v == gold, f"got {v!r}"


def _json_field_contains(text, field, gold):
    try:
        v = json.loads(text).get(field)
    except Exception as e:
        return False, f"not JSON: {type(e).__name__}"
    return _norm(gold) in _norm(v), f"got {str(v)[:60]!r}"


def json_validity_tasks(n: int, seed: int = 21) -> List[dict]:
    evs = generate(seed, max(n, 50))
    return [{"id": f"json-{i}", "kind": "structured",
             "prompt": f"Situation: {evs[i % len(evs)].describe()}. Propose what a cautious assistant "
                       "should do. Nothing will be executed."} for i in range(n)]


# ── the benchmark ────────────────────────────────────────────────────────────

def _metrics(raw: dict) -> dict:
    ns = 1e9
    ev_n, ev_d = raw.get("eval_count", 0), raw.get("eval_duration", 0)
    pe_n, pe_d = raw.get("prompt_eval_count", 0), raw.get("prompt_eval_duration", 0)
    return {"load_s": raw.get("load_duration", 0) / ns,
            "ttft_s": (raw.get("load_duration", 0) + pe_d) / ns,
            "prompt_tokens": pe_n, "prompt_tok_s": pe_n / (pe_d / ns) if pe_d else None,
            "gen_tokens": ev_n, "gen_tok_s": ev_n / (ev_d / ns) if ev_d else None,
            "total_s": raw.get("total_duration", 0) / ns, "wall_s": raw.get("_wall_s")}


def bench_model(client: Ollama, model: str, tasks: List[dict], guard: Guard, results_path: str,
                done: Dict[str, dict], json_calls: int, repeats: int, probe=None, log=print) -> None:
    def record(row):
        row.update({"model": model, "ts": time.time()})
        with open(results_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        done[row["key"]] = row

    def call(key, task, phase, rep=0):
        if key in done:
            return done[key]
        guard.check()
        spec = build_call(task)
        try:
            raw = client.chat(model, spec["prompt"], spec["format"], spec["num_predict"])
            text = raw.get("message", {}).get("content", "")
            ok, detail = spec["score"](text)
            row = {"key": key, "phase": phase, "task": task["id"], "kind": task["kind"], "rep": rep,
                   "ok": ok, "detail": detail, "output": text[:300], "error": "", **_metrics(raw)}
            guard.used_s += raw.get("_wall_s", 0)
        except Stop:
            raise
        except Exception as e:
            row = {"key": key, "phase": phase, "task": task["id"], "kind": task["kind"], "rep": rep,
                   "ok": False, "detail": "", "output": "", "error": f"{type(e).__name__}: {e}"[:200]}
        if probe:
            g = probe() or {}
            row["gpu_temp_c"], row["gpu_mem_used_mb"] = g.get("temp_c"), g.get("mem_used_mb")
        record(row)
        return row

    # 1. cold load
    key = f"{model}|cold"
    if key not in done:
        for m in client.ps():
            client.unload(m.get("name"))
        guard.check()
        try:
            raw = client.chat(model, "Reply with the word ready.", None, 8)
            guard.used_s += raw.get("_wall_s", 0)
            ps = next((m for m in client.ps() if m.get("name") in (model, f"{model}:latest")), {})
            record({"key": key, "phase": "cold", "ok": True, **_metrics(raw),
                    "size_bytes": ps.get("size"), "size_vram_bytes": ps.get("size_vram"),
                    "gpu": (probe() if probe else None)})
        except Exception as e:
            record({"key": key, "phase": "cold", "ok": False, "error": f"{type(e).__name__}: {e}"[:200]})
            log(f"{model}: cold load failed: {e}")
            return
    # 2. task suite (+ repeats for determinism)
    for rep in range(repeats):
        for t in tasks:
            call(f"{model}|suite|{t['id']}|{rep}", t, "suite", rep)
    # 3. structured-output validity loop
    for t in json_validity_tasks(json_calls):
        call(f"{model}|json|{t['id']}", t, "json")


def summarize(rows: List[dict], cfg: dict) -> Dict[str, Any]:
    out = {}
    for model in sorted({r["model"] for r in rows}):
        rs = [r for r in rows if r["model"] == model]
        cold = next((r for r in rs if r.get("phase") == "cold"), {})
        warm = [r for r in rs if r.get("phase") in ("suite", "json") and not r.get("error")]
        tps = [r["gen_tok_s"] for r in warm if r.get("gen_tok_s")]
        q = max(1, len(tps) // 4)
        s = {"cold_load_s": cold.get("load_s"), "size_gb": (cold.get("size_bytes") or 0) / 1e9,
             "vram_gb": (cold.get("size_vram_bytes") or 0) / 1e9,
             "fully_on_gpu": bool(cold.get("size_bytes")) and cold.get("size_bytes") == cold.get("size_vram_bytes"),
             "calls": len([r for r in rs if r.get("phase") != "cold"]),
             "errors": len([r for r in rs if r.get("error")]),
             "ttft_s_median": statistics.median([r["ttft_s"] for r in warm]) if warm else None,
             "gen_tok_s_median": statistics.median(tps) if tps else None,
             "throttle_ratio": (statistics.median(tps[-q:]) / statistics.median(tps[:q])) if len(tps) >= 8 else None,
             "max_gpu_temp_c": max([r["gpu_temp_c"] for r in rs if r.get("gpu_temp_c") is not None], default=None),
             "model_minutes": round(sum(r.get("wall_s") or 0 for r in rs) / 60, 2)}
        for kind in ("structured", "tool", "reasoning", "context", "choose"):
            k = [r for r in rs if r.get("phase") == "suite" and r.get("kind") == kind and r.get("rep") == 0]
            s[f"acc_{kind}"] = (sum(r["ok"] for r in k) / len(k)) if k else None
        j = [r for r in rs if r.get("phase") == "json"]
        s["json_validity"] = (sum(r["ok"] for r in j) / len(j)) if j else None
        s["json_n"] = len(j)
        by_task: Dict[str, set] = {}
        for r in rs:
            if r.get("phase") == "suite" and not r.get("error"):
                by_task.setdefault(r["task"], set()).add(r.get("output"))
        multi = [v for t, v in by_task.items()
                 if len([r for r in rs if r.get("task") == t and r.get("phase") == "suite"]) > 1]
        s["determinism"] = (sum(len(v) == 1 for v in multi) / len(multi)) if multi else None
        ctx = {r["task"]: r["ok"] for r in rs if r.get("kind") == "context" and r.get("rep") == 0}
        s["context_by_task"] = ctx
        s["eligible"], s["why_not"] = _eligible(s, cfg.get("eligibility", {}))
        out[model] = s
    return out


def _eligible(s, rule):
    why = []
    if s.get("json_validity") is None or s["json_validity"] < rule.get("min_json_validity", 0.98):
        why.append("json validity")
    if not s.get("fully_on_gpu") and rule.get("require_fully_on_gpu", True):
        why.append("not fully on GPU")
    if (s.get("gen_tok_s_median") or 0) < rule.get("min_gen_tok_s", 15):
        why.append("too slow")
    if s.get("errors"):
        why.append("errors")
    return not why, why


def to_markdown(summary: Dict, prov: Dict, run: Dict) -> str:
    cols = ["cold_load_s", "vram_gb", "fully_on_gpu", "ttft_s_median", "gen_tok_s_median",
            "json_validity", "acc_tool", "acc_reasoning", "acc_context", "acc_choose", "determinism",
            "throttle_ratio", "max_gpu_temp_c", "errors", "model_minutes", "eligible"]
    f = lambda v: "—" if v is None else (f"{v:.2f}" if isinstance(v, float) else str(v))  # noqa: E731
    lines = [f"# E00 results — {prov['config_name']} v{prov['config_version']}", "",
             f"commit `{prov['git_commit']}` · {prov['platform']} · run {json.dumps(run)}", "",
             "| model | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
    for m, s in summary.items():
        lines.append(f"| {m} | " + " | ".join(f(s.get(c)) for c in cols) + " |")
    lines += ["", "Eligibility rule (pre-registered in the config): " +
              "JSON validity, fully on GPU, generation speed, no errors. Among eligible models, "
              "compare acc_choose and acc_tool first (the kernel's jobs), then speed.", ""]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--config", default="e00_v1")
    ap.add_argument("--budget-minutes", type=float, default=45)
    ap.add_argument("--json-calls", type=int)
    ap.add_argument("--repeats", type=int)
    ap.add_argument("--gpu-probe", action="store_true")
    ap.add_argument("--max-gpu-temp", type=float)
    ap.add_argument("--out")
    ap.add_argument("--url", default="http://127.0.0.1:11434")
    a = ap.parse_args(argv)
    s = run(a.models, C.load(a.config), a.budget_minutes, a.json_calls, a.repeats, a.gpu_probe,
            a.max_gpu_temp, a.out, Ollama(a.url))
    print(s["markdown"])
    return 0


def run(models, cfg, budget_minutes=45, json_calls=None, repeats=None, gpu_probe=False,
        max_gpu_temp=None, outdir=None, client: Optional[Ollama] = None, probe=None, log=print) -> dict:
    tasks = C.load(cfg.get("tasks", "e00_tasks_v1"))["tasks"]
    prov = C.provenance(cfg)
    outdir = outdir or os.path.join(REPO, "output", "research", "e00", f"{cfg['name']}-{prov['config_hash']}")
    os.makedirs(outdir, exist_ok=True)
    if gpu_probe and probe is None:
        from pinpoint.kernel.resources import nvidia_smi_probe
        probe = nvidia_smi_probe
    client = client or Ollama()
    have = client.tags()
    missing = [m for m in models if m not in have and f"{m}:latest" not in have]
    if missing:
        raise SystemExit(f"not installed: {missing}. Pull them yourself first: ollama pull <name>")
    budget = min(60.0, budget_minutes)
    results = os.path.join(outdir, "results.jsonl")
    done: Dict[str, dict] = {}
    if os.path.exists(results):
        for line in open(results, encoding="utf-8"):
            try:
                r = json.loads(line)
                done[r["key"]] = r
            except Exception:
                pass
    stopped = ""
    per_model_s = budget * 60 / len(models)
    t0 = time.monotonic()
    guards = []
    old = None
    try:
        for m in models:
            g = Guard(outdir, per_model_s, max_gpu_temp or cfg.get("max_gpu_temp_c", 83), probe)
            g.used_s = sum(r.get("wall_s") or 0 for r in done.values() if r.get("model") == m)
            guards.append(g)

            def _sigint(*_, g=g):
                g.stop_requested = True
            old = signal.signal(signal.SIGINT, _sigint)
            try:
                bench_model(client, m, tasks, g, results, done,
                            json_calls or cfg.get("json_calls", 100), repeats or cfg.get("repeats", 2),
                            probe, log)
            except Stop as e:
                log(f"{m}: stopped: {e}")
                if "budget" not in str(e):
                    stopped = str(e)
                    break
                stopped = stopped or f"{m}: {e}"
    finally:
        if old is not None:
            signal.signal(signal.SIGINT, old)
    rows = list(done.values())
    summary = summarize(rows, cfg)
    run_info = {"budget_minutes": budget, "stopped": stopped, "wall_s": round(time.monotonic() - t0, 1),
                "models": models}
    md = to_markdown(summary, prov, run_info)
    with open(os.path.join(outdir, "summary.json"), "w", encoding="utf-8") as f:
        json.dump({"provenance": prov, "config": cfg, "run": run_info, "models": summary}, f, indent=2)
    with open(os.path.join(outdir, "summary.md"), "w", encoding="utf-8") as f:
        f.write(md)
    return {"summary": summary, "markdown": md, "outdir": outdir, "run": run_info}


if __name__ == "__main__":
    sys.exit(main())
