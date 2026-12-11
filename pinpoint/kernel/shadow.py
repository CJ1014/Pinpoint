"""Shadow-mode enforcement: technically enforced, not a behavioural instruction.

Three layers, each independently tested (tests/test_kernel_shadow.py):

1. Construction. The kernel is built with a ``ShadowExecutor`` (every method
   raises) and has no ToolPort with side effects. Proposals are data.

2. Import blocks. Inside a guarded process, importing the modules that can act
   on the world (the tool layer, the executor, messaging providers, desktop
   automation, the sandbox runner) raises ``ShadowViolation``. Both the audit
   "import" event (import statements) and a first-position meta_path finder
   (importlib.import_module, which raises no audit event) enforce this.

3. Process-wide audit hook (``sys.addaudithook``, PEP 578). Once installed it
   cannot be removed for the life of the process. It refuses:
     - starting programs (subprocess, os.system, exec*, spawn*, fork,
       posix_spawn, startfile), except argv tuples on an explicit allowlist
       (the nvidia-smi temperature probe);
     - signalling other processes (os.kill / killpg);
     - network connections, except to the approved local model endpoint;
     - name resolution of anything but localhost;
     - writing, deleting, renaming or chmod-ing files outside the kernel's
       own state directory; opening SQLite databases elsewhere;
     - loading native libraries through ctypes after installation;
     - writing the Windows registry; opening a web browser.

Honest limits: an audit hook is an in-process guard against *our own code*
doing something it should not (a bug, a mis-wiring, a future change), not a
sandbox against hostile native code. The kernel never executes model output,
so there is no hostile code inside it. Generated code still only runs in the
Gate 0B OS sandbox, and the kernel cannot reach that either.
"""

from __future__ import annotations

import os
import sys
import threading
from typing import Iterable, List, Optional, Sequence, Tuple

BLOCKED_IMPORTS = (
    "tools", "agent", "main", "toolapi",
    "pinpoint.action.executor", "pinpoint.communication", "pinpoint.toolapi",
    "pinpoint.sandbox", "pinpoint.monitoring.watchers",
    "pyautogui", "pynput", "keyboard", "mouse", "win32api", "win32con", "win32gui",
    "twilio", "smtplib", "webbrowser",
)
_SPAWN_EVENTS = {"os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork",
                 "os.forkpty", "os.startfile", "pty.spawn"}
_KILL_EVENTS = {"os.kill", "os.killpg"}
_FS_MUTATE_1 = {"os.remove", "os.rmdir", "os.mkdir", "os.chmod", "os.chown",
                "os.truncate", "os.utime", "shutil.rmtree", "os.setxattr", "os.removexattr"}
_FS_MUTATE_2 = {"os.rename", "os.link", "os.symlink", "shutil.copyfile", "shutil.copytree",
                "shutil.move"}
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC


class ShadowViolation(RuntimeError):
    pass


_state = {"installed": False, "violations": [], "roots": (), "hosts": (), "commands": ()}
_lock = threading.Lock()


def violations() -> List[str]:
    return list(_state["violations"])


def installed() -> bool:
    return _state["installed"]


def _norm(p) -> Optional[str]:
    if isinstance(p, int):
        return None
    try:
        return os.path.normcase(os.path.realpath(os.fsdecode(p)))
    except Exception:
        return "<unresolvable>"


def _within_roots(p) -> bool:
    n = _norm(p)
    if n is None:
        return True                                  # an fd: opened under an earlier check
    for root in _state["roots"]:
        try:
            if os.path.commonpath([n, root]) == root:
                return True
        except ValueError:
            continue
    return False


def _deny(event: str, detail: str):
    msg = f"shadow mode blocked {event}: {detail}"[:300]
    _state["violations"].append(msg)
    raise ShadowViolation(msg)


def _check_import(name: str) -> None:
    for blocked in BLOCKED_IMPORTS:
        if name == blocked or name.startswith(blocked + "."):
            _deny("import", name)


class _BlockingFinder:
    """First entry on sys.meta_path. Needed because importlib.import_module()
    does not raise the "import" audit event; only the import statement does."""

    @staticmethod
    def find_spec(name, path=None, target=None):
        _check_import(name)
        return None                     # not ours: let the normal finders continue


def _hook(event: str, args: tuple) -> None:
    if event == "import":
        _check_import(args[0] or "")
        return
    if event == "open":
        path, mode, flags = (list(args) + [None, None, None])[:3]
        writing = (isinstance(mode, str) and any(c in mode for c in "wax+")) or \
                  (isinstance(flags, int) and flags & _WRITE_FLAGS)
        if writing and not _within_roots(path):
            _deny("file write", str(path))
        return
    if event == "subprocess.Popen":
        executable, argv = args[0], args[1]
        argv = [os.fsdecode(a) for a in (argv if isinstance(argv, (list, tuple)) else [argv])]
        if argv:
            argv[0] = os.path.basename(argv[0])
            if argv[0].lower().endswith(".exe"):
                argv[0] = argv[0][:-4]
        if tuple(argv) not in _state["commands"]:
            _deny("process start", " ".join(argv)[:120])
        return
    if event in _SPAWN_EVENTS:
        _deny("process start", event)
    if event in _KILL_EVENTS:
        _deny("signal", str(args[:2]))
    if event in ("socket.connect", "socket.sendto", "socket.sendmsg"):
        addr = args[1] if len(args) > 1 else None
        if not (isinstance(addr, tuple) and len(addr) >= 2
                and (str(addr[0]), int(addr[1])) in _state["hosts"]):
            _deny("network", str(addr))
        return
    if event == "socket.getaddrinfo":
        if str(args[0]).lower() not in ("localhost", "127.0.0.1", "::1", "none"):
            _deny("name resolution", str(args[0]))
        return
    if event in _FS_MUTATE_1:
        if event == "os.mkdir" and args and isinstance(args[0], (str, bytes, os.PathLike)) \
                and os.path.isdir(args[0]):
            return                     # makedirs(exist_ok=True) on an existing dir: no change
        if args and not _within_roots(args[0]):
            _deny(event, str(args[0]))
        return
    if event in _FS_MUTATE_2:
        for p in args[:2]:
            if isinstance(p, (str, bytes, os.PathLike)) and not _within_roots(p):
                _deny(event, str(p))
        return
    if event == "sqlite3.connect":
        db = args[0] if args else ""
        if db not in (":memory:", b":memory:", "") and not _within_roots(db):
            _deny("sqlite3.connect", str(db))
        return
    if event in ("ctypes.dlopen", "ctypes.dlsym", "ctypes.call_function"):
        _deny(event, str(args[:1]))
    if event.startswith("winreg.") and event not in ("winreg.OpenKey", "winreg.QueryValue",
                                                     "winreg.EnumKey", "winreg.EnumValue",
                                                     "winreg.QueryInfoKey", "winreg.ConnectRegistry",
                                                     "winreg.OpenKey/result", "winreg.PyHKEY.Detach"):
        _deny(event, "registry write")
    if event == "webbrowser.open":
        _deny(event, str(args[:1]))


def install(write_roots: Sequence[str], *,
            model_endpoints: Iterable[Tuple[str, int]] = (("127.0.0.1", 11434), ("::1", 11434)),
            allowed_commands: Iterable[Sequence[str]] = ()) -> None:
    """Install the guard for the rest of this process. Can be called once."""
    with _lock:
        if _state["installed"]:
            raise ShadowViolation("shadow guard already installed; it cannot be widened")
        roots = []
        for r in write_roots:
            os.makedirs(r, exist_ok=True)
            roots.append(os.path.normcase(os.path.realpath(r)))
        _state["roots"] = tuple(roots)
        _state["hosts"] = tuple((h, int(p)) for h, p in model_endpoints)
        _state["commands"] = tuple(tuple(c) for c in allowed_commands)
        # Already-imported dangerous modules would bypass the import block.
        loaded = [m for m in BLOCKED_IMPORTS if m in sys.modules]
        if loaded:
            raise ShadowViolation(f"cannot enter shadow mode: already imported {loaded}")
        # Bytecode caching would write __pycache__ next to the source, outside the roots.
        sys.dont_write_bytecode = True
        sys.meta_path.insert(0, _BlockingFinder)
        sys.addaudithook(_hook)
        _state["installed"] = True
