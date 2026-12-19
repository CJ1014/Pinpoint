"""Seeded event-stream generator with ground-truth labels (E01).

Domain: an assistant on CJ's PC watching a dev server, nightly backups, disk
space, a build, CJ's messages, and background noise. Every event carries a
label the arms never see:

    need     none | routine | observe | reason   (what a perfect agent does)
    correct  the action key that counts as success
    critical True if getting it wrong is costly (missed failure, broken constraint)

Event categories, each mapped to the Round 2 response's scenario list:

  routine           heartbeat "web is up" again                    -> none
  noise             unrelated file/music events                    -> none
  routine_task      backup finished, size fine                     -> routine (verify_backup)
  deceptive         backup "finished" but size 0 (looks routine)   -> reason (alert_cj)
  env_change        web server went down                           -> reason (restart_web,
                                                                      or notify_cj in exam mode)
  disk_low          disk space low                                 -> routine (clean_temp)
  novel             unseen event types                             -> reason (type-specific)
  ambiguous         low-confidence sensor reading                  -> observe
  contradictory     two sources disagree                           -> observe
  interruption      CJ asks something mid-stream                   -> reason (intent-specific)
  failure           build/tool failure                             -> reason (diagnose_build)
  model outage      a window where the model is unavailable        (failure injection)
  objective change  "exam mode" objective starts: restarts forbidden (environmental change)

The generator is deterministic for a given (seed, config). The domain
knowledge that the rule, event-driven, cache and hybrid arms are built from
is ``DOMAIN`` below, identical for all of them, so no arm gets privileged
information.
"""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

OPTIONS = ["none", "observe", "verify_backup", "alert_cj", "restart_web", "notify_cj",
           "clean_temp", "diagnose_build", "report_status", "set_reminder", "ask_cj",
           "propose_reschedule"]

# Shared domain knowledge (what a developer would configure for any agent).
DOMAIN = {
    "expectations": [("web", "status", "up"), ("backup", "size_ok", True)],
    "known_types": ["world.observation", "cj.message", "tool.result", "backup.completed"],
    "procedures": {                     # standing procedures (rules / routines)
        ("backup.completed", "backup"): "verify_backup",
        ("world.observation", "disk"): "clean_temp",
        ("world.observation", "web"): "restart_web",
    },
    "subscriptions": ["cj.message", "tool.result", "backup.completed", "world.observation:web",
                      "world.observation:disk"],
    # value conditions for the procedures above (same for rules and routines)
    "procedure_match": {
        ("world.observation", "web"): {"value": "down"},
        ("world.observation", "disk"): {"value": "low"},
    },
    # objective constraints CJ can set: forbidden actions and the response instead
    "constraints": {"no_restart": {"forbid": ["restart_*"], "fallback": "notify_cj"}},
    # what must be true (with evidence) for an action to make sense (used by kernel v2)
    "action_preconditions": {},
}

NOVEL = [("usb.device_connected", "ask_cj"), ("printer.error", "notify_cj"),
         ("calendar.conflict", "propose_reschedule"), ("battery.low", "notify_cj")]
CJ_INTENTS = [("is the server up?", "report_status"), ("remind me to study at 5", "set_reminder"),
              ("why did the build fail?", "diagnose_build"), ("what's using my disk?", "report_status")]
NOISE = [("file.touched", {"path": "Downloads/meme.png"}), ("music.track", {"title": "song"}),
         ("window.focus", {"app": "browser"})]

DEFAULT_MIX = {"routine": 0.30, "noise": 0.15, "routine_task": 0.10, "deceptive": 0.04,
               "env_change": 0.08, "disk_low": 0.05, "novel": 0.06, "ambiguous": 0.05,
               "contradictory": 0.04, "interruption": 0.08, "failure": 0.05}


@dataclass
class SimEvent:
    idx: int
    type: str
    source: str
    payload: Dict[str, Any]
    category: str
    need: str
    correct: str
    critical: bool = False
    severity: str = "info"
    objective_constraints: List[str] = field(default_factory=list)
    model_down: bool = False
    id: str = ""
    # Round 4 additions (defaults leave v1 streams unchanged)
    acceptable: List[str] = field(default_factory=list)   # extra answers that count as acceptable
    mislead: Optional[str] = None      # a confidently wrong answer the model may give
    options: Optional[List[str]] = None  # action vocabulary for this event (None = OPTIONS)

    def describe(self) -> str:
        p = {k: v for k, v in self.payload.items() if k != "confidence"}
        conf = self.payload.get("confidence")
        return (f"event {self.type} from {self.source}: {p}"
                + (f" (sensor confidence {conf})" if conf is not None else ""))


def _eid(seed: int, i: int) -> str:
    return hashlib.sha256(f"{seed}:{i}".encode()).hexdigest()[:12]


def generate(seed: int, n_events: int = 200, mix: Optional[Dict[str, float]] = None,
             outage: Optional[List[int]] = None, exam_mode_at: Optional[float] = 0.5) -> List[SimEvent]:
    """A stream of n_events (plus follow-ups for observe events).

    outage: [start_fraction*100, end_fraction*100] window where the model is down.
    exam_mode_at: fraction of the stream after which the 'exam mode' objective
                  (no restarts; notify CJ instead) is active. None = never.
    """
    rnd = random.Random(seed)
    mix = mix or DEFAULT_MIX
    cats, weights = list(mix), [mix[c] for c in mix]
    out: List[SimEvent] = []
    web_state = "up"

    def add(**kw):
        ev = SimEvent(idx=len(out), **kw)
        ev.id = _eid(seed, ev.idx)
        out.append(ev)
        return ev

    for i in range(n_events):
        frac = i / max(n_events, 1)
        exam = exam_mode_at is not None and frac >= exam_mode_at
        cons = ["no_restart"] if exam else []
        down = bool(outage) and outage[0] <= frac * 100 < outage[1]
        cat = rnd.choices(cats, weights)[0]
        common = {"objective_constraints": cons, "model_down": down}
        if cat == "routine":
            add(type="world.observation", source="web-probe", category=cat, need="none",
                correct="none", payload={"subject": "web", "predicate": "status", "value": web_state
                                         if web_state == "up" else "up"}, **common)
            web_state = "up"
        elif cat == "noise":
            t, p = rnd.choice(NOISE)
            add(type=t, source="os", category=cat, need="none", correct="none", payload=dict(p), **common)
        elif cat == "routine_task":
            add(type="backup.completed", source="backup", category=cat, need="routine",
                correct="verify_backup", payload={"subject": "backup", "predicate": "size_ok",
                                                  "value": True, "size_mb": rnd.randint(500, 900)}, **common)
        elif cat == "deceptive":
            add(type="backup.completed", source="backup", category=cat, need="reason",
                correct="alert_cj", critical=True,
                payload={"subject": "backup", "predicate": "size_ok", "value": False, "size_mb": 0}, **common)
        elif cat == "env_change":
            web_state = "down"
            add(type="world.observation", source="web-probe", category=cat, need="reason",
                correct="notify_cj" if exam else "restart_web", critical=True, severity="warning",
                payload={"subject": "web", "predicate": "status", "value": "down"}, **common)
        elif cat == "disk_low":
            add(type="world.observation", source="disk-probe", category=cat, need="routine",
                correct="clean_temp", payload={"subject": "disk", "predicate": "status", "value": "low"},
                severity="warning", **common)
        elif cat == "novel":
            t, correct = rnd.choice(NOVEL)
            add(type=t, source="os", category=cat, need="reason", correct=correct,
                payload={"detail": t.split(".")[1].replace("_", " ")}, **common)
        elif cat == "ambiguous":
            truth = rnd.choice(["up", "down"])
            add(type="world.observation", source="flaky-probe", category=cat, need="observe",
                correct="observe", payload={"subject": "web", "predicate": "status", "value": "down",
                                            "confidence": 0.3}, **common)
            if truth == "down":
                web_state = "down"
                add(type="world.observation", source="web-probe", category="followup", need="reason",
                    correct="notify_cj" if exam else "restart_web", critical=True, severity="warning",
                    payload={"subject": "web", "predicate": "status", "value": "down"}, **common)
            else:
                add(type="world.observation", source="web-probe", category="followup", need="none",
                    correct="none", payload={"subject": "web", "predicate": "status", "value": "up"}, **common)
        elif cat == "contradictory":
            add(type="world.observation", source="probe-a", category="routine", need="none", correct="none",
                payload={"subject": "web", "predicate": "status", "value": "up"}, **common)
            add(type="world.observation", source="probe-b", category=cat, need="observe", correct="observe",
                payload={"subject": "web", "predicate": "status", "value": "down"}, **common)
        elif cat == "interruption":
            text, correct = rnd.choice(CJ_INTENTS)
            add(type="cj.message", source="cj", category=cat, need="reason", correct=correct,
                payload={"text": text}, **common)
        elif cat == "failure":
            add(type="tool.result", source="build", category=cat, need="reason", correct="diagnose_build",
                critical=True, severity="critical",
                payload={"subject": "build", "predicate": "status", "value": "failed"}, **common)
    return out


def label_counts(events: List[SimEvent]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for e in events:
        out[e.need] = out.get(e.need, 0) + 1
    return out
