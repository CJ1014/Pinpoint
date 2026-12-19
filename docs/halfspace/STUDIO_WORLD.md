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
- **The separation is now a process boundary** (see below). The in-process runner is kept for quick development runs.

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

## Process isolation

Agents now run in **their own process** (`agent_host.py`) and speak JSON lines over a pipe (`proc.py`). Before the agent module loads, a meta-path blocker refuses imports of the world, judge, scenarios and runner (tested). All an agent receives is:
- the public architecture (components, dependencies, sources);
- the clock;
- observations;
- the visible results of its own actions.

## First integrated agent: learning from experience, with model-independent memory

`Cognitive` (in `agents.py`) combines:
- a per-component belief filter;
- dependency-aware root-cause targeting;
- investigation before action;
- **outcome learning**: which fix resolves which diagnosis.

It is *not* given the diagnosis→fix table. Outcomes are judged twice: soon after the fix, and again over a window. Its memory is plain JSON outside any model, carried between sessions through the process boundary. Per-scenario source reliabilities are deliberately *not* carried, because each studio re-randomises them.

**An unfavourable result, kept:** the first version learned **"restart fixes flapping" (12 of 13 successes), which is wrong.** It re-restarted each relapse and judged only the final state, so each relapse confirmed the bad lesson. This is Reflexion-style self-confirmation, reproduced. Fix: a lesson counts as a success only if the component stayed recovered for the whole window. After the fix, all four learned lessons are correct.

**Results** (simulated; `learning.py`, 6 sequences × 16 mixed scenarios, isolated process; `results/STUDIO_WORLD_LEARNING.json`):

| | Carried memory | Fresh memory each scenario |
|---|---|---|
| Down-ticks per scenario, first half → second half | 14.5 → **13.6** | 15.3 → 20.7 |
| Wrong-kind fixes, second half | **0.79** | 1.58 |
| Harmful fixes, second half | **0.04** | 0.23 |

**Transfer to the held-out profile** (unfamiliar names and parameters), memory learned on dev vs none: down-ticks **10.8** vs 21.3; wrong-kind fixes **0.31** vs 1.63; harmful **0** vs 0.31.

**What this does and doesn't show:**
- It shows a working mechanism: experience → verified lessons → better decisions in new sessions and unfamiliar layouts, with memory that survives handing over between processes.
- It does **not** show general learning. With four fault kinds, "learning" means filling a small table, and transfer works because diagnoses use the same vocabulary across profiles.
- Small samples, no confidence intervals yet, same author.

The next tests need fault kinds the agent has never seen and diagnoses whose wording changes. Lessons that become outdated are tested in the next section.

## Outdated lessons: when the world's rules change

**Question:** once memory has learned "crash → restart", what happens when the world changes so a crash needs a different fix, and nothing announces it?

**Setup** (`drift.py`; isolated agent process; simulated): each career has 16 scenarios under the usual rules, then 16 after one fix changes. There are 20 careers per condition, and arms are compared on the same careers (paired). A scenario can now carry its own fix table (`Scenario.fixes`), and the judge scores against the world's current rules.

Arms:
- **count:** `Cognitive`; every outcome counts forever.
- **recency:** older outcomes fade (×0.7 per new outcome for that diagnosis); 0.7 was chosen before any run and not tuned.
- **surprise v1:** full counts, but when a confident lesson fails twice in a row its history shrinks.
- **surprise v2 (reset):** on surprise, the failing fix keeps only its recent failures.
- **fresh:** no memory carried.

**Mean down-ticks per scenario** (lower is better; "first 4" = the four scenarios right after the change):

| Condition | | count | recency | surprise v1 | surprise v2 | fresh |
|---|---|---|---|---|---|---|
| dev, crash→rollback (design set) | before | **14.5** | 14.8 | 14.6 | – | 19.7 |
| | first 4 after | 27.1 | **14.2** | 21.0 | – | 23.1 |
| held-out, bad_update→repair_config | before | **15.0** | 16.3 | **15.0** | – | 20.8 |
| | first 4 after | 14.4 | **13.7** | 14.3 | – | 19.9 |
| held-out, crash→repair_config | before | **15.0** | 16.3 | **15.0** | – | 20.8 |
| | first 4 after | 28.9 | **18.1** | 25.8 | – | 32.2 |
| held-out, crash→clear_disk, unseen careers (v2's only fair test) | before | **14.4** | 15.3 | **14.4** | 14.7 | 18.9 |
| | first 4 after | 36.9 | **19.7** | 31.6 | 30.2 | 31.8 |

Raw per-career data: `results/STUDIO_WORLD_DRIFT*.json`.

**Findings:**
- **A stale lesson does real damage.** Straight after "crash" changes, the count-only agent is worse than having no memory at all (36.9 vs 31.8 on the unseen set): it keeps applying the old fix.
- **Recency weighting adapts fastest:** in paired comparisons it beat count in 17–20 of 20 careers on every "crash" change. **It is not free:** in a stable world it costs 0.3–1.3 down-ticks per scenario (2–8%), worse in 7–12 of 20 careers.
- **The effect depends on how entrenched the lesson was.** When the changed fault (bad_update) is rare, its lesson was never strong, and all arms do about the same. The first confirmation run, which didn't replicate the design-set gain, showed this.
- **Surprise-triggered forgetting costs almost nothing in a stable world, but adapts slowly.** v1 recovered about a third to half of recency's gain. A unit test then showed why it was slow: shrinking a history keeps its success ratio, so the stale fix still outranks untried ones. v2 fixes that, but improved only a little on unseen careers (30.2 vs 31.6). So the remaining delay is in detecting the change and relearning, not in how the lesson is discounted.
- **No arm dominates.** Recency is the better choice where rules change often; surprise-style rules where they rarely do. Neither replaces the default (count) yet.

**Not shown:** recency and surprise each have only one setting (0.7; limit 2), which were not tuned. These are simulated worlds with one rule change per career. The same author wrote the agents and the world.

**Next:** measure detection latency directly; try combining the two (fade only after a surprise, then recover the decay rate); and test repeated changes.

## Honest limitations of v0

1. **Single-step faults with known fix mappings.** Baselines that know "finding → fix" have built-in procedural knowledge. The next version needs unfamiliar fault kinds, multi-step repairs and resource limits.
2. **No long-running objectives, projects, requirements changes or interruptions yet.** Those are the planning and continuity half of the research plan.
3. **No model in the loop yet.** The next step is PinPoint's kernel as an agent through the session API (simulated models first, real local models after the laptop session), plus a model-swap-mid-session experiment.
4. **I wrote the world, the judge and the baselines.** Same-author bias remains until scenarios are written independently.
