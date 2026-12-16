# Halfspace development backlog

*Continuously updated. This is the active plan. Round and milestone documents are historical records (see `README.md`).*

**Status values**
- **ready:** authorised; can start now.
- **active:** being worked on.
- **needs CJ:** waiting on CJ's action or approval.
- **blocked:** waiting on another task.
- **done:** evidence linked.

**Priority:** P0 urgent · P1 high · P2 normal · P3 later.

**Authorisation rule**
- Routine development needs no extra approval: code, tests, CPU experiments and docs in this repository, on the development branch, inside existing isolation (shadow kernel, sandbox, disposable temp dirs).
- Anything that touches CJ's computer, accounts, money, GPU budget, other repositories or safety infrastructure needs CJ's approval for that task.

## Active and ready

| ID | Initiative | Task | P | Status | Needs CJ | Depends | Origin |
|---|---|---|---|---|---|---|---|
| T-01 | Security | Revoke the two previously pasted Anthropic API keys | P0 | needs CJ | **yes**: only CJ can | — | R5-D2 |
| T-02 | Reasoning reliability | Kernel v2.1: fix the self-reinforcing escalation loop (defect found in E02); evaluate on a newly frozen held-out set | P1 | **done** | no | — | R5-D3 |
| T-03 | Independent evaluation | Generate and freeze held-out set v3 *before* the T-02 code changes | P1 | **done** (now used) | no | — | R5-D3 |
| T-04 | Intelligence (evidence) | Laptop: validation script, E00 benchmark, E01 real model (runbook; ~95 GPU-min already approved in D9) | P1 | needs CJ | **yes**: CJ at the laptop | — | R5-D1 |
| T-05 | Intelligence (evidence) | Analyse returned laptop results; hardware results report | P1 | blocked | no | T-04 | R5-D1 |
| T-06 | Persistent learning | E02b design: continuity with long-lived state (constraints stated once, delayed-value strategies, planted wrong conclusions); pre-register; simulated run | P2 | ready | no | — | R5-D5 |
| T-07 | Persistent learning | E02b real-model run (two local models, proposed ≤ 40 GPU-min) | P2 | blocked | **yes**: GPU budget | T-04, T-06 | R5-D5 |
| T-08 | Integration | Observer rating tool (flagged items → CSV for CJ to rate) | P2 | ready | no | — | R5-D4 |
| T-09 | Integration | One-week opt-in observer trial on the laptop; CJ rates flagged items | P2 | blocked | **yes**: CJ's use and time | T-04, T-08 | R5-D4 |
| T-10 | Sentinel | Windows Job-Object prototype (S1/S4/S5) + Windows fault-injection workers + runbook (code only) | P2 | ready | no | — | R5-D6 |
| T-11 | Sentinel | Create a separate Windows test account and run T-10 there (dummy workers only) | P2 | blocked | **yes**: system change | T-10 | R5-D6 |
| T-12 | Phoenix | Tabletop exercise script (damaged install, host compromise, lost key) | P2 | ready | no | — | R5-D7 |
| T-13 | Phoenix | Tabletop walkthrough with CJ (30–45 min, nothing destructive) | P3 | blocked | **yes**: CJ's time | T-12 | R5-D7 |
| T-14 | Phoenix | Real-media vault test on spare USB drives; choose encryption | P3 | needs CJ | **yes**: purchase / VeraCrypt install | T-13 | R5-D7 |
| T-15 | Independent evaluation | Evaluator runner + scorecard format (code, in this repo, for later move) | P2 | ready | no | — | R5-D8 |
| T-16 | Independent evaluation | Private evaluator repository owned by CJ, with no agent write access; move T-15 there | P2 | needs CJ | **yes**: create the repo | T-15 | R5-D8 |
| T-17 | Self-improvement | First hand-authored candidate (v2.1) re-scored by the independent evaluator | P2 | blocked | no | T-16 | R5-D8 |
| T-18 | Halfspace integration | Fill in the inventory for other projects (incl. Wildlines, SOVEREIGN) | P3 | needs CJ | **yes**: either read-only access to chosen repos, or CJ fills in the template | — | R5-D9 |
| T-19 | Halfspace Command | Choose the task registry (GitHub Issues/Projects per repo, or one board in Halfspace-Command-Center); read-only dashboard prototype | P3 | needs CJ | **yes**: where tasks live, plus any tokens | — | Command concept |
| T-20 | Cognitive architecture | Interventional failure attribution (knowledge gap vs strategy failure; Round 3 candidate M1): design + simulated test | P3 | ready | no | T-02 | ORIGINALITY_ROUND3 |
| T-22 | Reasoning reliability | Close the routine-accuracy gap vs v1 (v2.1 0.88 vs v1 0.98) without losing v2's gains; needs held-out v4 | P1 | active | no | — | KERNEL_V21 |
| T-23 | Independent evaluation | Generate and freeze held-out v4 before the next kernel change | P1 | ready | no | — | KERNEL_V21 |
| T-21 | Reasoning reliability | Reduce unneeded human contacts with weak models (H6 failure) without losing critical accuracy | P2 | ready | no | T-02 | KERNEL_V2 report |

## Done (recent)

| ID | Task | Evidence |
|---|---|---|
| T-02/T-03 | Kernel v2.1, held-out v3: all pre-registered criteria pass | `ba965b0`, `286e828`, `KERNEL_V21.md` |
| — | Seccomp for the Gate 0B sandbox | `9524fc5`, `SECCOMP_ROUND4.md` |
| — | Kernel v2 + held-out evaluation | `53aac8c`, `32a06f0`, `KERNEL_V2_ROUND4.md` |
| — | E02 continuity pilot + kernel snapshots | `8120ecf` |
| — | Read-only observer bridge | `9462988` |
| — | Sentinel mock, Phoenix prototype | `25cec7f`, `1487140` |
| — | Inventory, including Wildlines and SOVEREIGN | `a27dfc0` |
