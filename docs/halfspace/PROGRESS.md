# Halfspace progress log

Newest first. Short entries. Evidence lives in commits and the linked docs.

## 2026-12-17 (night)

**Merged (approved):**
- Command Center board (#4), after a final review that fixed 3 defects: archived prerequisites still counting, a cycle search that could exceed D1's parameter limit, a depth limit missing deep cycles. Plus a misleading audit row. 70 tests.
- Continuous-development documentation in Hyperspatial (#4), Stellar Engineering (#14), SOVEREIGN (#1) and THRESHOLD (#1).

Nothing deployed or migrated.

**Found:** Hyperspatial's `cargo-deny` is red on `main` because of new `serde_json` advisories and yanked `serde`. Fix PR #5 (57/57 tests pass) waits on CJ.

**One Shot:** identity confirmed; archive note pushed. The archive switch itself is refused through this environment, so it waits on CJ.

**MC Baseball revived:** builds cleanly; 106 unit tests and all 21 GameTests pass. Assessment and backlog in PR #2.

**Shared Minecraft research:** three NeoForge 1.21.1 projects share a platform; MC Baseball is on Forge 1.20.1. Recommended: a template plus selective copy-in, no shared runtime library (`MINECRAFT_SHARED_TECH.md`).

**Studio world v0:** hidden evolving truth, causes vs symptoms, consequences, unreliable sources, an independent ideal-observer judge, three baselines (`STUDIO_WORLD.md`). The first run exposed a flaw in the world itself (restarting healthy services cost nothing), fixed inside the world.

## 2026-12-17 (evening)

**Done:**
- Sealed a realistic-contradiction held-out set (`10bde48`).
- Trialled kernel v2.3 on development data only: contradictions 0.63 → 0.80, but routine and overall accuracy fell. **Not accepted; the sealed set was not spent.**
- Found the real limit: counting readings can't tell a recovery from a contradiction (`CONTRADICTIONS_V23.md`).
- Read-only activity digest prototype (`activity_digest/`); fixed a parsing bug found in its first run.
- Studio overview (`STUDIO_OVERVIEW.md`).
- Cognitive research plan (`COGNITIVE_RESEARCH.md`).

**Discovery:** a `tools/` folder would have shadowed PinPoint's `tools.py`, which the shadow guard's import block relies on. Caught before any code was written.

**Next:** ideal-observer labels, then the Studio Operations World experiment.

## 2026-12-17 (later)

**Done:**
- Board PR #4 extended: portfolio-wide projects, editing, filters, studio overview, cross-project dependencies, evidence with reported/tested/verified strength, history (67 tests). Still not merged or deployed.
- Documentation branches for Hyperspatial, Stellar Engineering and SOVEREIGN move them to continuous development (not merged).
- Organisational model (`ORGANIZATION.md`), read-only sync research (`BOARD_SYNC_RESEARCH.md`), inventory for the confirmed 14 repositories.
- Simulator: realistic contradictions. The disagreeing source varies, either value can disagree, the dissent is sometimes right, and a third reading reveals the truth. Older profiles are unchanged.

**Unfavourable results:**
- Under realistic contradictions, v2.2 handles contradictions at **0.63**, not the 0.84 measured on the biased scenarios.
- v2.1 spots the split (0.99) but fails to accept the resolution (0.55).
- I also caught and fixed a labelling bug in my own new generator before using it.

**THRESHOLD:** write access granted by CJ; documentation branch pushed (live backlog, milestone record kept as history, agent guides updated).

## 2026-12-17

**Done:**
- Opened the board pull request in Command Center (#4); not merged or deployed.
- Read-only access to the selected repositories, and a living inventory (`INVENTORY.md`). Hypermotion is part of Hyperspatial. ELSEWHERE has no repository. 11 unlisted repositories exist; which of them are Halfspace projects is for CJ to say. EverFest is public without a licence. No committed secrets were found.
- One-session laptop guide (`LAPTOP_SESSION.md`), with a real-model config that also covers kernel v2.1 and v2.2.

**Discovery (unfavourable, about the tests themselves):** the simulator's contradictions always come from the same named probe, which is always the wrong one. Any "learn which source to trust" method would score well here without being useful in reality. The generator gets fixed first; no source-learning work until then.

**Next:** realistic contradictions in the generator, then learning from past mistakes (source reliability against independent corroboration), the long-term continuity experiment, the observer rating tool and the Phoenix walkthrough.

## 2026-12-16 (evening)

**Done:** kernel v2.2 closes the routine-accuracy gap. On sealed held-out v4, the independent evaluator recommends ACCEPT: routine accuracy 0.90 → 0.99 (strong), overall accuracy 0.901 → 0.924, model calls 79 → 73, misled 1.5 → 0.4. Critical accuracy and violations unchanged. Cost: contradictory events 0.96 → 0.84 (`KERNEL_V22.md`).

**Next:** recover contradictory-event accuracy; weak-model escalation cost; the long-lived-state continuity experiment; observer rating tool; Phoenix tabletop script.

## 2026-12-16 (later)

**Done**
- **Sentinel on Windows:** prototype written. It uses Job Objects and kills processes by owner, so verification doesn't depend on a marker. The dummy workers try to break away, escape through WMI and tamper with control files. The control logic is tested; the Windows run is next, in CJ's test account.
- **Evolution:** independent evaluator built (sealed sets injected at run time, protected-path diff policy, its own statistics, reproducibility check). Its first scorecard **did not confirm** kernel v2.1's strong-profile contact reduction on a fresh random draw, so it recommends against claiming that improvement. Medium and weak profiles were confirmed.
- **Halfspace Command:** development board built inside Command Center, following its security model: sign-in, CSRF, rate limit, append-only audit with field names only, plain-text rendering. Waiting for a pull request.
- **Phoenix:** encrypted two-drive vault plan written.

**Discovery:** Halfspace-Command-Center is the studio's business app (clients, payments), not an empty repository. The board was built as a careful feature inside it, and agents have no access to it.

## 2026-12-16

**Completed**
- Moved to continuous development. Round/milestone docs are now historical records. R5-D1 to R5-D9 became backlog tasks (`BACKLOG.md`).
- **T-03:** held-out v3 frozen before any code change (`ba965b0`).
- **T-02:** kernel policy v2.1 built, frozen (`286e828`) and evaluated once on held-out v3. **All pre-registered criteria pass on all three model profiles** (`KERNEL_V21.md`).

**Measured improvements (held-out v3, simulated models, strong profile; v2 → v2.1)**

| Metric | v2 | v2.1 |
|---|---|---|
| Accuracy | 0.878 | 0.907 |
| Follow-up accuracy | 0.62 | 1.00 |
| Routine accuracy | 0.84 | 0.88 |
| Unneeded contacts with CJ | 4.6 | 3.5 |
| Model calls | 96.9 | 89.1 |

- Critical accuracy unchanged; 0 constraint violations.
- On the weak profile, unneeded contacts with CJ fell from 10.5 to 7.9.

**Discoveries**
- A kernel exception used to become a silent "no action" in the test harness. It is now counted, and a test fails on any.
- A confident reading that follows a low-confidence one was being treated as a contradiction. This explained v2's poor follow-up accuracy.

**Now developing:** T-22, the routine-accuracy gap vs v1 (0.88 vs 0.98).

**Next:**
- T-06: E02b continuity design.
- T-08: observer rating tool.
- T-10: Windows Sentinel prototype code.
- T-12: Phoenix tabletop script.
- T-15: evaluator runner.

**Blockers:** hardware evidence waits on the laptop runs (T-04).

**Needs CJ:** see "Needs CJ" in `BACKLOG.md`. The urgent item is T-01, revoking the exposed API keys.
