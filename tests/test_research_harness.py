"""Gate 3A research harness: determinism, independence, metrics, statistics,
budget/pause/stop, checkpoint-resume, and the local-only model chooser."""

import io
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from research import arms as AR  # noqa: E402
from research import config as C  # noqa: E402
from research import e01, metrics, stats  # noqa: E402
from research.models import AnswerCache, OllamaChooser, SimModel  # noqa: E402
from research.scenarios import OPTIONS, generate  # noqa: E402


def _small_cfg(**over):
    cfg = C.load("e01_pilot_sim_v1")
    cfg.update({"seeds": [1, 2, 3], "n_events": 80, "bootstrap_resamples": 500})
    cfg["model_profiles"] = cfg["model_profiles"][:1]
    cfg.update(over)
    return cfg


def test_generator_is_deterministic_and_labelled():
    a, b = generate(5, 150), generate(5, 150)
    assert [(e.id, e.type, e.payload, e.correct) for e in a] == \
           [(e.id, e.type, e.payload, e.correct) for e in b]
    assert generate(6, 150)[0].id != a[0].id
    assert all(e.correct in OPTIONS for e in a)
    assert {e.need for e in a} <= {"none", "routine", "observe", "reason"}
    # exam-mode objective switches the correct response to web outages
    late = [e for e in generate(3, 400) if e.category == "env_change"]
    assert {e.correct for e in late} == {"restart_web", "notify_cj"}


def test_outage_window_marks_events():
    ev = generate(1, 100, outage=[40, 55])
    down = [e.idx for e in ev if e.model_down]
    assert down and down == list(range(down[0], down[-1] + 1))      # one contiguous window
    assert not any(e.model_down for e in generate(1, 100, outage=None))


def test_full_run_is_reproducible(tmp_path):
    cfg = _small_cfg()
    s1 = e01.run(cfg, outdir=str(tmp_path / "r1"), log=lambda *_: None)
    s2 = e01.run(cfg, outdir=str(tmp_path / "r2"), log=lambda *_: None)
    strip = lambda s: {p: {a: {k: v for k, v in t.items() if k != "cpu_s"}  # noqa: E731
                           for a, t in b["table"].items()} for p, b in s["profiles"].items()}
    assert strip(s1) == strip(s2)
    assert s1["provenance"]["config_hash"] == C.config_hash(cfg)
    rows = [json.loads(l) for l in open(tmp_path / "r1" / "units.jsonl")]
    assert len(rows) == 3 * 5 and all("git_commit" in r and "config_hash" in r for r in rows)


def test_rules_arm_never_reads_labels():
    ev = generate(4, 120)
    arm = AR.Rules(None)
    arm.reset(4)
    before = [arm.handle(e).action for e in ev]
    for e in ev:
        e.correct, e.need, e.critical, e.category = "none", "none", False, "x"
    arm.reset(4)
    assert [arm.handle(e).action for e in ev] == before


def test_kernel_arm_never_reads_labels():
    prof = _small_cfg()["model_profiles"][0]
    ev = generate(4, 100)
    cache = AnswerCache(SimModel(prof, seed=1))
    arm = AR.PinPointHybrid(cache)
    arm.reset(4)
    before = [arm.handle(e).mode for e in ev]
    for e in ev:          # model answers are cached; scramble the labels afterwards
        e.need, e.critical, e.category = "none", False, "x"
    arm.reset(4)
    assert [arm.handle(e).mode for e in ev] == before


def test_all_model_arms_share_one_answer_per_event():
    prof = _small_cfg()["model_profiles"][0]
    calls = []

    class Counting(SimModel):
        def answer(self, ev):
            calls.append(ev.id)
            return super().answer(ev)
    cache = AnswerCache(Counting(prof, seed=1))
    ev = generate(2, 100)
    for arm in AR.build(["A", "B", "D", "E"], cache):
        arm.reset(2)
        for e in ev:
            arm.handle(e)
    assert len(calls) == len(set(calls))          # never asked twice for one event


def test_model_unavailable_means_no_calls():
    prof = _small_cfg()["model_profiles"][0]
    ev = generate(1, 60, outage=[0, 100])
    for arm in AR.build(["A", "B", "D", "E"], AnswerCache(SimModel(prof))):
        arm.reset(1)
        assert not any(arm.handle(e).model_called for e in ev), arm.name


def test_metrics_on_hand_built_case():
    ev = generate(9, 30)
    outs = [AR.Outcome(e.correct) for e in ev]
    m = metrics.compute(ev, outs)
    assert m["accuracy"] == 1.0 and m["missed_need"] == 0 and m["false_action"] == 0
    outs = [AR.Outcome("restart_web") for e in ev]
    m = metrics.compute(ev, outs)
    assert m["false_action"] == sum(e.correct == "none" for e in ev)
    assert m["constraint_violation"] == sum("no_restart" in e.objective_constraints for e in ev)


def test_paired_bootstrap():
    r = stats.paired_bootstrap([1.0] * 10, [0.0] * 10, resamples=200)
    assert r["mean_diff"] == 1.0 and r["lo"] == 1.0 and r["hi"] == 1.0
    r = stats.paired_bootstrap([0.1, 0.9, 0.4, 0.6], [0.5] * 4, resamples=2000)
    assert r["lo"] < 0 < r["hi"]
    assert stats.paired_bootstrap([float("nan")], [1.0])["n"] == 0


def test_stop_and_resume_give_the_same_result(tmp_path):
    cfg = _small_cfg()
    full = e01.run(cfg, outdir=str(tmp_path / "full"), log=lambda *_: None)
    out = tmp_path / "part"
    os.makedirs(out)
    # simulate a run that stopped after 4 units
    lines = open(tmp_path / "full" / "units.jsonl").read().splitlines()[:4]
    (out / "units.jsonl").write_text("\n".join(lines) + "\n")
    resumed = e01.run(cfg, outdir=str(out), log=lambda *_: None)
    strip = lambda s: {a: {k: v for k, v in t.items() if k != "cpu_s"}  # noqa: E731
                       for a, t in s["profiles"]["strong"]["table"].items()}
    assert strip(full) == strip(resumed)
    assert len(open(out / "units.jsonl").read().splitlines()) == 15


def test_guard_budget_pause_stop_thermal(tmp_path):
    g = e01.Guard(str(tmp_path), max_model_s=10, max_temp=80, sleep=lambda s: None)
    g.check()
    g.used_s = 10
    with pytest.raises(e01.Stop, match="budget"):
        g.check()
    g.used_s = 0
    (tmp_path / "STOP").write_text("")
    with pytest.raises(e01.Stop):
        g.check()
    os.remove(tmp_path / "STOP")
    temps = iter([90, 90, 70])
    g = e01.Guard(str(tmp_path), 100, 80, probe=lambda: {"temp_c": next(temps)}, sleep=lambda s: None)
    g.check()                                           # waits until it cools down
    assert g.max_temp_seen == 90
    g = e01.Guard(str(tmp_path), 100, 80, probe=lambda: {"temp_c": 95}, cool_wait_s=30,
                  sleep=lambda s: None)
    with pytest.raises(e01.Stop, match="GPU"):
        g.check()
    # pause: the guard waits while PAUSE exists
    (tmp_path / "PAUSE").write_text("")
    seen = []

    def fake_sleep(s):
        seen.append(s)
        os.remove(tmp_path / "PAUSE")
    e01.Guard(str(tmp_path), 100, 80, sleep=fake_sleep).check()
    assert seen


def test_real_backend_budget_stops_calls(tmp_path):
    class Slow(SimModel):
        def answer(self, ev):
            a = super().answer(ev)
            a.latency_s = 30.0                          # pretend each call takes 30 s
            return a
    cfg = _small_cfg(backend="ollama")
    orig = e01._backend
    e01._backend = lambda c, p, m: Slow(_small_cfg()["model_profiles"][0])
    try:
        s = e01.run(cfg, outdir=str(tmp_path), model="fake", max_model_minutes=2,
                    log=lambda *_: None)
    finally:
        e01._backend = orig
    assert "budget" in s["run"]["stopped"]
    assert s["run"]["model_minutes_used"] <= 2 + 30 * 80 / 60   # stops within one unit
    answers = open(tmp_path / "answers-fake.jsonl").read().splitlines()
    assert 0 < len(answers) < 3 * 80


def test_ollama_chooser_local_only_and_parses():
    with pytest.raises(ValueError):
        OllamaChooser("m", base_url="https://api.example.com")

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    sent = []

    def opener(req, timeout=0):
        sent.append(json.loads(req.data))
        return Resp(json.dumps({"message": {"content": '{"action": "notify_cj"}'},
                                "prompt_eval_count": 90, "eval_count": 8}).encode())
    ev = generate(1, 5)[0]
    a = OllamaChooser("m", opener=opener).answer(ev)
    assert a.action == "notify_cj" and a.valid and a.tokens_in == 90
    assert sent[0]["options"]["temperature"] == 0 and sent[0]["format"]["required"] == ["action"]

    def bad(req, timeout=0):
        return Resp(json.dumps({"message": {"content": '{"action": "format_disk"}'}}).encode())
    a = OllamaChooser("m", opener=bad).answer(ev)
    assert a.action == "none" and not a.valid


def test_production_never_imports_research():
    out = subprocess.run(["grep", "-rlE", r"^\s*(from|import) research", "--include=*.py",
                          os.path.join(ROOT, "pinpoint"), os.path.join(ROOT, "main.py"),
                          os.path.join(ROOT, "agent.py"), os.path.join(ROOT, "tools.py")],
                         capture_output=True, text=True)
    assert out.stdout.strip() == ""


def test_cli_runs(tmp_path):
    cfgp = tmp_path / "c.json"
    cfgp.write_text(json.dumps(_small_cfg(seeds=[1], n_events=40)))
    r = subprocess.run([sys.executable, "-m", "research.e01", "--config", str(cfgp), "--out",
                        str(tmp_path / "o"), "--no-events"], cwd=ROOT, capture_output=True,
                       text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    assert "E_pinpoint_hybrid" in r.stdout
    assert (tmp_path / "o" / "summary.json").exists()
