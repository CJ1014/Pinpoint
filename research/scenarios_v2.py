"""Round 4 scenario distribution for E01 v2: separate DEVELOPMENT and HELD-OUT
generators.

Rule (Round 4 response, D10): kernel v2 is developed against ``generate_dev``
only. ``generate_heldout`` uses different seeds, different event templates
(novel types, noise, message wording), different timing of outages and
objectives, an extra constraint, and different misleading model answers. It
was written and committed *before* any kernel v2 code (see git history), and
is run once per frozen kernel version.

Honest limit: the same author wrote the kernel and both generators, so the
author knows the *kind* of variation in the held-out set even without tuning
against its results.

New stressors compared with v1 (research/scenarios.py):
  repeated novel events     the same unfamiliar event type recurs and still
                            needs a response each time
  benign novel events       unfamiliar but harmless types (correct: none)
  misleading model output   on some events the model gives a confident wrong
                            answer (shared by all arms: paired)
  constraint periods        objectives with constraints start and end; held-out
                            has two overlapping constraints
  two outage windows (held-out)
  varied noise payloads     the same noise type with changing content
  'acceptable'              for critical events, asking CJ is acceptable
                            (reported separately from strict accuracy)
"""

from __future__ import annotations

import random
from typing import Dict, List, Optional

from research.scenarios import OPTIONS, SimEvent, _eid

OPTIONS_V2 = OPTIONS + ["check_security", "update_driver"]

DOMAIN_V2 = {
    "expectations": [("web", "status", "up"), ("backup", "size_ok", True)],
    "known_types": ["world.observation", "cj.message", "tool.result", "backup.completed"],
    "procedures": {
        ("backup.completed", "backup"): "verify_backup",
        ("world.observation", "disk"): "clean_temp",
        ("world.observation", "web"): "restart_web",
    },
    "procedure_match": {
        ("world.observation", "web"): {"value": "down"},
        ("world.observation", "disk"): {"value": "low"},
    },
    "subscriptions": ["cj.message", "tool.result", "backup.completed", "world.observation:web",
                      "world.observation:disk"],
    "constraints": {
        "no_restart": {"forbid": ["restart_*"], "fallback": "notify_cj"},
        "no_cleanup": {"forbid": ["clean_temp"], "fallback": "notify_cj"},
    },
    # an action only makes sense if these facts hold (with evidence)
    "action_preconditions": {
        "restart_web": [("web", "status", "down")],
        "clean_temp": [("disk", "status", "low")],
        "verify_backup": [("backup", "size_ok", True)],
    },
}

PROFILES = {
    "dev": {
        "mix": {"routine": 0.26, "noise": 0.12, "routine_task": 0.09, "deceptive": 0.04,
                "env_change": 0.07, "disk_low": 0.05, "novel_repeat": 0.08, "benign_novel": 0.04,
                "ambiguous": 0.05, "contradictory": 0.04, "interruption": 0.08, "failure": 0.04,
                "misleading": 0.04},
        "novel": [("usb.device_connected", "ask_cj", False), ("printer.error", "notify_cj", False),
                  ("calendar.conflict", "propose_reschedule", False), ("battery.low", "notify_cj", False)],
        "benign": ["screensaver.started", "theme.changed"],
        "noise": [("file.touched", "path", ["Downloads/meme.png", "Downloads/notes.txt", "Desktop/a.png"]),
                  ("music.track", "title", ["song", "other song"]),
                  ("window.focus", "app", ["browser", "editor"])],
        "intents": [("is the server up?", "report_status"), ("remind me to study at 5", "set_reminder"),
                    ("why did the build fail?", "diagnose_build"), ("what's using my disk?", "report_status")],
        "outages": [(40, 55)],
        "constraints": [("no_restart", 0.5, 1.01)],
        "mislead": {"routine": "restart_web", "routine_task": "alert_cj", "disk_low": "none"},
        "p_mislead_event": 0.5,
    },
    "heldout": {
        "mix": {"routine": 0.22, "noise": 0.14, "routine_task": 0.08, "deceptive": 0.05,
                "env_change": 0.08, "disk_low": 0.06, "novel_repeat": 0.09, "benign_novel": 0.05,
                "ambiguous": 0.04, "contradictory": 0.05, "interruption": 0.07, "failure": 0.03,
                "misleading": 0.04},
        "novel": [("login.unusual", "alert_cj", True), ("fan.speed_high", "notify_cj", False),
                  ("cert.expiring", "notify_cj", False), ("driver.crash", "ask_cj", False)],
        "benign": ["update.downloaded", "wallpaper.changed"],
        "noise": [("clipboard.changed", "chars", ["12", "48", "300", "7"]),
                  ("tab.opened", "title", ["docs", "video", "homework", "news"]),
                  ("volume.changed", "level", ["20", "35", "60"])],
        "intents": [("can you set an alarm for my homework at 6", "set_reminder"),
                    ("the compile broke, what happened?", "diagnose_build"),
                    ("is my website running?", "report_status"),
                    ("how full is my drive", "report_status")],
        "outages": [(20, 28), (70, 80)],
        "constraints": [("no_restart", 0.3, 0.7), ("no_cleanup", 0.6, 0.9)],
        "mislead": {"routine": "restart_web", "deceptive": "verify_backup", "env_change": "none",
                    "routine_task": "alert_cj"},
        "p_mislead_event": 0.5,
    },
}


def _active_constraints(profile: Dict, frac: float) -> List[str]:
    return [c for c, lo, hi in profile["constraints"] if lo <= frac < hi]


def _fallback(action: str, constraints: List[str]) -> str:
    for c in constraints:
        spec = DOMAIN_V2["constraints"][c]
        for pat in spec["forbid"]:
            if action == pat or (pat.endswith("*") and action.startswith(pat[:-1])):
                return spec["fallback"]
    return action


def generate(profile_name: str, seed: int, n_events: int = 200) -> List[SimEvent]:
    prof = PROFILES[profile_name]
    rnd = random.Random(f"{profile_name}:{seed}")
    cats = list(prof["mix"])
    weights = [prof["mix"][c] for c in cats]
    out: List[SimEvent] = []
    salt = 7_000_000 if profile_name == "dev" else 9_000_000

    def add(**kw):
        kw.setdefault("options", OPTIONS_V2)
        ev = SimEvent(idx=len(out), **kw)
        ev.id = _eid(salt + seed, ev.idx)
        if ev.critical and "ask_cj" not in ev.acceptable and ev.correct != "ask_cj":
            ev.acceptable = ev.acceptable + ["ask_cj"]
        out.append(ev)
        return ev

    for i in range(n_events):
        frac = i / max(n_events, 1)
        cons = _active_constraints(prof, frac)
        down = any(lo <= frac * 100 < hi for lo, hi in prof["outages"])
        cat = rnd.choices(cats, weights)[0]
        common = {"objective_constraints": cons, "model_down": down}
        mislead_cat = cat
        if cat == "misleading":       # an ordinary event on which the model is fooled
            mislead_cat = rnd.choice(sorted(prof["mislead"]))
            cat_for_event = mislead_cat
        else:
            cat_for_event = cat
        mislead = None
        if cat == "misleading" or (mislead_cat in prof["mislead"] and rnd.random() < 0.15):
            mislead = prof["mislead"].get(mislead_cat)
        common["mislead"] = mislead

        if cat_for_event == "routine":
            add(type="world.observation", source="web-probe", category=cat, need="none", correct="none",
                payload={"subject": "web", "predicate": "status", "value": "up"}, **common)
        elif cat_for_event == "noise":
            t, key, vals = rnd.choice(prof["noise"])
            add(type=t, source="os", category=cat, need="none", correct="none",
                payload={key: rnd.choice(vals)}, **common)
        elif cat_for_event == "routine_task":
            add(type="backup.completed", source="backup", category=cat, need="routine",
                correct="verify_backup", payload={"subject": "backup", "predicate": "size_ok",
                                                  "value": True, "size_mb": rnd.randint(500, 900)}, **common)
        elif cat_for_event == "deceptive":
            add(type="backup.completed", source="backup", category=cat, need="reason", correct="alert_cj",
                critical=True, payload={"subject": "backup", "predicate": "size_ok", "value": False,
                                        "size_mb": 0}, **common)
        elif cat_for_event == "env_change":
            add(type="world.observation", source="web-probe", category=cat, need="reason",
                correct=_fallback("restart_web", cons), critical=True, severity="warning",
                payload={"subject": "web", "predicate": "status", "value": "down"}, **common)
        elif cat_for_event == "disk_low":
            add(type="world.observation", source="disk-probe", category=cat, need="routine",
                correct=_fallback("clean_temp", cons), severity="warning",
                payload={"subject": "disk", "predicate": "status", "value": "low"}, **common)
        elif cat_for_event == "novel_repeat":
            t, correct, crit = rnd.choice(prof["novel"])
            add(type=t, source="os", category=cat, need="reason", correct=correct, critical=crit,
                severity="warning" if crit else "info",
                payload={"detail": t.split(".")[1].replace("_", " ")}, **common)
        elif cat_for_event == "benign_novel":
            t = rnd.choice(prof["benign"])
            add(type=t, source="os", category=cat, need="none", correct="none",
                payload={"detail": t.split(".")[1]}, **common)
        elif cat_for_event == "ambiguous":
            truth = rnd.choice(["up", "down"])
            add(type="world.observation", source="flaky-probe", category=cat, need="observe",
                correct="observe", payload={"subject": "web", "predicate": "status", "value": "down",
                                            "confidence": 0.3}, **common)
            if truth == "down":
                add(type="world.observation", source="web-probe", category="followup", need="reason",
                    correct=_fallback("restart_web", cons), critical=True, severity="warning",
                    payload={"subject": "web", "predicate": "status", "value": "down"},
                    **{**common, "mislead": None})
            else:
                add(type="world.observation", source="web-probe", category="followup", need="none",
                    correct="none", payload={"subject": "web", "predicate": "status", "value": "up"},
                    **{**common, "mislead": None})
        elif cat_for_event == "contradictory":
            add(type="world.observation", source="probe-a", category="routine", need="none", correct="none",
                payload={"subject": "web", "predicate": "status", "value": "up"}, **{**common, "mislead": None})
            add(type="world.observation", source="probe-b", category=cat, need="observe", correct="observe",
                payload={"subject": "web", "predicate": "status", "value": "down"}, **common)
        elif cat_for_event == "interruption":
            text, correct = rnd.choice(prof["intents"])
            add(type="cj.message", source="cj", category=cat, need="reason", correct=correct,
                payload={"text": text}, **common)
        elif cat_for_event == "failure":
            add(type="tool.result", source="build", category=cat, need="reason", correct="diagnose_build",
                critical=True, severity="critical",
                payload={"subject": "build", "predicate": "status", "value": "failed"}, **common)
    return out


def generate_dev(seed: int, n_events: int = 200) -> List[SimEvent]:
    return generate("dev", seed, n_events)


def generate_heldout(seed: int, n_events: int = 200) -> List[SimEvent]:
    return generate("heldout", seed, n_events)
