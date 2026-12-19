# Updated cognitive architecture and originality (Round 4, deliverables 8 and 9)

## 1. Architecture as implemented after Round 4

```
 observations (watchers, opt-in assistant observer D12, screen awareness if consented)
        │ KernelEvent (typed, provenance)
        ▼
 K02 EventBus ─► K03 Store (versioned, hash-chained events, ownership per table, schema v2)
        │
        ▼
 K05 Attention ─ novelty / surprise / conflict (now per reading across sources) / priority
        │
        ▼
 K07 Arbitration
   v1 (preserved): REASON | ROUTINE | OBSERVE_MORE | NO_ACTION
   v2 (opt-in):    + significance memory per event signature (AssessmentMemory)
                   + STRUCTURED (constraint fallback, no model)
                   + ASK_CJ (critical with no model; repeatedly unreliable reasoning)
                   + deferral queue (pending) with later drain
        │
        ├─► K06 Routines (CJ-approved, verified)      ─┐
        ├─► K08 Reasoning service (model = proposer)    ├─► Proposal (status: proposed / rejected / replacement)
        └─► STRUCTURED / ASK_CJ (rule)                 ─┘
                                  │
                                  ▼
                 v2 AUDIT: constraint check (fails closed on unknown constraints)
                           evidence-precondition check (OBSERVED/VERIFIED facts)
                           "model dismissed failure" → escalate
                                  │
                                  ▼
                 K09 Verification (ShadowExecutor: never executes) ─► Observability, comparisons
 K04 World model: facts with provenance (OBSERVED, VERIFIED, STATED_BY_CJ, MODEL_GENERATED);
                  a model output is never stored as a verified fact
 K10 Objectives: CJ's goals and constraints, which drive active constraints
 Snapshot: export / verify / selective import (E02 continuity; Phoenix vault)
```

**The separation that matters most.**
- *Model proposals*: data, with status and provenance.
- *Verified facts*: observed or confirmed.
- *Authorised actions*: none in the kernel. Shadow only; consequential actions go only through the assistant's Gate 0 with CJ's approval.

Round 4 made this separation explicit in storage (`Proposal.status`, rejected proposals kept with notes) and checks it on every proposal.

## 2. What Round 4's evidence says about the architecture

| Question | Evidence | Status |
|---|---|---|
| Do repeated novel events get re-assessed? | held-out novel-repeat 0.73 (v1 0.18) | improved; the limit is now model accuracy |
| Can a model silently override constraints? | v2: 0 violations across all held-out runs (v1: 0.6–1.1 per run) | fixed in simulation |
| Are misleading model outputs caught? | misled 1.7 vs 6.3 (v1) vs 14.4 (model on every event) | improved; evidence preconditions must be declared per action |
| Is failure/uncertainty recognised? | deferral + late fixes (eventual > immediate accuracy); critical events go to CJ in outages | improved; human-contact cost is too high with a weak model (H6) |
| Does the memory help over long runs? | **E02: a fresh kernel beat a long-running one late in the run**: a self-reinforcing escalation loop | **defect**; v2.1 fix proposed, not applied (needs a new held-out set) |
| Does transferring state across a model swap help? | E02 Part A: no measurable outcome benefit; drift lower | inconclusive; the domain lacks long-lived state |

## 3. Originality investigation, updated

The Round 3 assessment (`ORIGINALITY_ROUND3.md`) stands. The Round 4 additions, rated the same way:

| Round 4 mechanism | Closest prior art | Rating |
|---|---|---|
| Per-signature significance memory (habituation keyed on content and past conclusions) | habituation / novelty detection in robotics and anomaly detection; alert deduplication and suppression in SIEM/monitoring tools; case-based reasoning | **engineering** |
| Constraint checking of model proposals with declared fallbacks; fail-closed unknown constraints | safety shields (safe RL), runtime verification, policy engines (e.g. OPA-style policy-as-code), guardrail frameworks for LLM agents | **not original**; a standard pattern applied carefully |
| Evidence-precondition audit of proposed actions | STRIPS-style action preconditions (1971), plan monitoring and execution checking | **not original** |
| Deferral queue + escalation when reasoning is unavailable or unreliable | learning-to-defer / selective prediction; human-in-the-loop escalation; job queues | **engineering** |
| Provenance-labelled state transfer across model swaps (E02) | data provenance (W3C PROV), event sourcing, agent memory systems (MemGPT/Letta, ExpeL, Memento) | **engineering**; E02 found no measured benefit yet |
| Independent evaluation for self-improvement (D16) | CI/CD gating, held-out evaluation, red-team/eval suites, canary releases | **conventional by design** |

**Conclusion, stated plainly.** Nothing built in Round 4 is a novel scientific contribution. The value is in a careful, measured combination, and in honest negative results (the escalation loop; the null continuity result). The Round 3 candidate M1 (interventional failure attribution) remains the only idea rated "incremental at best". It has not been implemented.

No claims of consciousness, identity or a "self" are made anywhere in this work.
