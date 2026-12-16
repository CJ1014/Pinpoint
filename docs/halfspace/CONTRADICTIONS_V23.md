# Contradiction handling: v2.3 trial and the limit it found

*Development data only. The sealed realistic held-out set (`research/sealed/heldout_v5_realistic`, frozen at `10bde48`) was **deliberately not used**, because the candidate would very likely fail a pre-registered criterion and a sealed set can only be used once.*

## What was tried

v2.3 is opt-in and **not accepted**. It changes one rule: an even split between independent sources is a contradiction **whichever value dissents**, and a strict majority settles it. v2.2 let a "back to normal" reading win ties.

## Development results (20 seeds; simulated models)

| Strong profile | v2.1 | v2.2 | v2.3 |
|---|---|---|---|
| Realistic contradictions: split recognised | 0.99 | 0.63 | 0.80 |
| Realistic contradictions: resolution accepted | 0.55 | 0.96 | 0.92 |
| Routine events (realistic dev) | 0.92 | 0.98 | **0.90** |
| Overall accuracy (realistic dev) | 0.899 | **0.911** | 0.900 |
| Overall accuracy (original dev) | 0.925 | **0.945** | 0.928 |

Critical accuracy and missed needs are essentially unchanged across all three versions.

## The limit (the significant finding)

Every rule that only counts readings trades one category against another. The reason is in the labels, not in the rules:
- A "down" from one source followed by an "up" from another is labelled **observe** when the generator calls it a contradiction.
- The **same pattern** is labelled **nothing to do** when the "up" is a routine reading that happens to follow an outage report.

From the evidence the kernel can see, the two are indistinguishable, so no rule can get both right. Further rule tuning would be fitting the labelling convention, not improving judgement.

## Root cause, one level deeper

The scenario generator draws each event independently by category. There is **no hidden world state that persists from one event to the next**: an outage and a later "up" reading are unrelated draws. So "the best decision given what could be known" isn't even defined for most events, and every scenario family since the first one has inherited this.

**Fix:** a **stateful world simulator**, in which components have a true state that changes over time for causal reasons, and sources observe it with their own noise and reliability. Labels then come from that state. This is the same simulator the Studio Operations World needs (`COGNITIVE_RESEARCH.md` §5), so the two are one piece of work.

## Next (evaluation first, then reasoning)

1. **Ideal-observer labels.** The simulator knows the true server state. Label each event with the decision that is best given only the information available at that moment: the readings so far, their timing and their sources. Where the evidence really is split, the right answer is "observe"; where it isn't, act on it.
2. Re-baseline v2.1–v2.3 against those labels on development data.
3. Only then build reasoning that goes beyond counting: the timing of readings (a recovery follows an outage; a contradiction is simultaneous disagreement), and per-source reliability learned from later independent readings. That last part needs a generator where some sources really are systematically flaky; today's realistic generator has none, so learning there would be meaningless.
4. Then use the sealed set once.
