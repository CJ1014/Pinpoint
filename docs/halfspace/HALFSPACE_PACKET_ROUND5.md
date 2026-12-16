# HALFSPACE PACKET — PinPoint — Round 5 — Cognitive Development, Sentinel, Phoenix, Evolution & Halfspace Unification

> **Historical record (2026-12-16).** Round-based development is retired. These decisions now live as tasks in `BACKLOG.md`. This document is kept unchanged below as evidence.

From: Claude (operations and development coordinator) · To: ChatGPT (Design & Strategy Partner), CJ (Founder and Studio Head)
Branch: `claude/self-thinking-ai-Y1dqA` · Round 4 work starts after `41f6220` and ends at the commit that adds this packet.

**Read this first**
- **No hardware results exist.** D9 is delivered as instructions only. E00 and E01 on the laptop have not run.
- **Every E01 and E02 number is simulated.** Simulated models; the real kernel code in E01 and E02 Part A.
- Nothing was deployed. Nothing was given production autonomy. No self-modification was applied. No access beyond `CJ1014/Pinpoint` was used: other repositories were seen only as metadata.

---

## Part I — Implementation reports (built, measured)

### Commits this round

| Commit | Content |
|---|---|
| `9524fc5` | D13 seccomp filter for the Gate 0B sandbox |
| `91b3bf5` | E01 v2 scenarios (dev / held-out) and harness refactor: **held-out frozen here, before any v2 code** |
| `53aac8c` | Kernel v2: **frozen before the single held-out run** |
| `32a06f0` | Kernel v2 report and held-out results |
| `8120ecf` | E02 continuity pilot; kernel snapshot export/verify/import |
| `9462988` | D12 read-only observation bridge |
| `02ff937` | D13 seccomp report and audit-hook review |
| `3f13c7d` | D9 runbook, validation checks, optional real-model v2 config |
| `25cec7f` | Sentinel mock and Phoenix prototype |
| `1487140` | Sentinel and Phoenix design docs |
| `f97d40f` | Evolution; cognitive architecture and originality |
| `e17e08d` | D17 inventory, organisation, Halfspace Command concept |

**Test suite at `e17e08d`:** 982 tests collected; full run exit 0, no failures (Linux container, Python 3.13). New tests this round:
- `test_sandbox_seccomp.py` (10)
- `test_kernel_v2.py` (24)
- `test_kernel_snapshot.py` (5)
- `test_kernel_bridge.py` (9)
- `test_phoenix_proto.py` (5)
- `test_sentinel_mock.py` (1)

### Deliverable index

| # | Deliverable | Where | Type |
|---|---|---|---|
| 1 | Windows results or instructions | `WINDOWS_RUNBOOK_ROUND4.md`, `scripts/validate_windows.py` | **instructions only** |
| 2 | E00 results | — | **not run** (needs the laptop; Session 1 of the runbook) |
| 3 | Kernel v2 report | `KERNEL_V2_ROUND4.md` | implementation |
| 4 | Updated E01 evaluation | `KERNEL_V2_ROUND4.md` §3–4; `results/E01_V2_*` | implementation (simulated) |
| 5 | E02 results | `E02_CONTINUITY_ROUND4.md`; `results/E02_SUMMARY.json` | implementation (simulated) |
| 6 | Integration report | `INTEGRATION_ROUND4.md` | implementation |
| 7 | Seccomp report | `SECCOMP_ROUND4.md` | implementation |
| 8 | Updated cognitive architecture | `COGNITIVE_ARCHITECTURE_ROUND4.md` §1–2 | implementation |
| 9 | Originality investigation | `COGNITIVE_ARCHITECTURE_ROUND4.md` §3 (+ `ORIGINALITY_ROUND3.md`) | assessment |
| 10 | Sentinel threat model and architecture | `SENTINEL_ROUND4.md` §1–5, 7, 10–11 | strategy + mock results |
| 11 | Sentinel hardware feasibility | `SENTINEL_ROUND4.md` §6, 8–9 | strategy |
| 12 | Phoenix architecture | `PHOENIX_ROUND4.md` §1, 4–6 | strategy + prototype results |
| 13 | Vault design | `PHOENIX_ROUND4.md` §2 | strategy + prototype |
| 14 | Recovery Mode design | `PHOENIX_ROUND4.md` §3 | prototype |
| 15 | Evolution architecture | `EVOLUTION_ROUND4.md` §2 | strategy |
| 16 | Independent self-improvement evaluation methodology | `EVOLUTION_ROUND4.md` §3 | strategy |
| 17 | Project inventory | `HALFSPACE_UNIFICATION_ROUND4.md` §1–2 | verified from metadata only |
| 18 | Organisational structure | same, §3 | strategy |
| 19 | Halfspace Command concept | same, §4 | strategy |
| 20 | Roadmap | this packet, Part II | strategy |
| 21 | Resource and cost estimates | this packet, Part II | strategy |
| 22 | Blockers, risks and decisions | this packet, Part III | — |

All paths are under `docs/halfspace/` unless shown otherwise.

### Measured results in brief

**D10 Kernel v2 (held-out, 30 seeds, simulated models).**
- v2 passes **H1–H5 on all three model profiles**:
  - critical accuracy +0.16 to +0.27 vs model-on-every-event (CI excludes 0);
  - 0 constraint violations (v1: 0.6–1.1 per run);
  - misses about 18 fewer per run than v1;
  - "misled" 1.7 vs 6.3 (v1) vs 14.4 (A).
- **Failures:**
  - H6 fails on the weak profile (6.7% unneeded human contacts vs a 5% limit);
  - follow-up (0.63 vs 0.91) and routine (0.79 vs 0.97) accuracy regress vs v1.
- v1 is preserved: its E01 re-run has 0 metric differences.

**D11 E02 (simulated).**
- Part A, real kernel with a model swap: transferring kernel state gave **no measurable outcome benefit** (all CIs include 0, point estimates −0.5 to −1.5 points). It did **lower behavioural drift** (0.07–0.11 vs 0.08–0.16).
- **A v2 defect was found:** a self-reinforcing escalation loop on benign "recovered" readings. It explains much of the routine regression. It is documented and **not fixed**: v2 is frozen and its held-out set has been used.
- Part B, the abstract five-arm comparison, is assumption-driven. It is reported as such, and its "hybrid wins" result is called a tautology.

**D12 Read-only integration.**
- Opt-in and metadata only. It is one-way to an inbox outside the kernel's write root, and the kernel runs under the shadow guard.
- Assistant behaviour is identical with it on or off.
- Overhead: about 50 µs median per tool call.
- The first version dropped 56% of records under a burst. Fixed by batching: 0 dropped.
- The kernel's admission limit refusals are now counted, not silent.
- **Usefulness is not measured**: it needs real sessions.

**D13 Seccomp.**
- 146-instruction cBPF filter; fails closed; blocks AF_VSOCK (the WSL2 path to the Windows host).
- Overhead within noise on Linux. Windows/WSL not measured yet.
- The audit hook is reviewed separately and is explicitly **not** isolation.

**D14 Sentinel mock (8 adversarial dummy workers).**
- S1–S5 worked in about 50–75 ms against workers that ignore SIGTERM, fork, escape the process group or respawn.
- **Two limits were demonstrated:**
  - a same-account worker deleted the control files;
  - a worker that scrubbed its tracking marker escaped termination **while S4 reported success**.

  Conclusion: verification must use kernel-tracked containment (cgroups / Job Objects) under a separate account or on separate hardware.

**D15 Phoenix exercises (disposable directories).**
- 5 incidents recovered completely.
- 3 were correctly refused: bit-rot, an edited manifest, and a vault made with the wrong key carrying a planted file.
- Secrets were excluded from every vault.
- Repository-sized vault: create 0.12 s, verify 0.01 s, staged restore 0.03 s.

### Reproduce (Linux, repository root)

```
python3 -m pytest -q
python3 -m research.e01 --config e01_pilot_sim_v1   --out out/v1 --no-events
python3 -m research.e01 --config e01_v2_dev_sim     --out out/dev --no-events
python3 -m research.e01 --config e01_v2_heldout_sim --out out/heldout --no-events
python3 -m research.e02 --seeds 20 --draws 300
python3 -m research.phoenix_proto
python3 -m research.sentinel_mock
python3 scripts/bench_sandbox.py
python3 scripts/validate_windows.py --skip-tests --no-model   # 10 PASS / 0 FAIL / 4 SKIP in the container (not Windows validation)
```

---

## Part II — Strategic proposals (not built)

### Roadmap

*Direction update (2026-12-16):* Halfspace is moving to continuous, task-based development. The table below shows ordering and dependencies, not fixed rounds. Approved decisions become tasks with per-task approval by risk class, and "rounds" become periodic review checkpoints (see `HALFSPACE_UNIFICATION_ROUND4.md` §4).

| Round | Intelligence / Research | Safety (Sentinel / Phoenix) | Halfspace |
|---|---|---|---|
| **5** | Laptop: validation, E00, E01 (+ optional real-model v2), about 95 GPU-min. Kernel v2.1 escalation fix, evaluated on a **new** held-out set. E02b with long-lived state and two real models. | Windows Job-Object Sentinel agent in a test account (dummy workers). Phoenix tabletop exercise; a real-USB vault test. Credential register; **revoke the exposed API keys**. | CJ completes the per-project records; decide on read-only repo access. |
| **6** | D12 observer used for a week with CJ rating flagged items. First Evolution cycle by hand (human-authored candidate, independent evaluator). | PinPoint runs as a standard user, with the Sentinel service under admin. Monthly revocation drill. | Halfspace Command read-only dashboard prototype. |
| Later | Automated proposer, only after the evaluator custody is in place. | Dedicated host + controller + switch + PDU (purchase decision). | Division structure if the number of projects grows. |

### Resource and cost estimates

| Item | Cost | Note |
|---|---|---|
| Round 5 laptop work | 0 USD; about 95 GPU-minutes; about 2–3 h of CJ's supervised time; 4–15 GB of disk for models | within the approved budget |
| Kernel v2.1 + new held-out set + E02b design | 0 USD; CPU only | coordinator time |
| Spare USB drives ×2 for the vault | about 15–30 USD | R5-D7 |
| Hardware security keys ×2 (later) | about 50–120 USD | Sentinel phase |
| Dedicated Sentinel infrastructure (later) | about 700–2,000 USD | `SENTINEL_ROUND4.md` §8; not requested now |
| Paid services / cloud APIs | 0 | none used or proposed |

All prices are rough estimates; check current prices before buying anything. CJ is a minor, so purchases go through a parent or guardian.

---

## Part III — Blockers, risks and decisions

### Blockers

1. **Hardware results (D9, E00, E01)** need CJ at the laptop. Until then there is no model recommendation and no real-model evidence.
2. **Kernel v2.1** needs a new held-out set, because the current one has been used.
3. **Inventory details** for every project except PinPoint need CJ's notes or read-only repository access.

### Risks

| Risk | Severity | Mitigation |
|---|---|---|
| Simulated results over-read as real-model evidence | high | labelled everywhere; real-model runs are the next step |
| Same author wrote the kernel, scenarios and metrics | medium | held-out freeze; propose independently authored scenarios |
| Exposed Anthropic API keys from an earlier chat | **high until revoked** | CJ revokes them in the Anthropic console |
| Same-account controls give false assurance (shown in the mock) | high once anything acts for real | separate account / Job Objects before any non-shadow autonomy |
| v2 escalation loop in long runs | medium (shadow only) | v2.1 fix plus a new held-out evaluation |
| Overhead or reliability of the observer on Windows/OneDrive | low | measure in Round 5; off by default |
| Scope creep across many projects | medium | inventory first; no migrations without a per-project plan |

### Decisions requested

**The full decision packet** (the exact wording, options, recommendations, risks and implementation scope for each decision, plus an approval form) is in `ROUND5_DECISIONS.md`. **No Round 5 implementation starts until these are reviewed and approved.**

| ID | Decision | Recommendation |
|---|---|---|
| R5-D1 | Run the Round 5 laptop sessions (runbook), including the optional real-model v2 run if budget remains | yes |
| R5-D2 | Revoke the two previously pasted Anthropic API keys now | **yes, urgent** |
| R5-D3 | Build kernel v2.1 (escalation fix) evaluated on a newly generated, frozen held-out set | yes |
| R5-D4 | After the hardware runs, a one-week opt-in observer trial with CJ rating flagged items | yes, after D1 |
| R5-D5 | E02b: continuity with long-lived state and two real local models | yes, after D1 |
| R5-D6 | Create a separate Windows test account for the Sentinel Job-Object prototype (dummy workers only) | yes |
| R5-D7 | Two spare USB drives for a real-media Phoenix vault test; choose encryption (VeraCrypt or none) | CJ's choice |
| R5-D8 | Evolution evaluator custody: held-out sets and evaluator in a location the proposer cannot write | yes, before any automated proposer |
| R5-D9 | Grant read-only access to the other Halfspace repositories for the inventory, or have CJ fill in the template | CJ's choice |

**Kept unchanged, per the Round 4 final direction:**
- no unrestricted production autonomy;
- no unvalidated self-modification;
- no access beyond the approved development scope.

The kernel remains shadow-only. The assistant's consequential actions remain behind Gate 0 and CJ's approval.
