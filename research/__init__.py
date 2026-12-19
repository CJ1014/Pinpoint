"""PinPoint research harness (Gate 3A).

Independent of production: nothing in ``pinpoint/`` imports this package, and
it never executes actions. Arm E drives the real shadow kernel
(``pinpoint.kernel``) with an in-memory store; the other arms are written
here from the same shared domain description (``scenarios.DOMAIN``).

    research/scenarios.py   seeded event streams with ground-truth labels
    research/models.py      simulated model, local Ollama chooser, answer cache
    research/arms.py        arms A-E
    research/metrics.py     per-run metrics
    research/stats.py       paired bootstrap
    research/e01.py         E01 runner (checkpoint, pause/stop, budget, export)
    research/e00_bench.py   E00 local model benchmark (Ollama)
    research/configs/       versioned configs

See docs/halfspace/RESEARCH_HARNESS.md.
"""
