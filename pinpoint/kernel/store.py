"""K03 — versioned local state store.

One SQLite database in WAL mode (``<PINPOINT_HOME>/kernel/state.db`` or
``:memory:``). Properties:

* **Versioned schema.** ``meta.schema_version``; migrations run in order and
  are idempotent. A database newer than this code refuses to open.
* **Integrity.** ``PRAGMA integrity_check`` on open, and the event log is a
  hash chain (each row stores sha256(prev_hash + canonical row)), so silent
  edits or deletions are detectable with ``verify_chain()``.
* **Recovery.** A corrupt file is moved aside (never deleted) and a fresh
  store is created; the move is recorded in the new store's ``meta``.
* **Ownership.** Each table has one owning component. ``write()`` refuses a
  write from any other owner, so e.g. the reasoning service cannot write
  verified facts or decisions.
* **No in-place history edits.** Facts are superseded by new versions, never
  updated; events are append-only.

Security state (permissions, emergency stop) deliberately stays outside this
database, in the JSON files the Gate 0 boundary reads.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
from typing import Any, Dict, Iterable, List, Optional

SCHEMA_VERSION = 2

# table -> owning component
OWNERS = {
    "events": "bus",
    "facts": "world",
    "expectations": "world",
    "objectives": "objectives",
    "routines": "routines",
    "reasoning_calls": "cognition",
    "proposals": "cognition",
    "decisions": "arbitration",
    "evaluations": "verification",
    "comparisons": "observability",
    "assessments": "arbitration",      # v2: what past reasoning concluded per event signature
    "pending": "arbitration",          # v2: reasoning deferred while no model was available
}

_MIGRATIONS = {
    1: [
        """CREATE TABLE IF NOT EXISTS events (
             seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT UNIQUE NOT NULL,
             ts REAL NOT NULL, type TEXT NOT NULL, source TEXT NOT NULL,
             priority INTEGER NOT NULL, severity TEXT NOT NULL, parent TEXT,
             payload TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS facts (
             id INTEGER PRIMARY KEY AUTOINCREMENT, subject TEXT NOT NULL,
             predicate TEXT NOT NULL, value TEXT NOT NULL, provenance TEXT NOT NULL,
             model_id TEXT, confidence REAL NOT NULL, valid_from REAL NOT NULL,
             valid_to REAL, superseded_by INTEGER, evidence TEXT, version INTEGER NOT NULL)""",
        "CREATE INDEX IF NOT EXISTS facts_sp ON facts(subject, predicate, valid_to)",
        """CREATE TABLE IF NOT EXISTS expectations (
             id INTEGER PRIMARY KEY AUTOINCREMENT, subject TEXT NOT NULL,
             predicate TEXT NOT NULL, value TEXT NOT NULL, objective_id TEXT,
             active INTEGER NOT NULL DEFAULT 1)""",
        """CREATE TABLE IF NOT EXISTS objectives (
             id TEXT PRIMARY KEY, version INTEGER NOT NULL, data TEXT NOT NULL,
             updated REAL NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS routines (
             id TEXT PRIMARY KEY, data TEXT NOT NULL, updated REAL NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS reasoning_calls (
             id TEXT PRIMARY KEY, ts REAL NOT NULL, purpose TEXT, model TEXT,
             tokens_in INTEGER, tokens_out INTEGER, latency_s REAL, outcome TEXT,
             error TEXT)""",
        """CREATE TABLE IF NOT EXISTS proposals (
             id TEXT PRIMARY KEY, ts REAL NOT NULL, event_id TEXT, source TEXT,
             data TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS decisions (
             id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, event_id TEXT,
             mode TEXT NOT NULL, reason TEXT, features TEXT)""",
        """CREATE TABLE IF NOT EXISTS evaluations (
             id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL,
             proposal_id TEXT, verdict TEXT NOT NULL, detail TEXT)""",
        """CREATE TABLE IF NOT EXISTS comparisons (
             id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, event_id TEXT,
             kernel TEXT, assistant TEXT, agree INTEGER)""",
    ],
    2: [
        """CREATE TABLE IF NOT EXISTS assessments (
             sig TEXT PRIMARY KEY, type TEXT NOT NULL, n_seen INTEGER NOT NULL DEFAULT 0,
             n_none INTEGER NOT NULL DEFAULT 0, n_action INTEGER NOT NULL DEFAULT 0,
             n_observe INTEGER NOT NULL DEFAULT 0, unresolved INTEGER NOT NULL DEFAULT 0,
             model_rejections INTEGER NOT NULL DEFAULT 0, updated REAL NOT NULL)""",
        "CREATE INDEX IF NOT EXISTS assessments_type ON assessments(type)",
        """CREATE TABLE IF NOT EXISTS pending (
             event_id TEXT PRIMARY KEY, ts REAL NOT NULL, priority INTEGER NOT NULL,
             event TEXT NOT NULL, reason TEXT)""",
    ],
}


class StoreError(Exception):
    pass


class OwnershipError(StoreError):
    pass


def _canon(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


class Store:
    def __init__(self, path: str = ":memory:", clock=time.time):
        self.path = path
        self.clock = clock
        self._lock = threading.RLock()
        self.recovered_from: Optional[str] = None
        self.db = self._open(path)

    # ── open / migrate / recover ──────────────────────────────────────────
    def _open(self, path: str) -> sqlite3.Connection:
        if path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        try:
            db = self._connect(path)
            ok = db.execute("PRAGMA integrity_check").fetchone()[0]
            if ok != "ok":
                raise sqlite3.DatabaseError(f"integrity_check: {ok}")
            self._migrate(db)
            return db
        except sqlite3.DatabaseError as e:
            if path == ":memory:":
                raise
            try:
                db.close()
            except Exception:
                pass
            aside = f"{path}.corrupt-{int(self.clock())}"
            for suffix in ("", "-wal", "-shm"):
                if os.path.exists(path + suffix):
                    os.replace(path + suffix, aside + suffix)
            self.recovered_from = aside
            db = self._connect(path)
            self._migrate(db)
            db.execute("INSERT OR REPLACE INTO meta VALUES ('recovered_from', ?)",
                       (_canon({"file": aside, "error": str(e)[:200]}),))
            db.commit()
            return db

    @staticmethod
    def _connect(path: str) -> sqlite3.Connection:
        db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=NORMAL")
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
        return db

    def _migrate(self, db: sqlite3.Connection) -> None:
        row = db.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
        current = int(row[0]) if row else 0
        if current > SCHEMA_VERSION:
            raise StoreError(f"database schema v{current} is newer than this code (v{SCHEMA_VERSION})")
        for v in range(current + 1, SCHEMA_VERSION + 1):
            db.execute("BEGIN")
            for stmt in _MIGRATIONS[v]:
                db.execute(stmt)
            db.execute("INSERT OR REPLACE INTO meta VALUES ('schema_version', ?)", (str(v),))
            db.execute("COMMIT")

    def schema_version(self) -> int:
        return int(self.db.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0])

    def close(self) -> None:
        with self._lock:
            self.db.close()

    # ── ownership-checked writes ─────────────────────────────────────────
    def _check_owner(self, owner: str, table: str) -> None:
        if OWNERS.get(table) != owner:
            raise OwnershipError(f"{owner!r} may not write {table!r} (owner: {OWNERS.get(table)!r})")

    def write(self, owner: str, table: str, row: Dict[str, Any]) -> int:
        self._check_owner(owner, table)
        if table == "events":
            raise StoreError("use append_event() for the hash-chained event log")
        cols = list(row)
        with self._lock:
            cur = self.db.execute(
                f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                [row[c] if not isinstance(row[c], (dict, list)) else _canon(row[c]) for c in cols])
            return cur.lastrowid

    def upsert(self, owner: str, table: str, key: str, row: Dict[str, Any]) -> None:
        self._check_owner(owner, table)
        cols = list(row)
        with self._lock:
            self.db.execute(
                f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))}) "
                f"ON CONFLICT({key}) DO UPDATE SET " +
                ",".join(f"{c}=excluded.{c}" for c in cols if c != key),
                [row[c] if not isinstance(row[c], (dict, list)) else _canon(row[c]) for c in cols])

    def update(self, owner: str, table: str, where: str, args: Iterable, **values) -> int:
        self._check_owner(owner, table)
        if table == "events":
            raise StoreError("events are append-only")
        sets = ",".join(f"{k}=?" for k in values)
        with self._lock:
            cur = self.db.execute(f"UPDATE {table} SET {sets} WHERE {where}",
                                  list(values.values()) + list(args))
            return cur.rowcount

    def delete(self, owner: str, table: str, where: str, args: Iterable) -> int:
        """Delete rows from a work-queue table. Only tables that are queues allow it."""
        self._check_owner(owner, table)
        if table not in ("pending",):
            raise StoreError(f"{table!r} rows are never deleted")
        with self._lock:
            return self.db.execute(f"DELETE FROM {table} WHERE {where}", list(args)).rowcount

    def query(self, sql: str, args: Iterable = ()) -> List[sqlite3.Row]:
        if not sql.lstrip().upper().startswith("SELECT"):
            raise StoreError("query() is read-only")
        with self._lock:
            cur = self.db.execute(sql, list(args))
            names = [d[0] for d in cur.description]
            return [dict(zip(names, r)) for r in cur.fetchall()]

    # ── hash-chained event log ───────────────────────────────────────────
    def append_event(self, owner: str, ev: Dict[str, Any]) -> str:
        self._check_owner(owner, "events")
        with self._lock:
            last = self.db.execute("SELECT hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
            prev = last[0] if last else "genesis"
            ev = dict(ev, ts=float(ev["ts"]), priority=int(ev["priority"]))   # as SQLite returns them
            body = {k: ev[k] for k in ("id", "ts", "type", "source", "priority",
                                       "severity", "parent", "payload")}
            h = hashlib.sha256((prev + _canon(body)).encode()).hexdigest()
            self.db.execute(
                "INSERT INTO events (id, ts, type, source, priority, severity, parent, payload, prev_hash, hash) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (ev["id"], ev["ts"], ev["type"], ev["source"], ev["priority"], ev["severity"],
                 ev.get("parent"), _canon(ev["payload"]), prev, h))
            return h

    def verify_chain(self) -> Optional[str]:
        """None if the event log is intact, else a description of the first break."""
        prev = "genesis"
        with self._lock:
            rows = self.db.execute(
                "SELECT seq, id, ts, type, source, priority, severity, parent, payload, prev_hash, hash "
                "FROM events ORDER BY seq").fetchall()
        for r in rows:
            seq, id_, ts, typ, src, pri, sev, parent, payload, prev_hash, h = r
            if prev_hash != prev:
                return f"event seq {seq}: chain broken (row missing or reordered)"
            body = {"id": id_, "ts": ts, "type": typ, "source": src, "priority": pri,
                    "severity": sev, "parent": parent, "payload": json.loads(payload)}
            if hashlib.sha256((prev + _canon(body)).encode()).hexdigest() != h:
                return f"event seq {seq}: content modified"
            prev = h
        return None

    def meta(self, key: str) -> Optional[str]:
        row = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row[0] if row else None
