# Phoenix Protocol — architecture, offline vault, Recovery Mode (Round 4, D15)

*This is a design document plus measured results from a prototype.*
- Prototype: `research/phoenix_proto.py`, tests in `tests/test_phoenix_proto.py`.
- It reuses `pinpoint/kernel/snapshot.py`.
- Every exercise ran in disposable temporary directories in the cloud container. **No recovery testing touched CJ's computer.**

## 1. Recovery lifecycle

```
 PREPARE ──► DETECT ──► CONTAIN ──► ASSESS ──► (CLEAN HOST?) ──► RESTORE (staged) ──► VERIFY ──► PROMOTE ──► REVIEW
   vault      Sentinel/   Sentinel   Recovery    rebuild OS         from vault into      integrity,  CJ-confirmed  what failed,
   copies,    integrity   S1–S5      Mode, read-  if host may be     a NEW directory,     tests,      switch-over   new vault
   key kept   checks,                only         compromised        authorised parts     probe
   offline    CJ notices                                             only
```

## 2. Offline vault design

| Property | Design |
|---|---|
| **Medium** | Two USB drives (A and B) used in rotation, plus optionally one off-site copy. **A connected drive is not offline**: each drive is plugged in only during backup or restore, then removed and stored. |
| **Contents** | Project files (code, config, docs) with secrets excluded by rule (`.env`, `*.key`, `*.pem`, credentials files); a kernel state snapshot (facts with provenance, objectives, assessments; *not* the event log, which is kept separately as evidence); `manifest.json` with the sha256 and size of every file. |
| **Trust anchor** | A secret key held **offline by CJ**, written on paper or on a third stick stored separately. The manifest is HMAC-SHA256-authenticated with it. The key never goes into the vault or onto the PinPoint machine. Without the key, a vault can only be checked for *consistency*, not *authenticity*. |
| **Not in the vault** | API keys and passwords: they are re-issued after an incident, never restored. Model weights: re-downloaded from the original source and checked against published hashes. |
| **Retention** | Rotate A/B weekly; keep the last 4 manifests; test-restore monthly (§5). |
| **Encryption** | The prototype does not encrypt. For removable media, use BitLocker To Go (available on Windows 11 Home only for *reading*; creating needs Pro) or VeraCrypt. That is a CJ decision (R5-D7). |

## 3. Recovery Mode

A restricted object (`RecoveryMode`) with exactly four operations: `diagnose_install`, `verify`, `authorize`, `restore`. These are tested, including that the module never imports network, subprocess or tool modules.

| D15 requirement | How |
|---|---|
| No autonomous actions | Recovery Mode has no scheduler or loop; every operation is a human call |
| No self-modification | it writes only into a **new** staging directory; promotion to live is a separate human step |
| No unrestricted code | no exec, eval or subprocess anywhere in the module (tested) |
| No production credentials | secrets are excluded from vaults; Recovery Mode has no credential store |
| No network | no network imports (tested); vaults are local media |
| Read-only diagnostics | `diagnose_install` and `verify` only read |
| No automatic restore of compromised memory | kernel memory is restored only for the parts CJ lists in the plan, only from a vault whose MAC verifies, and into staging |
| Human authorisation | `authorize(plan, "RESTORE <plan digest>")`: CJ types the exact digest; the token is single-use and bound to that exact plan (tested) |

## 4. Host-compromise procedure

If there is any sign that Windows itself is compromised (unknown admin accounts, disabled Defender, unexplained startup items, Sentinel tamper alerts):
1. **Contain:** disconnect the network (cable or Wi-Fi off; router block). Do not log in to accounts from that machine.
2. **Preserve:** if wanted, image the disk to a separate drive for later analysis. Do not plug the vault drives into the suspect machine.
3. **Re-issue credentials from a different, clean device** (phone or another computer): Anthropic and other API keys, GitHub tokens, email passwords. Turn on 2FA where it is missing.
4. **Clean OS first:** reinstall Windows from official Microsoft media (Settings → Recovery → Reset this PC → *Remove everything* plus cloud download, or a USB installer made on a clean machine). **Only after that** connect a vault drive.
5. **Restore in Recovery Mode:** verify the vault with the offline key, restore code and config into staging, *do not* restore kernel memory at first, run the test suite, then promote.
6. **Memory:** restore kernel facts and objectives only after review, and only from a vault made *before* the suspected compromise date.
7. **Review:** record what happened; add a check that would have caught it.

## 5. Recovery exercises (synthetic incidents, disposable environments)

`python3 -m research.phoenix_proto`. Each exercise builds a synthetic install (122 files including a fake `.env`), makes a vault with the exercise key, damages something, and recovers through Recovery Mode.

| Incident | Result | Time | Completeness / integrity |
|---|---|---|---|
| Corrupted install (10 files altered) | recovered | 0.018 s | 10/10 changes detected; 122 files restored to staging; all hashes match |
| Damaged kernel DB (random bytes written) | recovered | 0.043 s | the store moved the corrupt file aside (K03); facts (50) and objectives (1) restored *only because the plan listed them* |
| Missing dependencies (requirements.txt + a package dir deleted) | recovered | 0.017 s | 25 missing files detected and restored; third-party packages are reinstalled by CJ online, *outside* Recovery Mode |
| Invalid backup (bit-rot in one vault file) | **refused correctly** | 0.005 s | corrupted file named; restore refused |
| Compromised config (permissions set to unrestricted) | recovered | 0.011 s | change detected; restored profile = standard |
| Interrupted restore (leftover partial directory) | recovered | 0.011 s | the partial directory is never visible as staging; the leftover is removed; the restore is complete |
| Failed integrity check (manifest hash edited, MAC not re-computed) | **refused correctly** | 0.006 s | authentic = false; restore refused |
| Accidental restore of untrusted material (well-formed vault, wrong key, extra `backdoor.py`) | **refused correctly** | 0.013 s | authentic = false; the unexpected file is listed; restore refused even with a valid authorisation token |
| Secrets excluded from every vault | ok | – | no `.env` in any vault |

At the size of the real repository (251 files, 4.9 MB, excluding `.git` and `output`): vault creation 0.12 s, verify 0.01 s, staged restore 0.03 s (container SSD; USB drives will be slower).

**Limits of these exercises**
- Synthetic files.
- Linux filesystem.
- No real USB media, no Windows ACLs or OneDrive interaction.
- No test of the *human* steps (finding the key, typing the digest).

A tabletop exercise with CJ (no destructive steps) is proposed for Round 5. A real-media test needs a spare USB drive and CJ's approval (R5-D7).

## 6. Relation to Sentinel and continuity

- Sentinel S5 hands over to Phoenix: quarantine first, rebuild later.
- The same snapshot format serves E02 continuity and Phoenix. Its rules (provenance never upgraded, selective import, the event log not replayed) were chosen for both.
- E02's finding (inherited assessments carry old errors) supports Phoenix's rule against automatically restoring memory.
