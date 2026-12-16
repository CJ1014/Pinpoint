# Halfspace progress log

Newest first. Short entries. Evidence lives in commits and the linked docs.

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
