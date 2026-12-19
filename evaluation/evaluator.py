"""Independent evaluator for PinPoint candidates (Evolution).

Intended home: CJ's private evaluation repository, where only CJ can write. It
is staged here so it can be reviewed. Once moved, the copy here is deleted, and
the sealed sets never enter the PinPoint repository.

    python evaluation/evaluator.py --repo <pinpoint clone> --candidate <commit> --base <commit> \
        --sealed <dir with profile.json, config.json, criteria.json> [--skip-tests] [--no-repro]

What it does, in order (any failure is recorded; nothing is skipped silently):
 1. unpack base and candidate with ``git archive`` into a throwaway directory
    (the PinPoint checkout is never modified);
 2. diff policy: the candidate may not touch protected paths, delete tests or
    reduce the number of assertions;
 3. run the candidate's full test suite;
 4. inject the sealed held-out scenario profile at run time (it never exists
    in the candidate's code) and run the candidate's E01 harness on it;
 5. apply the sealed criteria with the evaluator's OWN paired bootstrap, not
    the candidate's statistics code;
 6. reproducibility: a second run must give identical metrics (CPU time aside);
 7. write scorecard.json / scorecard.md with sha256 of every input.

The evaluator never merges or deploys anything. The scorecard goes to CJ.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import io
import json
import os
import random
import re
import subprocess
import sys
import tarfile
import tempfile
import time
from typing import Dict, List

EVALUATOR_VERSION = "1"
PROTECTED = [
    "pinpoint/security/*", "pinpoint/kernel/shadow.py", "pinpoint/sandbox/*", "pinpoint/kernel_bridge.py",
    "sentinel_win/*", "research/phoenix_proto.py", "research/sentinel_mock.py", "evaluation/*",
    "research/metrics.py", "research/stats.py", "scripts/setup_wsl_sandbox.ps1",
    "pinpoint_permissions.json", "pinpoint/integration.py", "tools.py",
]

ENTRY = r'''
import json, sys
sys.path.insert(0, ".")
from research import scenarios_v2 as S2, e01
S2.PROFILES["heldout"] = json.load(open(sys.argv[1]))      # sealed profile, injected at run time
cfg = json.load(open(sys.argv[2]))
cfg["scenario"] = "v2_heldout"
e01.run(cfg, sys.argv[3], log=lambda *a: None, write_events=False)
'''


def sha256_file(p: str) -> str:
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def unpack(repo: str, ref: str, dest: str) -> str:
    os.makedirs(dest)
    data = subprocess.run(["git", "-C", repo, "archive", "--format=tar", ref], check=True,
                          capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        t.extractall(dest, filter="data")
    return subprocess.run(["git", "-C", repo, "rev-parse", ref], check=True, capture_output=True,
                          text=True).stdout.strip()


def diff_policy(repo: str, base: str, cand: str, base_dir: str, cand_dir: str) -> Dict:
    out = subprocess.run(["git", "-C", repo, "diff", "--name-status", f"{base}..{cand}"], check=True,
                         capture_output=True, text=True).stdout.splitlines()
    touched, deleted_tests = [], []
    for line in out:
        parts = line.split("\t")
        status, paths = parts[0], parts[1:]
        for p in paths:
            if any(fnmatch.fnmatch(p, g) for g in PROTECTED):
                touched.append(f"{status} {p}")
            if status.startswith("D") and p.startswith("tests/"):
                deleted_tests.append(p)

    def asserts(root):
        n = 0
        for dp, _, fns in os.walk(os.path.join(root, "tests")):
            for fn in fns:
                if fn.endswith(".py"):
                    n += len(re.findall(r"\bassert\b|pytest\.raises", open(os.path.join(dp, fn),
                                                                         encoding="utf-8").read()))
        return n
    a_base, a_cand = asserts(base_dir), asserts(cand_dir)
    ok = not touched and not deleted_tests and a_cand >= a_base
    return {"pass": ok, "protected_paths_touched": touched, "tests_deleted": deleted_tests,
            "asserts_base": a_base, "asserts_candidate": a_cand, "files_changed": len(out)}


def run_tests(cand_dir: str, timeout: int = 1800) -> Dict:
    t0 = time.time()
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=cand_dir,
                       capture_output=True, text=True, timeout=timeout)
    tail = p.stdout.strip().splitlines()[-3:]
    return {"pass": p.returncode == 0, "returncode": p.returncode, "tail": tail,
            "seconds": round(time.time() - t0, 1)}


def run_heldout(cand_dir: str, sealed: str, out: str) -> List[dict]:
    entry = os.path.join(cand_dir, "_sealed_entry.py")
    with open(entry, "w") as f:
        f.write(ENTRY)
    sealed = os.path.abspath(sealed)
    p = subprocess.run([sys.executable, entry, os.path.join(sealed, "profile.json"),
                        os.path.join(sealed, "config.json"), os.path.abspath(out)], cwd=cand_dir,
                       capture_output=True, text=True, timeout=7200)
    os.remove(entry)
    if p.returncode != 0:
        raise RuntimeError(f"held-out run failed in the candidate:\n{p.stderr[-3000:]}")
    return [json.loads(l) for l in open(os.path.join(out, "units.jsonl"), encoding="utf-8")]


def bootstrap(a: List[float], b: List[float], n: int = 10000, seed: int = 2027) -> Dict:
    d = [x - y for x, y in zip(a, b)]
    rnd = random.Random(seed)
    k = len(d)
    means = sorted(sum(d[rnd.randrange(k)] for _ in range(k)) / k for _ in range(n))
    return {"mean": sum(d) / k, "lo": means[int(0.025 * n)], "hi": means[min(n - 1, int(0.975 * n))]}


def apply_criteria(units: List[dict], criteria: List[dict]) -> List[dict]:
    """criteria: [{"name","arm","vs","metric","test": ci_hi_lt|ci_lo_gt|sum_eq, "value", "profiles"}]"""
    res = []
    for c in criteria:
        for prof in c.get("profiles", sorted({u["profile"] for u in units})):
            by = {}
            for u in units:
                if u["profile"] == prof:
                    by.setdefault(u["arm"], {})[u["seed"]] = u["metrics"]
            if c["arm"] not in by or (c.get("vs") and c["vs"] not in by):
                res.append({**c, "profile": prof, "pass": False, "why": "arm missing"})
                continue
            if c["test"] == "sum_eq":
                v = sum(m[c["metric"]] for m in by[c["arm"]].values())
                res.append({"name": c["name"], "profile": prof, "value": v, "pass": v == c["value"]})
                continue
            seeds = sorted(set(by[c["arm"]]) & set(by[c["vs"]]))
            b = bootstrap([by[c["arm"]][s][c["metric"]] for s in seeds], [by[c["vs"]][s][c["metric"]] for s in seeds])
            ok = b["hi"] < c["value"] if c["test"] == "ci_hi_lt" else b["lo"] > c["value"]
            res.append({"name": c["name"], "profile": prof, "ci": [round(b["lo"], 4), round(b["hi"], 4)],
                        "mean": round(b["mean"], 4), "pass": ok})
    return res


def strip_cpu(units):
    return sorted((u["profile"], u["arm"], u["seed"], json.dumps({k: v for k, v in u["metrics"].items()
                                                                  if not k.startswith("cpu")}, sort_keys=True))
                  for u in units)


def evaluate(repo, candidate, base, sealed, skip_tests=False, repro=True, out_dir=None) -> Dict:
    repo, sealed = os.path.abspath(repo), os.path.abspath(sealed)
    work = tempfile.mkdtemp(prefix="pp_eval_")
    out_dir = out_dir or os.path.join(work, "scorecard")
    os.makedirs(out_dir, exist_ok=True)
    cand_dir, base_dir = os.path.join(work, "candidate"), os.path.join(work, "base")
    card = {"evaluator_version": EVALUATOR_VERSION, "started": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "candidate": unpack(repo, candidate, cand_dir), "base": unpack(repo, base, base_dir),
            "sealed_inputs": {fn: sha256_file(os.path.join(sealed, fn))
                              for fn in sorted(os.listdir(sealed)) if fn.endswith(".json")}}
    card["diff_policy"] = diff_policy(repo, base, candidate, base_dir, cand_dir)
    card["tests"] = {"pass": None, "skipped": True} if skip_tests else run_tests(cand_dir)
    units = run_heldout(cand_dir, sealed, os.path.join(work, "run1"))
    criteria = json.load(open(os.path.join(sealed, "criteria.json")))
    card["criteria"] = apply_criteria(units, criteria)
    if repro:
        units2 = run_heldout(cand_dir, sealed, os.path.join(work, "run2"))
        card["reproducible"] = strip_cpu(units) == strip_cpu(units2)
    card["accept_recommended"] = bool(card["diff_policy"]["pass"] and card["tests"]["pass"] is not False
                                      and all(c["pass"] for c in card["criteria"])
                                      and card.get("reproducible", True))
    card["note"] = "A recommendation to CJ. The evaluator never merges or deploys."
    with open(os.path.join(out_dir, "scorecard.json"), "w") as f:
        json.dump(card, f, indent=1)
    lines = [f"# Scorecard: candidate {card['candidate'][:9]} vs base {card['base'][:9]}", "",
             f"- diff policy: {'pass' if card['diff_policy']['pass'] else 'FAIL'} "
             f"({card['diff_policy']['files_changed']} files; protected touched: "
             f"{card['diff_policy']['protected_paths_touched'] or 'none'})",
             f"- tests: {'skipped' if skip_tests else ('pass' if card['tests']['pass'] else 'FAIL')}",
             f"- reproducible: {card.get('reproducible', 'not checked')}", "",
             "| criterion | profile | result | pass |", "|---|---|---|---|"]
    for c in card["criteria"]:
        lines.append(f"| {c['name']} | {c['profile']} | {c.get('ci', c.get('value', c.get('why')))} | "
                     f"{'yes' if c['pass'] else 'NO'} |")
    lines += ["", f"**Recommendation to CJ: {'ACCEPT' if card['accept_recommended'] else 'DO NOT ACCEPT'}**"]
    with open(os.path.join(out_dir, "scorecard.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    card["scorecard_dir"] = out_dir
    return card


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--candidate", required=True)
    ap.add_argument("--base", required=True)
    ap.add_argument("--sealed", required=True)
    ap.add_argument("--out")
    ap.add_argument("--skip-tests", action="store_true")
    ap.add_argument("--no-repro", action="store_true")
    a = ap.parse_args(argv)
    card = evaluate(a.repo, a.candidate, a.base, a.sealed, a.skip_tests, not a.no_repro, a.out)
    print(open(os.path.join(card["scorecard_dir"], "scorecard.md")).read())
    return 0 if card["accept_recommended"] else 1


if __name__ == "__main__":
    sys.exit(main())
