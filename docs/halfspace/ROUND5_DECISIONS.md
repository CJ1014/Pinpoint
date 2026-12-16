# Round 5 decision packet: R5-D1 to R5-D9

> **Historical record (2026-12-16).** Round-based development is retired. These decisions now live as tasks in `BACKLOG.md`. This document is kept unchanged below as evidence.

From: Claude (operations and development coordinator) · For review by: CJ (Founder and Studio Head) and ChatGPT (Design & Strategy Partner)
Basis: `HALFSPACE_PACKET_ROUND5.md` (commit `791b729`) and the Round 4 reports it indexes.

> **Status: awaiting review. No Round 5 implementation has started.** Nothing in this document is carried out until the decision it belongs to is approved. Each decision can be approved, modified or rejected on its own. Where one depends on another, that is stated.

**How to read each entry**
- **Wording:** the decision exactly as it appears in the Round 5 packet.
- **Context:** why it is being asked.
- **Options:** what can be chosen. The recommended option is marked ★.
- **Risks:** of the recommended option and of not doing it.
- **Implementation scope if approved:** what would be done, what would not, the cost, and when it counts as done.

Because Halfspace is moving to continuous, task-based development, each approved decision becomes **one or more tasks** in the task flow (see `HALFSPACE_UNIFICATION_ROUND4.md` §4), not a block of work held for the next round. Task IDs are suggested under each decision.

---

## Summary

| ID | Wording (exact) | Recommendation | Depends on | Who acts |
|---|---|---|---|---|
| R5-D1 | Run the Round 5 laptop sessions (runbook), including the optional real-model v2 run if budget remains | Approve (A) | — | CJ at the laptop; Claude analyses |
| R5-D2 | Revoke the two previously pasted Anthropic API keys now | **Approve, urgent** (A) | — | CJ only |
| R5-D3 | Build kernel v2.1 (escalation fix) evaluated on a newly generated, frozen held-out set | Approve (A) | — (better after D1) | Claude |
| R5-D4 | After the hardware runs, a one-week opt-in observer trial with CJ rating flagged items | Approve, scheduled after D1 (A) | D1 | CJ + Claude |
| R5-D5 | E02b: continuity with long-lived state and two real local models | Approve, after D1 (B: design now, run after D1) | D1 | Claude; CJ runs the GPU part |
| R5-D6 | Create a separate Windows test account for the Sentinel Job-Object prototype (dummy workers only) | Approve (A) | — | CJ creates the account; Claude writes the code |
| R5-D7 | Two spare USB drives for a real-media Phoenix vault test; choose encryption (VeraCrypt or none) | CJ's choice; suggested: tabletop now, media later (C) | — | CJ (purchase via parent/guardian) |
| R5-D8 | Evolution evaluator custody: held-out sets and evaluator in a location the proposer cannot write | Approve (A) | — | CJ creates the location; Claude sets it up |
| R5-D9 | Grant read-only access to the other Halfspace repositories for the inventory, or have CJ fill in the template | CJ's choice; suggested: read-only metadata + README pass (B) | — | CJ |

---

## R5-D1 — Laptop validation and real-model experiments

**Wording:** Run the Round 5 laptop sessions (runbook), including the optional real-model v2 run if budget remains.

**Context.** Every intelligence result so far uses simulated models. No hardware result exists. D9 approved about 95 GPU-minutes in two supervised sessions. The runbook is `WINDOWS_RUNBOOK_ROUND4.md`.

**Options**

| Option | Content | GPU budget |
|---|---|---|
| ★ A | Full runbook: Session 1 (tests, validation script, E00 benchmark) + Session 2 (E01 v1; then E01 v2 on real-model held-out data *only if* ≤ 30 min were used) | ≤ 95 min total |
| B | As A, without the optional v2 run | ≤ 95 min (less likely to be used in full) |
| C | Validation script only (no GPU) | 0 |
| D | Defer | 0 |

**Recommendation: A.** The optional v2 run gives the first real-model evidence about kernel v2, using a config that is already pre-registered (`e01_ollama_v2.json`, hash `de10ecf7c6da6583`). It stays inside the approved budget because the runbook caps it.

**Risks**
- Laptop heat: mitigated by the 83 °C automatic stop and supervision.
- Disk use for models: 4–15 GB.
- OneDrive syncing output files: harmless; pausing sync is optional.
- The WSL sandbox setup (runbook 1.2) is a system change. It is optional and reversible (`wsl --unregister PinPointSandbox`).
- *Not doing it:* the project stays on simulated evidence, and no model choice can be made.

**Implementation scope if approved**
- **CJ:** the runbook steps. Claude does nothing on the laptop.
- **Claude:** analyse the returned files; write `HARDWARE_RESULTS_ROUND5.md` with raw numbers, eligibility per model, E01 criteria outcomes and a comparison with the simulated results; flag any failing validation check as a task.
- **Not in scope:** model fine-tuning, resumed training, Hugging Face downloads, anything beyond the stated budget.
- **Done when:** the validation JSON, E00 summary and E01 summary(ies) are received and reported, including partial runs reported as partial.
- **Tasks:** T-D1a validation, T-D1b E00, T-D1c E01 v1, T-D1d E01 v2 (optional), T-D1e analysis.

---

## R5-D2 — Revoke the exposed API keys

**Wording:** Revoke the two previously pasted Anthropic API keys now.

**Context.** Two Anthropic API keys were pasted in plain text in an earlier conversation. Anything shared in a chat should be treated as exposed. They have not been repeated or stored anywhere in this work.

**Options**

| Option | Content |
|---|---|
| ★ A | Revoke both keys in the Anthropic Console now; create new keys only if and when a task needs one, and never paste them into a chat |
| B | Revoke later |
| C | Keep using them |

**Recommendation: A, urgent.** Revocation takes about a minute and costs nothing.

**Risks**
- *Of A:* anything currently using those keys stops working until given a new key. Nothing in PinPoint's approved scope needs them.
- *Of B or C:* anyone who saw the keys can run up charges or use the account.

**Implementation scope if approved**
- **CJ only:** Anthropic Console → API Keys → revoke both. Claude cannot and will not do this.
- **Claude, afterwards:** add a "credential register" entry (issuer, scope, how to revoke) as part of the Sentinel S2 strategy, holding no key values.
- **Done when:** CJ confirms both keys are revoked.
- **Tasks:** T-D2a (CJ).

---

## R5-D3 — Kernel v2.1

**Wording:** Build kernel v2.1 (escalation fix) evaluated on a newly generated, frozen held-out set.

**Context.** E02 found a defect in frozen v2: benign readings that are a return to normal are treated as "the model dismissed a surprise". The model is marked unreliable, and the resulting "ask CJ" decisions are recorded as "action needed". This forms a self-reinforcing loop. It explains much of the routine regression (0.79 vs 0.97) and part of the excess human contacts (H6). The v2 held-out set has been used once, so a fix cannot honestly be evaluated on it.

**Options**

| Option | Content |
|---|---|
| ★ A | v2.1 with three targeted fixes. The new held-out set is generated with a new seed family **and frozen in a commit before any v2.1 code**. Run once. Compare v2.1, v2, v1 and the baselines. |
| B | As A, plus the new held-out scenarios written by an independent author (CJ, or a separate agent with no access to the kernel code) |
| C | Fix and re-run on the old held-out set (**not recommended**: it would tune on held-out data) |
| D | Leave v2 as is |

**Recommendation: A**, with B's independent scenarios added later as a separate task if CJ wants. B would be stronger but needs another author's time.

**Risks**
- *Of A:* the fixes may reduce some of v2's gains (for example misled-event handling), and that will be reported. The same author still writes system and tests (known weakness).
- *Of D:* the kernel keeps a known defect that gets worse over long runs. It is shadow-only, so there is no real-world effect.

**Implementation scope if approved**
1. Commit a new held-out profile (different novel types, outages, constraint timing, mislead targets) and its frozen config, *before* any kernel change.
2. Fixes, all on the dev set only:
   - count "model dismissed a surprise" only for deviations *away from* an expectation;
   - do not record ASK_CJ as evidence that action was needed;
   - let model-rejection counts decay over time.
3. Unit tests for each fix; full suite passes; v1 and v2 results reproduce unchanged.
4. Freeze v2.1 in a commit, run held-out once, and report all criteria including failures.
5. Re-run E02 Part A to check whether a fresh kernel still beats a long-running one.

- **Not in scope:** new arbitration modes, real-model runs (those belong to D1/D5), any change to the shadow-only status.
- **Cost:** CPU only.
- **Done when:** report `KERNEL_V21_ROUND5.md` with commit refs for freeze points and results.
- **Tasks:** T-D3a held-out v3 freeze, T-D3b fixes + tests, T-D3c freeze + run + report.

---

## R5-D4 — One-week observer trial

**Wording:** After the hardware runs, a one-week opt-in observer trial with CJ rating flagged items.

**Context.** The read-only observer (D12) is built and tested, but its usefulness is unmeasured. That can only be measured on real use.

**Options**

| Option | Content |
|---|---|
| ★ A | After D1: CJ turns the observer on for 7 days of normal PinPoint use; the kernel runs with the local model chosen in D1; CJ rates each flagged item (useful / noise / wrong) |
| B | Shorter (2–3 days) trial |
| C | Trial without a local model (flags only failures; much less informative) |
| D | No trial |

**Recommendation: A**, starting only after D1 has identified an eligible local model.

**Risks**
- **Privacy:** metadata only (tool names, parameter names, outcome class, lengths). No message text, parameter values or result text. Records stay on the laptop.
- **Overhead:** about 50 µs per tool call; the kernel run uses GPU when it reasons, so it is run by CJ, not left running.
- **Burden:** rating takes time; capped at 50 items.
- *Not doing it:* D12 stays unevaluated.

**Implementation scope if approved**
- **Claude:** a rating sheet generator (`python -m pinpoint.kernel observe-report --rate`) that writes flagged items to a CSV for CJ to fill in; analysis script; report.
- **CJ:** `observer on`, normal use, run `observe` daily or at the end, rate items, `observer off`.
- **Not in scope:** any channel from the kernel back to the assistant; content collection; leaving the observer on after the trial.
- **Done when:** a report with precision (useful / total flagged), noise rate and overhead from real use.
- **Tasks:** T-D4a rating tool, T-D4b trial (CJ), T-D4c analysis.

---

## R5-D5 — E02b, continuity with real models

**Wording:** E02b: continuity with long-lived state and two real local models.

**Context.** E02 Part A found no measurable benefit from transferring state across a model swap. The scenario domain had almost no long-lived state: constraints were re-stated with every event and facts refreshed quickly. So the test could not show a benefit even if one exists.

**Options**

| Option | Content |
|---|---|
| A | Design and run now with simulated models only |
| ★ B | Design the long-lived-state scenarios now (CPU) and pre-register them; run the real-model part after D1, within a separately approved GPU budget |
| C | Drop continuity research for now |

**Recommendation: B.** The design is cheap and pre-registering avoids tuning. The real-model run needs two eligible models from E00 and its own budget approval.

**Risks**
- Real-model runs cost GPU time: proposed ≤ 40 min, to be approved separately when requested.
- The result may again be null. That is still worth knowing.
- No originality claim is made either way.

**Implementation scope if approved**
- New scenario family: multi-session objectives, constraints stated once and *not* repeated, strategies whose value appears only later, planted wrong conclusions.
- The five arms from Round 4, implemented on the real kernel where possible; criteria pre-registered in a frozen config.
- Simulated run first; the real-model run is only requested after D1.
- **Not in scope:** any claim of identity or consciousness; GPU use without a separate approval.
- **Done when:** a pre-registered design plus simulated results, then real-model results if approved.
- **Tasks:** T-D5a design + freeze, T-D5b simulated run, T-D5c real-model run (separate approval).

---

## R5-D6 — Windows test account for the Sentinel prototype

**Wording:** Create a separate Windows test account for the Sentinel Job-Object prototype (dummy workers only).

**Context.** The Linux mock showed that same-account controls can be defeated: control files were deleted, and a process escaped while termination was reported as verified. Real emergency control needs containment that the OS tracks (Windows Job Objects) and a different account. Running PinPoint itself as a standard user is a later step (Round 6).

**Options**

| Option | Content |
|---|---|
| ★ A | CJ creates a local standard (non-admin) account, e.g. `pp-sentinel-test`. The prototype runs dummy workers in that account, contained by a Job Object, controlled from CJ's account. |
| B | Prototype in CJ's own account only (simpler, but repeats the same-account weakness the mock already demonstrated) |
| C | Defer Sentinel work |

**Recommendation: A.**

**Risks**
- Creating a local account is a system change, but small and reversible (Settings → Accounts → Other users → Remove).
- A family-managed Microsoft account setup may need a parent or guardian to allow account creation.
- Only dummy workers are used; PinPoint itself is not touched.
- There must be no capability that could lock CJ out: the prototype never changes CJ's account, passwords or admin rights (Sentinel principle P6).

**Implementation scope if approved**
- **Claude** writes, and **CJ** runs:
  - a stdlib-only Windows prototype for S1 suspend, S4 terminate via Job Object with breakaway disabled, and S5 quarantine lock;
  - the Linux fault-injection workers ported to Windows (ignore termination, spawn children, try to break away, delete control files);
  - verification by Job-Object accounting, not markers.
- Runbook with exact PowerShell steps, expected output, troubleshooting and undo.
- **Not in scope:** S2 real credential revocation, S3 firewall changes, power control, running PinPoint under the test account, anything persistent (no services, no startup entries).
- **Done when:** a fault-injection table on Windows, with every escape attempt either contained or reported as a failure.
- **Tasks:** T-D6a account (CJ), T-D6b prototype + tests, T-D6c Windows run (CJ), T-D6d report.

---

## R5-D7 — Real-media Phoenix vault test

**Wording:** Two spare USB drives for a real-media Phoenix vault test; choose encryption (VeraCrypt or none).

**Context.** The Phoenix prototype was tested only in temporary directories on Linux. A real test needs removable media that is disconnected after use ("a connected drive is not offline"). Windows 11 Home cannot *create* BitLocker To Go drives, so the encryption choices are VeraCrypt (free, open source, needs installing) or none.

**Options**

| Option | Content | Cost |
|---|---|---|
| A | Buy 2 USB drives; vault test with VeraCrypt encryption | ~15–30 USD; VeraCrypt install |
| B | Buy 2 USB drives; vault test without encryption (no secrets are in the vault by design) | ~15–30 USD |
| ★ C | Now: tabletop exercise only (a walkthrough with CJ, no destructive steps, no purchase). Later: A or B. | 0 now |
| D | Use a drive CJ already owns, if it is spare and empty | 0 |

**Recommendation: C**, then D or B. The vault excludes secrets by design, so encryption mainly protects code and kernel notes if a drive is lost. That matters less than proving the procedure works. Purchases go through a parent or guardian.

**Risks**
- A real-media test means plugging a drive into CJ's laptop. The test **only writes to the USB drive and to a new staging folder**; it never restores over the real PinPoint folder (D15: no destructive recovery testing on CJ's computer).
- VeraCrypt is a system-level install (driver), so it is CJ's decision.
- The offline key must be kept safe: losing it means vaults can no longer be authenticated.

**Implementation scope if approved (C)**
- **Claude:** a tabletop script covering a damaged install, a suspected host compromise and a lost key, with questions and the expected answers from `PHOENIX_ROUND4.md`.
- **CJ:** a 30–45 minute walkthrough.
- **Then, on media (later):** create vault → disconnect → reconnect → verify → staged restore into a new folder → compare; measure times.
- **Not in scope:** restoring over live files, OS reinstall, touching other drives.
- **Done when:** a tabletop record exists (and later, measured media results).
- **Tasks:** T-D7a tabletop, T-D7b media test (later).

---

## R5-D8 — Evolution evaluator custody

**Wording:** Evolution evaluator custody: held-out sets and evaluator in a location the proposer cannot write.

**Context.** D16 requires that the experimental system never be the sole judge. Today the held-out sets and evaluation code live in the same repository and branch that the coordinating agent writes to. Independence is only procedural: freeze, run once, report everything.

**Options**

| Option | Content |
|---|---|
| ★ A | A new **private** repository owned by CJ, e.g. `CJ1014/pinpoint-eval`, holding sealed held-out sets, frozen criteria and the evaluator runner. The coordinating agent gets **no write access**. CJ adds sets, or approves additions by reviewing them. |
| B | A protected branch in the PinPoint repository (GitHub branch protection: changes only by CJ's review) |
| C | Keep the procedural freeze only |

**Recommendation: A.** It is the clearest technical separation, free on GitHub, and reversible.

**Risks**
- Overhead: CJ must handle additions to the evaluation repository.
- If CJ grants the agent write access for convenience, the separation is lost.
- A private repository read by an agent can still leak held-out content into proposals, so the proposer runs without read access too; the evaluator runs separately.
- *Of C:* the "never the sole judge" requirement rests on trust alone.

**Implementation scope if approved**
- **CJ:** create the repository, with no write access for agents.
- **Claude:** a proposal (as a patch file for CJ to apply, or via a pull request CJ merges) containing the evaluator runner (sandboxed build, test suite, held-out run, resources, reproducibility, diff-policy check) and a scorecard format.
- **Not in scope:** any automated proposer; any automatic merge; moving existing E01 results.
- **Done when:** the repository exists, the evaluator scores one hand-written candidate (for example the v2.1 from D3), and the scorecard is reported.
- **Tasks:** T-D8a repository (CJ), T-D8b evaluator proposal, T-D8c first scored candidate.

---

## R5-D9 — Information for the rest of the inventory

**Wording:** Grant read-only access to the other Halfspace repositories for the inventory, or have CJ fill in the template.

**Context.**
- Repository metadata now shows 20 repositories, including **Wildlines** and **SOVEREIGN** (both private, both pushed 2026-12-15).
- Seven projects on CJ's list have no repository: Hypermotion, ELSEWHERE, Alexandria, Soma, Oneiric, Synapse and Phoenix + Lifeline.
- Purpose, status, architecture and licence are unknown for everything except PinPoint.

**Options**

| Option | Content |
|---|---|
| A | Read-only access to all Halfspace repositories; full inventory records |
| ★ B | Read-only access to a **list CJ chooses**, limited to README, licence, top-level file listing and recent commit messages; no code-level review |
| C | CJ fills in the per-project template (`HALFSPACE_UNIFICATION_ROUND4.md` §5) himself |
| D | Keep metadata only |

**Recommendation: B, or C** if CJ prefers that no agent reads the other projects. B gives accurate records with little exposure. C keeps the other projects completely private.

**Risks**
- Read access lets the agent see private code and any secrets committed in those repositories. Anything secret found would be reported by *location only*, never copied.
- Access grants mint credentials and widen this session's scope. That needs CJ's explicit approval, repository by repository.
- *Of D:* the inventory, organisational structure and Halfspace Command stay largely hypothetical.

**Implementation scope if approved (B)**
- Attach only the approved repositories, read-only. Fill in the template for each. Flag (not fix) issues such as a missing licence or committed secrets.
- **Not in scope:** any write, rename, transfer, licence change, migration, issue creation or code change in any other repository.
- **Done when:** an updated inventory with a source noted for every field.
- **Tasks:** T-D9a CJ chooses repositories, T-D9b read-only pass, T-D9c inventory update.

---

## Approval form

CJ or ChatGPT can reply with one line per decision, for example:

```
R5-D1: approve A
R5-D2: approve A (done / will do today)
R5-D3: approve A
R5-D4: approve A (after D1)
R5-D5: approve B (GPU part to be requested separately)
R5-D6: approve A / reject
R5-D7: approve C
R5-D8: approve A / B
R5-D9: approve B for: <list repositories> / C
```

Anything not approved stays unimplemented. Approved items enter the task flow in this order:
1. D2 (CJ, immediate);
2. D1 (CJ, laptop), alongside D3 and D5-design (Claude, CPU);
3. D8, D6, D9 as CJ sets them up;
4. D4 and D5-real after D1's results.
