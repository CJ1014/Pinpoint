# Legacy source backups

These are the timestamped backups (`agent.py.bak_*`, `tools.py.bak_*`, `viewer.html.bak_*`)
that `modify_own_source` wrote into the repository root in April 2026. They include
the snapshots from 2026-04-23. That day, PinPoint's own self-edits cut `agent.py`
from 1398 lines to 86 and `tools.py` from 2252 to 183 (see `self_mod_log.txt`).

They were moved here unchanged with `git mv` in Halfspace Round 2 (Gate 1). Each
file's history is intact (`git log --follow archive/legacy_backups/<file>`).

They are not imported or run by anything. New backups from `modify_own_source`
still land in the root and are now git-ignored (`/*.bak_*`).
