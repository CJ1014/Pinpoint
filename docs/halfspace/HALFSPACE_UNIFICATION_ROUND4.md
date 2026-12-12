# Halfspace Unification: inventory, organisational structure, Halfspace Command concept (Round 4, D17)

*Inventory phase only.* No repository was renamed, transferred, re-licensed, migrated or changed outside `CJ1014/Pinpoint`.

## 1. Method and what was verified

| Source | What it can show | Used how |
|---|---|---|
| `list_repos` (read-only GitHub metadata, 2026-12-11) | name, visibility, last push | the 18 repositories below |
| This repository (`CJ1014/Pinpoint`, 372 commits since 2026-05-03) | full contents | PinPoint, Sentinel, Phoenix, Evolution |
| Text search of this repository for every named project | whether PinPoint references it | **no references** except Round 4 documents (Sentinel, Phoenix, Evolution) |

**Not done, deliberately.** I did not read the contents of the other repositories. This session's GitHub access is limited to `CJ1014/Pinpoint`, and attaching other repositories mints new credentials, which is beyond the approved development scope. For that reason, purpose, architecture, status, issues and licence are **unknown** for every project except PinPoint, and are marked "?" below. Read-only access to the other repositories is proposed as decision R5-D9.

## 2. Inventory

Status key:
- **verified**: seen in the source listed;
- **named only**: in CJ's list, but no repository or file found;
- **?**: not checked.

| Project | Location (verified) | Visibility | Last push | Status | Relation to PinPoint | Next action |
|---|---|---|---|---|---|---|
| **PinPoint** | `CJ1014/Pinpoint` | public | 2026-12-11 | verified: active; kernel v2 (shadow), sandbox, research harness; Rounds 1–4 | — | Round 5 (laptop runs) |
| **Sentinel** | `docs/halfspace/SENTINEL_ROUND4.md`, `research/sentinel_mock.py` | (in PinPoint) | 2026-12-11 | verified: design + mock only | emergency control *for* PinPoint; must stay independent of it | Windows Job-Object prototype in a test account (R5-D6) |
| **Phoenix Protocol** | `docs/halfspace/PHOENIX_ROUND4.md`, `research/phoenix_proto.py` | (in PinPoint) | 2026-12-11 | verified: design + prototype | recovery for PinPoint | tabletop exercise; real USB test (R5-D7) |
| **Evolution** | `docs/halfspace/EVOLUTION_ROUND4.md` | (in PinPoint) | 2026-12-11 | verified: architecture only | gated self-improvement for PinPoint | evaluator custody decision (R5-D8) |
| **Halfspace Command** | `CJ1014/Halfspace-Command-Center` (assumed match by name) | private | 2026-12-07 | ? | concept in §4 | CJ confirms what it holds |
| Halfspace Website | `CJ1014/Halfspace-Website` | private | 2026-12-07 | ? | probably the public face of Halfspace | CJ confirms |
| **Hyperspatial Engine / Studio** | `CJ1014/Hyperspatial` (one repo; whether it holds both is unknown) | private | 2026-12-04 | ? | ? | CJ confirms |
| **Hypermotion** | not found | — | — | named only | ? | CJ: location, or not started |
| **Stellar Engineering** | `CJ1014/Stellar-Engineering` | private | 2026-12-04 | ? | ? | CJ confirms |
| **EverFest** | `CJ1014/Everfest` | public | 2026-12-04 | ? | ? | CJ confirms |
| **ELSEWHERE** | not found | — | — | named only | ? | CJ: location |
| **Streetbound** | `CJ1014/streetbound` | private | 2026-12-02 | ? | ? | CJ confirms |
| **Alexandria** | not found | — | — | named only | ? | CJ: location |
| **Soma** | not found | — | — | named only | ? | CJ: location |
| **Oneiric** | not found | — | — | named only | ? | CJ: location |
| **Synapse** | not found | — | — | named only | ? | CJ: location |
| **Phoenix + Lifeline** | not found (separate from the Phoenix Protocol above?) | — | — | named only | possibly related to Phoenix Protocol, or a separate project; unknown | CJ clarifies |
| *Found, not in CJ's list:* THRESHOLD | `CJ1014/THRESHOLD` | private | 2026-11-22 | ? | ? | CJ: include? |
| OddFrame-Production | `CJ1014/OddFrame-Production` | private | 2026-11-17 | ? | ? | CJ: include? |
| Mc-Baseball | `CJ1014/Mc-Baseball` | public | 2026-10-03 | ? | ? | |
| Way-Through | `CJ1014/Way-Through` | public | 2026-09-27 | ? | ? | |
| BikeHub | `CJ1014/BikeHub` | private | 2026-09-09 | ? | ? | |
| Video-Editor | `CJ1014/Video-Editor` | private | 2026-05-31 | ? | ? | |
| MacOS | `CJ1014/MacOS` | public | 2026-05-29 | ? | ? | |
| CardSurge | `CJ1014/CardSurge` | public | 2026-04-23 | ? | ? | |
| AllCreateStufAndThings | `CJ1014/AllCreateStufAndThings` | public | 2025-08-26 | ? | ? | likely archive candidate (CJ decides) |
| shadowline-terminal, shadowline-terminal-1 | `CJ1014/shadowline-terminal(-1)` | public | 2025-04-21 | ? | ? | possible duplicate pair (CJ decides) |

The remaining fields D17 asked for (architecture, history, milestone, dependencies, docs, issues, resources, IP/licensing) are recorded for PinPoint in the Round 1–4 packets. For every other project they are **unknown** until read access or CJ's own notes are available. A per-project template is in §5.

**IP and licensing note (PinPoint only).** PinPoint's `LICENSE` is the MIT License ("Copyright (c) 2026 CJ1014"). It was not changed. Anyone may reuse PinPoint's code under MIT terms, so the project's value has to come from execution, not from secrecy. Licences of the other repositories were not checked. CJ is a minor, so any licence, trademark or contract step should involve a parent or guardian.

## 3. Proposed organisational structure (provisional)

| Division | Scope | Candidate projects (pending confirmation) |
|---|---|---|
| **Intelligence** | PinPoint assistant and kernel | PinPoint |
| **Research** | experiments, evaluation, originality | E00–E02, Evolution methodology |
| **Engineering** | shared infrastructure, safety engineering | Gate 0/0B sandbox, Sentinel, Phoenix |
| **Games** | interactive projects | EverFest?, Streetbound?, THRESHOLD?, Mc-Baseball?, Way-Through? (by name only) |
| **Creative** | media and tools | Hyperspatial Studio?, Video-Editor?, OddFrame-Production? (by name only) |
| **Infrastructure** | Halfspace-wide operations | Halfspace Command, Halfspace Website |

**Rules proposed with it**
- **Safety systems are separate.** Sentinel and Phoenix sit in Engineering but have their own custody. The Intelligence division (PinPoint) never administers them (D14 P2).
- **One owner per project.** Today every project's owner is CJ. Divisions are labels for planning, not separate accounts or permissions.
- **No migrations** until CJ approves a per-project plan.

## 4. Halfspace Command: conceptual architecture only

The purpose is a **read-mostly dashboard** for CJ across Halfspace projects. It is *not* an agent with organisation-wide powers (D17: no production-wide account access, no automated takeover).

```
 CJ ──► Halfspace Command (web dashboard, CJ login + hardware key)
          │  read-only connectors, one per project, each with its own narrowly scoped token
          ├── repo metadata (last push, open issues, CI status)
          ├── PinPoint status (validation results, kernel observer counters; never its controls)
          ├── Sentinel status (read-only mirror; commands stay on Sentinel's own channel)
          └── roadmap / decisions register (this packet series)
        Actions: none automatic. "Open in GitHub", "draft an issue for CJ to file".
```

| Principle | Meaning |
|---|---|
| Read-only by default | Tokens with metadata/read scopes only; each one revocable on its own (D14 §7). |
| No control plane over safety systems | Command can *display* Sentinel status but cannot send it commands. |
| No agent with organisation-wide write access | Any future write action is per project, human-initiated and logged. |
| Separate from PinPoint | PinPoint does not run Command and holds none of its tokens. |

**Status.** `CJ1014/Halfspace-Command-Center` exists, but its contents were not read. Whether it already resembles this concept is unknown.

## 5. Per-project record template (for CJ, or a read-only pass once approved)

```
Name / purpose / status (idea, prototype, active, paused, archived)
Location (repo, folder, devices) / owner
Architecture (languages, engines, services) / dependencies / external accounts
History (start date, milestones) / current milestone / next action
Docs / known issues / resources (time, money, compute)
IP: licence, third-party assets and their licences, names or trademarks used
Relation to PinPoint and to other Halfspace projects
```
