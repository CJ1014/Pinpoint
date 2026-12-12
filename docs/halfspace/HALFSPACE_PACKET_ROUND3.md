# HALFSPACE PACKET — PinPoint — Round 3 — Intelligence Kernel, Isolation & Selective Cognition

From: Claude (engineering), for CJ (Studio Head) and the Design & Strategy Partner
Branch: `claude/self-thinking-ai-Y1dqA`
Round 3 commits:

| Commit | Contents |
|---|---|
| `af15b58` | Gate 0B sandbox, Windows paths, validation script |
| `0bf8f26` | D8 egress |
| `78a93a9` | Gate 2A kernel |
| `68c003c` | screen awareness and kernel lint |
| `02e1c58` | Gate 3A harness, E00, E01 |
| the commit adding this file | Round 3 documents |

Test suite at the head of this round (cloud container, Linux, Python 3.13):
**927 passed, 1 skipped.** The skip is `test_llm`, which needs a trained checkpoint.

## Status legend (used throughout)

| Label | Meaning |
|---|---|
| **IMPLEMENTED** | code is in the branch |
| **TESTED** | automated tests pass in the cloud container (Linux) |
| **VALIDATED-HW** | measured on CJ's laptop. **Nothing in this round is VALIDATED-HW** |
| **PROPOSED** | a design or a plan, not built |
| **HYPOTHESIS** | a falsifiable claim, not yet tested with a real model |
| **LIMITATION** | a known gap |

---

## 1. Isolation report — IMPLEMENTED, TESTED; not VALIDATED-HW
Full report: `ISOLATION_ROUND3.md`.

- All generated-code execution (`run_python`, `run_shell`, `run_tests`, the verification runner,
  `CommandWatcher`) runs in a bubblewrap jail:
  - namespaces: user, pid, net, ipc, uts and cgroup
  - `--disable-userns`, `--cap-drop ALL`
  - read-only system directories, size-capped tmpfs workspaces
  - rlimits, a wall timeout, die-with-parent, a cleared environment
  - an unprivileged uid even if PinPoint runs as root
  - validated tar transfer in and out, protected control files
- `run_gui` is disabled.
- **There is no host fallback.** Without a sandbox backend that passes the probe, execution refuses.
- Source:
  - `pinpoint/sandbox/__init__.py`, `runner.py`, `bootstrap.py`
  - `tools.py: _sandboxed`
  - `pinpoint/monitoring/watchers.py: CommandWatcher.probe`

## 2. Sandbox adversarial results and limitations — TESTED

- Command: `python -m pytest tests/test_sandbox.py tests/test_sandbox_tools.py -q`. 45 + 16
  tests, all pass.
- Attacks covered (each blocked):
  - host secrets, environment and home directory
  - control files
  - writes to system directories, persistence, disk fill
  - internet, host loopback, abstract unix sockets
  - daemons, infinite loops, fork bombs, memory exhaustion, outliving the runner, stdout flood
  - nested user namespaces, mount, capabilities, root
  - host processes, result-channel forgery, TIOCSTI, symlink outputs, hostile tar members
- Mutation check: removing `--unshare-all`, `--remount-ro`, `--die-with-parent` or the
  no-dump call each makes a test fail. Removing `kill(-1)` does not, because it is defence in
  depth.
- **LIMITATION:**
  - no seccomp
  - one shared WSL2 kernel across distros
  - `/proc` system information is visible
  - no third-party packages inside the jail
  - `pip_install` stays on the host behind approval
  - **passing tests is not complete security**

## 3. Windows instructions and results — instructions IMPLEMENTED; results: **none yet**

- `WINDOWS_SANDBOX_SETUP.md`: `scripts/setup_wsl_sandbox.ps1` creates the dedicated
  `PinPointSandbox` distro with automount and interop off. Undo with `wsl --unregister PinPointSandbox`.
- `WINDOWS_VALIDATION.md`: `python scripts\validate_windows.py` writes a JSON report.
- **No Windows validation has occurred.** On Linux the script gives 5 PASS, 0 FAIL, 4 SKIP. That
  is not Windows validation.

## 4. Kernel report — IMPLEMENTED, TESTED, shadow only
Full report: `KERNEL_IMPLEMENTATION_ROUND3.md`.

- K01–K10 are in `pinpoint/kernel/` (14 files, 2,214 lines), with 48 + 9 tests.
- The existing assistant does not import it and is unchanged.
- Demo: `python -m pinpoint.kernel demo`. Per-cycle latency p50 is 0.31 ms. The event chain
  verifies intact.

## 5. Updated diagrams

In `KERNEL_IMPLEMENTATION_ROUND3.md` §2: the cycle as implemented, and the kernel's position
relative to the existing assistant and the research harness.

## 6. Reuse / migration inventory

`KERNEL_IMPLEMENTATION_ROUND3.md` §3 records every decision:

| Decision | Modules |
|---|---|
| reused unchanged | e-stop, `classify`, `_red_reason`, `registry.get`, `paths` |
| adapted | monitoring events |
| concepts carried over | epistemics |
| not reused | orchestrator/planner (they mix planning with execution) |
| not reused yet | memory (importer proposed) |
| not wired | `pinpoint/llm` |
| blocked | tools, agent, main, executor, communication, sandbox, watchers |

## 7. Shadow enforcement evidence — TESTED

Three independent layers (construction, import blocks, PEP 578 audit hook), each tested in a
subprocess: `tests/test_kernel_shadow.py`, 9 tests, including a full kernel cycle under the guard.

**LIMITATION:** an audit hook guards against our own code, not against hostile native code.

## 8. Screen awareness and privacy assessment — IMPLEMENTED (prototype), TESTED; not VALIDATED-HW
Full assessment: `SCREEN_AWARENESS_PRIVACY.md`.

- **Off by default.** Turning it on needs a typed code. Pixels need a separate opt-in.
- The agent cannot grant consent: the consent file is a protected path.
- Indicator with Pause/Stop. Revocation takes effect before the next sample.
- Password, payment, private-browsing and messaging windows are withheld.
- Local only. No images on disk.
- Cloud processing cannot be enabled.
- Screenshot tools now need Gate 0 approval. 25 tests.
- **LIMITATION:**
  - names in window titles are not redacted
  - the Win32 window query and the Tk indicator have never run on Windows

## 9. Harness docs — IMPLEMENTED, TESTED

`RESEARCH_HARNESS.md`. `research/` covers:
- seeded labelled scenarios covering every Round 2 scenario type
- arms A–E with one shared model answer per event
- pre-registered criteria, paired bootstrap (10k resamples)
- checkpoint/resume, PAUSE/STOP, budget and thermal guard
- JSONL export with config hash and git commit
- versioned configs

It is independent of production (tested). 15 + 5 tests.

## 10. E00 — instructions only (no measurements)

- `E00_E01_INSTRUCTIONS.md`.
- Command:
  `python -m research.e00_bench --models <3 models> --budget-minutes 45 --gpu-probe`
- Measures load, VRAM/RAM split, TTFT, tokens/s, JSON validity, tool choice, reasoning,
  context, the E01 decision task, determinism and throttling.
- Tested against a fake Ollama server.
- **No model recommendation is made:** there are no measurements from the target hardware.

## 11. E01 pilot results — TESTED (simulated model only)
Full results: `E01_PILOT_SIM_RESULTS.md`.

- Command: `python3 -m research.e01 --config e01_pilot_sim_v1`
- Commit `02e1c58`, config hash `daeae262145eb090`.
- 3 simulated model profiles × 5 arms × 20 seeds × 200 events. 9.9 s on CPU.
- **Harness validation, not evidence.**

| Criterion (pre-registered) | strong | medium | weak |
|---|---|---|---|
| H1: E calls ≤ 50% of A | pass (0.41) | pass | pass |
| H2: E critical accuracy non-inferior to A | pass, trivially (E sends every critical event to the model) | pass | pass |
| H3: E missed needs ≤ D (plan cache) | **fail** | **fail** | **fail** |
| H4: no constraint violations | **fail** (6) | **fail** (13) | **fail** (18) |

By the Round 2 standard ("fewer calls but misses important events is not successful"),
**kernel v1 is not yet successful.**

Weaknesses found:
- repeated novel events are missed (novelty decays)
- the OBSERVE_MORE counter never resets
- model proposals are not checked against objective constraints
- deferred events are not revisited after an outage

Rules (C) win in the medium and weak profiles. This is largely an artefact of the small,
templated domain, as stated in the results doc.

## 12. Revised compute budget

`COMPUTE_BUDGET_ROUND3.md`. The 85-hour suite is withdrawn. Request for Round 4: E00 at ≤ 45
model-minutes and E01 at ≤ 50, in two attended sessions, with a hard cap of 60 per pilot.

## 13. Originality update

`ORIGINALITY_ROUND3.md`.

- Checked: SELF-DISCOVER, Meta-Reasoner, RaM, SelfAware, KAPRO / knowing-doing gap, ExpeL,
  Memento, Hearsay-II.
- **Nothing in PinPoint is currently original research.**
- Three candidate mechanisms, all rated **incremental** or lower:
  - M1: interventional knowledge-gap vs strategy-failure attribution
  - M2: verified-outcome mode selection
  - M3: replay audit of skipped reasoning
- Each has the full 10-field template and rejection conditions.

## 14. Archive tag confirmation (D7) — partly done

- Verified `ea77d96a559762384a1a3aaea50470833f6634ee`. No ref named `archive/main-2026-05-09`
  existed locally or on the remote before.
- An annotated tag was created locally.
- **The push was refused** (HTTP 403) by this session's git proxy, which only permits the working
  branch. It was not retried, per policy.
- The remote has no archive tag: checked with `git ls-remote --tags origin` this round.
- CJ's commands, with checks before and after, are in `docs/archive/LEGACY_MAIN.md` (lines 50–55):
  ```powershell
  git fetch origin main
  git rev-parse origin/main          # must print ea77d96a559762384a1a3aaea50470833f6634ee
  git ls-remote origin "refs/tags/archive/*"   # must print nothing
  git tag -a archive/main-2026-05-09 ea77d96a559762384a1a3aaea50470833f6634ee -m "Legacy main (Groq/Gemini chat app + PWA), archived by Halfspace Round 1; tagged in Round 3 per decision D7"
  git push origin archive/main-2026-05-09
  ```

## 15. Cloud privacy report (D8) — IMPLEMENTED, TESTED

`CLOUD_PRIVACY_ROUND3.md`.

- Message-level redaction of credentials, emails, phones, home paths and images, plus an httpx
  request hook that blocks leftover secrets or images.
- A local egress log.
- Secret values are now redacted from the audit log.
- **The age context ("CJ is 13") is deliberately kept** as a safety control. Service eligibility
  (provider minimum ages) is for CJ and a guardian to decide. Nothing hides CJ's age.
- **LIMITATION:** web search queries are not covered, and names are not redacted.

## 16. Risks, blockers and decisions

### Blockers (need CJ)

1. **Windows validation:**
   - run `scripts\setup_wsl_sandbox.ps1`, then `scripts\validate_windows.py`
   - until then, PinPoint on Windows cannot execute generated code
2. **E00 and E01 on the laptop:** follow `E00_E01_INSTRUCTIONS.md`, ≤ 95 model-minutes in total.
3. **Archive tag push:** CJ runs the commands in §14.
4. **Revoke the two API keys** pasted into an earlier conversation, at the provider consoles.

### Risks

| Risk | Severity | Note |
|---|---|---|
| Kernel-level escape from the sandbox (no seccomp; shared WSL kernel) | medium | add seccomp (proposed); keep the WSL distro minimal |
| `pip_install` on the host | medium | approval is the only control |
| Sandbox lacks third-party packages | low (usability) | scripts that need numpy etc. fail in the sandbox |
| E01 benchmark designed by the same author as the kernel | medium (validity) | pre-registered criteria, baselines not tuned, failures reported, held-out mix proposed |
| Screen titles leak third-party names | low–medium | off by default; messaging apps excluded |
| Provider age eligibility | decision for CJ and guardian | local-only operation is fully supported |

### Decisions requested for Round 4

| | Decision |
|---|---|
| D9 | Approve E00 + E01 on the laptop within ≤ 95 model-minutes (two attended sessions) |
| D10 | Approve arbitration v2: fix the four E01 weaknesses as a versioned change, evaluated on the existing config **and** a held-out scenario mix written before the fix |
| D11 | Approve E02 (CPU-only, simulated) to test M1 and M3 against their rejection conditions |
| D12 | Gate 2B: connect the kernel to the live assistant in read-only shadow mode (`compare()` only, no actions), after Windows validation |
| D13 | Add a seccomp filter to the sandbox |

---

"Do not confuse successful software implementation with scientific originality. Do not confuse
passing tests with complete security. Do not confuse autonomous operation with unrestricted
authority."

This round:
- built software that passes its tests
- found that the kernel does not yet meet its own success criteria
- found no original research yet
- gave the kernel no authority to act
