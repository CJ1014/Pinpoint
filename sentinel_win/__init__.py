"""Sentinel for Windows: independent emergency control prototype.

Deliberately independent of PinPoint: nothing here imports ``pinpoint``. It is
a deterministic controller (no model, no learning) that:

* starts dummy workers under a separate, standard Windows test account
  (CJ-approved), inside a Job Object that does not allow breakaway;
* applies S1 suspend, S4 terminate and S5 quarantine;
* verifies each level by two independent means: the Job Object's own
  process accounting, and a system-wide scan of every process owned by the test
  account (catches anything that escaped the job);
* keeps its control state in CJ's profile, where the test account cannot write.

It never touches CJ's account, passwords or admin rights, and it creates no
service, scheduled task or startup entry. It is a prototype for dummy workers
only. It does not supervise PinPoint.
"""
