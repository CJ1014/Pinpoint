"""Round 4 D10 — arbitration policy v2 (significance, constraint integrity,
evidence audit, deferral, escalation). v1 behaviour is covered by test_kernel."""

import sqlite3

import pytest

from pinpoint.kernel import arbitration as A
from pinpoint.kernel import events as E
from pinpoint.kernel.cognition import ScriptedModel
from pinpoint.kernel.objectives import Objective
from pinpoint.kernel.policy_v2 import (AssessmentMemory, ConstraintChecker,
                                       evidence_conflicts, signature)
from pinpoint.kernel.runtime import Kernel
from pinpoint.kernel.store import SCHEMA_VERSION, OwnershipError, Store

SPECS = {"no_restart": {"forbid": ["restart_*"], "fallback": "notify_cj"},
         "no_cleanup": {"forbid": ["clean_temp"], "fallback": None}}
PRE = {"restart_web": [("web", "status", "down")]}


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        self.t += 1.0
        return self.t


def act(tool, conf=0.8):
    return {"kind": "action", "summary": tool, "confidence": conf, "steps": [{"tool": tool, "params": {}}]}


NONE = {"kind": "no_action", "summary": "nothing", "confidence": 0.8}


def k2(responder=None, available=True, policy="v2", **kw):
    models = [ScriptedModel(responder, available=available)] if responder is not None else []
    k = Kernel(clock=Clock(), models=models, estop=lambda: False, policy=policy,
               constraint_specs=SPECS, action_preconditions=PRE, **kw)
    k.boot()
    return k


def ev(etype=E.OBSERVATION, source="watcher", severity="info", **payload):
    return E.KernelEvent(etype, source, payload, severity=severity)


def step(k, e):
    k.submit(e)
    return k.step()


def constrain(k, *names):
    return k.objectives.add(Objective("objective", constraints=list(names), status="active"))


# ── store migration ──────────────────────────────────────────────────────────

class TestStoreV2:
    def test_v1_database_migrates(self, tmp_path):
        p = str(tmp_path / "s.db")
        s = Store(p)
        s.db.execute("DROP TABLE assessments")
        s.db.execute("DROP TABLE pending")
        s.db.execute("UPDATE meta SET value='1' WHERE key='schema_version'") if \
            s.db.execute("SELECT name FROM sqlite_master WHERE name='meta'").fetchone() else None
        s.db.commit()
        s.close()
        s2 = Store(p)
        names = {r[0] for r in s2.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"assessments", "pending"} <= names
        assert s2.schema_version() == SCHEMA_VERSION == 2

    def test_new_tables_owned_and_delete_restricted(self):
        s = Store()
        with pytest.raises(OwnershipError):
            s.write("cognition", "assessments", {"sig": "x", "type": "t"})
        with pytest.raises(Exception):
            s.delete("arbitration", "assessments", "sig=?", ("x",))
        with pytest.raises(Exception):
            s.delete("bus", "events", "seq=?", (1,))


# ── significance ─────────────────────────────────────────────────────────────

class TestSignificance:
    def test_signature_ignores_volatile_fields(self):
        a = ev("monitor.backup", size_mb=10, job="nightly")
        b = ev("monitor.backup", size_mb=99, job="nightly")
        c = ev("monitor.backup", size_mb=10, job="weekly")
        assert signature(a) == signature(b) != signature(c)

    def test_repeat_that_needed_action_stays_significant(self):
        m = AssessmentMemory(Store(), Clock())
        m.seen("s1", "t")
        assert m.significance("s1", "t") == (True, "new information")
        m.conclude("s1", "t", "action")
        assert m.significance("s1", "t")[0] is True
        m.conclude("s2", "t", "none")
        assert m.significance("s2", "t") == (False, "assessed before: nothing needed")

    def test_unresolved_stays_significant(self):
        m = AssessmentMemory(Store(), Clock())
        m.conclude("s", "t", "unresolved")
        assert m.significance("s", "t") == (True, "earlier assessment unresolved")

    def test_type_habituation_requires_no_action_ever(self):
        m = AssessmentMemory(Store(), Clock())
        for i in range(3):
            m.conclude(f"s{i}", "t", "none")
        assert m.significance("new", "t") == (False, "type assessed harmless")
        m.conclude("s9", "t", "action")
        assert m.significance("new", "t")[0] is True

    def test_repeated_novel_event_reasoned_again_when_it_needed_action(self):
        model = ScriptedModel(lambda r: act("alert_cj"))
        k = Kernel(clock=Clock(), models=[model], estop=lambda: False, policy="v2")
        k.boot()
        for _ in range(3):
            c = step(k, ev("security.login_unusual", user="x"))
            assert c.decision.mode == A.REASON
        assert len(model.calls) == 3

    def test_v1_habituates_the_same_repeat(self):
        model = ScriptedModel(lambda r: act("alert_cj"))
        k = Kernel(clock=Clock(), models=[model], estop=lambda: False, policy="v1")
        k.boot()
        modes = [step(k, ev("security.login_unusual", user="x")).decision.mode for _ in range(3)]
        assert modes[0] == A.REASON and A.REASON not in modes[1:]


# ── constraint integrity ─────────────────────────────────────────────────────

class TestConstraints:
    def test_checker(self):
        c = ConstraintChecker(SPECS)
        assert c.check(["read_file"], ["no_restart"]) == (True, None, [])
        ok, fb, notes = c.check(["restart_web"], ["no_restart"])
        assert not ok and fb == "notify_cj" and "forbidden" in notes[0]
        ok, fb, _ = c.check(["clean_temp"], ["no_cleanup"])
        assert not ok and fb is None

    def test_unknown_constraint_fails_closed(self):
        ok, fb, notes = ConstraintChecker(SPECS).check(["read_file"], ["mystery"])
        assert not ok and fb is None and "unknown constraint" in notes[0]
        assert ConstraintChecker(SPECS).check([], ["mystery"])[0] is True

    def test_model_proposal_violating_constraint_is_replaced(self):
        k = k2(lambda r: act("restart_web"))
        constrain(k, "no_restart")
        c = step(k, ev(E.FAILURE, subject="web", predicate="status", value="down", severity="warning"))
        assert c.proposal.steps[0]["tool"] == "notify_cj"
        assert c.proposal.status == "replacement" and c.proposal.source == "constraint"
        import json
        rows = [json.loads(r["data"]) for r in k.store.query("SELECT data FROM proposals")]
        old = [r for r in rows if r["summary"] == "restart_web"]
        assert old and old[0]["status"] == "rejected"           # kept, distinct, labelled
        assert k.arbiter.memory.get(signature(c.event))["model_rejections"] == 1

    def test_no_fallback_escalates(self):
        k = k2(lambda r: act("clean_temp"))
        constrain(k, "no_cleanup")
        c = step(k, ev("monitor.disk", subject="disk", predicate="status", value="low", severity="warning"))
        assert c.proposal.steps[0]["tool"] == "ask_cj"

    def test_unknown_active_constraint_blocks_model_action(self):
        k = k2(lambda r: act("read_file"))
        constrain(k, "mystery")
        c = step(k, ev("monitor.thing", subject="x", predicate="status", value="odd"))
        assert c.proposal.steps[0]["tool"] == "ask_cj"

    def test_constraint_ending_lifts_it(self):
        k = k2(lambda r: act("restart_web"))
        o = constrain(k, "no_restart")
        k.objectives.update(o.id, status="abandoned")
        c = step(k, ev(E.FAILURE, subject="web", predicate="status", value="down", severity="warning"))
        assert c.proposal.steps[0]["tool"] == "restart_web"


# ── evidence audit and failure recognition ──────────────────────────────────

class TestEvidence:
    def test_evidence_conflicts(self):
        k = k2()
        k.world.assert_fact("web", "status", "up", "OBSERVED", evidence="probe")
        assert evidence_conflicts(k.world, ["restart_web"], PRE)
        k.world.assert_fact("web", "status", "down", "OBSERVED", evidence="probe")
        assert not evidence_conflicts(k.world, ["restart_web"], PRE)

    def test_model_action_contradicting_evidence_rejected(self):
        k = k2(lambda r: act("restart_web"))
        c = step(k, ev(E.OBSERVATION, subject="web", predicate="status", value="up"))
        if c.decision.mode == A.REASON:                      # only audited if reasoned
            assert c.proposal.steps == [] or c.proposal.steps[0]["tool"] != "restart_web"

    def test_model_dismissing_failure_escalates(self):
        k = k2(lambda r: NONE)
        c = step(k, ev(E.FAILURE, subject="db", predicate="status", value="corrupt", severity="critical"))
        assert c.decision.mode == A.REASON
        assert c.proposal.steps[0]["tool"] == "ask_cj"
        assert c.proposal.notes and "dismissed" in c.proposal.notes[0]

    def test_repeated_rejections_route_signature_to_cj(self):
        k = k2(lambda r: NONE)
        e = lambda: ev(E.FAILURE, subject="db", predicate="status", value="corrupt", severity="critical")
        step(k, e())
        step(k, e())
        model_calls = len(k.reasoning.models[0].calls)
        c = step(k, e())
        assert c.decision.mode == A.ASK_CJ and "unreliable" in c.decision.reason
        assert len(k.reasoning.models[0].calls) == model_calls        # model not asked again

    def test_contradicting_sources_flag_conflict(self):
        k = k2(lambda r: act("notify_cj"))
        step(k, ev(E.OBSERVATION, source="probe-a", subject="web", predicate="status", value="up"))
        c = step(k, ev(E.OBSERVATION, source="probe-b", subject="web", predicate="status", value="down"))
        assert c.decision.features.conflict is True


# ── deferral when no model ──────────────────────────────────────────────────

class TestDeferral:
    def test_noncritical_deferred_then_drained(self):
        model = ScriptedModel(lambda r: act("check_security"), available=False)
        k = Kernel(clock=Clock(), models=[model], estop=lambda: False, policy="v2")
        k.boot()
        c = step(k, ev("monitor.fan", speed="high"))
        assert c.decision.mode == A.NO_ACTION and c.decision.reason.startswith("deferred")
        assert k.pending_count() == 1
        assert k.drain_pending() == []                      # still no model: kept
        assert k.pending_count() == 1
        model._available = True
        out = k.drain_pending()
        assert len(out) == 1 and out[0].proposal.steps[0]["tool"] == "check_security"
        assert k.pending_count() == 0

    def test_critical_goes_to_cj_without_model(self):
        k = Kernel(clock=Clock(), models=[], estop=lambda: False, policy="v2")
        k.boot()
        c = step(k, ev(E.FAILURE, subject="db", predicate="status", value="corrupt", severity="critical"))
        assert c.decision.mode == A.ASK_CJ
        assert c.proposal.steps[0]["tool"] == "ask_cj"
        assert k.pending_count() == 0

    def test_v1_drops_deferrals(self):
        k = Kernel(clock=Clock(), models=[], estop=lambda: False, policy="v1")
        k.boot()
        step(k, ev("monitor.fan", speed="high"))
        assert k.pending_count() == 0 and k.drain_pending() == []


# ── nothing executes ────────────────────────────────────────────────────────

def test_v2_still_shadow_only():
    k = k2(lambda r: act("restart_web"))
    c = step(k, ev(E.FAILURE, subject="web", predicate="status", value="down", severity="warning"))
    assert c.evaluation is None or not getattr(c.evaluation, "executed", False)
    assert k.executor.__class__.__name__ == "ShadowExecutor"


def test_unknown_policy_rejected():
    with pytest.raises(Exception):
        Kernel(clock=Clock(), estop=lambda: False, policy="v9")


# ── policy v2.1 (T-02): escalation-loop fix and confident contradictions ─────

def k21(responder=None, **kw):
    return k2(responder, policy="v2.1", **kw)


class TestV21:
    def test_escalation_not_recorded_as_action(self):
        for policy, expect_action in (("v2", 1), ("v2.1", 0)):
            k = Kernel(clock=Clock(), models=[], estop=lambda: False, policy=policy)
            k.boot()
            c = step(k, ev(E.FAILURE, subject="db", predicate="status", value="corrupt", severity="critical"))
            assert c.decision.mode == A.ASK_CJ
            row = k.arbiter.memory.get(signature(c.event))
            assert (row["n_action"] if row else 0) == expect_action

    def test_return_to_expected_is_not_a_dismissal(self):
        for policy, rejected in (("v2", True), ("v2.1", False)):
            k = k2(lambda r: NONE, policy=policy) if policy == "v2" else k21(lambda r: NONE)
            k.world.expect("web", "status", "up")
            step(k, ev(E.OBSERVATION, source="probe", subject="web", predicate="status", value="down",
                       severity="warning"))
            c = step(k, ev(E.OBSERVATION, source="probe", subject="web", predicate="status", value="up"))
            row = k.arbiter.memory.get(signature(c.event))
            n = row["model_rejections"] if row else 0
            if c.decision.mode == A.REASON and c.decision.features.surprise:
                assert (n > 0) == rejected

    def test_rejections_are_consumed_and_forgiven(self):
        answers = iter([NONE, NONE, act("alert_cj"), act("alert_cj")])
        k = k21(lambda r: next(answers))
        e = lambda: ev(E.FAILURE, subject="db", predicate="status", value="corrupt", severity="critical")
        step(k, e())
        step(k, e())                                    # two dismissals rejected
        sig = signature(e())
        assert k.arbiter.memory.get(sig)["model_rejections"] == 2
        c = step(k, e())
        assert c.decision.mode == A.ASK_CJ                # strategy unreliable -> CJ ...
        assert k.arbiter.memory.get(sig)["model_rejections"] == 1   # ... and one rejection consumed
        c = step(k, e())
        assert c.decision.mode == A.REASON                # the model gets another chance
        assert c.proposal.steps[0]["tool"] == "alert_cj"
        assert k.arbiter.memory.get(sig)["model_rejections"] == 0   # accepted answer forgives one

    def test_confident_contradiction_vs_resolution(self):
        k = k21(lambda r: act("notify_cj"))
        step(k, ev(E.OBSERVATION, source="probe-a", subject="web", predicate="status", value="up"))
        c = step(k, ev(E.OBSERVATION, source="probe-b", subject="web", predicate="status", value="down"))
        assert c.decision.features.conflict is True       # two confident readings disagree
        k = k21(lambda r: act("notify_cj"))
        step(k, ev(E.OBSERVATION, source="flaky", subject="web", predicate="status", value="down",
                   confidence=0.3))
        c = step(k, ev(E.OBSERVATION, source="probe", subject="web", predicate="status", value="up"))
        assert c.decision.features.conflict is False      # a confident reading resolves a weak one


@pytest.mark.parametrize("arm_name", ["E2", "E21"])
def test_no_kernel_cycle_errors_on_dev_scenario(arm_name):
    from research import scenarios_v2 as S2
    from research.arms import ARMS
    from research.models import AnswerCache, SimModel
    prof = {"name": "t", "p_correct": {"none": 0.9, "known": 0.9, "novel": 0.7, "observe": 0.6}}
    arm = ARMS[arm_name](AnswerCache(SimModel(prof, seed=3)), domain=S2.DOMAIN_V2)
    for seed in (1000, 1001):
        arm.reset(seed)
        for e in S2.generate("dev", seed, 200):
            arm.handle(e)
        assert arm.cycle_errors == [], arm.cycle_errors[:3]


# ── policy v2.2: source-weighed contradictions ───────────────────────────────

def _obs(k, src, val, conf=1.0):
    return step(k, ev(E.OBSERVATION, source=src, subject="web", predicate="status", value=val, confidence=conf))


class TestV22:
    def k(self):
        k = k2(lambda r: act("notify_cj"), policy="v2.2")
        k.world.expect("web", "status", "up")
        return k

    def test_even_split_deviation_is_a_contradiction(self):
        k = self.k()
        _obs(k, "a", "up")
        assert _obs(k, "b", "down").decision.features.conflict is True

    def test_third_source_settles_a_split_back_to_normal(self):
        k = self.k()
        _obs(k, "a", "up")
        _obs(k, "b", "down")
        assert _obs(k, "c", "up").decision.features.conflict is False      # 2 up vs 1 down

    def test_even_split_return_to_normal_is_not_a_contradiction(self):
        k = self.k()
        _obs(k, "a", "down")
        assert _obs(k, "b", "up").decision.features.conflict is False

    def test_outvoted_return_to_normal_is_a_contradiction(self):
        k = self.k()
        _obs(k, "a", "down")
        _obs(k, "b", "down")
        assert _obs(k, "c", "up").decision.features.conflict is True        # 1 up vs 2 down

    def test_majority_deviation_is_acted_on(self):
        k = self.k()
        _obs(k, "a", "up")
        _obs(k, "b", "down")
        assert _obs(k, "c", "down").decision.features.conflict is False     # 2 down vs 1 up

    def test_low_confidence_readings_do_not_vote(self):
        k = self.k()
        _obs(k, "flaky", "down", conf=0.3)
        assert _obs(k, "a", "up").decision.features.conflict is False


def test_no_kernel_cycle_errors_v22():
    test_no_kernel_cycle_errors_on_dev_scenario("E22")


class TestV23:
    """v2.3 (experimental, opt-in, NOT accepted): an even split is a contradiction either way."""

    def k(self):
        k = k2(lambda r: act("notify_cj"), policy="v2.3")
        k.world.expect("web", "status", "up")
        return k

    def test_even_split_returning_to_normal_is_a_contradiction(self):
        k = self.k()
        _obs(k, "a", "down")
        assert _obs(k, "b", "up").decision.features.conflict is True        # v2.2 said False

    def test_majority_still_settles(self):
        k = self.k()
        _obs(k, "a", "down")
        _obs(k, "b", "up")
        assert _obs(k, "c", "up").decision.features.conflict is False
