"""Kernel command line (shadow mode only).

    python -m pinpoint.kernel demo
        Synthetic scenario, in memory, deterministic scripted model.
    python -m pinpoint.kernel shadow --events events.jsonl [--ollama MODEL]
                                     [--max-events N] [--gpu-probe]
        Enforced shadow run over a file of authorized events. State goes to
        <PINPOINT_HOME>/kernel/. Installs the shadow guard before anything runs.
    python -m pinpoint.kernel status
        Summary of the stored kernel state.
    python -m pinpoint.kernel observer on|off|status
        CJ's switch for the read-only assistant integration (D12). Off by default.
    python -m pinpoint.kernel observe [--ollama MODEL] [--follow SECONDS]
        Enforced shadow run over new lines of the assistant's observation inbox.

Each line of the events file is a JSON object: {"type", "source", "payload",
optional "priority", "severity"}. The kernel only reads the file it is given.
Nothing else is watched, and screen observations arrive only if CJ enabled
screen awareness (pinpoint/perception).
"""

import argparse
import json
import os
import sys


def _demo():
    from pinpoint.kernel import events as E
    from pinpoint.kernel.cognition import ScriptedModel
    from pinpoint.kernel.objectives import Objective
    from pinpoint.kernel.routines import Routine
    from pinpoint.kernel.runtime import Kernel

    t = [1000.0]

    def clock():
        t[0] += 1
        return t[0]

    model = ScriptedModel(lambda req: {
        "kind": "plan", "summary": f"investigate: {req.purpose[:60]}", "confidence": 0.7,
        "steps": [{"tool": "read_file", "params": {"filename": "server.log"}},
                  {"tool": "run_shell", "params": {"command": "systemctl restart web"}}]})
    k = Kernel(clock=clock, models=[model], estop=lambda: False)
    print("boot:", json.dumps(k.boot()))
    obj = k.objectives.add(Objective("keep the web server up", completion=[
        {"subject": "web", "predicate": "status", "value": "up"}]))
    k.world.expect("web", "status", "up", obj.id)
    k.routines.save(Routine(trigger_type=E.OBSERVATION, trigger_match={"subject": "backup"},
                            steps=[{"tool": "list_files", "params": {}}], status="active",
                            n_success=5, summary="check backup folder"))
    script = [
        E.KernelEvent(E.OBSERVATION, "watcher", {"subject": "web", "predicate": "status", "value": "up"}),
        E.KernelEvent(E.OBSERVATION, "watcher", {"subject": "web", "predicate": "status", "value": "up"}),
        E.KernelEvent(E.OBSERVATION, "cron", {"subject": "backup", "predicate": "ran", "value": True}),
        E.KernelEvent(E.OBSERVATION, "watcher", {"subject": "web", "predicate": "status", "value": "down"},
                      severity="warning"),
        E.KernelEvent(E.CJ_MESSAGE, "cj", {"text": "what's going on?"}),
        E.KernelEvent(E.OBSERVATION, "other-probe", {"subject": "web", "predicate": "status", "value": "up"}),
    ]
    for ev in script:
        k.submit(ev)
    for c in k.run():
        v = c.evaluation.verdict if c.evaluation else "-"
        print(f"{c.event.type:18} {c.event.payload.get('value', c.event.payload.get('text', '')):<18} "
              f"-> {c.decision.mode:12} {c.decision.reason[:50]:<50} verdict={v}")
    print(json.dumps(k.status(), indent=1, default=str))


def _shadow(args):
    from pinpoint import paths
    base = os.path.join(args.home or paths.home(), "kernel")
    os.makedirs(base, exist_ok=True)
    paths.output_dir()          # the e-stop file's directory must exist before the guard
    from pinpoint.kernel import resources as R
    from pinpoint.kernel import shadow
    commands = [R.NVIDIA_SMI_ARGV] if args.gpu_probe else []
    shadow.install([base], allowed_commands=commands)          # before anything else runs
    from pinpoint.kernel import events as E
    from pinpoint.kernel.cognition import OllamaModel
    from pinpoint.kernel.runtime import open_kernel
    models = [OllamaModel(args.ollama)] if args.ollama else []
    res = R.ResourceManager(__import__("time").time,
                            gpu_probe=R.nvidia_smi_probe if args.gpu_probe else None)
    k = open_kernel(args.home, models=models, resources=res)
    print("boot:", json.dumps(k.boot()))
    with open(args.events, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                d = json.loads(line)
                k.submit(E.KernelEvent(d["type"], d.get("source", "file"), d.get("payload", {}),
                                       d.get("priority", -1), d.get("severity", "info")))
    cycles = k.run(max_events=args.max_events)
    print(f"processed {len(cycles)} events; shadow violations: {shadow.violations()}")
    print(json.dumps(k.status(), indent=1, default=str))


def _observer(args):
    from pinpoint import kernel_bridge as B
    if args.action == "on":
        cfg = B.enable(by="cj", home=args.home)
        print("Kernel observer ON (metadata only, read-only). Inbox:", B.inbox_path(args.home))
        print(json.dumps(cfg))
    elif args.action == "off":
        B.disable(home=args.home)
        print("Kernel observer OFF.")
    print(B.status_line(home=args.home))


def _observe(args):
    from pinpoint import paths
    home = args.home or paths.home()
    base = os.path.join(home, "kernel")
    os.makedirs(base, exist_ok=True)
    paths.output_dir()
    from pinpoint.kernel import shadow
    shadow.install([base])                                   # before anything else runs
    from pinpoint.kernel import observe as O
    from pinpoint.kernel.cognition import OllamaModel
    from pinpoint.kernel.runtime import open_kernel
    from pinpoint import kernel_bridge as B
    models = [OllamaModel(args.ollama)] if args.ollama else []
    k = open_kernel(home, models=models, policy="v2")
    print("boot:", json.dumps(k.boot()))
    import time as _t
    end = _t.monotonic() + max(0.0, args.follow)
    while True:
        recs = O.read_new(B.inbox_path(home), base)
        if recs:
            print(json.dumps(O.process(k, recs)))
        if _t.monotonic() >= end:
            break
        _t.sleep(2.0)
    print(f"shadow violations: {shadow.violations()}")
    print(json.dumps(O.report(k), indent=1, default=str)[:4000])


def _status(args):
    from pinpoint.kernel.runtime import open_kernel
    k = open_kernel(args.home, estop=lambda: False)
    print(json.dumps(k.status(), indent=1, default=str))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m pinpoint.kernel")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("demo")
    s = sub.add_parser("shadow")
    s.add_argument("--events", required=True)
    s.add_argument("--ollama", default="")
    s.add_argument("--max-events", type=int, default=None)
    s.add_argument("--gpu-probe", action="store_true")
    s.add_argument("--home", default=None)
    st = sub.add_parser("status")
    st.add_argument("--home", default=None)
    ob = sub.add_parser("observer")
    ob.add_argument("action", choices=["on", "off", "status"])
    ob.add_argument("--home", default=None)
    oe = sub.add_parser("observe")
    oe.add_argument("--ollama", default="")
    oe.add_argument("--follow", type=float, default=0.0)
    oe.add_argument("--home", default=None)
    a = ap.parse_args(argv)
    if a.cmd == "demo":
        _demo()
    elif a.cmd == "shadow":
        _shadow(a)
    elif a.cmd == "observer":
        _observer(a)
    elif a.cmd == "observe":
        _observe(a)
    else:
        _status(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
