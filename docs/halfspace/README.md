# Halfspace development docs

Halfspace now works continuously. There are no rounds and no milestone gates.

| Live documents | Purpose |
|---|---|
| `BACKLOG.md` | the prioritised task list: what is ready, active, blocked or needs CJ |
| `PROGRESS.md` | short, dated progress notes (newest first) |

The remaining files are **historical records**:
- `*_ROUND1` to `*_ROUND5`;
- `HALFSPACE_PACKET_*`;
- `ROUND5_DECISIONS.md`;
- `E00_E01_INSTRUCTIONS.md`, `E01_PILOT_SIM_RESULTS.md`.

They are kept unchanged as the technical history and research evidence. They are not active gates. Where a historical document describes a live system (for example `SENTINEL_ROUND4.md`, `PHOENIX_ROUND4.md`, `SECCOMP_ROUND4.md`, `WINDOWS_RUNBOOK_ROUND4.md`), it remains the current reference until a task replaces it.

The R5-D1 to R5-D9 decisions have been turned into backlog tasks T-01 to T-19.

Standing boundaries, unchanged:
- the kernel is shadow-only;
- generated code runs only in the sandbox;
- no automatic deployment or self-modification;
- consequential infrastructure changes, spending, GPU budget and access to other accounts or repositories need CJ's approval for that task.
