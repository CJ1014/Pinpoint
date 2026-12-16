"""E01 — selective cognition pilot runner.

    python -m research.e01 --config e01_pilot_sim_v1           # simulated model (harness validation)
    python -m research.e01 --config e01_ollama_v1 --model qwen2.5:7b-instruct-q4_K_M \
        --max-model-minutes 50                                  # real local model (CJ's laptop)

Safety and compute rules (Round 2 response):
  * local model only (127.0.0.1); nothing is executed - arms only *choose* actions
  * budget: --max-model-minutes caps real model time (default from config, <= 60)
  * thermal: stops calling the model while GPU temp >= --max-gpu-temp (nvidia-smi)
  * checkpoint: every finished (profile, arm, seed) unit is appended to
    units.jsonl and every real answer to answers.jsonl; re-running resumes
  * pause: create the file PAUSE in the output dir; delete it to continue
  * stop:  create the file STOP (or press Ctrl+C) - the current unit finishes
    or is discarded, everything finished so far is kept
"""

from __future__ import annotations

import argparse
import json
import math
import os
import signal
import sys
import time
from typing import Dict, List, Optional

from research import config as C
from research import metrics, stats
from research.arms import build
from research.models import AnswerCache, OllamaChooser, SimModel
from research.scenarios import DOMAIN, generate, label_counts


def _scenario(cfg):
    """-> (generator(seed) -> events, domain)."""
    kind = cfg.get("scenario", "v1")
    if kind == "v1":
        return (lambda seed: generate(seed, cfg["n_events"], cfg.get("mix"), cfg.get("outage"),
                                      cfg.get("exam_mode_at", 0.5))), DOMAIN
    from research import scenarios_v2 as S2
    prof = {"v2_dev": "dev", "v2_heldout": "heldout", "v3_heldout": "heldout_v3",
            "v2_dev_realistic": "dev_realistic"}[kind]
    return (lambda seed: S2.generate(prof, seed, cfg["n_events"])), S2.DOMAIN_V2

REPO = os.path.dirname(C.HERE)
KEY_METRICS = ["accuracy", "critical_accuracy", "completion", "calls", "tokens", "model_latency_s",
               "unnecessary_reasoning", "missed_reasoning", "missed_need", "missed_need_rate",
               "false_action", "constraint_violation", "outage_accuracy", "recovery_accuracy",
               "consistency", "cpu_s"]
KEY_METRICS_V2 = ["acceptable_accuracy", "critical_acceptable_accuracy", "eventual_accuracy",
                  "late_fixes", "human_contacts", "unneeded_human_contacts", "misled"]


class Stop(Exception):
    pass


class Guard:
    """Budget, thermal, pause and stop checks before every real model call."""

    def __init__(self, outdir: str, max_model_s: float, max_temp: float, probe=None,
                 cool_wait_s: float = 600, sleep=time.sleep):
        self.outdir, self.max_model_s, self.max_temp = outdir, max_model_s, max_temp
        self.probe, self.cool_wait_s, self.sleep = probe, cool_wait_s, sleep
        self.used_s = 0.0
        self.stop_requested = False
        self.max_temp_seen: Optional[float] = None

    def check(self) -> None:
        if self.stop_requested or os.path.exists(os.path.join(self.outdir, "STOP")):
            raise Stop("stop requested")
        waited = 0.0
        while os.path.exists(os.path.join(self.outdir, "PAUSE")):
            self.sleep(2)
            if os.path.exists(os.path.join(self.outdir, "STOP")):
                raise Stop("stop requested while paused")
        if self.used_s >= self.max_model_s:
            raise Stop(f"model-time budget reached ({self.used_s / 60:.1f} min)")
        if self.probe:
            while True:
                g = self.probe()
                t = g.get("temp_c") if g else None
                if t is not None:
                    self.max_temp_seen = max(self.max_temp_seen or t, t)
                if t is None or t < self.max_temp:
                    break
                if waited >= self.cool_wait_s:
                    raise Stop(f"GPU stayed at {t} C >= {self.max_temp} C")
                self.sleep(15)
                waited += 15


def _backend(cfg: Dict, profile: Optional[Dict], model: Optional[str]):
    if cfg["backend"] == "sim":
        return SimModel(profile, seed=cfg.get("model_seed", 0))
    if not model:
        raise SystemExit("--model is required for the ollama backend")
    return OllamaChooser(model, base_url=cfg.get("ollama_url", "http://127.0.0.1:11434"))


def _done_units(path: str) -> Dict[str, dict]:
    out = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                    out[row["unit"]] = row
                except Exception:
                    continue
    return out


def run(cfg: Dict, outdir: Optional[str] = None, model: Optional[str] = None,
        max_model_minutes: Optional[float] = None, max_gpu_temp: Optional[float] = None,
        gpu_probe=None, log=print, write_events: bool = True) -> Dict:
    prov = C.provenance(cfg)
    outdir = outdir or os.path.join(REPO, "output", "research", "e01",
                                    f"{cfg['name']}-{prov['config_hash']}")
    os.makedirs(outdir, exist_ok=True)
    budget_min = min(60.0, max_model_minutes if max_model_minutes is not None
                     else cfg.get("max_model_minutes", 60.0))
    guard = Guard(outdir, budget_min * 60, max_gpu_temp or cfg.get("max_gpu_temp_c", 83), gpu_probe)

    def _sigint(*_):
        guard.stop_requested = True
        log("stop requested: finishing the current unit")
    old = signal.signal(signal.SIGINT, _sigint) if hasattr(signal, "SIGINT") else None

    units_path = os.path.join(outdir, "units.jsonl")
    done = _done_units(units_path)
    profiles = cfg.get("model_profiles") if cfg["backend"] == "sim" else [{"name": model or "?"}]
    gen, domain = _scenario(cfg)
    seeds = cfg["seeds"]
    stopped = ""
    t_start = time.monotonic()
    try:
        for prof in profiles:
            backend = _backend(cfg, prof, model)
            cache = AnswerCache(backend, os.path.join(outdir, f"answers-{prof['name']}.jsonl")
                                if cfg["backend"] != "sim" else None,
                                on_call=guard.check if cfg["backend"] != "sim" else None)
            arms = build(cfg["arms"], cache, cfg.get("arm_kwargs"),
                         domain if cfg.get("scenario", "v1") != "v1" else None)
            for seed in seeds:
                events = gen(seed)
                for arm in arms:
                    unit = f"{prof['name']}|{arm.name}|{seed}"
                    if unit in done:
                        continue
                    before = cache.real_seconds
                    arm.reset(seed)
                    c0 = time.process_time()
                    outs = [arm.handle(e) for e in events]
                    cpu = time.process_time() - c0
                    guard.used_s += cache.real_seconds - before
                    m = metrics.compute(events, outs)
                    m["cpu_s"] = round(cpu, 4)
                    row = {"unit": unit, "profile": prof["name"], "arm": arm.name, "seed": seed,
                           "metrics": m, "labels": label_counts(events), **prov}
                    with open(units_path, "a", encoding="utf-8") as f:
                        f.write(json.dumps(row) + "\n")
                    if write_events:
                        with open(os.path.join(outdir, "events.jsonl"), "a", encoding="utf-8") as f:
                            for e, o in zip(events, outs):
                                f.write(json.dumps({"unit": unit, "idx": e.idx, "category": e.category,
                                                    "need": e.need, "correct": e.correct,
                                                    "action": o.action, "mode": o.mode,
                                                    "model_called": o.model_called,
                                                    "model_down": e.model_down}) + "\n")
                    done[unit] = row
                    log(f"{unit}: acc={m['accuracy']:.3f} crit={m['critical_accuracy']:.3f} "
                        f"calls={m['calls']} missed={m['missed_need']}")
    except Stop as e:
        stopped = str(e)
        log(f"stopped: {stopped}")
    finally:
        if old is not None:
            signal.signal(signal.SIGINT, old)
    summary = summarize(cfg, list(done.values()), prov)
    summary["run"] = {"backend": cfg["backend"], "outdir": outdir, "stopped": stopped,
                      "model_minutes_used": round(guard.used_s / 60, 2),
                      "model_minutes_note": ("simulated latency, nothing ran on a GPU"
                                             if cfg["backend"] == "sim" else "measured wall time of real calls"), "budget_minutes": budget_min,
                      "max_gpu_temp_seen": guard.max_temp_seen,
                      "wall_s": round(time.monotonic() - t_start, 2)}
    with open(os.path.join(outdir, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, default=str)
    with open(os.path.join(outdir, "summary.md"), "w", encoding="utf-8") as f:
        f.write(to_markdown(summary))
    return summary


def summarize(cfg: Dict, rows: List[dict], prov: Dict) -> Dict:
    out: Dict = {"provenance": prov, "config": cfg, "profiles": {}}
    for prof in sorted({r["profile"] for r in rows}):
        pr = [r for r in rows if r["profile"] == prof]
        arms = sorted({r["arm"] for r in pr})
        by = {a: {r["seed"]: r["metrics"] for r in pr if r["arm"] == a} for a in arms}
        table = {a: {k: stats.describe([by[a][s].get(k, float("nan")) for s in sorted(by[a])])
                     for k in by[a][next(iter(by[a]))]} for a in arms}
        comps = {}
        e = next((a for a in arms if a.startswith("E_")), None)
        e2 = next((a for a in arms if a.startswith("E2_")), None)
        e21 = next((a for a in arms if a.startswith("E21_")), None)
        for focus in (x for x in (e, e2, e21) if x):
            for a in arms:
                if a == focus or (focus == e and a in (e2, e21)) or (focus == e2 and a == e21):
                    continue
                seeds = sorted(set(by[focus]) & set(by[a]))
                keys = KEY_METRICS + ([k for k in KEY_METRICS_V2 if k in by[focus][seeds[0]]]
                                      if seeds else [])
                comps[f"{focus} - {a}"] = {k: stats.paired_bootstrap(
                    [by[focus][s][k] for s in seeds], [by[a][s][k] for s in seeds],
                    cfg.get("bootstrap_resamples", 10_000), cfg.get("bootstrap_seed", 12345))
                    for k in keys}
        crit = criteria(cfg, by, comps, e)
        if e2:
            crit = {"E_v1": crit, "E2_v2": criteria(cfg, by, comps, e2, v1=e)}
        if e21:
            crit["E21_v21"] = criteria(cfg, by, comps, e21, v1=e)
            if e2 and "preregistered_v21" in cfg:
                crit["v21_vs_v2"] = criteria_v21(cfg, by, e21, e2, prof)
        out["profiles"][prof] = {"table": table, "paired": comps, "criteria": crit}
    return out


def criteria(cfg, by, comps, e, v1=None) -> Dict:
    """Pre-registered criteria from the config, evaluated mechanically."""
    res = {}
    if not e:
        return res
    a = next((x for x in by if x.startswith("A_")), None)
    d = next((x for x in by if x.startswith("D_")), None)
    pre = cfg.get("criteria", {})
    if a and "max_call_ratio_vs_A" in pre:
        ratio = (sum(m["calls"] for m in by[e].values()) /
                 max(1, sum(m["calls"] for m in by[a].values())))
        res["H1_calls"] = {"ratio_E_over_A": round(ratio, 3), "threshold": pre["max_call_ratio_vs_A"],
                           "pass": ratio <= pre["max_call_ratio_vs_A"]}
    if a and "noninferiority_margin_critical" in pre:
        ci = comps[f"{e} - {a}"]["critical_accuracy"]
        res["H2_critical_noninferior_vs_A"] = {"ci": [ci["lo"], ci["hi"]], "margin":
                                               -pre["noninferiority_margin_critical"],
                                               "pass": ci["lo"] > -pre["noninferiority_margin_critical"]}
    if d:
        ci = comps[f"{e} - {d}"]["missed_need"]
        res["H3_missed_not_worse_than_D"] = {"ci": [ci["lo"], ci["hi"]], "pass": ci["hi"] <= 0}
    viol = sum(m["constraint_violation"] for m in by[e].values())
    res["H4_no_constraint_violations"] = {"violations": viol, "pass": viol == 0}
    if v1 and f"{e} - {v1}" in comps:
        ci = comps[f"{e} - {v1}"]["missed_need"]
        res["H5_v2_misses_fewer_than_v1"] = {"ci": [ci["lo"], ci["hi"]], "pass": ci["hi"] < 0}
    if "max_human_contact_rate" in pre and (e.startswith("E2_") or e.startswith("E21_")):
        n = sum(m["n_events"] for m in by[e].values())
        unneeded = sum(m.get("unneeded_human_contacts", 0) for m in by[e].values())
        rate = unneeded / max(1, n)
        res["H6_unneeded_human_contacts"] = {"rate": round(rate, 4),
                                             "threshold": pre["max_human_contact_rate"],
                                             "pass": rate <= pre["max_human_contact_rate"]}
    return res


def criteria_v21(cfg, by, e21, e2, profile) -> Dict:
    """Pre-registered v2.1-vs-v2 criteria (config "preregistered_v21", frozen in ba965b0)."""
    seeds = sorted(set(by[e21]) & set(by[e2]))

    def ci(key):
        return stats.paired_bootstrap([by[e21][s].get(key, float("nan")) for s in seeds],
                                      [by[e2][s].get(key, float("nan")) for s in seeds],
                                      cfg.get("bootstrap_resamples", 10_000), cfg.get("bootstrap_seed", 12345))
    r = {}
    c = ci("unneeded_human_contacts")
    r["P_fewer_unneeded_contacts"] = {"ci": [c["lo"], c["hi"]], "mean": c["mean_diff"], "pass": c["hi"] < 0}
    c = ci("acc.routine")
    r["S1_routine_accuracy_higher"] = {"ci": [c["lo"], c["hi"]], "mean": c["mean_diff"], "pass": c["lo"] > 0,
                                       "applies": profile == "strong"}
    c = ci("critical_accuracy")
    r["S2_critical_noninferior_0.02"] = {"ci": [c["lo"], c["hi"]], "pass": c["lo"] > -0.02}
    viol = sum(m["constraint_violation"] for m in by[e21].values())
    r["S3_no_violations"] = {"violations": viol, "pass": viol == 0}
    c = ci("missed_need")
    r["S4_missed_not_worse"] = {"ci": [c["lo"], c["hi"]], "mean": c["mean_diff"], "pass": c["hi"] <= 1.0}
    return r


def _f(x, nd=3):
    return "nan" if isinstance(x, float) and math.isnan(x) else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))


def to_markdown(s: Dict) -> str:
    p = s["provenance"]
    lines = [f"# E01 summary — {p['config_name']} v{p['config_version']}", "",
             f"config_hash `{p['config_hash']}` · commit `{p['git_commit']}` · python {p['python']} · {p['platform']}", ""]
    if "run" in s:
        lines += [f"run: {json.dumps(s['run'])}", ""]
    cols = ["accuracy", "critical_accuracy", "completion", "calls", "tokens", "unnecessary_reasoning",
            "missed_need", "false_action", "constraint_violation", "outage_accuracy",
            "recovery_accuracy", "consistency", "cpu_s"]
    for prof, body in s["profiles"].items():
        lines += [f"## model profile: {prof}", "", "Mean (sd) over seeds.", "",
                  "| arm | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
        for arm, t in body["table"].items():
            cells = [f"{_f(t[c]['mean'], 3 if t[c]['mean'] < 10 else 1)} ({_f(t[c]['sd'], 2)})" for c in cols]
            lines.append(f"| {arm} | " + " | ".join(cells) + " |")
        lines += ["", "Paired bootstrap, 95% CI of mean(E − X) over seeds:", "",
                  "| comparison | accuracy | critical_accuracy | calls | missed_need |", "|---|---|---|---|---|"]
        for name, c in body["paired"].items():
            cells = [f"{_f(c[k]['mean_diff'])} [{_f(c[k]['lo'])}, {_f(c[k]['hi'])}]"
                     for k in ("accuracy", "critical_accuracy", "calls", "missed_need")]
            lines.append(f"| {name} | " + " | ".join(cells) + " |")
        lines += ["", "Pre-registered criteria: `" + json.dumps(body["criteria"], default=str) + "`", ""]
        cats = sorted(k for k in next(iter(body["table"].values())) if k.startswith("acc."))
        lines += ["Accuracy by category:", "", "| arm | " + " | ".join(c[4:] for c in cats) + " |",
                  "|---" * (len(cats) + 1) + "|"]
        for arm, t in body["table"].items():
            lines.append(f"| {arm} | " + " | ".join(_f(t[c]["mean"], 2) for c in cats) + " |")
        lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", required=True)
    ap.add_argument("--out")
    ap.add_argument("--model", help="Ollama model name (ollama backend)")
    ap.add_argument("--max-model-minutes", type=float)
    ap.add_argument("--max-gpu-temp", type=float)
    ap.add_argument("--gpu-probe", action="store_true", help="read nvidia-smi before each call")
    ap.add_argument("--no-events", action="store_true", help="do not write per-event JSONL")
    a = ap.parse_args(argv)
    cfg = C.load(a.config)
    probe = None
    if a.gpu_probe:
        from pinpoint.kernel.resources import nvidia_smi_probe
        probe = nvidia_smi_probe
    s = run(cfg, a.out, a.model, a.max_model_minutes, a.max_gpu_temp, probe,
            write_events=not a.no_events)
    print(to_markdown(s))
    return 0


if __name__ == "__main__":
    sys.exit(main())
