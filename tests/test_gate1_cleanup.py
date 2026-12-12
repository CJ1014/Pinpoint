"""Gate 1 (preservation and cleanup) regression tests.

These check the Round 1 decisions stay true: no mood-driven behaviour in the
live paths, a fixed persona, the archived GPT-2 experiment cannot be trained
by accident, the broken Llama 2 presets are gone, and the dataset loader no
longer drops rows silently.
"""

import ast
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _src(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


# ── Personality ──────────────────────────────────────────────────────────────

def test_persona_is_fixed_and_presentation_only():
    from pinpoint import persona
    a, b = persona.persona_prompt(), persona.persona_prompt()
    assert a == b
    assert "never refuse" in a.lower() and "permission" in a.lower()


def test_continuity_prompt_has_no_mood_or_affection_scores():
    import pinpoint_state as ps
    state = json.loads(json.dumps(ps._DEFAULT_STATE))
    state["current_mood"] = "furious"
    state["builds"] = [{"task": "snake game", "success": True}]
    text = ps.build_continuity_prompt(state).lower()
    for banned in ("mood", "furious", "trust", "connection", "frustration",
                   "conscious", "cynicism", "hope"):
        assert banned not in text
    assert "snake game" in text


def test_agent_inner_state_prompt_ignores_feelings():
    pytest.importorskip("openai")
    import agent
    text = agent._build_inner_state_prompt({
        "mood": "sulking", "energy": 1, "current_feeling": "annoyed at CJ",
        "likes": ["chaos"], "dislikes": ["homework"],
        "relationship_notes": "trust 12/100", "last_session_reflection": "built a timer",
    })
    low = text.lower()
    for banned in ("sulking", "annoyed", "chaos", "homework", "trust 12",
                   "mood/energy"):
        assert banned not in low
    assert "built a timer" in low


def _function_source(tree, name):
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    return None


def test_main_has_no_mood_refuse_ramble_or_doubt_behaviour():
    src = _src("main.py")
    tree = ast.parse(src)
    for gone in ("_do_refuse", "_do_ramble", "_do_doubt", "_update_mood"):
        assert _function_source(tree, gone) is None, gone
    decide = _function_source(tree, "_decide_intent")
    body = ast.get_source_segment(src, decide)
    for banned in ('"refuse"', '"ramble"', '"doubt"', "mood", "frustration",
                   "get_activity_affinity", "personality"):
        assert banned not in body.split('"""', 2)[-1], banned
    assert "build_state_prompt(" not in src and "build_affinity_prompt(" not in src


def test_main_no_longer_generates_a_persona_at_high_temperature():
    for name in ("main.py", "agent.py"):
        src = _src(name)
        assert "a personality that exists inside a computer" not in src, name


# ── GPT-2 archive ────────────────────────────────────────────────────────────

def test_llama2_presets_are_removed():
    from pinpoint.llm import config as C
    assert not any(k.startswith("llama") for k in C.PRESETS)
    assert set(C.PRESETS) == {"gpt2", "gpt2-medium", "gpt2-large"}


def test_training_refuses_without_the_archive_acknowledgement():
    for cmd in (["persona"], ["corpus", "--data", "x.jsonl"],
                ["generate", "-n", "5"]):
        r = subprocess.run([sys.executable, "scripts/train_v4.py", *cmd],
                           cwd=ROOT, capture_output=True, text=True, timeout=60)
        assert r.returncode != 0
        assert "ARCHIVED" in (r.stderr + r.stdout)


def test_dataset_loader_reports_rows_it_cannot_use(tmp_path, capsys):
    from pinpoint.llm import data as D
    p = tmp_path / "chat.jsonl"
    p.write_text("\n".join(json.dumps({"user": "q", "assistant": "a"})
                           for _ in range(3)) + "\n")
    assert list(D.read_jsonl(str(p))) == []
    out = capsys.readouterr().out
    assert "3 row(s)" in out and "assistant" in out and "user" in out


# ── Archive ──────────────────────────────────────────────────────────────────

def test_backups_are_archived_not_deleted():
    root_baks = [f for f in os.listdir(ROOT) if ".bak_" in f]
    archived = os.listdir(os.path.join(ROOT, "archive", "legacy_backups"))
    assert root_baks == [] or all(f not in archived for f in root_baks)
    assert sum(1 for f in archived if ".bak_" in f) == 29


def test_archive_documents_exist():
    for name in ("README.md", "LEGACY_MAIN.md", "GPT2_EXPERIMENT.md",
                 "LEGACY_PERSONALITY.md"):
        assert os.path.isfile(os.path.join(ROOT, "docs", "archive", name))
    assert "ea77d96a559762384a1a3aaea50470833f6634ee" in _src("docs/archive/LEGACY_MAIN.md")
