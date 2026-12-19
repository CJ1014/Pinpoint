# Originality investigation (Round 3)

Rule from the Round 2 response: do not inflate ratings, and do not confuse successful software
with scientific originality. Ratings use four levels:

- **not original**: already done
- **engineering**: a known idea applied to this setting
- **incremental**: a small, testable variation on published work
- **potentially novel**: no close prior art found, after a real search

A rating is a statement about what was found in this search, not proof that nothing else exists.

## Prior art checked this round (web, December 2026)

| Work | What it does | Relevance |
|---|---|---|
| SELF-DISCOVER, Zhou et al., arXiv 2402.03620 (NeurIPS 2024) | the LLM selects and composes atomic reasoning modules into a task-level structure | "reorganising cognition" for reasoning tasks is published |
| Meta-Reasoner, Sui et al., arXiv 2502.19918 (v5, Dec 2025) | a meta-level reasons about progress and redirects strategy, with a policy learned by a contextual bandit | experience-driven strategy selection at inference time, without changing weights, is published |
| Rational Metareasoning (RaM), De Sabbata, Sumers, Griffiths, arXiv 2410.05563 | value-of-computation reward; the model learns to reason only when it helps (20–42% fewer tokens) | "think only when worth it" is published (trained) |
| SelfAware, Yin et al., arXiv 2305.18153 (Findings ACL 2023) | do LLMs recognise unanswerable questions | knowledge-gap recognition from self-report is published, with a known gap to humans |
| Cognitive vs executive failure in agents (KAPRO, arXiv 2606.20661); knowing-doing gap in tool use (arXiv 2605.14038); MIRROR (arXiv 2604.19809) | separate "doesn't know what is needed" from "knows but does not act" | the closest prior art to knowledge-gap vs strategy-failure. These are recent preprints, so the numbers have not been verified here |
| Failure attribution in multi-agent systems (survey arXiv 2605.14892) | which agent or step caused a failure | related, but attributes blame rather than the *type* of failure |
| ExpeL (arXiv 2308.10144), Memento (arXiv 2508.16153) | learning from experience without fine-tuning: distilled insights, or a case bank with a learned retrieval policy | experience changing behaviour without retraining is published |
| Hearsay-II, Erman et al., ACM Computing Surveys 12(2), 1980 | blackboard: independent knowledge sources cooperating through a shared representation, with opportunistic control | "cooperation through representation" dates to the 1970s |
| Agentic Plan Caching; AutoMix (from the Round 2 doc) | reuse plans; route between models with self-verification | baselines D and a future two-model cascade |

## The six questions

| Question | Closest prior art | Rating for PinPoint's current approach |
|---|---|---|
| 1. Recognising that the cognitive process is inadequate | Meta-Reasoner (progress monitoring), AutoMix self-verification, learning-to-defer | **engineering** today: arbitration v1 has no self-assessment. Mechanism M3 below is **incremental at best** |
| 2. Experience changing strategy without retraining | Meta-Reasoner (CMAB), ExpeL, Memento, APC | **not original** as a general claim. Verified-outcome routine promotion is **engineering** (Soar chunking, Voyager) |
| 3. Reorganising cognition | SELF-DISCOVER, Meta-Reasoner | **not original** |
| 4. Coherent objectives while components change | runtime verification, safety shields (safe RL), constitutional checks | **engineering**. E01 shows the kernel does *not* yet do this (H4 failed) |
| 5. Cooperation through representation | Hearsay-II blackboard, later blackboard systems, LLM blackboard agents | **not original**. PinPoint's provenance-typed world model is a sensible engineering choice |
| 6. Telling a knowledge gap from a strategy failure | KAPRO, knowing-doing gap work, SelfAware | **incremental** for the interventional mechanism (M1), if it holds up against KAPRO-style probes |

## Candidate mechanisms (10-field template)

### M1 — Interventional failure attribution (knowledge gap vs strategy failure)

1. **Prior art:** KAPRO (cognitive vs executive), knowing-doing gap, SelfAware (self-report),
   MAS failure attribution, Meta-Reasoner (strategy redirection).
2. **Unresolved problem:** these mostly *measure* the two failure types with probes or
   self-report, or attribute blame to a step. An always-on agent needs to *decide*, after a
   failure and cheaply, whether to gather information or to change approach.
3. **Mechanism:** after a verified failure, run two bounded counterfactual probes:
   - (a) the *same strategy* with the missing evidence added from the world model. These are
     facts with OBSERVED/VERIFIED provenance that were absent from the original request.
   - (b) a *different strategy* with the *same evidence*.

   Success only under (a) means a gap: route to OBSERVE_MORE, retrieval or asking CJ. Success
   only under (b) means a strategy failure: update the strategy statistics. Both or neither
   counts as unresolved. The attribution is recorded with provenance.
4. **Distinction:** attribution by intervention on provenance-tracked inputs, not by
   self-report. The world model's provenance is what tells us which evidence the model did not
   have.
5. **Falsifiable hypothesis:** on a labelled failure set, interventional attribution beats
   self-report attribution by ≥ 15 percentage points, and cuts recovery attempts by ≥ 20%,
   within a budget of ≤ 2 extra model calls per failure.
6. **Baselines:** model self-report ("was it missing info or the wrong approach?"), a
   KAPRO-style pre-registration probe, always-retry, always-gather.
7. **Evaluation:** attribution accuracy against injected ground truth (failures created by
   removing a fact vs by forcing a bad strategy), recovery steps, and extra calls.
8. **Feasibility:** high in the E01 harness. Failure injection already exists; it needs a
   strategy library of at least 2 strategies.
9. **Contribution if it works:** a small, practical method for always-on agents. Incremental.
10. **Rejection conditions:** gain over self-report below 15 points, or extra calls above 2 per
    failure, or KAPRO-style probing matching it at the same cost.

### M2 — Verified-outcome mode selection (including "do not think")

1. **Prior art:** Meta-Reasoner (CMAB over strategies), RaM (trained value of computation),
   AutoMix (POMDP routing), APC, rational metareasoning (Russell & Wefald).
2. **Unresolved problem:** most work selects *how* to reason for a posed task. An always-on agent
   must also choose whether to reason at all for unrequested events. Outcomes are delayed, and
   only some are verifiable.
3. **Mechanism:** a contextual bandit per situation class over REASON / ROUTINE / OBSERVE_MORE /
   NO_ACTION. Only *verified* outcomes give reward. Unverified ones are excluded, never assumed
   successful. Objective constraints act as a hard filter on the arms.
4. **Distinction:** "no reasoning" is one of the options, rewards come only from verification,
   and constraints are hard. These are small differences from Meta-Reasoner.
5. **Hypothesis:** compared with fixed arbitration v1, M2 reduces missed_need by ≥ 30% at equal
   or fewer calls after 500 events. Measured in E01-style streams with a drifting mix.
6. **Baselines:** A–D, arbitration v1, and a bandit that also counts unverified outcomes.
7. **Evaluation:** E01 metrics over time (learning curves), with a held-out scenario mix.
8. **Feasibility:** high (CPU only in simulation).
9. **Contribution:** engineering to incremental.
10. **Rejection:** no improvement over v1 with fixed rules, or no gain from verified-only reward
    over counting unverified outcomes.

### M3 — Replay audit of skipped reasoning (recognising an inadequate process)

1. **Prior art:** off-policy evaluation, learning-to-defer, AutoMix self-verification, active
   learning.
2. **Unresolved problem:** an always-on agent rarely learns about the events it *chose not to
   think about*. E01 found exactly this: repeated novel events were missed silently.
3. **Mechanism:** when the GPU is idle and within budget, sample a small fraction of past
   NO_ACTION and ROUTINE decisions. Replay them through the model offline, never acting on the
   result. Estimate the missed-reasoning rate per situation class, and lower the attention
   threshold for a class whose estimated miss rate is above a target, with a confidence bound.
4. **Distinction:** applies off-policy auditing to the decision *not to deliberate*, in an
   always-on assistant.
5. **Hypothesis:** with a replay budget of ≤ 5% of events, the estimated per-class miss rate is
   within ±5 points of the truth, and threshold adjustment cuts missed_need by ≥ 25%.
6. **Baselines:** no audit, random threshold lowering, always reasoning on novel types.
7. **Evaluation:** E01 harness with ground truth.
8. **Feasibility:** high in simulation. On the laptop it costs model minutes, so it needs a budget.
9. **Contribution:** incremental.
10. **Rejection:** estimate error above ±5 points at a 5% budget, or no reduction in missed need.

## Summary

**Nothing in PinPoint is currently original research.** The implemented kernel is engineering on
well-known ideas: blackboard/world model, plan caching, routines from verified experience, and
rule-based metareasoning.

M1 and M3 are the most defensible next questions. Both are rated **incremental** and both can be
tested CPU-only in the existing harness. That would be E02 work, which needs a new authorisation.
