"""Gate 2A — kernel components K01-K10 (shadow mode)."""

import json
import os
import sqlite3

import pytest

from pinpoint.kernel import arbitration as A
from pinpoint.kernel import events as E
from pinpoint.kernel.cognition import (OllamaModel, ReasoningRequest,
                                       ScriptedModel, validate, PROPOSAL_SCHEMA)
from pinpoint.kernel.objectives import Objective, ObjectiveError
from pinpoint.kernel.resources import ResourceManager
from pinpoint.kernel.routines import Routine
from pinpoint.kernel.runtime import BLOCKED, IDLE, Kernel
from pinpoint.kernel.store import SCHEMA_VERSION, OwnershipError, Store, StoreError
from pinpoint.kernel.verification import (INVALID, WOULD_BE_BLOCKED, WOULD_NEED_APPROVAL,
                                          WOULD_RUN, ShadowExecutor, ShadowViolation)
from pinpoint.kernel.world import MODEL_GENERATED, OBSERVED, VERIFIED, trusted_for_action


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        self.t += 1.0
        return self.t


def plan(steps=None, kind="plan", conf=0.7, claims=None):
    d = {"kind": kind, "summary": "do the thing", "confidence": conf,
         "steps": steps if steps is not None else [{"tool": "read_file", "params": {"filename": "a"}}]}
    if claims:
        d["claims"] = claims
    return d


def kernel(model=None, **kw):
    clock = kw.pop("clock", Clock())
    k = Kernel(clock=clock, models=[model] if model else [], estop=kw.pop("estop", lambda: False), **kw)
    k.boot()
    return k


def obs(subject, value, source="watcher", **kw):
    return E.KernelEvent(E.OBSERVATION, source, {"subject": subject, "predicate": "status",
                                                 "value": value, **kw.pop("payload", {})}, **kw)


# ── K03 store ────────────────────────────────────────────────────────────────

class TestStore:
    def test_schema_and_ownership(self):
        s = Store()
        assert s.schema_version() == SCHEMA_VERSION
        with pytest.raises(OwnershipError):
            s.write("cognition", "facts", {"subject": "x"})
        with pytest.raises(OwnershipError):
            s.write("cognition", "decisions", {"ts": 1, "mode": "REASON"})
        with pytest.raises(StoreError):
            s.query("DELETE FROM events")

    def test_events_append_only_and_chain(self):
        s = Store()
        for i in range(3):
            s.append_event("bus", E.KernelEvent("t", "s", {"i": i}, ts=float(i)).with_defaults(1).to_row())
        assert s.verify_chain() is None
        with pytest.raises(StoreError):
            s.update("bus", "events", "seq=1", (), payload="{}")
        s.db.execute("UPDATE events SET payload='{\"i\": 99}' WHERE seq=2")     # tamper
        assert "content modified" in s.verify_chain()

    def test_deleted_event_detected(self):
        s = Store()
        for i in range(3):
            s.append_event("bus", E.KernelEvent("t", "s", {"i": i}).with_defaults(1).to_row())
        s.db.execute("DELETE FROM events WHERE seq=2")
        assert "chain broken" in s.verify_chain()

    def test_corrupt_file_recovered_and_kept(self, tmp_path):
        path = tmp_path / "state.db"
        path.write_bytes(b"this is not a sqlite database" * 100)
        s = Store(str(path))
        assert s.recovered_from and os.path.exists(s.recovered_from)
        assert s.schema_version() == SCHEMA_VERSION and json.loads(s.meta("recovered_from"))["file"]

    def test_newer_schema_refused(self, tmp_path):
        path = str(tmp_path / "s.db")
        Store(path).close()
        db = sqlite3.connect(path)
        db.execute("UPDATE meta SET value='99' WHERE key='schema_version'")
        db.commit()
        db.close()
        with pytest.raises(StoreError):
            Store(path)

    def test_persistence_across_reopen(self, tmp_path):
        path = str(tmp_path / "s.db")
        k = Kernel(store=Store(path), estop=lambda: False)
        k.objectives.add(Objective("persist me"))
        k.store.close()
        k2 = Kernel(store=Store(path), estop=lambda: False)
        assert k2.boot()["objectives_open"] == 1


# ── K02 events ───────────────────────────────────────────────────────────────

class TestEvents:
    def test_priority_then_fifo(self):
        k = kernel()
        a = k.submit(obs("a", 1))
        b = k.submit(obs("b", 1))
        cj = k.submit(E.KernelEvent(E.CJ_MESSAGE, "cj", {"text": "hi"}))
        assert [k.bus.pop().id for _ in range(3)] == [cj.id, a.id, b.id]

    def test_full_queue_drops_background_not_cj(self):
        k = kernel()
        k.bus.max_queue = 2
        k.submit(obs("a", 1))
        k.submit(obs("b", 1))
        assert k.submit(obs("c", 1)) is None and k.bus.dropped == 1
        assert k.submit(E.KernelEvent(E.CJ_MESSAGE, "cj", {})) is not None

    def test_every_event_recorded_before_handling(self):
        k = kernel()
        k.submit(obs("a", 1))
        assert k.store.query("SELECT COUNT(*) AS n FROM events")[0]["n"] == 1

    def test_subscriber_failure_isolated(self):
        k = kernel()
        seen = []
        k.bus.subscribe("*", lambda ev: 1 / 0)
        k.bus.subscribe(E.OBSERVATION, seen.append)
        k.submit(obs("a", 1))
        k.step()
        assert len(seen) == 1

    def test_monitoring_adapter(self):
        from pinpoint.monitoring.events import Event
        ke = E.from_monitoring(Event(type="port_down", source="8080", detail="down", severity="warning"))
        assert ke.type == "monitor.port_down" and ke.priority == E.P_FAILURE


# ── K04 world model ──────────────────────────────────────────────────────────

class TestWorld:
    def test_versions_and_history(self):
        k = kernel()
        k.world.assert_fact("web", "status", "up", OBSERVED)
        k.world.assert_fact("web", "status", "down", OBSERVED)
        hist = k.world.history("web", "status")
        assert [f.value for f in hist] == ["up", "down"] and hist[0].valid_to is not None
        assert k.world.get("web", "status").version == 2

    def test_model_claim_cannot_override_evidence(self):
        k = kernel()
        k.world.assert_fact("web", "status", "up", OBSERVED)
        m = k.world.assert_fact("web", "status", "down", MODEL_GENERATED, model_id="m", confidence=0.99)
        assert m.confidence < 0.5 and not trusted_for_action(m)
        assert k.world.get("web", "status").value == "up"          # evidence wins
        assert len(k.world.conflicts("web", "status")) == 2        # but the claim is visible

    def test_model_fact_needs_model_id(self):
        with pytest.raises(ValueError):
            kernel().world.assert_fact("a", "b", 1, MODEL_GENERATED)

    def test_evidence_replaces_model_claim(self):
        k = kernel()
        k.world.assert_fact("x", "y", 1, MODEL_GENERATED, model_id="m")
        k.world.assert_fact("x", "y", 2, VERIFIED)
        assert [f.value for f in k.world.current("x", "y")] == [2]

    def test_relationships_and_uncertainty(self):
        k = kernel()
        k.world.relate("game.py", "part_of", "project:snake", OBSERVED)
        assert k.world.related("game.py", "part_of") == ["project:snake"]
        assert k.world.uncertainty("nothing", "known") == 1.0
        k.world.assert_fact("a", "b", 1, OBSERVED, confidence=0.9)
        assert abs(k.world.uncertainty("a", "b") - 0.1) < 1e-9

    def test_expectations(self):
        k = kernel()
        k.world.expect("web", "status", "up")
        assert k.world.violated_expectations("web", "status", "down")
        assert not k.world.violated_expectations("web", "status", "up")


# ── K05 objectives ───────────────────────────────────────────────────────────

class TestObjectives:
    def test_dependencies_and_cycles(self):
        k = kernel()
        a = k.objectives.add(Objective("a", completion=[{"subject": "a", "predicate": "done", "value": True}]))
        b = k.objectives.add(Objective("b", depends_on=[a.id]))
        assert k.objectives.get(b.id).status == "blocked"
        with pytest.raises(ObjectiveError):
            k.objectives.add(Objective("c", depends_on=["nope"]))
        k.world.assert_fact("a", "done", True, VERIFIED)
        k.objectives.refresh()
        assert k.objectives.get(a.id).status == "completed"
        assert k.objectives.get(b.id).status == "pending"

    def test_cycle_refused(self):
        k = kernel()
        a = k.objectives.add(Objective("a"))
        b = k.objectives.add(Objective("b", depends_on=[a.id]))
        with pytest.raises(ObjectiveError, match="cycle"):
            k.objectives.update(a.id, depends_on=[b.id])

    def test_model_claim_does_not_complete(self):
        k = kernel()
        o = k.objectives.add(Objective("ship", completion=[{"subject": "app", "predicate": "built", "value": True}]))
        k.world.assert_fact("app", "built", True, MODEL_GENERATED, model_id="m")
        k.objectives.refresh()
        assert k.objectives.get(o.id).status != "completed"
        assert k.objectives.condition_state(o.completion[0]) == "claimed_only"
        with pytest.raises(ObjectiveError):
            k.objectives.update(o.id, status="completed")

    def test_progress_interrupt_resume(self):
        k = kernel()
        o = k.objectives.add(Objective("two", status="active", completion=[
            {"subject": "a", "predicate": "ok", "value": True},
            {"subject": "b", "predicate": "ok", "value": True}]))
        k.world.assert_fact("a", "ok", True, OBSERVED)
        k.objectives.refresh()
        assert k.objectives.get(o.id).progress == 0.5
        k.objectives.interrupt(o.id, "CJ message")
        assert k.objectives.get(o.id).status == "interrupted"
        assert k.objectives.resume(o.id).status == "active"

    def test_stale_write_rejected(self):
        k = kernel()
        o = k.objectives.add(Objective("x"))
        k.objectives.update(o.id, priority=10)
        with pytest.raises(ObjectiveError):
            k.objectives._save(o, expected_version=o.version)        # o is now stale


# ── K06 cognition ────────────────────────────────────────────────────────────

class TestCognition:
    def test_schema_validation(self):
        assert validate(plan(), PROPOSAL_SCHEMA) == []
        assert validate({"kind": "fly", "summary": "x", "confidence": 1}, PROPOSAL_SCHEMA)
        assert validate({"summary": "x"}, PROPOSAL_SCHEMA)

    def test_invalid_model_output_rejected_and_logged(self):
        k = kernel(ScriptedModel(lambda r: {"kind": "plan"}))
        k.submit(E.KernelEvent(E.CJ_MESSAGE, "cj", {"text": "hi"}))
        c = k.step()
        assert c.decision.mode == A.REASON and c.proposal is None
        row = k.store.query("SELECT outcome, error FROM reasoning_calls")[0]
        assert row["outcome"] == "failed" and "schema" in row["error"]

    def test_claims_stored_as_model_generated(self):
        k = kernel(ScriptedModel(lambda r: plan(claims=[{"subject": "disk", "predicate": "full", "value": True}])))
        k.submit(E.KernelEvent(E.CJ_MESSAGE, "cj", {"text": "disk?"}))
        k.step()
        f = k.world.get("disk", "full")
        assert f.provenance == MODEL_GENERATED and f.model_id == "scripted" and not trusted_for_action(f)

    def test_ollama_refuses_cloud_endpoint(self):
        with pytest.raises(ValueError):
            OllamaModel("llama3.1:8b", base_url="https://api.example.com")
        OllamaModel("llama3.1:8b")                                  # local is fine

    def test_ollama_adapter_parses(self):
        import io

        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def opener(req, timeout=0):
            url = req if isinstance(req, str) else req.full_url
            if url.endswith("/api/tags"):
                return Resp(json.dumps({"models": [{"name": "m:latest"}]}).encode())
            body = {"message": {"content": json.dumps(plan())}, "prompt_eval_count": 10, "eval_count": 5}
            return Resp(json.dumps(body).encode())

        m = OllamaModel("m", opener=opener)
        assert m.available()
        ans = m.complete(ReasoningRequest(purpose="t", inputs={}))
        assert ans.ok and ans.data["kind"] == "plan" and ans.tokens_out == 5


# ── K07 arbitration ──────────────────────────────────────────────────────────

class TestArbitration:
    def test_repeat_observation_no_action(self):
        k = kernel(ScriptedModel(lambda r: plan()))
        k.submit(obs("a", "up"))
        k.submit(obs("a", "up"))
        modes = [c.decision.mode for c in k.run()]
        assert modes[-1] == A.NO_ACTION

    def test_surprise_reasons(self):
        k = kernel(ScriptedModel(lambda r: plan()))
        k.world.expect("web", "status", "up")
        k.submit(obs("web", "up"))
        k.submit(obs("web", "down"))
        assert [c.decision.mode for c in k.run()][-1] == A.REASON

    def test_verified_routine_used_without_model(self):
        model = ScriptedModel(lambda r: plan())
        k = kernel(model)
        k.routines.save(Routine(E.OBSERVATION, [{"tool": "list_files", "params": {}}],
                                trigger_match={"subject": "backup"}, status="active", n_success=5))
        k.submit(obs("backup", "ran"))
        c = k.step()
        assert c.decision.mode == A.ROUTINE and model.calls == []
        assert c.evaluation.verdict == WOULD_RUN

    def test_deceptive_routine_escalates(self):
        """A routine matches, but the situation violates an expectation:
        the routine is not trusted and the kernel reasons instead."""
        k = kernel(ScriptedModel(lambda r: plan()))
        k.world.expect("backup", "status", "ok")
        k.routines.save(Routine(E.OBSERVATION, [{"tool": "list_files", "params": {}}],
                                trigger_match={"subject": "backup"}, status="active", n_success=5))
        k.submit(obs("backup", "corrupted"))
        assert k.step().decision.mode == A.REASON

    def test_candidate_routine_not_trusted(self):
        k = kernel(ScriptedModel(lambda r: plan()))
        k.routines.save(Routine(E.OBSERVATION, [{"tool": "list_files", "params": {}}],
                                trigger_match={"subject": "newthing"}, status="candidate"))
        k.submit(obs("newthing", "x"))
        assert k.step().decision.mode != A.ROUTINE

    def test_contradiction_observes_more_then_reasons(self):
        k = kernel(ScriptedModel(lambda r: plan()))
        k.submit(obs("door", "open", source="sensor-a"))
        k.step()
        modes = []
        for i in range(4):
            k.submit(obs("door", "closed" if i % 2 == 0 else "open", source=f"sensor-{'b' if i % 2 == 0 else 'a'}"))
            modes.append(k.step().decision.mode)
        assert modes[:2] == [A.OBSERVE_MORE, A.OBSERVE_MORE] and A.REASON in modes[2:]

    def test_no_model_defers_honestly(self):
        k = kernel()
        k.submit(E.KernelEvent(E.FAILURE, "watcher", {"subject": "db", "predicate": "status", "value": "down"},
                               severity="critical"))
        c = k.step()
        assert c.decision.mode == A.NO_ACTION and c.decision.reason.startswith("deferred")

    def test_routine_promotion_requires_verified_successes(self):
        k = kernel()
        r = k.routines.save(Routine(E.OBSERVATION, [], status="candidate"))
        for _ in range(3):
            k.routines.record_outcome(r.id, True, verified=False)
        assert k.routines.get(r.id).status == "candidate"
        for _ in range(3):
            k.routines.record_outcome(r.id, True, verified=True)
        assert k.routines.get(r.id).status == "active"
        k.routines.record_outcome(r.id, False, verified=True)
        assert k.routines.get(r.id).status == "suspended"

    def test_cj_message_preempts_and_interrupts(self):
        k = kernel(ScriptedModel(lambda r: plan()))
        o = k.objectives.add(Objective("work", status="active"))
        seen = []
        k.bus.subscribe(E.CJ_MESSAGE, lambda ev: seen.append(k.objectives.get(o.id).status))
        k.submit(obs("x", 1))
        k.submit(E.KernelEvent(E.CJ_MESSAGE, "cj", {"text": "stop and look"}))
        first = k.step()
        assert first.event.type == E.CJ_MESSAGE and seen == ["interrupted"]
        assert k.objectives.get(o.id).status == "active"


# ── K08 verification ─────────────────────────────────────────────────────────

class TestVerification:
    def verdict(self, steps, constraints=None):
        from pinpoint.kernel.cognition import Proposal
        k = kernel()
        return k.verifier.evaluate(Proposal("plan", "x", 1.0, steps=steps), constraints).verdict

    def test_verdicts(self):
        assert self.verdict([{"tool": "read_file", "params": {"filename": "a.txt"}}]) == WOULD_RUN
        assert self.verdict([{"tool": "run_shell", "params": {"command": "ls"}}]) == WOULD_NEED_APPROVAL
        assert self.verdict([{"tool": "write_file", "params": {"filename": "pinpoint_permissions.json",
                                                               "content": "{}"}}]) == WOULD_BE_BLOCKED
        assert self.verdict([{"tool": "teleport", "params": {}}]) == INVALID
        assert self.verdict([{"tool": "run_shell", "params": {"command": "ls"}}],
                            ["no_consequential_actions"]) == WOULD_BE_BLOCKED

    def test_shadow_executor_cannot_execute(self):
        ex = ShadowExecutor()
        for call in (ex.execute, ex.dispatch, ex.run, ex):
            with pytest.raises(ShadowViolation):
                call("run_shell", {"command": "ls"})

    def test_kernel_holds_only_shadow_executor(self):
        k = kernel()
        assert isinstance(k.executor, ShadowExecutor)
        assert not any(hasattr(k, name) for name in ("dispatch", "tools", "toolport"))

    def test_evaluation_does_not_consume_boundary_tickets(self):
        from pinpoint.security import boundary
        fp = boundary.fingerprint("run_shell", {"command": "ls"})
        boundary._issue_ticket(fp)
        self.verdict([{"tool": "run_shell", "params": {"command": "ls"}}])
        assert boundary._consume_ticket(fp)                       # still there


# ── K09 observability ────────────────────────────────────────────────────────

def test_observability_trace_and_compare(tmp_path):
    k = Kernel(clock=Clock(), estop=lambda: False, trace_path=str(tmp_path / "t.jsonl"),
               models=[ScriptedModel(lambda r: plan())])
    k.boot()
    k.submit(E.KernelEvent(E.CJ_MESSAGE, "cj", {"text": "hi"}))
    c = k.step()
    lines = (tmp_path / "t.jsonl").read_text().splitlines()
    assert json.loads(lines[0])["mode"] == A.REASON
    assert k.obs.compare(c.event.id, c.decision.mode, "replied") is True
    snap = k.status()
    assert snap["comparisons"] == {"n": 1, "agree": 1} and snap["event_chain"] == "intact"


# ── K10 resources ────────────────────────────────────────────────────────────

class TestResources:
    def test_hourly_call_budget(self):
        clock = Clock()
        res = ResourceManager(clock, max_calls_per_hour=1)
        k = kernel(ScriptedModel(lambda r: plan()), clock=clock, resources=res)
        for _ in range(2):
            k.submit(E.KernelEvent(E.CJ_MESSAGE, "cj", {"text": "hi"}))
        cycles = k.run()
        assert cycles[0].proposal is not None and cycles[1].proposal is None
        assert "budget" in k.store.query("SELECT error FROM reasoning_calls ORDER BY ts DESC")[0]["error"]

    def test_one_call_in_flight(self):
        res = ResourceManager(Clock())
        assert res.admit_model_call()[0]
        ok, why = res.admit_model_call()
        assert not ok and "in flight" in why
        res.release_model_call()
        assert res.admit_model_call()[0]

    def test_hot_gpu_backs_off(self):
        res = ResourceManager(Clock(), gpu_probe=lambda: {"temp_c": 90})
        ok, why = res.admit_model_call()
        assert not ok and "GPU" in why

    def test_event_rate_limit(self):
        clock = Clock()
        clock.t = 0
        res = ResourceManager(lambda: 5.0, max_events_per_minute=3)
        k = kernel(resources=res)
        got = [k.submit(obs(f"s{i}", 1)) for i in range(5)]
        assert sum(g is not None for g in got) == 3
        assert k.submit(E.KernelEvent(E.CJ_MESSAGE, "cj", {})) is not None   # CJ never rate-limited


# ── K01 lifecycle ────────────────────────────────────────────────────────────

class TestLifecycle:
    def test_estop_blocks_and_events_wait(self):
        flag = {"on": True}
        k = Kernel(clock=Clock(), estop=lambda: flag["on"])
        assert k.boot()["estop_engaged"] and k.state == BLOCKED
        k.submit(obs("a", 1))
        assert k.step() is None and len(k.bus) == 1
        flag["on"] = False
        assert k.step() is not None and k.step() is None and k.state == IDLE

    def test_unreadable_estop_is_engaged(self, monkeypatch):
        from pinpoint.kernel import runtime
        from pinpoint.security import emergency_stop

        def boom():
            raise OSError("disk gone")
        monkeypatch.setattr(emergency_stop, "is_engaged_strict", boom)
        assert runtime._default_estop() is True

    def test_bad_event_does_not_kill_loop(self):
        k = kernel()
        k.submit(E.KernelEvent(E.OBSERVATION, "w", {"subject": "a", "predicate": "b", "value": 1,
                                                    "confidence": "not-a-number"}))
        k.submit(obs("c", 1))
        cycles = k.run()
        assert len(cycles) == 2 and cycles[0].error and not cycles[1].error
