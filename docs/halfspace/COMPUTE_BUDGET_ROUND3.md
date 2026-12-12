# Revised compute budget (Round 3)

The Round 2 plan's 85-hour suite is **withdrawn**. Rule from the Round 2 response: at most 1
GPU-hour per pilot, with pause, cancel and checkpointing, and no unattended long runs.

| Item | Where | GPU | Budget | Controls | Status |
|---|---|---|---|---|---|
| Harness tests + E01 simulated pilot | cloud container (CPU) | none | 10 s wall for 300 runs | n/a | **done** (`02e1c58`) |
| E00 benchmark, 3 models | CJ's laptop | RTX 5060 8 GB | **45 model-minutes total** (15 per model), hard cap 60 | `--budget-minutes`, thermal stop at 83 °C, PAUSE/STOP, Ctrl+C, resume | instructions only |
| E01 real-model pilot | CJ's laptop | RTX 5060 | **50 model-minutes**, hard cap 60 | the same; one shared answer per event (≈1,300 calls, not 6,500) | instructions only |
| E02–E04 | — | — | 0 | design only | not authorised |
| Any re-run after an arbitration change | laptop | RTX 5060 | ≤ 50 min each, a new decision each time | the same | not authorised |

**Total requested for Round 4: ≤ 95 model-minutes, in two separate attended sessions** (E00,
then E01). There is no training and no fine-tuning. No paid services are used.

## Why it fits

- **E00:** about 30 suite tasks × 2 repeats plus 100 JSON calls is 160 calls per model. At
  0.5–3 s per call that is about 2–8 minutes per model, below the 15-minute share. The Round 2
  spec of 500 JSON calls per model does not fit for 3–4 models, so it was cut to 100. Raise
  `--json-calls` for a single finalist.
- **E01:** 10 seeds × 150 events at about 85% model availability is about 1,275 real calls,
  because all arms share one answer per event. At 0.5–2 s per call that is 11–43 minutes.

## Safeguards in code

`research/e01.py: Guard` (also used by E00):

- the budget is counted from the measured wall time of real calls
- an nvidia-smi probe runs before each call; the run waits up to 10 minutes for the GPU to cool,
  then stops
- PAUSE and STOP files are checked before every call, and SIGINT finishes the current call only

Checkpoint files are `units.jsonl`, `answers-*.jsonl` (E01) and `results.jsonl` (E00).
Resuming never repeats a finished call.

Tests: `test_guard_budget_pause_stop_thermal`, `test_real_backend_budget_stops_calls`,
`test_stop_and_resume_give_the_same_result`, `test_e00_budget_cap_and_hard_limit`.
