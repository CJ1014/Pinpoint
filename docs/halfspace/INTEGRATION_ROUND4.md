# Read-only assistant integration (Round 4, D12)

*Implementation report.* What exists: a one-way, opt-in observation channel from the running assistant to a shadow-guarded kernel process. What does not exist: any path from the kernel back to the assistant.

| Item | Ref |
|---|---|
| Assistant side | `pinpoint/kernel_bridge.py` (stdlib + `pinpoint.paths` only; deliberately **outside** the `pinpoint.kernel` package, so the assistant never imports kernel code) |
| Hook points | `pinpoint/integration.py`: `record_action` (every tool call, already called by `tools.dispatch`), `handle_user_text`, `status_report` |
| Kernel side | `pinpoint/kernel/observe.py`; CLI `python -m pinpoint.kernel observe` |
| Switch | `python -m pinpoint.kernel observer on|off|status` |
| Tests | `tests/test_kernel_bridge.py` (9 tests) plus the existing `tests/test_kernel_shadow.py` |

## Data flow

```
assistant process                         |  kernel process (shadow guard installed first)
------------------------------------------+-------------------------------------------------
tools.dispatch -> integration.record_action|
   -> kernel_bridge.observe_tool_call      |
      (metadata, non-blocking queue)       |
   -> daemon thread appends to             |
      <home>/kernel_inbox/observations.jsonl  ---read-only--->  observe.read_new
                                           |                       -> v2 kernel (shadow)
<home>/config/kernel_observer.json  (switch)|                       -> proposals, comparisons
                                           |                    writes ONLY <home>/kernel/
          (no channel back)                |
```

## Enforcement: what each D12 restriction rests on

| Restriction | Mechanism | Test |
|---|---|---|
| Cannot replace the agent loop | The bridge only enqueues. Its public functions return `None` and swallow errors. `integration.*` return values are identical with the observer on or off. | `test_no_return_channel_static` (AST), `test_assistant_behaviour_identical_on_and_off` |
| Cannot execute consequential actions | The kernel's only executor is `ShadowExecutor`. The guard blocks importing `tools`, the executor, messaging and the sandbox, and blocks process spawning and network access except the local model endpoint. | `test_kernel_process_cannot_touch_switch_inbox_permissions_or_tools`, `test_kernel_shadow.py` |
| Cannot modify production behaviour | The guard's only write root is `<home>/kernel/`. The bridge is not added to the model prompt. | same subprocess test |
| Cannot expand its own permissions | `permissions.json`, the switch and the inbox are all outside the write root, so writes are blocked. | same |
| Cannot silently activate monitoring | Off by default. Only CJ's CLI writes the switch, which lives outside the kernel's root. Status appears in `integration.status_report()` and `observer status`. | `test_off_by_default_records_nothing`, `test_switch_lives_outside_kernel_write_root` |
| Cannot auto-deploy | No code path writes outside `<home>/kernel/`. The kernel has no deploy function. | guard tests |
| Metadata only | Records hold the tool name, parameter *names*, outcome class (ok/error/blocked/denied) and result length. User text is recorded as length only. | `test_metadata_only` (secret markers absent from the inbox) |

**Limit.** The guard is an in-process audit hook. It protects against *our own code* doing the wrong thing; it is not OS isolation (see `SECCOMP_ROUND4.md` §6). The kernel never runs model-generated code. If stronger isolation is wanted, the kernel process could run under the Gate 0B sandbox with the inbox mounted read-only. Not done; proposed for Round 5.

## Measurements (this container: 4 vCPU, Linux 6.18)

Synthetic session of 3000 tool calls through `integration.record_action`, with and without the observer:

| | Median | p99 |
|---|---|---|
| `record_action`, observer off | 383 µs | 707 µs |
| `record_action`, observer on | 435 µs | 935 µs |
| Bridge alone, off (switch check cached) | 0.2 µs/call | |
| Bridge alone, on | 2.4 µs/call | |

The added overhead is about 50 µs median, mainly queue and thread scheduling. `record_action` already spends about 380 µs on the audit log.

**Reliability**
- **First version dropped 56%** of records under a burst of 3000 calls in about 1 s, because the writer opened the file once per record. It was fixed by batching. After the fix: 3000/3000 written, 0 dropped, 0 errors.
- The kernel processed records at 0.12 ms each.
- **The kernel's own admission limit (600 events/min) refused 2400 of 3000** burst records. They are now counted (`not_admitted`) instead of disappearing silently. Real sessions make tool calls seconds apart, so the limit is kept as a resource protection.
- A second `observe` run re-reads nothing (offset kept in `<home>/kernel/`). Partial last lines are left for the next run. If CJ replaces the inbox, reading starts again from the beginning.

**Usefulness: not measured.** It needs real sessions on CJ's laptop with a local model available to the kernel. In this container there is no model, so tool failures go to ASK_CJ proposals and successes to NO_ACTION, and proposal-vs-next-tool agreement was 0/600. `observe` prints a "flagged for CJ review" list. Proposed measure: CJ rates each flagged item as useful, noise or wrong over a week of normal use, observer on, with a local model (decision R5-D4).

## How CJ uses it (Windows, PowerShell, from the repo folder)

```
python -m pinpoint.kernel observer status     # expect: Kernel observer: OFF ...
python -m pinpoint.kernel observer on         # opt in
#   ... use PinPoint normally ...
python -m pinpoint.kernel observe             # process what was recorded (add --ollama MODEL for reasoning)
python -m pinpoint.kernel observer off        # opt out; delete kernel_inbox\ to remove records
```

System changes: two new folders under the PinPoint home (`config\` for the switch, `kernel_inbox\` for records) plus the existing `kernel\` state folder. Nothing is installed or registered with Windows.
