"""CJ's controls for screen awareness. Off by default.

    python scripts/pinpoint_screen.py status
    python scripts/pinpoint_screen.py enable [--interval 30] [--pixels]
    python scripts/pinpoint_screen.py pause | resume | revoke
    python scripts/pinpoint_screen.py exclude --add notepad --remove discord
    python scripts/pinpoint_screen.py run [--to-file events.jsonl] [--no-window]

'enable' asks you to type a code shown on screen, so a program cannot turn it
on by piping input in. 'run' shows an indicator window with Pause and Stop
(or a console banner with --no-window); Ctrl+C stops it. Nothing is uploaded,
and no screenshots are saved.
"""
import argparse
import json
import os
import secrets
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pinpoint.perception import consent as C  # noqa: E402


def _confirm(what: str) -> bool:
    code = f"{secrets.randbelow(10000):04d}"
    print(f"{what}\nType {code} to confirm: ", end="", flush=True)
    try:
        return input().strip() == code
    except EOFError:
        return False


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    e = sub.add_parser("enable")
    e.add_argument("--interval", type=int, default=30)
    e.add_argument("--pixels", action="store_true",
                   help="also let a LOCAL vision model describe the screen (image never saved)")
    for name in ("pause", "resume", "revoke"):
        sub.add_parser(name)
    x = sub.add_parser("exclude")
    x.add_argument("--add", action="append", default=[])
    x.add_argument("--remove", action="append", default=[])
    r = sub.add_parser("run")
    r.add_argument("--to-file", default="")
    r.add_argument("--no-window", action="store_true")
    a = ap.parse_args()

    if a.cmd == "status":
        print(json.dumps(C.load().__dict__, indent=1))
    elif a.cmd == "enable":
        what = (f"Turn ON screen awareness: PinPoint notes the focused app and window title "
                f"every {a.interval}s" + (" and asks a LOCAL vision model to describe the screen"
                                          if a.pixels else "") +
                ". Password, sign-in, payment and messaging windows are skipped.")
        if not _confirm(what):
            print("Not enabled.")
            return 1
        C.enable(pixels=a.pixels, interval_s=a.interval, by="human-cli")
        print("Enabled. Stop any time: python scripts/pinpoint_screen.py revoke")
    elif a.cmd == "pause":
        C.pause(by="human-cli"); print("Paused.")
    elif a.cmd == "resume":
        C.resume(by="human-cli"); print("Resumed.")
    elif a.cmd == "revoke":
        C.revoke(by="human-cli"); print("Screen awareness is OFF.")
    elif a.cmd == "exclude":
        c = C.load()
        apps = (set(c.exclude_apps) | {x.lower() for x in a.add}) - {x.lower() for x in a.remove}
        C.set_exclusions(sorted(apps), c.sensitive_keywords, by="human-cli")
        print("Excluded apps:", ", ".join(sorted(apps)))
    elif a.cmd == "run":
        from pinpoint.perception import screen as S
        if not C.load().active:
            print("Screen awareness is off or paused. Enable it first.")
            return 1
        out = open(a.to_file, "a", encoding="utf-8") if a.to_file else None

        def sink(obs):
            line = json.dumps(S.to_kernel_event(obs))
            print(line)
            if out:
                out.write(line + "\n"); out.flush()
        if a.no_window:
            obs = S.ScreenObserver(sink)
            try:
                obs.run()
            except KeyboardInterrupt:
                pass
        else:
            import threading
            ind = S.TkIndicator()
            obs = S.ScreenObserver(sink, indicator=ind)
            t = threading.Thread(target=obs.run, daemon=True)
            t.start()
            ind.root.protocol("WM_DELETE_WINDOW", ind._stop)
            ind.root.mainloop()
            obs.stop()
        print("Stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
