# Kernel policy v2.2: source-weighed contradictions

*Simulated models; real kernel code. No hardware results.*

| Item | Ref |
|---|---|
| Sealed held-out v4 + acceptance criteria, frozen before any v2.2 code | `8c22c5d` (`research/sealed/heldout_v4/`, profile injected at run time) |
| v2.2 frozen | `6174801` |
| Independent evaluation (once) | `research/sealed/heldout_v4/SCORECARD_v22.md`: **ACCEPT** (all criteria, all profiles; tests pass; reproducible) |

## The change

v2.1 treated *any* recent disagreement between two sources as a contradiction, so a third source that settled a split was ignored and routine readings kept triggering "observe more". v2.2 weighs each source's latest confident reading inside the time window:

- **Moving away from normal** needs a strict majority of sources; an even split is a contradiction.
- **Returning to normal** is a contradiction only if it is outvoted.
- Readings below 0.5 confidence do not count.

**Tried and rejected on dev data:** requiring every source to agree before acting on a deviation. It fixed contradictory events but held back real outages behind a stale "up" reading, and critical accuracy fell from 0.892 to 0.859.

## Sealed held-out v4 (30 seeds × 250 events)

| Profile | v1 | v2.1 | **v2.2** |
|---|---|---|---|
| strong: accuracy / critical | 0.816 / 0.652 | 0.901 / 0.811 | **0.924** / 0.811 |
| strong: routine accuracy | 0.98 | 0.90 | **0.99** |
| strong: model calls / misled | 91.0 / 4.9 | 79.1 / 1.5 | **72.9 / 0.4** |
| medium: accuracy / routine | 0.784 / 0.97 | 0.875 / 0.88 | **0.900 / 0.98** |
| weak: accuracy / routine | 0.742 / 0.97 | 0.834 / 0.85 | **0.864 / 0.96** |

Unchanged from v2.1: critical accuracy, missed needs, 0 constraint violations, unneeded human contacts.

**The routine-accuracy gap to v1 is closed** (0.99 vs 0.98 on the strong profile), and v2's gains over v1 are kept: critical accuracy +0.16, missed needs halved, no violations.

## Costs, reported

- **Contradictory-event accuracy fell from 0.96 to 0.84 on the strong profile.** When 2 of 3 sources report a deviation, v2.2 acts (propose restart or notify) where the scenario's label expects "observe first". This is a deliberate tradeoff for critical accuracy, not an oversight.
- On an even split, a false "normal" reading is accepted.
- The sealed set was written by the same author as the kernel. It is sealed against tuning, but not against shared blind spots.
- Simulated models only. The real-model check waits on the laptop runs.
