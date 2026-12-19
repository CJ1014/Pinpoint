"""Kernel snapshots (D11 continuity, D15 Phoenix vault)."""

import copy

import pytest

from pinpoint.kernel import snapshot as SN
from pinpoint.kernel.objectives import Objective
from pinpoint.kernel.runtime import Kernel
from pinpoint.kernel.store import Store
from pinpoint.kernel.world import MODEL_GENERATED, OBSERVED


def _kernel():
    k = Kernel(clock=lambda: 1000.0, estop=lambda: False, policy="v2")
    k.boot()
    k.world.assert_fact("web", "status", "up", OBSERVED, evidence="probe")
    k.world.assert_fact("disk", "cause", "logs", MODEL_GENERATED, model_id="m1", confidence=0.6)
    k.objectives.add(Objective("keep web up", constraints=["no_restart"], status="active"))
    k.arbiter.memory.conclude("sig1", "t", "action")
    return k


def test_roundtrip_preserves_provenance_and_parts():
    k = _kernel()
    snap = SN.loads(SN.dumps(SN.export(k.store)))
    s2 = Store()
    n = SN.import_into(s2, snap)
    assert n["facts"] == 2 and n["objectives"] == 1 and n["assessments"] == 1
    prov = {r["subject"]: r["provenance"] for r in s2.query("SELECT subject, provenance FROM facts")}
    assert prov == {"web": OBSERVED, "disk": MODEL_GENERATED}    # never upgraded


def test_tamper_detected():
    snap = SN.export(_kernel().store)
    bad = copy.deepcopy(snap)
    bad["parts"]["facts"][1]["provenance"] = "VERIFIED"
    with pytest.raises(SN.SnapshotError, match="digest"):
        SN.import_into(Store(), bad)
    bad2 = copy.deepcopy(snap)
    bad2["parts"]["facts"][1]["provenance"] = "VERIFIED"
    bad2["digest"] = SN._digest({k: v for k, v in bad2.items() if k not in ("digest", "mac")})
    with pytest.raises(SN.SnapshotError, match="manifest"):
        SN.verify(bad2)


def test_key_authenticates():
    snap = SN.export(_kernel().store, key=b"offline-key")
    SN.verify(snap, key=b"offline-key")
    with pytest.raises(SN.SnapshotError, match="authentication"):
        SN.verify(snap, key=b"other")
    with pytest.raises(SN.SnapshotError, match="authentication"):
        SN.verify(SN.export(_kernel().store), key=b"offline-key")      # unsigned


def test_selective_import_and_events_refused():
    k = _kernel()
    snap = SN.export(k.store, parts=list(SN.PARTS) + ["events"])
    s2 = Store()
    assert SN.import_into(s2, snap, parts=["facts"]) == {"facts": 2}
    assert s2.query("SELECT COUNT(*) AS n FROM objectives")[0]["n"] == 0
    with pytest.raises(SN.SnapshotError, match="evidence"):
        SN.import_into(Store(), snap, parts=["events"])


def test_newer_schema_and_garbage_refused():
    snap = SN.export(_kernel().store)
    snap["schema_version"] = 99
    snap["digest"] = SN._digest({k: v for k, v in snap.items() if k not in ("digest", "mac")})
    with pytest.raises(SN.SnapshotError, match="newer"):
        SN.verify(snap)
    with pytest.raises(SN.SnapshotError):
        SN.loads("{not json")
    with pytest.raises(SN.SnapshotError):
        SN.verify({"format": "x"})
