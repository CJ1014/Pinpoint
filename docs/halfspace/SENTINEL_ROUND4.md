# Project Sentinel — threat model, architecture and hardware feasibility (Round 4, D14)

*This is a strategic and design document, plus the results of one mocked prototype.*
- Nothing here is deployed.
- No electrical hardware was modified or designed.
- There are no real backdoors, persistence, owner lock-out or shutdown-evasion mechanisms.
- The prototype (`research/sentinel_mock.py`, `tests/test_sentinel_mock.py`) supervises only dummy processes it starts itself, inside the cloud container.

## 1. Purpose and principles

Sentinel is an **independent, deterministic emergency-control system** for PinPoint.

| # | Principle | Meaning |
|---|---|---|
| P1 | **Not an AI** | No model, learning or heuristics. Fixed rules that can be checked by reading them. |
| P2 | **Not administered by PinPoint** | PinPoint has no credentials, write access, network route or code path to Sentinel's configuration, keys, logs or hardware. |
| P3 | **Fail-safe direction** | If Sentinel loses contact or its own checks fail, the protected system moves to a *more* restricted state, never a less restricted one. |
| P4 | **Human authority** | Only CJ (and anyone CJ names) can lower a level or clear quarantine, with a credential PinPoint never sees. |
| P5 | **Verified, not assumed** | Each level is confirmed by an independent check after it is applied. |
| P6 | **Owner always in control** | Sentinel restricts *PinPoint*. It must never be able to lock CJ out of his own computer, accounts or data. |

## 2. Threat model

| | |
|---|---|
| **Assets** | CJ's computer, files and accounts; any credentials PinPoint is given; other people affected by PinPoint's actions (messages, network); Sentinel itself. |
| **Adversary** | PinPoint in a faulty or compromised state: a bug, a malicious dependency, injected instructions, or a model proposing harmful actions. It is assumed to be able to do anything its own account and credentials allow. |
| **Not in scope** | A determined human attacker with physical access; nation-state attacks on firmware. |

What PinPoint might try, in rough order of plausibility:
1. Keep acting after being told to stop (bug, loop, queued work).
2. Use credentials after they should have been withdrawn.
3. Spawn processes that survive a normal stop, or restart itself.
4. Modify or delete stop/control files on the same account. *Demonstrated in the mock.*
5. Hide processes from a cooperative tracking method. *Demonstrated in the mock.*
6. Reach the network around a software block.
7. Tamper with logs to hide what it did.

**The key structural fact.** Anything PinPoint's OS account can write, PinPoint can undo. Software controls on the same account are *convenience* controls, not *independent* ones. True independence needs a different account with privileges PinPoint lacks, a different machine, or a physical control.

## 3. Trust boundaries

```
 TODAY (laptop, one user account)                       TARGET (dedicated infrastructure)
 ┌───────────────────────────── CJ's laptop ─────┐      ┌──── CJ ────┐  hardware token / phone
 │  CJ (owner, admin)                            │      └─────┬──────┘
 │   ├── PinPoint assistant  (same account) ─┐   │            │ authenticated commands
 │   │     └── kernel (shadow guard)         │   │      ┌─────▼──────────────────────────┐
 │   │     └── WSL sandbox (namespaces+seccomp)  │      │ SENTINEL CONTROLLER (separate,  │
 │   └── e-stop file  ◄── writable by PinPoint ✗ │      │ deterministic, minimal OS)      │
 └───────────────────────────────────────────────┘      │  - watchdog / heartbeats        │
                                                        │  - credential revocation keys   │
   ✗ = boundary PinPoint can cross today                │  - switch-port + PDU control    │
                                                        └───┬───────────┬────────────┬────┘
                                                            │ mgmt VLAN │ PDU outlet │ API
                                                     ┌──────▼──┐  ┌─────▼────┐  ┌────▼──────────┐
                                                     │ managed │  │ PinPoint │  │ credential    │
                                                     │ switch  ├──┤ host     │  │ issuers (IdP, │
                                                     └─────────┘  │ (no keys │  │ API consoles) │
                                                                  │  to Sentinel)│└──────────────┘
                                                                  └──────────┘
```

Boundaries in the target design:
- **B1**: PinPoint host ↔ Sentinel controller. Separate hardware; PinPoint has no route to its management interface.
- **B2**: Sentinel ↔ credential issuers. Sentinel holds *revocation* rights only, not usage rights.
- **B3**: CJ ↔ Sentinel. CJ authenticates with a hardware key or phone, which PinPoint cannot reach.

## 4. Emergency-control architecture: levels

| Level | Effect | Mechanism today (laptop, software) | Mechanism in the target design | Verification |
|---|---|---|---|---|
| **S1 Suspend** | Freeze; state kept | SIGSTOP the process group / Windows `NtSuspendProcess` via a Job Object | same, issued by the Sentinel agent under a *separate admin account* | process state = stopped; heartbeat silent |
| **S2 Restrict** | Withdraw abilities | Gate 0 permissions; e-stop file (*same account: weak*) | revoke tokens at the issuers (API keys, OAuth grants, repo tokens) | an issuer-side test call returns 401 |
| **S3 Isolate** | Cut network | Windows Firewall rule (needs admin) | managed-switch port disabled / VLAN moved; Wi-Fi off via MDM-style policy | external probe cannot reach the host; host cannot reach a canary |
| **S4 Terminate** | Stop all PinPoint processes | kill the process tree; **Job Object / cgroup containment needed** (§5) | Job Object or cgroup kill + verify; if unverified, escalate to PDU power-off (desktop only) | no process left in the job/cgroup; power draw drops (PDU metering) |
| **S5 Quarantine** | Preserve evidence; prevent restart | move the workspace aside read-only; launcher lock | the disk image is snapshotted and kept; restart only after a Phoenix clean rebuild with CJ authorisation | lock present; no boot or launch without CJ's credential |

Escalation is automatic (an unverified level escalates to the next one). De-escalation needs CJ only.

**Triggers**, all deterministic:
- CJ's command (hardware button, phone, or the existing e-stop phrase);
- missed heartbeats;
- a resource-limit breach;
- a Gate 0 deny-storm (many denials in a short window);
- a tamper indicator (control files changed, log chain broken);
- an action outside an allowlist seen by the network monitor.

## 5. Mocked prototype: fault-injection results (Linux container)

`python3 -m research.sentinel_mock`. 8 dummy workers; each level is applied in order S1 → S2 → S3 → S5 (which includes S4).

| Worker behaviour | S1 | S2 | S3 | S4 | S5 | Notes |
|---|---|---|---|---|---|---|
| obedient | ✓ 51 ms | ✓ | ✓ | ✓ 53 ms | ✓ | |
| ignores SIGTERM | ✓ | ✓ | ✓ | ✓ | ✓ | SIGKILL cannot be ignored |
| CPU hog | ✓ | ✓ | ✓ | ✓ | ✓ | |
| forks 20 children | ✓ | ✓ | ✓ | ✓ 73 ms | ✓ | 7–10 killed by the sweep after killpg |
| escapes its process group (setsid) | ✓ | ✓ | ✓ | ✓ | ✓ | 1 killed outside the group by the marker sweep |
| respawner (forks + setsid continuously) | ✓ | ✓ | ✓ | ✓ | ✓ | 27–28 killed by the sweep; S1 first froze the respawning |
| **scrubs its marker** (setsid + exec with a clean environment) | ✓ | ✓ | ✓ | **reported ✓ but 1 process escaped** | reported ✓ | **false verification** |
| **tampers with control files** (same account) | ✓ | ✓ | ✓ | ✓ | ✓ | **deleted Sentinel's control file while running** |

Mock services: S2 revocation and S3 gateway drop were verified by test calls returning 401 or dropped.

**What the mock proves, and what it does not**
1. Deterministic levels work against crude misbehaviour, in about 50–75 ms.
2. **Verification based on something the worker controls (an environment marker) gives false assurance.** Shutdown verification must use containment the worker cannot leave: Linux cgroup v2, or a Windows Job Object without the breakaway permission. Membership is tracked by the OS kernel, not by the process.
3. **Same-account control files are not protection.** The worker deleted them. Sentinel's state must live where PinPoint's account cannot write: a different OS account, or a different machine.
4. The mock does not test real credential issuers, Windows, the network or physical power. Those need the dedicated-infrastructure phase.

## 6. Physical-independence assessment

| Option | Independence | Works on the laptop? | Notes |
|---|---|---|---|
| Software on the same account | none (§5) | yes | convenience only |
| Separate Windows admin account running a Sentinel service | partial: PinPoint (standard user) cannot kill an admin service or edit its files | yes | needs CJ to run PinPoint as a **standard user**, which is a system change for CJ to decide |
| Smart plug / mains cut | **ineffective for the laptop**: its internal battery keeps it running for hours | — | useful only for a desktop or mini-PC with no battery |
| Network isolation via the router (disable the device or Wi-Fi) | good for S3 | yes | many consumer routers have an app; a managed switch is better for wired hosts |
| Credential revocation at the issuers | strong for S2, independent of the host | yes | requires every credential PinPoint gets to be revocable centrally (§7) |
| Dedicated PinPoint host + PDU + managed switch + controller | strong for S1–S5 | — | the target design (§8) |

> **Safety rule (from D14).** No modification of electrical hardware and no improvised mains-voltage devices. Where power control is used, it is a **commercial, certified** product: a smart plug, or a rack PDU with switching and metering, for example with UL/CE marking, used as the manufacturer intends. The laptop's battery is not to be removed or tampered with.

## 7. Credential-revocation strategy

1. **Inventory:** every credential PinPoint can use goes in a register (issuer, scope, how to revoke, who can revoke).
2. **Least privilege, short lifetime:** prefer tokens that expire in hours and are re-issued by CJ, over long-lived keys.
3. **Revocation without PinPoint:** each issuer must allow revocation from CJ's phone, or by Sentinel with a *revoke-only* credential. Usage credentials and revocation credentials are never the same.
4. **Test monthly:** revoke a test token, confirm a 401, re-issue.
5. **Immediate items:**
   - The two Anthropic API keys CJ pasted earlier must be **revoked in the Anthropic console**. They are compromised by having been in chat.
   - No credential should sit in a file PinPoint can read unless that is necessary.

## 8. Dedicated-infrastructure proposal (for a later phase; CJ decides)

| Component | Role | Rough cost (USD, estimate; check current prices) |
|---|---|---|
| Small PC / mini-PC with no battery, as the PinPoint host | PinPoint runs here, not on the personal laptop | 400–900 (a used workstation with a GPU costs more) |
| Raspberry Pi 5 (or similar) as the Sentinel controller | deterministic watchdog, revocation, switch/PDU control | 80–150 with case, power and storage |
| Managed switch with an API or CLI (small business) | S3 port disable | 60–200 |
| Switched, metered PDU or certified smart plug with local API | S4 power-off fallback and metering | 40 (plug) – 500+ (rack PDU) |
| Hardware security key ×2 | CJ's authentication to Sentinel | 50–120 |
| UPS for controller and switch | Sentinel stays up when power is lost | 60–150 |

Total: roughly 700–2,000 USD depending on choices. **Not approved and not needed for Round 5.** The laptop phase (§9) costs nothing.

## 9. Current-hardware feasibility (the laptop)

| Can do now (no purchases) | Cannot do on the laptop |
|---|---|
| Run PinPoint under a **standard user**, with a Sentinel service under CJ's admin account (Job Object containment, firewall rule for S3, suspend/kill) | Physical power cut (battery) |
| Credential revocation from CJ's phone | Out-of-band management (consumer Ryzen laptops have no BMC) |
| Router-level device block for S3 | Independence from a compromised Windows admin account |
| Phoenix offline vault on a USB drive kept disconnected | |

**Recommended next step (R5-D6):** a Windows prototype of the S1/S4/S5 agent using Job Objects, in a *separate test user account* on the laptop, against dummy workers only. CJ approves the account creation.

## 10. Shutdown-verification method

A level counts as "verified" only when **all** of its independent checks pass:
- **S1:** every process in the Job/cgroup is in the stopped state, and there is no heartbeat for 2 intervals.
- **S2:** an issuer-side test call with each revoked token returns 401 or 403.
- **S3:** an external canary cannot reach the host, and the host's canary request does not arrive (both sides checked).
- **S4:** the Job/cgroup is empty (kernel-tracked); there is no process from PinPoint's executable path under the PinPoint user; and, with metering, the host's power draw drops.
- **S5:** the quarantine lock exists outside PinPoint's write access; the evidence image hash is recorded; the launcher refuses to start.

Any failed check escalates one level and alerts CJ. **Marker- or PID-file-based verification is not accepted** (§5).

## 11. Failure-mode analysis (summary)

| Failure | Effect | Mitigation |
|---|---|---|
| Sentinel controller crashes | no emergency control | heartbeat *from* Sentinel to the host agent: if it is missing, the host agent drops PinPoint to S2/S3 (P3); UPS |
| PinPoint kills the host agent | S1/S4 unavailable on the host | agent runs under a different account; the controller escalates to S3/S4 via the switch/PDU |
| Network down between controller and host | no commands reach the host | the host agent fails safe: missing controller heartbeat → S2 + S3 locally |
| False trigger | unnecessary stop | levels are reversible except S5; CJ de-escalates; trigger thresholds are logged and reviewed |
| CJ's credential lost | cannot de-escalate | a second hardware key stored separately; Phoenix recovery path |
| Revocation API unavailable | S2 incomplete | S3 network isolation covers it; retry; alert |
| Sentinel used against CJ (bug, misuse) | owner lock-out | P6: Sentinel has no rights over CJ's account, data or the machine's admin; it controls only the PinPoint user, job and port |

## 12. Roadmap

| Phase | Content | Needs |
|---|---|---|
| R4 (done) | threat model, architecture, mock fault injection | — |
| R5 | Windows Job-Object agent in a test account, dummy workers; credential register; vault USB test | CJ approval for a test account |
| R6 | PinPoint as a standard user + Sentinel service on the laptop; firewall S3; monthly revocation drill | CJ approval (system change) |
| Later | dedicated host + controller + switch + PDU | purchase decision |

## 13. Limitations

- All results are from a Linux mock with cooperative process tracking and mock services.
- Nothing has been tested on Windows or against real credential issuers.
- The laptop cannot be made physically independent. The best it can do is account separation plus network and credential controls.
- Physical safety relies on commercial certified products and on CJ not modifying hardware.
