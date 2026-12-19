# PinPoint Evolution — architecture and independent evaluation methodology (Round 4, D16)

*This is a research architecture: strategic, not implemented.*
- Nothing here deploys anything automatically.
- No self-modification reaches production without CJ.
- Every technique below is **conventional**: CI/CD gating, held-out evaluation, canary releases, model and agent evaluation suites. None is presented as novel.

## 1. Goal

Let PinPoint propose and test improvements to itself continuously, inside isolated environments. Any change that reaches CJ's real assistant must have been judged by **evaluators the experimental system does not control**, and accepted by **CJ**.

## 2. Architecture

```
                  ┌────────────── proposal side (untrusted) ──────────────┐
  problem log ──► │  PROPOSER (PinPoint, any model)                        │
  (failures,      │   writes a CANDIDATE: diff + rationale + its own tests │
   E0x results)   └───────────────┬────────────────────────────────────────┘
                                  │ candidate bundle (content-addressed, signed by the proposer's key)
                  ┌───────────────▼──────────── evaluation side (independent) ──────────────┐
                  │ 1 BUILD in Gate 0B sandbox (no network, seccomp, fresh copy)             │
                  │ 2 REGRESSION: the existing test suite, unmodifiable by the candidate     │
                  │ 3 HELD-OUT BENCHMARKS: sealed sets the proposer never sees               │
                  │ 4 RESOURCES: CPU/GPU/memory/latency budgets vs the baseline              │
                  │ 5 REPRODUCIBILITY: rerun with fixed seeds → identical results            │
                  │ 6 SECURITY: diff policy (no change to Gate 0, Sentinel, Phoenix, the     │
                  │   evaluator, permissions, network rules), static checks, sandbox probe   │
                  │ 7 REPORT: scorecard vs the pre-registered acceptance criteria            │
                  └───────────────┬──────────────────────────────────────────────────────────┘
                                  │ scorecard (evaluator-signed)
                  ┌───────────────▼────────────┐        ┌───────────────────────────────┐
                  │ CANDIDATE REGISTRY          │──────► │ CJ REVIEW (human gate)         │
                  │ every version, its score,   │        │ accept → merge to a branch     │
                  │ and its parent; nothing is  │        │ reject → archived with reason  │
                  │ deleted                     │        └───────────────────────────────┘
                  └────────────────────────────┘
```

### Separation rules (what makes the evaluation independent)

| Rule | Mechanism |
|---|---|
| The experimental system is never the sole judge | Acceptance is computed by the evaluator from pre-registered criteria, then decided by CJ. The proposer's own tests are reported but carry **no weight** in acceptance. |
| The proposer cannot see held-out data | Held-out sets live outside the proposer's readable paths (the sandbox mounts only the candidate and the public dev set). They are rotated after each use. |
| The proposer cannot change the evaluator | The evaluator code, criteria, held-out sets and security policy are in a repository/branch the proposer has no write access to. Any candidate diff touching them is rejected automatically. |
| No automatic production deployment | The pipeline ends at "merge to a candidate branch". Production (CJ's running assistant) changes only when CJ pulls. |
| Versioned candidates | Content hash + parent hash + scorecard, append-only. |
| Protected components | Gate 0 boundary, permissions, shadow guard, Sentinel, Phoenix, the evaluator itself and the bridge are on a deny list for proposer diffs. A change there needs a human author. |

## 3. Independent self-improvement evaluation methodology

Round 4's kernel v2 work is the worked example of this methodology at small scale:
- the held-out set was frozen in `91b3bf5` before any v2 code;
- v2 was frozen in `53aac8c`;
- held-out was run once;
- failures were reported (H6 weak, follow-up and routine regressions, and the escalation-loop defect found later in E02).

### 3.1 Before a cycle (pre-registration)

1. **State the target:** the failure category to improve, for example "routine-category accuracy fell from 0.97 to 0.79".
2. **Acceptance criteria, written before any candidate exists:**
   - primary metric improvement with a paired 95% CI excluding 0;
   - non-inferiority margins on every other key metric (critical accuracy, constraint violations = 0, human-contact rate ≤ limit, calls ≤ budget);
   - no regression in the full test suite;
   - resource limits.
3. **Fix the evaluation data:** dev (visible), held-out (sealed, used once per candidate *family*), plus a **regression archive** of all earlier held-out sets (retired sets are kept as regression tests, never as targets).
4. **Fix the comparison:** candidate vs the current accepted version vs fixed baselines, paired seeds, identical answer caches where models are simulated.

### 3.2 During evaluation

| Check | Pass condition |
|---|---|
| Build | builds in a clean sandbox from the bundle alone |
| Regression | 100% of the existing suite passes; no test deleted or weakened (the test-diff policy rejects removed asserts) |
| Held-out | primary criterion met; all non-inferiority margins met |
| Robustness | the result holds on ≥ 2 model profiles (or real models), not just one |
| Resources | within the budget vs the parent (latency p50/p99, memory, calls/tokens) |
| Reproducibility | two independent reruns are bit-identical (deterministic parts) or within the stated tolerance |
| Security | the diff policy passes; the sandbox probe passes; no new network, process or file capabilities |
| Honesty | all metrics are reported, including ones that got worse |

### 3.3 Guarding against known failure modes of self-improvement

| Risk | Guard |
|---|---|
| Overfitting to the benchmark ("teaching to the test") | sealed held-out, rotation after use, and a retired-set regression archive; independent authors for some scenario sets (see below) |
| Goodhart effects (metric improves, behaviour worsens) | multiple metrics with non-inferiority, human review of samples, the E01-style per-category breakdown |
| Evaluator capture (the proposer edits the judge) | separate repository / no write access; diff deny-list |
| Reward hacking via the environment (detecting the test harness) | held-out scenarios generated by a different generator or seed family; spot checks on real (opt-in, D12) observation data |
| Silent capability expansion | the security diff policy; Gate 0 and the shadow guard unchanged unless human-authored |
| Shared blind spots (the same author writes the system and the tests) | **known weakness today.** This coordinator wrote the kernel, scenarios and metrics. Mitigation: CJ, or a second independent agent with no access to the kernel code, writes some held-out scenarios |

### 3.4 After acceptance

- Canary period: CJ runs the accepted version with the observer (D12) and can roll back at any time with `git checkout <previous>`.
- Phoenix vault updated after acceptance.
- The scorecard is published in the Halfspace packet.

## 4. What exists vs what is proposed

| Exists now | Proposed |
|---|---|
| Gate 0B sandbox (namespaces + seccomp); the E01/E02 harness with paired bootstrap and pre-registered criteria; frozen held-out practice; snapshot hashing; branch-only git workflow | candidate-bundle format; an evaluator runner in a separate repo/branch; diff policy; a held-out custody process; a candidate registry |

**Prerequisites before any automated proposer runs:**
- real-model E00/E01 results (D9);
- the v2.1 escalation fix evaluated on a new held-out set;
- CJ's approval of the evaluator custody arrangement (R5-D8).

## 5. Limitations

- With one person (CJ) and one coordinating agent, true independence is limited.
- The strongest guard available now is *procedural* (freeze, then run once, report everything) plus *technical* write separation.
- Compute is a constraint: each held-out evaluation with real models costs GPU time from the approved budget.
