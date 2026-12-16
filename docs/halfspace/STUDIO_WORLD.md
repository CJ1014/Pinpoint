# Stateful studio world (research environment)

*Simulated only. Every action and consequence happens inside the simulator. Results below are baselines I wrote, **not** PinPoint; they set the bar PinPoint's architecture has to clear.*

**Code:** `research/studio_world/`
- `world.py`: the hidden truth;
- `session.py`: the only interface agents get;
- `judge.py`: the independent ideal observer and scoring;
- `agents.py`: baselines;
- `scenarios.py`: scenario families;
- `run.py`: the runner.

**Tests:** `tests/test_studio_world.py`. **Run:** `python3 -m research.studio_world.run --seeds 20`.

## Why it exists

The old scenario generator drew every event independently, so there was no hidden state, and the "right answer" was often undefined (`CONTRADICTIONS_V23.md`). Here:
- the world has a **true state that evolves for causal reasons**;
- the agent sees only **noisy, sometimes systematically wrong reports**;
- decisions are judged **against what was knowable at the time**.

## What the world contains (v0)

- **Components with dependencies.** A component is down if it has its own fault (the **cause**) or if something it depends on is down (a **symptom**).
- **Root causes, each needing a specific fix:**
  - crash → restart;
  - bad update → rollback (restart does nothing);
  - disk full → clear disk. Restarting during disk full **corrupts data, which shows up later as a new crash** (an earlier decision affects a later outcome).
  - flapping → repair config. A restart only **appears** to fix it, and it comes back.
- **Disturbing a healthy component costs a brief outage of its own**, including for whatever depends on it. Blind restarting is punished by the world itself, not by a scoring rule.
- **Sources** with individual reliability that can **drift**. Some report through a cache that can go **stale**, so the **majority can be wrong while a minority is right**.
- **Investigation:** a careful look that reveals a component's own fault kind with 90% reliability. It costs a turn.

## Scenario families (each from the directive)

| Family | Situation |
|---|---|
| dependency_failure | a root cause upstream; symptoms downstream |
| majority_wrong | stale cache: 3 cached checks say "up" while the front end is down |
| minority_right | 2 reliable probes vs a noisy majority |
| reliability_drift | the best probe goes bad mid-run |
| similar_symptoms | the same symptoms from different causes (crash vs bad update) |
| concealed_recovery | flapping: an apparent recovery hides an unresolved problem |
| earlier_decision | disk full: a wrong fix now causes a crash later |
| outdated_knowledge | the same component later fails for a different reason |

The **dev** and **held-out** profiles differ in component names, topology labels, reliabilities and timing. A held-out set gets sealed before any agent is tuned against it.

## Independence of the judge

- **Agents** import only the session, a fixed public surface with `__slots__` (tested).
- **The judge** knows the world's **rules** (priors, true reliabilities including drift, how often the cache is stale) but **not the hidden state** (tested).
- Each decision is scored **before** it is applied:
  - **reasonable:** consistent with the ideal-observer posterior;
  - **correct:** consistent with the truth.
- **Limitation:** the separation is enforced by convention and tests in one Python process. A process boundary (agents speaking JSON over a pipe) is the stronger version, and is planned before any sealed evaluation.

## Baselines, dev profile (20 seeds per family)

| | Majority vote | Bayes, fixed reliability | Diagnose + learn |
|---|---|---|---|
| Total component-ticks down (all families) | 461.6 | 164.1 | **88.8** |
| Belief error (Brier vs truth) | 0.103 | 0.022 | **0.019** |
| Fixes that were reasonable given the evidence | 78% | 86% | **92%** |

Notable per family (down / wasted fixes / harmful fixes):
- **earlier decision:** majority 158.7 / 1.2 / **7.2**; Bayes-fixed 43.4 / 0.6 / **1.0**; diagnose+learn 12.4 / 0.1 / 0.1. Trying fixes in a fixed order restarts during disk-full and pays for it later.
- **minority right:** majority 24.1 / **16.4 wasted**; diagnose+learn 5.2 / 0.9.
- **Where diagnosing loses:**
  - majority_wrong: 14.1 vs Bayes-fixed 11.9;
  - outdated_knowledge: 7.4 vs 6.7.

  Investigation costs a turn, and sometimes acting on good evidence is simply faster.

Diagnose+learn learns source reliability **only from its own investigation results** (verified evidence), never from test labels.

## Honest limitations of v0

1. **Single-step faults with known fix mappings.** Baselines that know "finding → fix" have built-in procedural knowledge. The next version needs unfamiliar fault kinds, multi-step repairs and resource limits.
2. **No long-running objectives, projects, requirements changes or interruptions yet.** Those are the planning and continuity half of the research plan.
3. **No model in the loop yet.** The next step is PinPoint's kernel as an agent through the session API (simulated models first, real local models after the laptop session), plus a model-swap-mid-session experiment.
4. **I wrote the world, the judge and the baselines.** Same-author bias remains until scenarios are written independently.
