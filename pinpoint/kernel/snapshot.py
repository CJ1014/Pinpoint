"""Kernel state snapshots: export, verify, import (Round 4, D11 and D15).

A snapshot is a JSON document holding selected kernel tables, a per-table
sha256 manifest and an overall digest. It is used for:

* **model-independent continuity (E02).** The state that should survive a model
  swap (current facts *with provenance*, objectives and their constraints,
  verified routines, assessment memory and deferred work) is moved into a
  fresh kernel that uses a different model.
* **Phoenix recovery (D15).** The snapshot is what the vault stores. ``verify``
  detects corruption; an optional HMAC key (kept offline, never in the
  snapshot) detects substitution.

Rules:
* Provenance labels are copied exactly. A MODEL_GENERATED fact stays
  MODEL_GENERATED after import; nothing is upgraded to VERIFIED on the way in.
* ``import_into`` refuses a snapshot that fails verification, one from a newer
  schema, or one whose key check fails when a key is given. There is no
  "import anyway".
* Import is selective (``parts``). Phoenix uses this to restore only the parts a
  human approves (no automatic restore of possibly compromised memory).
* The event log is not included by default. It is evidence, kept in the vault
  as a separate item, not replayed into a new kernel.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from typing import Any, Dict, Iterable, List, Optional

from pinpoint.kernel.store import OWNERS, SCHEMA_VERSION, Store

FORMAT = "pinpoint-kernel-snapshot/1"
PARTS = ("facts", "objectives", "routines", "assessments", "pending")
OPTIONAL_PARTS = ("events",)

_QUERIES = {
    "facts": "SELECT subject, predicate, value, provenance, model_id, confidence, valid_from, "
             "evidence, version FROM facts WHERE valid_to IS NULL ORDER BY id",
    "objectives": "SELECT id, version, data, updated FROM objectives ORDER BY id",
    "routines": "SELECT id, data, updated FROM routines ORDER BY id",
    "assessments": "SELECT * FROM assessments ORDER BY sig",
    "pending": "SELECT * FROM pending ORDER BY ts, event_id",
    "events": "SELECT * FROM events ORDER BY seq",
}


class SnapshotError(Exception):
    pass


def _canon(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode()


def _digest(body: Dict[str, Any]) -> str:
    return hashlib.sha256(_canon(body)).hexdigest()


def export(store: Store, parts: Iterable[str] = PARTS, key: Optional[bytes] = None,
           note: str = "") -> Dict[str, Any]:
    parts = list(parts)
    for p in parts:
        if p not in _QUERIES:
            raise SnapshotError(f"unknown part {p!r}")
    data = {p: [dict(r) for r in store.query(_QUERIES[p])] for p in parts}
    body = {
        "format": FORMAT,
        "schema_version": store.schema_version(),
        "created": time.time(),
        "note": note,
        "parts": data,
        "manifest": {p: hashlib.sha256(_canon(rows)).hexdigest() for p, rows in data.items()},
        "counts": {p: len(rows) for p, rows in data.items()},
    }
    snap = dict(body, digest=_digest(body))
    if key is not None:
        snap["mac"] = hmac.new(key, snap["digest"].encode(), hashlib.sha256).hexdigest()
    return snap


def verify(snap: Dict[str, Any], key: Optional[bytes] = None) -> None:
    """Raise SnapshotError unless the snapshot is intact (and authentic, if key given)."""
    if not isinstance(snap, dict) or snap.get("format") != FORMAT:
        raise SnapshotError("not a kernel snapshot")
    body = {k: v for k, v in snap.items() if k not in ("digest", "mac")}
    if _digest(body) != snap.get("digest"):
        raise SnapshotError("digest mismatch: snapshot modified or corrupted")
    for p, rows in snap["parts"].items():
        if hashlib.sha256(_canon(rows)).hexdigest() != snap["manifest"].get(p):
            raise SnapshotError(f"manifest mismatch in {p!r}")
    if key is not None:
        want = hmac.new(key, snap["digest"].encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(want, str(snap.get("mac", ""))):
            raise SnapshotError("authentication failed: snapshot not made with this key")
    if int(snap.get("schema_version", 0)) > SCHEMA_VERSION:
        raise SnapshotError("snapshot is from a newer schema than this code")


def dumps(snap: Dict[str, Any]) -> str:
    return json.dumps(snap, sort_keys=True, indent=1, default=str)


def loads(text: str) -> Dict[str, Any]:
    try:
        return json.loads(text)
    except ValueError as e:
        raise SnapshotError(f"unreadable snapshot: {e}") from None


def import_into(store: Store, snap: Dict[str, Any], parts: Optional[Iterable[str]] = None,
                key: Optional[bytes] = None) -> Dict[str, int]:
    """Copy the chosen parts into ``store`` (normally a fresh one). Returns rows written."""
    verify(snap, key)
    chosen = list(parts) if parts is not None else [p for p in PARTS if p in snap["parts"]]
    out: Dict[str, int] = {}
    for p in chosen:
        if p not in snap["parts"]:
            raise SnapshotError(f"part {p!r} not in snapshot")
        if p == "events":
            raise SnapshotError("the event log is evidence, not state: it is not imported")
        owner = OWNERS[p]
        n = 0
        for row in snap["parts"][p]:
            row = dict(row)
            if p == "facts":
                row.setdefault("valid_to", None)
                store.write(owner, "facts", row)
            elif p == "objectives":
                store.upsert(owner, "objectives", "id", row)
            elif p == "routines":
                store.upsert(owner, "routines", "id", row)
            elif p == "assessments":
                store.upsert(owner, "assessments", "sig", row)
            elif p == "pending":
                store.upsert(owner, "pending", "event_id", row)
            n += 1
        out[p] = n
    return out
