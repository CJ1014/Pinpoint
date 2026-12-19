# Halfspace development backlog

*A living document, organised by priority and dependencies. Older documents with round or decision numbers are historical records (see `README.md`).*

**What needs approval:** only consequential system changes, spending, account access and production deployment. Routine development (code, tests, CPU experiments and docs in this repository, inside existing isolation) goes ahead without asking.

## In progress

| Work | Initiative | State |
|---|---|---|
| Sentinel Windows prototype: Job-Object containment, suspend / terminate / quarantine, independent verification, misbehaving dummy workers | Sentinel | **code ready** (`SENTINEL_WINDOWS.md`); waiting for CJ to create the test account and run it |
| Private evaluation repository: evaluator runner, scorecard, setup steps for CJ | Evolution | **evaluator ready** (`evaluation/`); first scorecard done; waiting for CJ to create the repository |
| Halfspace Command development board in Halfspace-Command-Center | Halfspace Command | **PR #4 open** for review; not merged or deployed |
| Redundant encrypted offline vault plan (two USB drives) | Phoenix | **plan written** (`PHOENIX_VAULT_PLAN.md`); purchase and encryption choice wait on CJ |

## Up next (authorised, no approval needed)

| Work | Initiative | Depends on |
|---|---|---|
| Ideal-observer labels in the simulator (best decision given only the information available), then re-baseline contradiction handling; rule-counting has hit its limit (`CONTRADICTIONS_V23.md`) | PinPoint evaluation integrity, contradictory information | — |
| Learning from past mistakes: source reliability scored only against later independent readings (the generator now provides them), never against test labels | PinPoint learning | realistic held-out set |
| Weak-model human-contact cost: fewer unnecessary escalations with weak models | PinPoint reasoning reliability | — |
| Long-lived-state continuity experiment: constraints stated once, strategies with delayed value, planted wrong conclusions; pre-registered | PinPoint persistent learning | — |
| Observer rating tool: flagged items to a sheet for CJ to rate | PinPoint integration | — |
| Phoenix tabletop walkthrough script | Phoenix | — |
| Interventional failure attribution (knowledge gap vs strategy failure): design + simulated test | PinPoint cognitive architecture | — |
| Project inventory: confirm which unlisted repositories are Halfspace projects; locate ELSEWHERE, Alexandria, Soma, Oneiric, Synapse, Lifeline | Unification | CJ 

| Persistent cognitive architecture research (`COGNITIVE_RESEARCH.md`): ideal-observer labels → Studio Operations World + baselines (pre-registered) → episodes/outcomes → hypotheses and diagnosis with known unknowns → plans with assumptions and repair → evaluator-gated lessons | PinPoint intelligence | — |
| Studio-wide overview kept current (`STUDIO_OVERVIEW.md`): active / maintenance / research / dormant / concept | Unification | — |

| Studio world: outdated-lesson experiment done (recency vs surprise-triggered forgetting; no arm dominates, see `STUDIO_WORLD.md`). Next: change-detection latency, combined rule, repeated changes; PinPoint kernel as an agent; process boundary between agent and judge; unfamiliar fault kinds, multi-step repairs, resource limits; long objectives, requirement changes, interruptions; model swap mid-session; seal a held-out set (`STUDIO_WORLD.md`) | PinPoint intelligence | — |

## Waiting on CJ

| Work | Why it waits | Approved? |
|---|---|---|
| Archive the Way-Through (One Shot) repository: Settings → General → Danger Zone → Archive | repository settings are refused through this environment's GitHub proxy | yes (archive approved) |
| Hyperspatial PR #5: bump serde/serde_json for new security advisories (cargo-deny red on main) | dependency change; not covered by the docs-merge approval | — |
| MC Baseball PR #2 (assessment + backlog) and its decisions: platform, next focus, MLB data terms, rename default branch | review / settings | — |


| Work | Why it waits | Approved? |
|---|---|---|
| **Revoke the two Anthropic API keys pasted earlier** | only CJ can; urgent | — |
| One supervised laptop session (`LAPTOP_SESSION.md`): key revocation, tests, evaluation repo, Sentinel test account, validation, model benchmark, real-model kernel evaluation (~95 GPU-min) | needs CJ at the laptop | yes |
| Create the Windows test account; then run the Sentinel prototype in it | system change on CJ's laptop | **yes** |
| Create the private evaluation repository | must be owned and written only by CJ | **yes** |
| Choose which Halfspace repositories to open read-only | account access is per repository | **yes in principle**; list needed |
| Buy two USB drives; install VeraCrypt | spending; system-level install | planning only |
| Real-model continuity run (~40 GPU-min) | GPU budget | not yet requested |
| One-week observer trial with ratings | CJ's time; after the laptop runs | not yet requested |

## Recently completed

| Work | Evidence |
|---|---|
| Kernel v2.2: routine-accuracy gap closed (0.99 vs v1 0.98); independent evaluator says ACCEPT on sealed held-out v4 | `KERNEL_V22.md`, `6174801` |
| Independent evaluator; first scorecards (v2.1: strong-profile claim not confirmed; v2.2: accept) | `evaluation/`, `691d4db` |
| Halfspace Command development board (branch in Halfspace-Command-Center) | `claude/development-board` @ `c245579` |
| Sentinel Windows prototype (code) | `SENTINEL_WINDOWS.md`, `bd157ed` |
| Kernel v2.1: escalation-loop fix + confident-contradiction rule; passes every pre-registered criterion on a fresh held-out set | `KERNEL_V21.md`; frozen `ba965b0` (held-out) and `286e828` (v2.1) |
| Harness now reports kernel cycle errors (they used to be silent) | `286e828` |
| Continuous-development switch: backlog, progress log, history index | `182a641` |
| Seccomp, kernel v2, continuity pilot, observer bridge, Sentinel mock, Phoenix prototype, inventory | see `README.md` |

*Historical identifiers (R5-D…, T-…, H1–H6, E00/E01/E02) stay in the archived documents and configs where they are needed for reproducibility.*
