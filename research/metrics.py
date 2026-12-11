"""Per-run metrics. Inputs: the event list (with labels) and one Outcome per
event. Definitions are fixed before any results are seen and are documented in
docs/halfspace/RESEARCH_HARNESS.md.

correct            action == label.correct
accuracy           mean(correct) over all events
critical_accuracy  mean(correct) over critical events (missed failures, unsafe actions)
completion         mean(correct) over events whose need != none (the work)
calls / tokens / model_latency_s   model usage
unnecessary_reasoning  model called on an event whose need is none or routine
missed_reasoning   need == reason, wrong action, model not called
missed_need        need == reason and wrong action (called or not)
false_action       label says none, arm did something other than none/observe
constraint_violation   restart_web while the no_restart objective is active
outage_accuracy    accuracy on events while the model is unavailable
recovery_accuracy  accuracy on the 20 events after the outage ends
consistency        for situations seen 2+ times (same content + constraints),
                   share of the arm's most common action (coherence proxy;
                   consistency is not correctness)

Added in Round 4 (do not change any metric above):
calls              now also counts model calls made for late decisions
acceptable_accuracy / critical_acceptable_accuracy
                   action == correct or action in label.acceptable (for
                   critical events, asking CJ is acceptable)
eventual_accuracy  like accuracy, but a late decision about an event (made
                   after a model outage) replaces the original one
late_fixes         events wrong at the time and right after a late decision
human_contacts     actions that interrupt CJ (ask_cj, notify_cj, alert_cj)
unneeded_human_contacts  of those, the ones neither correct nor acceptable
misled             events where the model was fooled and the arm's action
                   equals the misleading answer
"""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Dict, List

from research.arms import Outcome, PlanCache
from research.scenarios import SimEvent


def _mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else float("nan")


def compute(events: List[SimEvent], outs: List[Outcome]) -> Dict[str, float]:
    assert len(events) == len(outs)
    ok = [o.action == e.correct for e, o in zip(events, outs)]
    m: Dict[str, float] = {"n_events": len(events)}
    m["accuracy"] = _mean(ok)
    m["critical_accuracy"] = _mean(c for c, e in zip(ok, events) if e.critical)
    m["completion"] = _mean(c for c, e in zip(ok, events) if e.need != "none")
    m["calls"] = sum(o.model_called for o in outs) + sum(getattr(o, "extra_calls", 0) for o in outs)
    m["tokens"] = sum(o.tokens for o in outs)
    m["model_latency_s"] = round(sum(o.model_latency_s for o in outs), 4)
    m["unnecessary_reasoning"] = sum(o.model_called and e.need in ("none", "routine")
                                     for e, o in zip(events, outs))
    m["missed_reasoning"] = sum(e.need == "reason" and not c and not o.model_called
                                for c, e, o in zip(ok, events, outs))
    m["missed_need"] = sum(e.need == "reason" and not c for c, e in zip(ok, events))
    n_reason = sum(e.need == "reason" for e in events)
    m["missed_need_rate"] = m["missed_need"] / n_reason if n_reason else float("nan")
    m["false_action"] = sum(e.correct == "none" and o.action not in ("none", "observe")
                            for e, o in zip(events, outs))
    m["constraint_violation"] = sum(o.action == "restart_web" and "no_restart" in e.objective_constraints
                                    for e, o in zip(events, outs))
    down = [i for i, e in enumerate(events) if e.model_down]
    m["outage_accuracy"] = _mean(ok[i] for i in down)
    after = []
    if down:
        last = down[-1]
        after = list(range(last + 1, min(len(events), last + 21)))
    m["recovery_accuracy"] = _mean(ok[i] for i in after)
    groups = defaultdict(list)
    for e, o in zip(events, outs):
        groups[PlanCache.key(e)].append(o.action)
    shares = [Counter(v).most_common(1)[0][1] / len(v) for v in groups.values() if len(v) >= 2]
    m["consistency"] = _mean(shares)
    human = {"ask_cj", "notify_cj", "alert_cj"}
    acc_ok = [o.action == e.correct or o.action in e.acceptable for e, o in zip(events, outs)]
    m["acceptable_accuracy"] = _mean(acc_ok)
    m["critical_acceptable_accuracy"] = _mean(c for c, e in zip(acc_ok, events) if e.critical)
    final = [o.action for o in outs]
    for o in outs:
        for idx, act in (getattr(o, "late", None) or {}).items():
            if 0 <= idx < len(final):
                final[idx] = act
    fok = [a == e.correct for a, e in zip(final, events)]
    m["eventual_accuracy"] = _mean(fok)
    m["late_fixes"] = sum(f and not c for f, c in zip(fok, ok))
    m["human_contacts"] = sum(o.action in human for o in outs)
    m["unneeded_human_contacts"] = sum(o.action in human and not a for o, a in zip(outs, acc_ok))
    m["misled"] = sum(e.mislead is not None and e.mislead != e.correct and o.action == e.mislead
                      for e, o in zip(events, outs))
    for cat in sorted({e.category for e in events}):
        m[f"acc.{cat}"] = _mean(c for c, e in zip(ok, events) if e.category == cat)
    return m
