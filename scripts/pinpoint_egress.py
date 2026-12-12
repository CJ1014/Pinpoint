"""Show what PinPoint sent to cloud model providers (D8 visibility).

    python scripts/pinpoint_egress.py            # today's cloud requests
    python scripts/pinpoint_egress.py --day 20261211 --full

Local providers (Ollama on localhost) are never logged: nothing left the machine.
Set PINPOINT_EGRESS_LOG_FULL=1 before starting PinPoint to keep the redacted
text of each prompt, so --full can show it.
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pinpoint import paths  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", default=datetime.now(timezone.utc).strftime("%Y%m%d"))
    ap.add_argument("--full", action="store_true")
    a = ap.parse_args()
    path = os.path.join(paths.home(), "output", "egress", f"egress-{a.day}.jsonl")
    if not os.path.exists(path):
        print(f"No cloud egress recorded for {a.day}. (Local-only use leaves no entries.)")
        return 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            e = json.loads(line)
            if e.get("layer") == "http":
                flag = "BLOCKED " + e["reason"] if e.get("blocked") else "sent"
                print(f"{e['timestamp'][:19]}  HTTP  {e['destination']}{e.get('path','')}  "
                      f"{e['bytes']} bytes  {flag}")
            else:
                print(f"{e['timestamp'][:19]}  PROMPT {e['provider']} {e.get('model','')}  "
                      f"{e['messages']} msgs, {e['chars']} chars, redacted={e.get('redacted')}")
                if a.full and e.get("payload"):
                    print("    " + e["payload"][:4000].replace("\n", "\n    "))
    return 0


if __name__ == "__main__":
    sys.exit(main())
