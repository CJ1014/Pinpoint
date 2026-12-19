import argparse
import sys

from activity_digest import from_fixtures, from_local_git, load_portfolio, write


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m activity_digest", description="Read-only activity digest (proposals only).")
    ap.add_argument("--fixtures", help="synthetic or exported JSON (see activity_digest/fixtures/synthetic.json)")
    ap.add_argument("--local-repo", action="append", default=[], metavar="SLUG=PATH",
                    help="an existing local clone of an approved project (read with git log only)")
    ap.add_argument("--since", default="14 days ago")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    portfolio = load_portfolio()
    proposals = []
    if a.fixtures:
        proposals += from_fixtures(a.fixtures, portfolio)
    for spec in a.local_repo:
        slug, _, path = spec.partition("=")
        proposals += from_local_git(slug, path, a.since, portfolio)
    write(proposals, a.out, portfolio)
    print(f"{len(proposals)} proposals written to {a.out} (nothing applied)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
