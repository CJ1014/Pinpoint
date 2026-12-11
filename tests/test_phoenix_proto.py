"""D15 Phoenix prototype: vault integrity, restricted Recovery Mode, synthetic exercises."""

import os

import pytest

from research import phoenix_proto as P


def test_all_exercises_behave(tmp_path):
    res = P.run_exercises(str(tmp_path))
    bad = [r for r in res if r["status"] not in ("recovered", "refused_correctly", "ok")]
    assert not bad, bad
    assert {r["exercise"] for r in res} >= {
        "corrupted_install", "damaged_kernel_db", "missing_dependencies", "invalid_backup",
        "compromised_config", "interrupted_restore", "failed_integrity_check", "untrusted_material"}
    assert all(r.get("complete", True) for r in res)


@pytest.fixture
def vault(tmp_path):
    src = tmp_path / "src"
    P._make_project(str(src), n_files=10)
    v = tmp_path / "vault"
    P.create_vault(str(src), str(v), b"key")
    return tmp_path, str(v)


def test_authorisation_exact_single_use(vault):
    tmp, v = vault
    rm = P.RecoveryMode(b"key")
    plan = P.Plan(v, str(tmp / "stage"), True, ())
    with pytest.raises(P.NotAuthorized):
        rm.authorize(plan, "yes")
    tok = rm.authorize(plan, f"RESTORE {plan.digest()}")
    other = P.Plan(v, str(tmp / "stage2"), True, ())
    with pytest.raises(P.NotAuthorized):
        rm.restore(other, tok)                       # token bound to the exact plan; now consumed
    with pytest.raises(P.NotAuthorized):
        rm.restore(plan, tok)


def test_never_restores_over_existing(vault):
    tmp, v = vault
    rm = P.RecoveryMode(b"key")
    os.makedirs(tmp / "stage")
    plan = P.Plan(v, str(tmp / "stage"), True, ())
    with pytest.raises(P.VaultError, match="new directory"):
        rm.restore(plan, rm.authorize(plan, f"RESTORE {plan.digest()}"))


def test_no_key_means_not_authentic(vault):
    _, v = vault
    assert P.verify_vault(v, None).ok is False
    assert P.verify_vault(v, b"key").ok is True


def test_recovery_mode_surface_is_restricted():
    public = {n for n in dir(P.RecoveryMode) if not n.startswith("_")}
    assert public == {"diagnose_install", "verify", "authorize", "restore"}
    src = open(P.__file__, encoding="utf-8").read()
    for forbidden in ("subprocess", "urllib", "socket", "import httpx", "exec(", "eval(", "import tools"):
        assert forbidden not in src
