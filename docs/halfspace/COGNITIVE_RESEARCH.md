# PinPoint cognitive research: from event classification to a persistent cognitive architecture

*Research plan. A proposal, not results. No intelligence improvement is claimed here. Every capability below must earn its place through experiments with independent evaluation, unfamiliar scenarios and reproducible runs.*

## 1. Where PinPoint actually is (honest baseline)

What exists and is measured, with simulated models:
- a kernel that decides **when** to think (no action, routine, observe, structured response, reason, ask CJ);
- a world model with provenance;
- constraint and evidence audits of model proposals;
- deferral and late correction;
- verified routines;
- snapshots across model swaps;
- an independent evaluator that has already rejected one of its claims.

What it is **not** yet:
- It classifies single events. It does not reason over many steps, form hypotheses, plan, pursue objectives over days, or learn from outcomes.
- **Its best contradiction handling has hit a limit** (`CONTRADICTIONS_V23.md`). Counting readings cannot separate a recovery from a contradiction, because it uses no notion of time, cause or source behaviour. This is the clearest evidence that more rules won't do; it needs reasoning.
- All results so far are simulated. No real model has been run (laptop session pending).

## 2. Established research used as the baseline

| Capability | Established work | What it gives | Known limitation that matters here |
|---|---|---|---|
| Overall architecture | Soar (Laird, Newell, Rosenbloom, 1987); ACT-R (Anderson); Global Workspace / LIDA (Baars; Franklin); CoALA, "Cognitive Architectures for Language Agents" (Sumers et al., 2023) | working memory + long-term memories + a decision cycle; CoALA maps LLM agents onto that frame | classic architectures need hand-built knowledge; LLM agents have the opposite problem (fluent but unreliable, little persistent structure) |
| Multi-step reasoning, acting | ReAct (Yao et al., 2022); Tree of Thoughts (Yao et al., 2023) | interleaving reasoning with tool use; search over reasoning paths | cost grows quickly; errors compound; no built-in verification |
| Learning from mistakes | Reflexion (Shinn et al., 2023); ExpeL; Voyager's skill library (Wang et al., 2023) | verbal lessons and reusable skills without retraining | lessons are self-judged and can encode wrong conclusions, the same failure E02 found in inherited assessments |
| Long-term memory, continuity | Generative Agents memory stream (Park et al., 2023); MemGPT/Letta (Packer et al., 2023) | retrieval by recency, importance and relevance; paging context | memory is text; no provenance, so model guesses and verified facts mix |
| Objectives over time | BDI agents (Rao & Georgeff, 1995); HTN planning and plan repair | beliefs, desires, intentions; commitment strategies; repairing plans instead of replanning from scratch | hand-written plan libraries; brittle in unfamiliar situations |
| Causal reasoning, hypotheses | Pearl's causal models and interventions; model-based diagnosis (de Kleer & Williams, 1987); active learning / value of information | distinguishing correlation from cause; choosing the test that best separates hypotheses | needs a causal model; LLM causal claims are often confident and wrong |
| Knowing what it doesn't know | selective prediction / learning to defer; calibration; SelfAware (Yin et al., 2023) | abstaining and escalating when uncertain | self-reported confidence from LLMs is poorly calibrated |

**Position.** None of these mechanisms is new, and PinPoint will not claim them as original. What could still be worth research is how they are combined under two constraints that most agent work doesn't impose:
- every belief carries provenance, and model output is never silently trusted;
- every claimed improvement is judged independently.

## 3. Proposed integrated architecture (one system, not separate features)

```
                         ┌─────────────── persistent store (versioned, provenance on everything) ───────────────┐
                         │ WORLD MODEL      facts (observed / verified / stated by CJ / model-generated)         │
                         │ CAUSAL MODEL     systems, projects, dependencies, known cause→effect links + strength │
                         │ OBJECTIVES       CJ's goals, constraints, commitments (BDI-style intentions)          │
                         │ PLANS            current plan per objective, with assumptions it rests on             │
                         │ HYPOTHESES       open explanations: what would confirm or refute each                 │
                         │ EPISODES         decisions + what happened after (outcomes, verified or not)          │
                         │ LESSONS          rules distilled from episodes: adopted only after they pass evaluation│
                         │ KNOWN UNKNOWNS   explicit gaps: questions it can't answer yet, and who/what could       │
                         └───────────────────────────────────────────────────────────────────────────────────────┘
                                       ▲ read/write through one cycle, with ownership per table (as today)
 events ─► ATTENTION ─► ARBITRATION (when to think, how much) ─► one of:
              │                         • routine / structured response (cheap, verified)
              │                         • DIAGNOSE: generate hypotheses → choose the most informative check →
              │                           update beliefs (model proposes, evidence decides)
              │                         • PLAN / REPAIR: re-check plan assumptions against new facts; repair locally
              │                         • ASK: when a known unknown blocks progress and no check can resolve it
              ▼
         AUDIT (constraints, evidence, provenance) ─► shadow proposal ─► human / Gate 0
         OUTCOME TRACKING ─► episodes ─► candidate lessons ─► independent evaluation ─► adopted or discarded
```

How each requested capability maps onto this:
- **Multi-step reasoning, hypotheses and verification:** the diagnose loop. The model proposes hypotheses; the causal model and evidence rank checks by expected information; results update beliefs with provenance.
- **Causal reasoning:** explicit cause→effect links with strength, learned only from outcomes that were verified.
- **Dynamic planning and replanning:** plans store the assumptions they rest on. A new fact that breaks an assumption triggers local repair, not a full restart.
- **Objectives over long periods:** intentions persist in the store and are re-checked on every cycle (BDI commitment).
- **Learning from decisions:** every decision becomes an episode with its later outcome. Lessons are candidates until the evaluator accepts them. This avoids Reflexion's self-confirmed wrong lessons, and the inheritance problem found in E02.
- **Knowledge gaps:** explicit known unknowns. "I don't know X" becomes a first-class belief that drives looking something up or asking, instead of a guess.
- **Projects and systems:** the studio map from `STUDIO_OVERVIEW.md` lives in the causal and world models, kept current from the activity digest and backlogs.
- **Unfamiliar problems:** when no routine or lesson applies, the system falls back to diagnose/plan with explicit uncertainty, and the outcome becomes a new episode.
- **Model-independent continuity:** everything above lives in the store, not in the model. A model swap keeps beliefs, plans, hypotheses and lessons, with provenance. E02 showed that inherited conclusions need re-validation, so that becomes a rule.

## 4. Genuine limitations and risks (stated up front)

1. **Simulation ceiling.** Simulated worlds can only test what they model, and my own labels have been wrong twice already. This needs ideal-observer labelling (best decision given only the information available) and, eventually, independently authored scenarios.
2. **Real-model dependence.** Hypothesis generation and planning quality depend on the local model. Nothing is known about that until the laptop runs.
3. **Cost.** Search-heavy reasoning (Tree of Thoughts style) is expensive on an 8 GB laptop GPU. Arbitration must keep deciding *whether* deep reasoning is worth it.
4. **Lesson poisoning.** Learning from outcomes can learn the wrong thing from noisy outcomes. Hence evaluator-gated adoption, and lessons that expire.
5. **Same-author bias.** Until CJ or an independent agent writes evaluation scenarios, there is a shared blind spot.
6. **No consciousness or identity claims.** "Persistent intelligence" here means persistent state and behaviour, nothing more.

## 5. First experiment: "Studio Operations World" (to build next; pre-registered before any architecture code)

**Environment.** A simulated studio of 8–12 interdependent projects and systems, generated from the real dependency shapes in `STUDIO_OVERVIEW.md` but with synthetic content. It runs for 30–90 simulated days, with:
- hidden causal faults (for example a dependency update that breaks two builds; a flaky probe);
- objectives that last weeks;
- disruptions that invalidate plans;
- contradictory reports with a real hidden state (ideal-observer labels);
- a model swap halfway through;
- questions whose answers aren't in the data, where the right move is to say so.

**Arms.**
- A: model on every step (ReAct-style);
- B: A + Reflexion-style self-lessons;
- C: plan cache;
- D: current kernel v2.2;
- E: the integrated architecture, introduced component by component, so each part's contribution is measured.

**Pre-registered measures.**
- objective completion and maintenance over time;
- diagnosis accuracy per check spent;
- replanning success after disruptions;
- repeated-mistake rate (the same failure type again after it was seen once);
- calibration of stated uncertainty (Brier score) and correct "I don't know" rate;
- model calls and tokens;
- continuity after the model swap;
- critical errors and constraint violations (must stay 0).

**Evaluation.**
- development worlds for building;
- sealed worlds with different project shapes and fault types for the independent evaluator;
- a run once per candidate;
- every metric reported, including the ones that get worse.

## 6. Order of work

1. A **stateful world simulator**: true component state that evolves for causal reasons; sources with their own noise and reliability. Labels come from it (ideal observer). The current generator draws events independently, so it can't provide this (`CONTRADICTIONS_V23.md`).
2. Studio Operations World generator + baselines A–D, then pre-register.
3. Episodes and outcome tracking (needed by everything that learns).
4. Hypotheses + diagnose loop, with known unknowns.
5. Plans with assumptions + repair; persistent objectives.
6. Evaluator-gated lessons.
7. Real-model runs on the laptop, within approved budgets.
