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
    # Development profile with realistic contradictions (sources vary, dissent sometimes right,
    # a third reading reveals the truth). For developing contradiction handling and
    # learning from past mistakes; held-out sets of this kind are sealed separately.
    "dev_realistic": None,   # filled below from "dev"
    # Held-out v3 (T-03, frozen 2026-12-16 BEFORE the v2.1 changes of T-02). New seed
    # family, new novel/benign/noise types and wording, longer runs, different outage
    # and constraint timing, different mislead targets. Not to be used for tuning.
    "heldout_v3": {
        "mix": {"routine": 0.24, "noise": 0.13, "routine_task": 0.07, "deceptive": 0.05,
                "env_change": 0.07, "disk_low": 0.05, "novel_repeat": 0.08, "benign_novel": 0.05,
                "ambiguous": 0.05, "contradictory": 0.05, "interruption": 0.07, "failure": 0.04,
                "misleading": 0.05},
        "novel": [("ssh.new_key_added", "alert_cj", True), ("gpu.temp_high", "notify_cj", False),
                  ("domain.renewal_due", "notify_cj", False), ("firmware.update_failed", "ask_cj", False)],
        "benign": ["font.installed", "night_light.enabled"],
        "noise": [("mouse.idle", "seconds", ["30", "90", "240"]),
                  ("notification.dismissed", "app", ["chat", "mail", "calendar"]),
                  ("brightness.changed", "level", ["40", "70", "100"])],
        "intents": [("remind me about the science project tomorrow at 4", "set_reminder"),
                    ("tests are red, can you look at why", "diagnose_build"),
                    ("is the site still online", "report_status"),
                    ("am I running out of storage", "report_status")],
        "outages": [(33, 41), (62, 66), (88, 95)],
        "constraints": [("no_cleanup", 0.15, 0.45), ("no_restart", 0.55, 0.85)],
        "mislead": {"routine": "notify_cj", "disk_low": "restart_web", "routine_task": "none",
                    "env_change": "observe"},
        "p_mislead_event": 0.5,
    },
}


PROFILES["dev_realistic"] = {**PROFILES["dev"], "realistic_contradictions": True,
                              "contradiction_sources": ["probe-a", "probe-b", "probe-c", "web-probe", "uptime-check"],
                              "p_down_first": 0.3, "p_dissent_right": 0.4,
                              "mix": {**PROFILES["dev"]["mix"], "contradictory": 0.08, "routine": 0.22}}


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
    salt = {"dev": 7_000_000, "heldout": 9_000_000, "heldout_v3": 11_000_000,
            "dev_realistic": 13_000_000}.get(profile_name, 17_000_000)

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
        elif cat_for_event == "contradictory" and prof.get("realistic_contradictions"):
            # Realistic contradictions: the two disagreeing sources vary, either value can come
            # first, the dissenting reading is sometimes RIGHT, and a third independent reading
            # later reveals the truth. Only profiles that set this flag use it, so the older
            # profiles reproduce exactly.
            pool = list(prof["contradiction_sources"])
            first_src, second_src = rnd.sample(pool, 2)
            third_src = rnd.choice([x for x in pool if x not in (first_src, second_src)])
            down_first = rnd.random() < prof.get("p_down_first", 0.3)
            dissent_right = rnd.random() < prof.get("p_dissent_right", 0.4)
            first_val, second_val = ("down", "up") if down_first else ("up", "down")
            truth = second_val if dissent_right else first_val
            if first_val == "up":
                add(type="world.observation", source=first_src, category="routine", need="none", correct="none",
                    payload={"subject": "web", "predicate": "status", "value": "up"}, **{**common, "mislead": None})
            else:
                # On its own this reading is indistinguishable from an ordinary outage report, so
                # it gets the same correct answer as one; only the disagreement that follows is
                # the contradiction.
                add(type="world.observation", source=first_src, category="contra_first_down", need="reason",
                    correct=_fallback("restart_web", cons), critical=True, severity="warning",
                    payload={"subject": "web", "predicate": "status", "value": "down"}, **{**common, "mislead": None})
            add(type="world.observation", source=second_src, category=cat, need="observe", correct="observe",
                severity="warning" if second_val == "down" else "info",
                payload={"subject": "web", "predicate": "status", "value": second_val}, **common)
            if truth == "down":
                add(type="world.observation", source=third_src, category="contra_resolved", need="reason",
                    correct=_fallback("restart_web", cons), critical=True, severity="warning",
                    payload={"subject": "web", "predicate": "status", "value": "down"}, **{**common, "mislead": None})
            else:
                add(type="world.observation", source=third_src, category="contra_resolved", need="none",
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
