"""Windows validation for Halfspace Rounds 3-4 (run on CJ's laptop, not in CI).

    cd C:\\Users\\cjand\\OneDrive\\Desktop\\pinpoint
    python scripts\\validate_windows.py              # everything (~2-5 min)
    python scripts\\validate_windows.py --skip-tests # skip the pytest run
    python scripts\\validate_windows.py --no-model   # skip the Ollama check

It writes output\\validation\\windows-<timestamp>.json and prints a summary.
Every check is read-only or confined to a temporary PINPOINT_HOME; it does
not install anything, change settings, or contact the internet. The only
network use is http://127.0.0.1:11434 (local Ollama) unless --no-model.

Each check reports PASS / FAIL / SKIP with the evidence. Paste the JSON back
into the Halfspace thread; nothing here counts as "validated" until it has
actually been run on the target machine.
"""

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

RESULTS = []


def check(name):
    def deco(fn):
        def run(*a, **kw):
            t0 = time.time()
            try:
                status, evidence = fn(*a, **kw)
            except Exception as e:  # a crash is a FAIL with the traceback text
                status, evidence = "FAIL", f"{type(e).__name__}: {e}"
            RESULTS.append({"check": name, "status": status, "evidence": evidence,
                            "seconds": round(time.time() - t0, 2)})
            print(f"[{status:4}] {name}: {str(evidence)[:160]}")
        return run
    return deco


@check("environment")
def env_info():
    info = {"python": sys.version, "platform": platform.platform(),
            "edition": getattr(platform, "win32_edition", lambda: "")(),
            "machine": platform.machine(), "cpus": os.cpu_count()}
    try:
        import psutil
        vm = psutil.virtual_memory()
        info["ram_total_gb"] = round(vm.total / 2**30, 1)
        info["ram_available_gb"] = round(vm.available / 2**30, 1)
    except ImportError:
        info["psutil"] = "missing"
    if shutil.which("nvidia-smi"):
        q = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,memory.used,"
                            "temperature.gpu,power.limit,driver_version",
                            "--format=csv,noheader"], capture_output=True, text=True, timeout=20)
        info["gpu"] = q.stdout.strip()
    return "PASS", info


@check("test suite")
def test_suite():
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
                       cwd=REPO, capture_output=True, text=True, timeout=1800)
    tail = p.stdout.strip().splitlines()[-15:]
    return ("PASS" if p.returncode == 0 else "FAIL"), tail


def _fresh_home():
    home = tempfile.mkdtemp(prefix="pinpoint_validate_")
    os.environ["PINPOINT_HOME"] = home
    return home


@check("authorization boundary refuses unapproved execution")
def authorization():
    _fresh_home()
    from pinpoint.security import boundary
    boundary.reset_for_tests()
    out = {}
    for tool, params in [("run_shell", {"command": "echo hi"}),
                         ("run_python", {"filename": "x.py"}),
                         ("pip_install", {"package": "requests"}),
                         ("write_file", {"filename": "pinpoint_permissions.json", "content": "{}"})]:
        a = boundary.authorize(tool, params, ask=False, caller="validate")
        out[tool] = (a.verdict, a.category, a.reason[:80])
    ok = all(v[0] == "DENY" for v in out.values())
    return ("PASS" if ok else "FAIL"), out


@check("case-insensitive paths and Windows aliases")
def case_insensitive():
    if os.name != "nt":
        return "SKIP", "Windows-only (case-sensitive filesystem here)"
    from pinpoint.security import boundary, permissions as P
    out_dir = os.path.join(os.environ["PINPOINT_HOME"], "output")
    os.makedirs(out_dir, exist_ok=True)
    evidence = {
        "within_upper": boundary._within(out_dir.upper(), out_dir),
        "within_lower": boundary._within(out_dir.lower(), out_dir),
    }
    aliases = ["PINPOINT_PERMISSIONS.JSON", "pinpoint_permissions.json.",
               "pinpoint_permissions.json::$DATA", r"PinPoint\SECURITY\Boundary.py"]
    evidence["aliases_blocked"] = {a: bool(P._targets_protected_path({"filename": a}))
                                   for a in aliases}
    # 8.3 short name of a real file (only resolvable on a real NTFS volume).
    real = os.path.join(os.environ["PINPOINT_HOME"], "pinpoint_permissions.json")
    with open(real, "w") as f:
        f.write("{}")
    short = ""
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.kernel32.GetShortPathNameW(real, buf, 260):
            short = buf.value
    except Exception as e:
        short = f"unavailable: {e}"
    evidence["short_name"] = short
    if short and not short.startswith("unavailable") and short != real:
        evidence["short_name_blocked"] = bool(P._targets_protected_path({"filename": short}))
    else:
        evidence["short_name_blocked"] = "n/a (8.3 names disabled on this volume)"
    ok = (evidence["within_upper"] and evidence["within_lower"]
          and all(evidence["aliases_blocked"].values())
          and evidence["short_name_blocked"] in (True, "n/a (8.3 names disabled on this volume)"))
    return ("PASS" if ok else "FAIL"), evidence


@check("path normalization (slashes, .., drive case)")
def path_norm():
    if os.name != "nt":
        return "SKIP", "Windows-only (drive letters)"
    from pinpoint.security import boundary
    root = os.path.join(os.environ["PINPOINT_HOME"], "output")
    cases = {
        "forward_slashes": (root.replace("\\", "/") + "/a.txt", True),
        "dotdot_escape": (os.path.join(root, "..", "pinpoint_permissions.json"), False),
        "other_drive": ("Z:\\nowhere\\a.txt", False),
        "drive_lowercase": (root[0].lower() + root[1:] + "\\b.txt", True),
    }
    got = {k: boundary._within(p, root) == want for k, (p, want) in cases.items()}
    return ("PASS" if all(got.values()) else "FAIL"), got


@check("emergency stop engages, blocks, clears")
def estop():
    from pinpoint.security import boundary, emergency_stop
    emergency_stop.engage("validation", source="validate_windows")
    a = boundary.authorize("read_file", {"filename": "x"}, ask=False, caller="validate")
    blocked = not a.allowed
    agent_clear_refused = emergency_stop.clear(source="agent", reason="I decided") is False
    still_engaged = emergency_stop.is_engaged_strict()
    emergency_stop.clear(source=emergency_stop.HUMAN, reason="validation done")
    cleared = not emergency_stop.is_engaged_strict()
    ev = {"blocked_while_engaged": blocked, "agent_clear_refused": agent_clear_refused,
          "still_engaged_after_agent_clear": still_engaged, "human_cleared": cleared}
    return ("PASS" if all(ev.values()) else "FAIL"), ev


@check("background process tree terminates")
def proc_kill():
    code = ("import subprocess,sys,time;"
            "subprocess.Popen([sys.executable,'-c','import time;time.sleep(120)']);"
            "time.sleep(120)")
    flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    p = subprocess.Popen([sys.executable, "-c", code], creationflags=flags)
    time.sleep(1.5)
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
    else:
        p.kill()
    p.wait(timeout=10)
    time.sleep(1)
    survivors = []
    try:
        import psutil
        survivors = [c.pid for c in psutil.process_iter(["cmdline"])
                     if c.info["cmdline"] and "time.sleep(120)" in " ".join(c.info["cmdline"])]
    except ImportError:
        return "SKIP", "psutil not installed; cannot look for survivors"
    return ("PASS" if not survivors else "FAIL"), {"survivors": survivors}


@check("sandbox (Gate 0B)")
def sandbox_check():
    from pinpoint import sandbox
    sandbox.reset_probe()
    st = sandbox.status()
    if not st.get("usable"):
        return "FAIL", {"status": st, "meaning": "generated code will be refused (fail closed). "
                        "Run scripts\\setup_wsl_sandbox.ps1 to enable it."}
    r = sandbox.run(["{python}", "-c", "import os;print(os.path.exists('/mnt/c'), os.getuid())"])
    t0 = time.time()
    sandbox.run(["{python}", "-c", "pass"])
    overhead = round(time.time() - t0, 2)
    return ("PASS" if r.stdout.split() == ["False", "1000"] else "FAIL"), {
        "status": st, "inside": r.stdout.strip(), "startup_overhead_s": overhead}


@check("sandbox seccomp and vsock (Round 4, D13)")
def seccomp_check():
    from pinpoint import sandbox
    st = sandbox.status()
    if not st.get("usable"):
        return "SKIP", "sandbox not usable (see the sandbox check); seccomp cannot be checked"
    code = ("import socket,errno\n"
            "s=open('/proc/self/status').read()\n"
            "sec=[l for l in s.splitlines() if l.startswith('Seccomp:')]\n"
            "try:\n socket.socket(40,socket.SOCK_STREAM); v='OPEN'\n"
            "except OSError as e:\n v=errno.errorcode.get(e.errno,str(e.errno))\n"
            "import ctypes\nlibc=ctypes.CDLL(None,use_errno=True)\n"
            "r=libc.syscall(101,0,0,0,0); pe=ctypes.get_errno()\n"
            "print(sec[0] if sec else 'none', v, r, pe)")
    r = sandbox.run(["{python}", "-c", code])
    parts = r.stdout.split()
    ok = r.stdout.startswith("Seccomp:\t2") or (len(parts) >= 2 and parts[1] == "2")
    vsock_blocked = "EAFNOSUPPORT" in r.stdout
    ptrace_eperm = parts[-1:] == ["1"]
    return ("PASS" if ok and vsock_blocked and ptrace_eperm else "FAIL"), {
        "inside": r.stdout.strip(), "seccomp_mode_2": ok, "vsock_blocked": vsock_blocked,
        "ptrace_eperm": ptrace_eperm, "stderr": r.stderr[-300:]}


@check("kernel v2 smoke (Round 4, D10)")
def kernel_v2():
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                        "tests/test_kernel_v2.py", "tests/test_kernel_snapshot.py"],
                       cwd=REPO, capture_output=True, text=True, timeout=600)
    return ("PASS" if p.returncode == 0 else "FAIL"), p.stdout.strip().splitlines()[-3:]


@check("read-only integration is off by default (Round 4, D12)")
def observer_default():
    from pinpoint import kernel_bridge
    home = os.environ["PINPOINT_HOME"]
    kernel_bridge._state["checked"] = 0.0
    off = kernel_bridge.enabled(home) is False
    real = os.environ.get("_PINPOINT_REAL_HOME") or REPO
    real_state = kernel_bridge.enabled(real)
    return ("PASS" if off else "FAIL"), {"fresh_home_off": off,
                                        "your_real_setting": "ON" if real_state else "OFF",
                                        "status": kernel_bridge.status_line(real)}


@check("screen awareness is off unless consented")
def screen_privacy():
    from pinpoint.perception import consent
    c = consent.load()
    d = c.__dict__ if hasattr(c, "__dict__") else {}
    enabled = bool(d.get("enabled")) and not d.get("paused") and not d.get("revoked")
    return ("PASS" if not enabled else "FAIL"), {
        "fresh_home_consent": {k: d.get(k) for k in ("enabled", "pixels", "paused", "revoked") if k in d}}


@check("resource sample")
def resource_sample():
    out = {}
    try:
        import psutil
        out["cpu_percent_1s"] = psutil.cpu_percent(interval=1)
        vm = psutil.virtual_memory()
        out["ram_used_gb"] = round((vm.total - vm.available) / 2**30, 1)
        out["disk_free_gb"] = round(psutil.disk_usage(REPO).free / 2**30, 1)
        b = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
        if b is not None:
            out["battery_percent"] = b.percent
            out["plugged_in"] = b.power_plugged
    except ImportError:
        out["psutil"] = "missing"
    if shutil.which("nvidia-smi"):
        q = subprocess.run(["nvidia-smi", "--query-gpu=temperature.gpu,utilization.gpu,memory.used,"
                            "power.draw", "--format=csv,noheader"],
                           capture_output=True, text=True, timeout=20)
        out["gpu_now"] = q.stdout.strip()
    return "PASS", out


@check("dependencies import")
def deps():
    mods = ["httpx", "psutil", "PIL", "numpy", "pytest"]
    got = {}
    for m in mods:
        try:
            __import__(m)
            got[m] = "ok"
        except Exception as e:
            got[m] = f"missing ({type(e).__name__})"
    required_ok = got["httpx"] == "ok" and got["pytest"] == "ok"
    return ("PASS" if required_ok else "FAIL"), got


@check("local model inference (Ollama)")
def model(no_model):
    if no_model:
        return "SKIP", "--no-model"
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=5) as r:
            tags = [m["name"] for m in json.load(r).get("models", [])]
    except Exception as e:
        return "SKIP", f"Ollama not reachable on 127.0.0.1:11434 ({e})"
    if not tags:
        return "SKIP", "Ollama running but no models pulled"
    name = sorted(tags, key=len)[0]
    body = json.dumps({"model": name, "prompt": "Reply with the single word OK.",
                       "stream": False, "options": {"num_predict": 8}}).encode()
    t0 = time.time()
    req = urllib.request.Request("http://127.0.0.1:11434/api/generate", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        resp = json.load(r)
    return "PASS", {"models": tags, "used": name, "wall_s": round(time.time() - t0, 2),
                    "load_s": round(resp.get("load_duration", 0) / 1e9, 2),
                    "eval_tokens": resp.get("eval_count"),
                    "tok_per_s": round(resp.get("eval_count", 0) /
                                       max(resp.get("eval_duration", 1) / 1e9, 1e-9), 1),
                    "reply": resp.get("response", "")[:40]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-tests", action="store_true")
    ap.add_argument("--no-model", action="store_true")
    args = ap.parse_args()
    real_home = os.environ.get("PINPOINT_HOME")
    env_info()
    if not args.skip_tests:
        test_suite()
    authorization()
    case_insensitive()
    path_norm()
    estop()
    proc_kill()
    sandbox_check()
    seccomp_check()
    kernel_v2()
    os.environ["_PINPOINT_REAL_HOME"] = real_home or REPO
    observer_default()
    screen_privacy()
    resource_sample()
    deps()
    model(args.no_model)
    if real_home is None:
        os.environ.pop("PINPOINT_HOME", None)
    else:
        os.environ["PINPOINT_HOME"] = real_home
    out_dir = os.path.join(REPO, "output", "validation")
    os.makedirs(out_dir, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = os.path.join(out_dir, f"windows-{stamp}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"generated": stamp, "results": RESULTS}, f, indent=1)
    counts = {s: sum(r["status"] == s for r in RESULTS) for s in ("PASS", "FAIL", "SKIP")}
    print(f"\n{counts}  report: {path}")
    return 0 if counts["FAIL"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
