"""PinPoint's workspace: the one folder the chat app may edit, and sandboxed Python runs.

Boundaries (unchanged from the rest of PinPoint, reused rather than reimplemented):
- Files: only inside ``<PINPOINT_HOME>/output/workspace``. Paths are checked by the
  sandbox's own path rules and written with its symlink-safe writer; control files
  (permissions, emergency stop, audit) and secret-looking names are refused.
- Code: runs only through ``pinpoint.sandbox.run`` (Gate 0B). On Windows that is the
  locked-down WSL distro; if no verified sandbox exists, nothing runs (fail closed).
  The program sees a copy of the workspace; files it creates are copied back.
- Nothing here happens on its own: every write and every run comes from CJ pressing
  a button. Each one is recorded in the audit log, and the emergency stop blocks both.
"""

from __future__ import annotations

import os
import time
from typing import Dict, List

from pinpoint import sandbox
from pinpoint.paths import output_dir

MAX_FILE = 512 * 1024
MAX_LIST = 300
RUN_TIMEOUT_S = 30


class WorkspaceError(Exception):
    """Refused or failed. The message is safe to show CJ."""


def root() -> str:
    d = output_dir("workspace")
    os.makedirs(d, exist_ok=True)
    return d


def _check(rel: str) -> str:
    try:
        rel = sandbox._check_rel(str(rel).strip())
    except ValueError:
        raise WorkspaceError("That file name isn't allowed (it must stay inside the workspace folder).")
    name = rel.split("/")[-1]
    if sandbox._is_control(rel) or sandbox._is_secretish(name):
        raise WorkspaceError(f"PinPoint isn't allowed to touch {name}.")
    return rel


def _stopped() -> bool:
    try:
        from pinpoint.security import emergency_stop
        return emergency_stop.is_engaged_strict()
    except Exception:
        return True                                   # can't read it: treat as engaged (fail closed)


def _audit(action: str, params: dict, result: str = "", error: str = "") -> None:
    try:
        from pinpoint.security import audit
        audit.record(action, tool="chat_app", params=params, result=result, error=error,
                     approval="CJ pressed the button in the chat app")
    except Exception:
        pass


def list_files() -> List[dict]:
    base = os.path.realpath(root())
    out = []
    for dirpath, dirs, names in os.walk(base, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in sandbox.SKIP_DIRS and not os.path.islink(os.path.join(dirpath, d)))
        for n in sorted(names):
            full = os.path.join(dirpath, n)
            if os.path.islink(full) or not os.path.isfile(full):
                continue
            rel = os.path.relpath(full, base).replace(os.sep, "/")
            st = os.stat(full)
            out.append({"path": rel, "size": st.st_size, "modified": st.st_mtime})
            if len(out) >= MAX_LIST:
                return out
    return sorted(out, key=lambda f: -f["modified"])


def read(rel: str) -> str:
    rel = _check(rel)
    full = os.path.join(os.path.realpath(root()), *rel.split("/"))
    if os.path.islink(full) or not os.path.isfile(full):
        raise WorkspaceError("No such file.")
    if os.path.getsize(full) > MAX_FILE:
        raise WorkspaceError("That file is too big to show.")
    with open(full, "rb") as f:
        data = f.read()
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise WorkspaceError("That isn't a text file.")


def exists(rel: str) -> bool:
    rel = _check(rel)
    return os.path.isfile(os.path.join(os.path.realpath(root()), *rel.split("/")))


def write(rel: str, content: str) -> dict:
    """Creates or replaces one text file. Called only when CJ presses Save."""
    rel = _check(rel)
    if _stopped():
        raise WorkspaceError("The emergency stop is on, so nothing can be changed.")
    data = str(content).encode("utf-8")
    if len(data) > MAX_FILE:
        raise WorkspaceError("That file is too big (limit 512 KB).")
    existed = exists(rel)
    written = sandbox.apply_outputs({rel: data}, root())
    if rel not in written:
        _audit("workspace_write_refused", {"path": rel})
        raise WorkspaceError("Refused: that path isn't safe to write.")
    _audit("workspace_write", {"path": rel, "bytes": len(data), "replaced": existed})
    return {"path": rel, "replaced": existed, "bytes": len(data)}


def delete(rel: str) -> None:
    rel = _check(rel)
    if _stopped():
        raise WorkspaceError("The emergency stop is on, so nothing can be changed.")
    full = os.path.join(os.path.realpath(root()), *rel.split("/"))
    if os.path.islink(full) or not os.path.isfile(full):
        raise WorkspaceError("No such file.")
    os.remove(full)
    _audit("workspace_delete", {"path": rel})


def sandbox_status() -> dict:
    try:
        info = sandbox.probe()
        return {"usable": bool(info.get("usable")), "backend": info.get("backend", ""),
                "reason": info.get("reason", "")}
    except Exception as e:
        return {"usable": False, "backend": "", "reason": str(e)}


def run_python(code: str, filename: str = "main.py") -> dict:
    """Runs Python in the sandbox with a copy of the workspace. Called only when CJ presses Run."""
    filename = _check(filename or "main.py")
    if not filename.endswith(".py"):
        filename += ".py"
    if _stopped():
        raise WorkspaceError("The emergency stop is on, so nothing can run.")
    if len(code.encode("utf-8")) > MAX_FILE:
        raise WorkspaceError("That program is too big.")
    status = sandbox_status()
    if not status["usable"]:
        raise WorkspaceError(
            "Python can't run yet: PinPoint only runs code inside its sandbox, and the sandbox isn't "
            f"set up on this computer ({status['reason']}). To set it up once, open PowerShell as "
            "Administrator in the pinpoint folder and run:  "
            "powershell -ExecutionPolicy Bypass -File scripts\\setup_wsl_sandbox.ps1")
    before = {f["path"]: f["modified"] for f in list_files()}
    files: Dict[str, bytes] = sandbox.collect_dir(root())
    files[filename] = code.encode("utf-8")
    t0 = time.monotonic()
    try:
        res = sandbox.run(["{python}", filename], files=files,
                          limits={"timeout_s": RUN_TIMEOUT_S, "cpu_s": RUN_TIMEOUT_S}, caller="chat_app")
    except sandbox.SandboxUnavailable as e:
        raise WorkspaceError(f"The sandbox refused to run it ({e}). Nothing was executed.")
    except ValueError as e:
        raise WorkspaceError(f"Refused: {e}")
    outputs = {k: v for k, v in (res.outputs or {}).items() if k != filename}
    written = sandbox.apply_outputs(outputs, root()) if outputs else []
    changed = [p for p in written if p not in before or files.get(p) != outputs.get(p)]
    _audit("sandbox_run", {"file": filename, "bytes": len(code)},
           result=f"exit {res.exit_code}", error=res.error or ("timed out" if res.timed_out else ""))
    return {"ok": res.ok, "exit_code": res.exit_code, "stdout": res.stdout[-20000:],
            "stderr": res.stderr[-8000:], "timed_out": res.timed_out, "error": res.error,
            "seconds": round(time.monotonic() - t0, 2), "files_changed": changed[:50],
            "backend": res.backend}
