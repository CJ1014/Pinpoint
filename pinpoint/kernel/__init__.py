"""PinPoint intelligence kernel — Gate 2A, isolated shadow mode.

K01 runtime.py        lifecycle, the cognitive cycle
K02 events.py         typed events, priority queue, routing, hash-chained recording
K03 store.py          versioned SQLite store: integrity, recovery, ownership
K04 world.py          entities, relationships, observations, changes, uncertainty,
                      evidence versus model claims
K05 objectives.py     dependencies, constraints, progress, interruptions, completion
K06 cognition.py      provider-independent model interface (bounded, structured)
K07 arbitration.py    baseline selective cognition (+ routines.py)
K08 verification.py   hypothetical verification via the Gate 0 classifier
K09 observability.py  decisions, metrics, shadow-versus-assistant comparison
K10 resources.py      call/token/time/GPU/memory/event-rate limits
    shadow.py         technical enforcement of shadow mode

The kernel does not touch, import or modify the existing assistant. It cannot
execute actions. See docs/halfspace/KERNEL_IMPLEMENTATION_ROUND3.md.
"""

from pinpoint.kernel.runtime import Kernel, open_kernel  # noqa: F401
