# Phoenix: redundant encrypted offline vault (plan)

**Approved:** planning two encrypted USB drives for redundant offline recovery. **Not approved yet:** buying anything, or installing encryption software. This plan is what those two decisions would cover.

## The setup

| | Drive A | Drive B |
|---|---|---|
| Role | weekly vault | weekly vault, alternate weeks |
| Kept | at home, away from the laptop | in a different place (another room or building; a guardian's keeping is fine) |
| Connected | only while writing or restoring, then unplugged | same |

Using the two drives in rotation means a failed, lost or corrupted drive costs at most one week, and both are never plugged in at once. **A connected drive is not offline**, so each one is unplugged as soon as a backup finishes.

**What goes on them:**
- the Phoenix vault: code, config and docs, with secrets excluded by rule, and a manifest authenticated with the offline key (`research/phoenix_proto.py`);
- a kernel state snapshot;
- the event log as evidence.

Never API keys or passwords: those are re-issued after an incident, not restored.

## Encryption options

| Option | Works on Windows 11 Home? | Notes |
|---|---|---|
| **VeraCrypt** (free, open source) | yes | **Recommended.** Encrypted container file or whole-drive volume. Installing it adds a driver, a system change that needs CJ's approval. To open a drive on another computer, VeraCrypt must be installed there too. |
| BitLocker To Go | Home can **read and unlock** but not **create** | Would need a Windows Pro machine to set up. Not recommended. |
| Hardware-encrypted USB drive (keypad) | yes, no software | Costs more (typically several times a normal drive); no driver needed. Reasonable if CJ prefers not to install software. |
| No encryption | yes | The vault holds no secrets by design, but it does hold PinPoint's code and notes. Losing a drive would expose those. |

## Shopping list (estimate only; nothing bought)

| Item | Rough cost |
|---|---|
| 2 × reputable USB 3 drives, 64–128 GB | ~15–30 USD total |
| *or* 2 × keypad hardware-encrypted drives | ~100–200 USD total |
| VeraCrypt | free |

Purchases go through a parent or guardian. The PinPoint vault is about 5 MB today, so even small drives leave room for years of rotation.

## Keys and passwords

- **Vault authentication key** (Phoenix manifest key): written on paper and kept with the guardian, or in a password manager *not* on the PinPoint machine.
- **Encryption password** (VeraCrypt or keypad): different from every other password, stored the same way.
- **If both are lost, the vaults cannot be trusted or opened.** That is by design: the recovery path then is a clean OS plus a fresh clone from GitHub.

## Monthly check (about 10 minutes, after setup)

1. Plug in this week's drive. Unlock it.
2. `verify` the latest vault with the offline key, then do a staged restore into a **new** folder and compare. Nothing is restored over the live install.
3. Write a new vault; record the time, size and result.
4. Lock it, unplug it, put it back.

## When this becomes active work

1. CJ approves the purchase, and approves VeraCrypt or chooses keypad drives.
2. Claude writes the Windows vault commands, a PowerShell wrapper around `phoenix_proto` with prompts and no stored secrets, plus a runbook.
3. First real-media test, measuring time, completeness and integrity, and recording the result.
