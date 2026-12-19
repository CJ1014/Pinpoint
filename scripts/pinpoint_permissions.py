"""CJ's control panel for PinPoint's authorization boundary.

Run this yourself in a terminal. PinPoint has no tool that calls it, so the
model cannot use it to give itself permission.

    python scripts/pinpoint_permissions.py status
    python scripts/pinpoint_permissions.py grants
    python scripts/pinpoint_permissions.py allow run_python --param filename=games/ --hours 2
    python scripts/pinpoint_permissions.py revoke run_python
    python scripts/pinpoint_permissions.py revoke-all
    python scripts/pinpoint_permissions.py profile SAFE|ASSISTED|AUTONOMOUS
    python scripts/pinpoint_permissions.py stop "reason"
    python scripts/pinpoint_permissions.py resume
    python scripts/pinpoint_permissions.py check run_shell command="ls"
    python scripts/pinpoint_permissions.py log [N]

Grants are narrow on purpose: each one must name at least one parameter
constraint (``--param key=prefix``, or ``key==exact``), and expires
(default 8 hours). There is no command that grants a tool unconditionally.
Self-modification (modify_own_source, edits to PinPoint's own files) can
never be granted: it always asks, and only in a /dev session.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pinpoint.security import audit, boundary, emergency_stop, permissions  # noqa: E402

HUMAN = permissions.HUMAN


def _params(pairs):
    out = {}
    for pair in pairs or []:
        if "=" not in pair:
            sys.exit(f"bad parameter '{pair}', expected key=value")
        k, v = pair.split("=", 1)
        out[k] = v
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("grants")
    a = sub.add_parser("allow")
    a.add_argument("tool")
    a.add_argument("--param", action="append", required=True,
                   help="key=prefix, or key==exact (repeatable)")
    a.add_argument("--hours", type=float, default=8.0)
    a.add_argument("--always", action="store_true",
                   help="survive session restarts (still expires)")
    a.add_argument("--note", default="")
    r = sub.add_parser("revoke")
    r.add_argument("tool")
    sub.add_parser("revoke-all")
    p = sub.add_parser("profile")
    p.add_argument("name", choices=list(permissions.PROFILES))
    s = sub.add_parser("stop")
    s.add_argument("reason", nargs="?", default="CJ stopped PinPoint from the terminal")
    sub.add_parser("resume")
    c = sub.add_parser("check")
    c.add_argument("tool")
    c.add_argument("params", nargs="*")
    lg = sub.add_parser("log")
    lg.add_argument("n", nargs="?", type=int, default=20)
    args = ap.parse_args(argv)

    if args.cmd == "status":
        print(f"profile        : {permissions.get_profile()}")
        print(f"approval mode  : {boundary.approval_mode()}")
        print(f"emergency stop : {json.dumps(emergency_stop.status())}")
        print(f"grants         : {len(permissions.matching_grants_all())}")
    elif args.cmd == "grants":
        rows = permissions.matching_grants_all()
        if not rows:
            print("No standing grants.")
        for g in rows:
            kind = "narrow" if g.get("_narrow") else "blanket (ignored for consequential tools)"
            print(f"{g.get('tool', '?'):18} {kind:10} scope={g.get('scope')} "
                  f"constraints={g.get('constraints') or g.get('fingerprint') or '-'} "
                  f"expires_at={g.get('expires_at')} note={g.get('note', '')}")
    elif args.cmd == "allow":
        cons = {}
        for k, v in _params(args.param).items():
            cons[k] = v       # "key==x" arrives as k="key", v="=x" → exact match
        cat, _ = boundary.classify(args.tool, {})
        if cat in (boundary.SELF_MODIFICATION,) or args.tool == "modify_own_source":
            print("Refused: self-modification can never be granted.")
            return 1
        ok = permissions.grant_narrow(args.tool, source=HUMAN, constraints=cons,
                                      expires_in_seconds=args.hours * 3600,
                                      scope="always" if args.always else "session",
                                      note=args.note or "granted from the terminal")
        print("Granted." if ok else "Refused.")
        return 0 if ok else 1
    elif args.cmd == "revoke":
        print("Revoked." if permissions.revoke(args.tool, source=HUMAN) else "No grant found.")
    elif args.cmd == "revoke-all":
        print(f"Revoked {permissions.revoke_all(source=HUMAN)} grant(s).")
    elif args.cmd == "profile":
        ok = permissions.set_profile(args.name, source=HUMAN)
        print(f"Profile is now {args.name}." if ok else "Refused.")
        print("Note: code execution, installs, deletes, messages, desktop control and "
              "self-modification still ask in every profile.")
    elif args.cmd == "stop":
        emergency_stop.engage(args.reason, source=emergency_stop.HUMAN)
        print("Emergency stop engaged. Nothing will run until you resume.")
    elif args.cmd == "resume":
        ok = emergency_stop.clear(source=emergency_stop.HUMAN, reason="terminal")
        print("Resumed." if ok else "Could not clear the stop.")
    elif args.cmd == "check":
        auth = boundary.authorize(args.tool, _params(args.params),
                                  caller="cli-check", ask=False)
        print(json.dumps(auth.to_dict(), indent=2))
    elif args.cmd == "log":
        for row in audit.query(action="authorization")[-args.n:]:
            print(f"{row.get('timestamp', '')[:19]}  {row.get('verdict', ''):5}  "
                  f"{row.get('tool', ''):18} {row.get('rule', ''):28} "
                  f"{str(row.get('target', ''))[:60]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
