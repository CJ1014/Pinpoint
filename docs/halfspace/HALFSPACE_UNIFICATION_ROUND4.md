# Halfspace Unification: inventory, organisational structure, Halfspace Command concept (Round 4, D17)

*Inventory phase only.* No repository was renamed, transferred, re-licensed, migrated or changed outside `CJ1014/Pinpoint`.

## 1. Method and what was verified

| Source | What it can show | Used how |
|---|---|---|
| `list_repos` (read-only GitHub metadata, 2026-12-11; re-checked 2026-12-16) | name, visibility, last push | the 20 repositories below (Wildlines and SOVEREIGN appeared in the 2026-12-16 check) |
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
| **Stellar Engineering** | `CJ1014/Stellar-Engineering` | private | 2026-12-15 | ? (active: pushed 2026-12-15) | ? | CJ confirms |
| **WILDLINES** | `CJ1014/Wildlines` (name matches; spelled "Wildlines" on GitHub) | private | 2026-12-15 | ? (active: pushed 2026-12-15) | ? (no reference in PinPoint) | CJ confirms purpose and division; include in R5-D9 |
| **SOVEREIGN** | `CJ1014/SOVEREIGN` | private | 2026-12-15 | ? (active: pushed 2026-12-15) | ? (no reference in PinPoint; the only text match was an unrelated word in training data) | CJ confirms purpose and division; include in R5-D9 |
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
| *Unassigned until purpose is known* | — | WILDLINES, SOVEREIGN, Stellar Engineering, Hypermotion and the other "named only" projects |

**Rules proposed with it**
- **Safety systems are separate.** Sentinel and Phoenix sit in Engineering but have their own custody. The Intelligence division (PinPoint) never administers them (D14 P2).
- **One owner per project.** Today every project's owner is CJ. Divisions are labels for planning, not separate accounts or permissions.
- **No migrations** until CJ approves a per-project plan.

## 4. Halfspace Command: conceptual architecture only (revised for continuous, task-based development)

**Direction (CJ, 2026-12-16).** Halfspace is moving from rigid milestone-based development (large rounds approved and delivered as one block) to **continuous, task-based development**. In the new model:
- the unit of work is a **task**: small, independently approved, independently reviewed;
- work flows continuously;
- **rounds become periodic review checkpoints and digests**, not delivery gates.

Halfspace Command is the place where that flow is visible and governed.

It remains **conceptual**. D17 forbids production-wide account access and automated organisational takeover, and that still holds. Command records, displays and routes approvals. It does not execute work, merge code or act on accounts.

### 4.1 The task as the unit of work

```
Task {
  id            T-<project>-<n>            e.g. T-PINPOINT-112
  project       one inventory entry (§2)   one task, one project
  objective     one sentence
  acceptance    checkable criteria, written before work starts
  risk_class    R0 docs/analysis | R1 code in a sandbox/branch | R2 touches CJ's machine,
                accounts, money, GPU budget or other people | R3 safety systems (Gate 0,
                Sentinel, Phoenix, evaluator, permissions)
  approval      required level (from risk_class) + who approved + when
  assignee      CJ | Claude | ChatGPT | another named agent (never "any")
  scope_limits  what the assignee may touch (repo, branch, paths, budget)
  status        proposed → triaged → approved → in_progress → in_review → done
                (or rejected / blocked / withdrawn)
  evidence      commit refs, result files, test runs, review notes
  links         decision it implements (e.g. R5-D3), parent/child tasks, dependencies
}
```

A Round-style **decision** (such as R5-D1) becomes a task of type *decision*. Approving it creates its child tasks (for example T-D3a…c in `ROUND5_DECISIONS.md`).

### 4.2 Gates by risk, not by milestone

| Risk class | Example | Before work starts | Before it counts as done |
|---|---|---|---|
| R0 | write a report, analyse returned results | triage (Claude or ChatGPT may triage) | review by CJ or ChatGPT |
| R1 | new code and tests on a feature branch, CPU-only experiment | **CJ approval** of the task (can be approved in batches) | tests pass + review; merge only by CJ |
| R2 | laptop run, GPU budget, purchase, account creation, other-repo access | **CJ approval, per task**, with the exact budget or change stated | CJ confirms the result |
| R3 | anything touching Gate 0, Sentinel, Phoenix, the evaluator, permissions | **CJ approval per task**; a human author or explicit review of the diff | independent check (evaluator or a second reviewer) + CJ |

Standing rules carried over unchanged:
- no unrestricted production autonomy;
- no unvalidated self-modification;
- no access beyond the approved scope;
- no automatic deployment or merge.

Continuous flow changes *how often* approval happens (per task, any time), not *whether* it is needed.

### 4.3 Flow controls

| Control | Purpose |
|---|---|
| **Work-in-progress limit** (e.g. ≤ 3 in-progress tasks per assignee, ≤ 1 R2/R3 task at a time) | prevents half-finished work piling up; keeps CJ's review load small |
| **Review queue visible to CJ** | nothing waits silently; overdue reviews are flagged, never auto-approved |
| **Budgets per task** (GPU minutes, money, time) | the round-level 95-GPU-minute style budget becomes per-task allocations, totalled in a ledger |
| **Definition of done** = acceptance criteria met + evidence linked | no "done" without evidence |
| **Blocked state with reason** | waiting on CJ, hardware or another task is explicit |
| **Weekly digest** (generated, read-only) | replaces the large round packet for routine progress: tasks done, evidence, failures, decisions waiting |
| **Periodic checkpoint** (the former "round") | ChatGPT/CJ strategy review of the digest plus any new decisions; not a delivery deadline |

### 4.4 Architecture

```
 CJ ─(login + hardware key)─► HALFSPACE COMMAND  (web dashboard; read-mostly)
                                │
         ┌──────────────────────┼─────────────────────────────────────────────┐
         │ TASK REGISTRY         │ APPROVAL SERVICE        │ DIGEST GENERATOR    │
         │ tasks, status,        │ CJ approves/rejects a   │ weekly summary from │
         │ evidence links,       │ task; records who/when; │ the registry; no    │
         │ dependencies, budgets │ the only path to        │ write access to     │
         │ (append-only history) │ "approved"              │ anything else       │
         └──────────┬────────────┴────────────┬────────────┴─────────────────────┘
                    │ read-only connectors, one narrowly scoped token per project
     ┌──────────────┼──────────────┬───────────────┬─────────────────┬─────────────┐
   repo metadata  CI / test     result files    PinPoint status   Sentinel status
   (pushes,       results       (E0x summaries) (validation,      (read-only mirror;
    branches,                                     observer counts) commands stay on
    issues)                                                        Sentinel's own channel)

 Agents (Claude, ChatGPT, others):
   - read the tasks assigned to them and their scope_limits;
   - post evidence and status changes (proposed → in_review);
   - cannot approve, cannot set "done", cannot widen their own scope,
     cannot create R2/R3 work without CJ approval.
```

**Where tasks live (options; CJ decides, later).** The task registry could be:
- GitHub Issues + a GitHub Project board in each repository, which is free, already where the code is, and gives an audit trail;
- or a single board in `CJ1014/Halfspace-Command-Center`.

Command would then be a read-mostly view over that registry. Agents would get issue-comment access only to their own assigned tasks, which is the smallest scope that lets them report progress. This is a proposal; no repository, board or token has been created.

### 4.5 Principles (unchanged from the first concept, extended)

| Principle | Meaning |
|---|---|
| Read-only by default | tokens with read/metadata scopes; each revocable on its own (Sentinel §7) |
| Approval is human and per task | the approval service is the only path to "approved"; no agent holds it |
| No control plane over safety systems | Command displays Sentinel and Phoenix status; it cannot command them |
| No organisation-wide agent | agents are scoped per task and per project; no agent has write access across projects |
| Separate from PinPoint | PinPoint does not run Command and holds none of its tokens |
| Evidence over status | a task's state is backed by links to commits, results and reviews |

### 4.6 How the current work maps onto this

| Today | In the task model |
|---|---|
| Round 5 decisions R5-D1…D9 | 9 decision tasks; their child tasks are listed in `ROUND5_DECISIONS.md` |
| Halfspace packet per round | weekly digest + an occasional checkpoint packet for strategy |
| Round-level GPU budget | per-task GPU allocations with a running ledger |
| Commit refs and reports | the evidence field of each task |

**Status.** `CJ1014/Halfspace-Command-Center` exists, but its contents were not read. Whether it already resembles this concept is unknown (see R5-D9).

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
