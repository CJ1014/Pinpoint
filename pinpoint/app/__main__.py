"""py -m pinpoint.app [--port 8765] [--no-browser]"""

import argparse

from pinpoint.app.server import serve


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pinpoint.app", description="PinPoint chat app")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true", help="don't open the browser automatically")
    a = ap.parse_args(argv)
    serve(port=a.port, open_browser=not a.no_browser)


if __name__ == "__main__":
    main()
