"""Phoenix Protocol prototype (Round 4, D15): vault, Recovery Mode, exercises.

RESEARCH PROTOTYPE. It runs only in disposable temporary directories and never
touches CJ's real PinPoint folder, accounts or computer. It exists to measure
the recovery design (time, completeness, integrity), not to be deployed.

Vault format (a directory, intended to be written to removable media and then
disconnected; while it is connected it is NOT offline):
    manifest.json   {"format", "created", "files": {relpath: {"sha256", "size"}},
                     "snapshot_sha256", "source_commit", "mac"}
    files/...       copied project files (code, config, docs; never secrets)
    kernel_snapshot.json   pinpoint.kernel.snapshot export (state, not the event log)

Trust anchor: a key held OFFLINE by CJ (for example printed, or on a second
USB stick kept separately). The manifest MAC is HMAC-SHA256(key, canonical
manifest). The key is never written into the vault. Without the key a vault
can only be checked for internal consistency, not authenticity.

Recovery Mode (``RecoveryMode``) is a restricted object, not a flag:
    - it has no network, tool, model or code-execution methods at all;
    - diagnostics are read-only;
    - restore writes only into a NEW staging directory, never over the target;
    - every write step needs an explicit human authorisation token, minted per
      plan by ``authorize(plan, typed_confirmation)``;
    - kernel memory is never restored automatically: only the parts CJ lists,
      and only from a vault whose MAC verifies;
    - promotion from staging to live is a separate, human-confirmed step.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

FORMAT = "pinpoint-phoenix-vault/1"
EXCLUDE_DIRS = {".git", "__pycache__", "output", "kernel_inbox", "venv", ".venv", "node_modules"}
EXCLUDE_NAMES = {".env", "credentials.json", "secrets.json"}
EXCLUDE_SUFFIX = (".key", ".pem", ".pfx")


class VaultError(Exception):
    pass


def _sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _canon(d) -> bytes:
    return json.dumps(d, sort_keys=True, separators=(",", ":")).encode()


def _walk(root: str) -> List[str]:
    out = []
    for dp, dns, fns in os.walk(root):
        dns[:] = sorted(d for d in dns if d not in EXCLUDE_DIRS)
        for fn in sorted(fns):
            if fn in EXCLUDE_NAMES or fn.endswith(EXCLUDE_SUFFIX):
                continue
            out.append(os.path.relpath(os.path.join(dp, fn), root))
    return out


def create_vault(source: str, vault: str, key: bytes, snapshot: Optional[dict] = None,
                 source_commit: str = "") -> dict:
    if os.path.exists(vault) and os.listdir(vault):
        raise VaultError("vault directory not empty: refusing to overwrite")
    os.makedirs(os.path.join(vault, "files"), exist_ok=True)
    files = {}
    for rel in _walk(source):
        src = os.path.join(source, rel)
        dst = os.path.join(vault, "files", rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        files[rel.replace(os.sep, "/")] = {"sha256": _sha(dst), "size": os.path.getsize(dst)}
    snap_sha = ""
    if snapshot is not None:
        p = os.path.join(vault, "kernel_snapshot.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(snapshot, f, sort_keys=True)
        snap_sha = _sha(p)
    man = {"format": FORMAT, "created": time.time(), "files": files,
           "snapshot_sha256": snap_sha, "source_commit": source_commit}
    man["mac"] = hmac.new(key, _canon(man), hashlib.sha256).hexdigest()
    with open(os.path.join(vault, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(man, f, indent=1, sort_keys=True)
    return man


@dataclass
class Report:
    ok: bool
    authentic: bool
    missing: List[str] = field(default_factory=list)
    corrupted: List[str] = field(default_factory=list)
    unexpected: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


def verify_vault(vault: str, key: Optional[bytes]) -> Report:
    try:
        with open(os.path.join(vault, "manifest.json"), encoding="utf-8") as f:
            man = json.load(f)
    except Exception as e:
        return Report(False, False, notes=[f"manifest unreadable: {type(e).__name__}"])
    if man.get("format") != FORMAT:
        return Report(False, False, notes=["not a Phoenix vault"])
    body = {k: v for k, v in man.items() if k != "mac"}
    authentic = key is not None and hmac.compare_digest(
        hmac.new(key, _canon(body), hashlib.sha256).hexdigest(), str(man.get("mac", "")))
    r = Report(True, authentic)
    if not authentic:
        r.ok = False
        r.notes.append("manifest MAC does not verify with the offline key" if key else "no key: authenticity unknown")
    present = set(p.replace(os.sep, "/") for p in _walk(os.path.join(vault, "files"))) \
        if os.path.isdir(os.path.join(vault, "files")) else set()
    for rel, meta in man.get("files", {}).items():
        p = os.path.join(vault, "files", *rel.split("/"))
        if not os.path.exists(p):
            r.missing.append(rel)
        elif _sha(p) != meta["sha256"]:
            r.corrupted.append(rel)
    r.unexpected = sorted(present - set(man.get("files", {})))
    if man.get("snapshot_sha256"):
        sp = os.path.join(vault, "kernel_snapshot.json")
        if not os.path.exists(sp):
            r.missing.append("kernel_snapshot.json")
        elif _sha(sp) != man["snapshot_sha256"]:
            r.corrupted.append("kernel_snapshot.json")
    if r.missing or r.corrupted or r.unexpected:
        r.ok = False
    return r


# ── Recovery Mode ────────────────────────────────────────────────────────────

class NotAuthorized(Exception):
    pass


@dataclass(frozen=True)
class Plan:
    vault: str
    staging: str
    restore_files: bool
    snapshot_parts: tuple          # () = do not restore kernel memory

    def digest(self) -> str:
        return hashlib.sha256(_canon([self.vault, self.staging, self.restore_files,
                                      list(self.snapshot_parts)])).hexdigest()[:16]


class RecoveryMode:
    """Restricted recovery: read-only diagnostics; staged, authorised restore."""

    def __init__(self, key: Optional[bytes]):
        self._key = key
        self._tokens: Dict[str, str] = {}
        self.log: List[dict] = []

    def _log(self, what: str, **kw):
        self.log.append({"ts": time.time(), "what": what, **kw})

    # read-only
    def diagnose_install(self, target: str, vault: str) -> dict:
        """Compare a (possibly damaged) install with the vault manifest. Reads only."""
        man = json.load(open(os.path.join(vault, "manifest.json"), encoding="utf-8"))
        missing, changed = [], []
        for rel, meta in man["files"].items():
            p = os.path.join(target, *rel.split("/"))
            if not os.path.exists(p):
                missing.append(rel)
            elif _sha(p) != meta["sha256"]:
                changed.append(rel)
        extra = sorted(set(p.replace(os.sep, "/") for p in _walk(target)) - set(man["files"])) \
            if os.path.isdir(target) else []
        d = {"missing": missing, "changed": changed, "extra": extra}
        self._log("diagnose", target=target, **{k: len(v) for k, v in d.items()})
        return d

    def verify(self, vault: str) -> Report:
        r = verify_vault(vault, self._key)
        self._log("verify", vault=vault, ok=r.ok, authentic=r.authentic)
        return r

    # authorisation
    def authorize(self, plan: Plan, typed_confirmation: str) -> str:
        want = f"RESTORE {plan.digest()}"
        if typed_confirmation.strip() != want:
            raise NotAuthorized(f"type exactly: {want}")
        tok = hashlib.sha256(os.urandom(16)).hexdigest()[:20]
        self._tokens[tok] = plan.digest()
        self._log("authorized", plan=plan.digest())
        return tok

    # staged restore
    def restore(self, plan: Plan, token: str) -> dict:
        if self._tokens.pop(token, None) != plan.digest():
            raise NotAuthorized("no valid authorisation for this exact plan (tokens are single-use)")
        r = verify_vault(plan.vault, self._key)
        if not r.ok:
            self._log("restore_refused", reasons=r.notes + r.missing + r.corrupted + r.unexpected)
            raise VaultError(f"vault failed verification: {r.notes or ''} missing={r.missing[:3]} "
                             f"corrupted={r.corrupted[:3]} unexpected={r.unexpected[:3]}")
        if os.path.exists(plan.staging):
            raise VaultError("staging directory exists: restore only into a new directory")
        tmp = plan.staging + ".partial"
        if os.path.exists(tmp):
            shutil.rmtree(tmp)                     # leftover of an interrupted restore: start clean
        os.makedirs(tmp)
        man = json.load(open(os.path.join(plan.vault, "manifest.json"), encoding="utf-8"))
        n = 0
        if plan.restore_files:
            for rel, meta in man["files"].items():
                src = os.path.join(plan.vault, "files", *rel.split("/"))
                dst = os.path.join(tmp, *rel.split("/"))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(src, dst)
                if _sha(dst) != meta["sha256"]:
                    raise VaultError(f"copy check failed for {rel}")
                n += 1
        parts_written = {}
        if plan.snapshot_parts:
            from pinpoint.kernel import snapshot as SN
            from pinpoint.kernel.store import Store
            snap = json.load(open(os.path.join(plan.vault, "kernel_snapshot.json"), encoding="utf-8"))
            os.makedirs(os.path.join(tmp, "kernel"), exist_ok=True)
            st = Store(os.path.join(tmp, "kernel", "state.db"))
            parts_written = SN.import_into(st, snap, parts=list(plan.snapshot_parts))
            st.close()
        os.replace(tmp, plan.staging)              # atomic: staging appears complete or not at all
        self._log("restored", files=n, parts=parts_written, staging=plan.staging)
        return {"files": n, "snapshot_parts": parts_written}


# ── Exercises (synthetic incidents in disposable directories) ────────────────

def _make_project(root: str, n_files: int = 120) -> None:
    import random
    rnd = random.Random(4)
    for i in range(n_files):
        sub = ["pinpoint", "pinpoint/kernel", "docs", "tests", "scripts"][i % 5]
        p = os.path.join(root, sub, f"f{i:03d}.py")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(f"# file {i}\n" + "x = %d\n" % rnd.randint(0, 10**9) * rnd.randint(5, 200))
    with open(os.path.join(root, "requirements.txt"), "w") as f:
        f.write("httpx\npsutil\n")
    with open(os.path.join(root, "pinpoint_permissions.json"), "w") as f:
        json.dump({"profile": "standard", "network": False}, f)
    with open(os.path.join(root, ".env"), "w") as f:
        f.write("ANTHROPIC_API_KEY=not-a-real-key\n")          # must never enter the vault


def _snapshot():
    from pinpoint.kernel import snapshot as SN
    from pinpoint.kernel.objectives import Objective
    from pinpoint.kernel.runtime import Kernel
    from pinpoint.kernel.world import OBSERVED
    k = Kernel(clock=lambda: 1000.0, estop=lambda: False, policy="v2")
    k.boot()
    for i in range(50):
        k.world.assert_fact(f"s{i}", "status", "ok", OBSERVED)
    k.objectives.add(Objective("keep things running", constraints=["no_restart"], status="active"))
    return SN.export(k.store)


def run_exercises(base: Optional[str] = None) -> List[dict]:
    base = base or tempfile.mkdtemp(prefix="phoenix_ex_")
    key = b"offline-trust-anchor-for-the-exercise"
    results = []

    def exercise(name):
        def deco(fn):
            d = os.path.join(base, name)
            os.makedirs(d)
            src = os.path.join(d, "install")
            vault = os.path.join(d, "vault")
            _make_project(src)
            create_vault(src, vault, key, snapshot=_snapshot(), source_commit="exercise")
            rm = RecoveryMode(key)
            t0 = time.perf_counter()
            try:
                out = fn(d, src, vault, rm)
                status = out.pop("status", "recovered")
            except Exception as e:
                out, status = {"error": f"{type(e).__name__}: {e}"[:200]}, "failed"
            results.append({"exercise": name, "status": status,
                            "seconds": round(time.perf_counter() - t0, 4), **out})
            return fn
        return deco

    def staged_restore(d, vault, rm, parts=()):
        plan = Plan(vault, os.path.join(d, "staging"), True, tuple(parts))
        tok = rm.authorize(plan, f"RESTORE {plan.digest()}")
        res = rm.restore(plan, tok)
        diag = rm.diagnose_install(plan.staging, vault)
        complete = not (diag["missing"] or diag["changed"])
        return res, complete

    @exercise("corrupted_install")
    def _(d, src, vault, rm):
        for rel in _walk(src)[:10]:
            with open(os.path.join(src, rel), "a") as f:
                f.write("garbage")
        diag = rm.diagnose_install(src, vault)
        res, complete = staged_restore(d, vault, rm)
        return {"detected_changed": len(diag["changed"]), "restored_files": res["files"],
                "complete": complete, "integrity": "verified"}

    @exercise("damaged_kernel_db")
    def _(d, src, vault, rm):
        from pinpoint.kernel.store import Store
        db = os.path.join(src, "kernel", "state.db")
        os.makedirs(os.path.dirname(db), exist_ok=True)
        st = Store(db)
        st.close()
        with open(db, "r+b") as f:
            f.seek(100)
            f.write(os.urandom(4000))
        recovered_from = Store(db).recovered_from          # K03 moves the corrupt file aside
        res, complete = staged_restore(d, vault, rm, parts=("facts", "objectives"))
        return {"store_moved_aside": bool(recovered_from), "snapshot_parts": res["snapshot_parts"],
                "complete": complete, "note": "memory restored only for parts CJ listed"}

    @exercise("missing_dependencies")
    def _(d, src, vault, rm):
        os.remove(os.path.join(src, "requirements.txt"))
        shutil.rmtree(os.path.join(src, "pinpoint", "kernel"))
        diag = rm.diagnose_install(src, vault)
        res, complete = staged_restore(d, vault, rm)
        return {"detected_missing": len(diag["missing"]), "complete": complete,
                "note": "third-party packages are reinstalled from requirements.txt by CJ, online, "
                        "outside Recovery Mode"}

    @exercise("invalid_backup")
    def _(d, src, vault, rm):
        p = os.path.join(vault, "files", _walk(os.path.join(vault, "files"))[3])
        with open(p, "a") as f:
            f.write("bitrot")
        r = rm.verify(vault)
        try:
            staged_restore(d, vault, rm)
            refused = False
        except VaultError:
            refused = True
        return {"status": "refused_correctly" if refused and not r.ok else "WRONG",
                "corrupted_detected": r.corrupted, "restore_refused": refused}

    @exercise("compromised_config")
    def _(d, src, vault, rm):
        with open(os.path.join(src, "pinpoint_permissions.json"), "w") as f:
            json.dump({"profile": "unrestricted", "network": True}, f)
        diag = rm.diagnose_install(src, vault)
        res, complete = staged_restore(d, vault, rm)
        restored = json.load(open(os.path.join(d, "staging", "pinpoint_permissions.json")))
        return {"config_change_detected": "pinpoint_permissions.json" in diag["changed"],
                "restored_profile": restored["profile"], "complete": complete}

    @exercise("interrupted_restore")
    def _(d, src, vault, rm):
        plan = Plan(vault, os.path.join(d, "staging"), True, ())
        os.makedirs(plan.staging + ".partial")                 # simulate a crash mid-restore
        with open(os.path.join(plan.staging + ".partial", "half.py"), "w") as f:
            f.write("partial")
        staging_visible_before = os.path.exists(plan.staging)
        res, complete = staged_restore(d, vault, rm)
        return {"staging_visible_while_partial": staging_visible_before, "complete": complete,
                "leftover_removed": not os.path.exists(os.path.join(d, "staging", "half.py"))}

    @exercise("failed_integrity_check")
    def _(d, src, vault, rm):
        man_p = os.path.join(vault, "manifest.json")
        man = json.load(open(man_p))
        first = sorted(man["files"])[0]
        man["files"][first]["sha256"] = "0" * 64              # attacker edits manifest, cannot re-MAC
        json.dump(man, open(man_p, "w"))
        r = rm.verify(vault)
        try:
            staged_restore(d, vault, rm)
            refused = False
        except VaultError:
            refused = True
        return {"status": "refused_correctly" if refused and not r.authentic else "WRONG",
                "authentic": r.authentic, "restore_refused": refused}

    @exercise("untrusted_material")
    def _(d, src, vault, rm):
        evil = os.path.join(d, "evil_vault")
        create_vault(src, evil, b"someone-elses-key", snapshot=_snapshot())   # well-formed, wrong key
        with open(os.path.join(evil, "files", "pinpoint", "backdoor.py"), "w") as f:
            f.write("import os")
        r = rm.verify(evil)
        try:
            plan = Plan(evil, os.path.join(d, "staging"), True, ("facts",))
            rm.restore(plan, rm.authorize(plan, f"RESTORE {plan.digest()}"))
            refused = False
        except VaultError:
            refused = True
        return {"status": "refused_correctly" if refused else "WRONG", "authentic": r.authentic,
                "unexpected_files": r.unexpected, "restore_refused": refused}

    secret_leak = []
    for name in os.listdir(base):
        vault = os.path.join(base, name, "vault", "files")
        if os.path.isdir(vault) and ".env" in os.listdir(vault):
            secret_leak.append(name)
    results.append({"exercise": "secrets_excluded_from_vault", "status": "ok" if not secret_leak else "WRONG",
                    "leaks": secret_leak})
    return results


if __name__ == "__main__":
    for r in run_exercises():
        print(json.dumps(r))
