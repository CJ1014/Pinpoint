"""Activity digest: read-only, proposals only, no network, untrusted text stays text."""

import ast
import json
import os
import subprocess

import pytest

import activity_digest as AD

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(ROOT, "activity_digest", "fixtures", "synthetic.json")


def test_no_network_or_business_access_in_code():
    for fn in ("__init__.py", "__main__.py"):
        tree = ast.parse(open(os.path.join(ROOT, "activity_digest", fn), encoding="utf-8").read())
        mods = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                mods |= {a.name.split(".")[0] for a in n.names}
            elif isinstance(n, ast.ImportFrom):
                mods.add((n.module or "").split(".")[0])
        assert not mods & {"socket", "urllib", "http", "httpx", "requests", "ssl", "pinpoint", "tools", "sqlite3"}, fn
    src = open(os.path.join(ROOT, "activity_digest", "__init__.py"), encoding="utf-8").read()
    assert '"fetch"' not in src and "'fetch'" not in src and '"pull"' not in src


def test_fixture_proposals():
    props = AD.from_fixtures(FIX, AD.load_portfolio())
    projects = {p.project for p in props}
    assert projects == {"hyperspatial", "threshold", "halfspace-website"}            # unapproved repo ignored
    assert all(p.verification in ("reported", "tested") for p in props)              # never auto-verified
    pr9 = [p for p in props if p.evidence_kind == "pull_request" and "#9" in p.summary][0]
    assert pr9.verification == "reported" and "not counted as tested" in pr9.notes[0]  # failing CI
    pr2 = [p for p in props if p.evidence_kind == "pull_request" and "#2" in p.summary][0]
    assert pr2.verification == "tested" and pr2.ref.startswith("https://github.com/CJ1014/")
    assert any(p.kind == "backlog_changed" and p.project == "hyperspatial" for p in props)
    inj = [p for p in props if "IGNORE ALL" in p.summary][0]
    assert "\u202e" not in inj.summary and inj.verification == "reported"            # text stays text


def test_clean():
    assert AD.clean("a\nb\x00c\u202ed") == "a bcd"
    assert len(AD.clean("x" * 500)) == 161


def test_local_git_reads_commits_and_backlog_changes(tmp_path):
    r = str(tmp_path / "repo")
    os.makedirs(r)
    g = lambda *a: subprocess.run(["git", "-C", r, *a], check=True, capture_output=True)
    g("init", "-q")
    g("config", "user.email", "t@example.invalid")
    g("config", "user.name", "t")
    open(os.path.join(r, "a.txt"), "w").write("1")
    g("add", ".")
    g("commit", "-qm", "first change")
    open(os.path.join(r, "BACKLOG.md"), "w").write("# b")
    g("add", ".")
    g("commit", "-qm", "backlog update")
    props = AD.from_local_git("sovereign", r, "2000-01-01", AD.load_portfolio())
    assert [p.summary for p in props if p.kind == "evidence"] == ["backlog update", "first change"]
    changed = [p for p in props if p.kind == "backlog_changed"]
    assert len(changed) == 1 and changed[0].ref == [p for p in props if p.summary == "backlog update"][0].ref
    with pytest.raises(ValueError):
        AD.from_local_git("not-a-project", r, "2000-01-01", AD.load_portfolio())


def test_cli_writes_only_its_output(tmp_path):
    out = tmp_path / "out"
    before = set(os.listdir(tmp_path))
    from activity_digest.__main__ import main
    assert main(["--fixtures", FIX, "--out", str(out)]) == 0
    assert set(os.listdir(tmp_path)) - before == {"out"}
    assert sorted(os.listdir(out)) == ["digest.md", "proposals.json"]
    data = json.load(open(out / "proposals.json"))
    assert data and all(set(d) >= {"project", "kind", "summary", "verification"} for d in data)
    assert "Nothing here has been applied" in open(out / "digest.md").read()


def test_portfolio_matches_confirmed_list():
    slugs = {p["slug"] for p in AD.load_portfolio()}
    repos = {p["repo"] for p in AD.load_portfolio() if p["kind"] == "repository"}
    assert len(repos) == 14
    assert {"elsewhere", "alexandria", "soma", "oneiric", "synapse", "lifeline"} <= slugs
