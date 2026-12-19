"""Tests for the PinPoint chat app (pinpoint/app), against a fake Ollama server."""

import json
import os
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from pinpoint.app import conversation as conv
from pinpoint.app import hardware, ollama, store

GB = 1024 ** 3


# ── hardware fit ─────────────────────────────────────────────────────────────
def test_fit_matches_cjs_laptop():
    sizes = {"llama3.1:8b": 4.9, "qwen3-vl:8b": 6.1, "qwen2.5-coder:14b": 9.0, "llama3.3:latest": 42.0,
             "llama2-uncensored:latest": 3.8}
    models = hardware.annotate([{"name": n, "size": int(s * GB), "capabilities": ["completion"]}
                                for n, s in sizes.items()], vram_gb=8.0, ram=32.0)
    fit = {m["name"]: m["fit"] for m in models}
    assert fit["llama3.1:8b"] == "gpu"
    assert fit["llama3.3:latest"] == "too_big"          # the 42 GB model that froze the laptop
    assert fit["qwen2.5-coder:14b"] == "partial"
    assert hardware.pick_default(models) == "llama3.1:8b"


def test_default_never_picks_a_too_big_model():
    models = hardware.annotate([{"name": "llama3.3:latest", "size": 42 * GB, "capabilities": ["completion"]}], 8, 32)
    assert hardware.pick_default(models) is None


def test_uncensored_or_coder_models_are_not_the_default_when_a_general_one_fits():
    models = hardware.annotate([{"name": "llama2-uncensored:latest", "size": int(3.8 * GB)},
                                {"name": "qwen2.5-coder:7b", "size": int(4.7 * GB)},
                                {"name": "gemma3:4b", "size": int(3.3 * GB)}], 8, 32)
    assert hardware.pick_default(models) == "gemma3:4b"


def test_embedding_models_are_hidden():
    models = hardware.annotate([{"name": "nomic-embed-text", "size": GB, "capabilities": ["embedding"]}], 8, 32)
    assert models == []


# ── prompt and context ───────────────────────────────────────────────────────
def test_system_prompt_is_short_and_honest():
    p = conv.system_prompt()
    assert conv.estimate_tokens(p) < 1100                 # legacy chat prompt was ~3,150 tokens
    low = p.lower()
    assert "can't do here" in low and "see the screen" in low
    assert "you can see" not in low


def test_about_me_note_is_included_and_capped():
    p = conv.system_prompt("I make Minecraft mods." + "x" * 5000)
    assert "I make Minecraft mods." in p and len(p) < len(conv.system_prompt()) + 2200


def test_context_keeps_newest_and_drops_oldest_whole_turns():
    hist = []
    for i in range(400):
        hist.append({"role": "user", "content": f"question {i} " + "word " * 40})
        hist.append({"role": "assistant", "content": f"answer {i} " + "word " * 40})
    hist.append({"role": "user", "content": "latest question"})
    msgs = conv.build_messages("SYS", hist)
    assert msgs[0] == {"role": "system", "content": "SYS"}
    assert msgs[-1]["content"] == "latest question"
    assert msgs[1]["role"] == "user"                      # never starts with an orphan reply
    total = sum(conv.estimate_tokens(m["content"]) for m in msgs)
    assert total <= conv.NUM_CTX - conv.REPLY_RESERVE
    assert len(msgs) < len(hist)


def test_context_keeps_a_single_huge_message():
    msgs = conv.build_messages("SYS", [{"role": "user", "content": "x" * 100000}])
    assert len(msgs) == 2


# ── storage ──────────────────────────────────────────────────────────────────
def test_conversations_roundtrip_and_title():
    c = store.new_conversation()
    store.append(c["id"], "user", "How do curveballs work in real baseball games?")
    store.append(c["id"], "assistant", "Spin.")
    got = store.get(c["id"])
    assert [m["role"] for m in got["messages"]] == ["user", "assistant"]
    assert got["title"].startswith("How do curveballs")
    assert store.list_conversations()[0]["id"] == c["id"]
    store.delete(c["id"])
    assert store.list_conversations() == []


def test_conversation_ids_cannot_escape_the_folder():
    with pytest.raises(KeyError):
        store.get("../../memory")


def test_app_ignores_legacy_memory(tmp_path):
    # Old session goals / knowledge must not leak into the app's prompt.
    (tmp_path / "pinpoint_knowledge.txt").write_text("STALE SESSION GOAL: build a synth", encoding="utf-8")
    assert "STALE" not in conv.system_prompt(store.load_settings()["about_me"])


def test_settings_only_known_keys():
    s = store.save_settings({"about_me": "hi", "evil": 1, "unload_on_exit": 0})
    assert s["about_me"] == "hi" and s["unload_on_exit"] is False and "evil" not in s


# ── Ollama address is local only ─────────────────────────────────────────────
def test_refuses_remote_ollama(monkeypatch):
    monkeypatch.setenv("PINPOINT_OLLAMA_URL", "http://example.com:11434")
    with pytest.raises(ollama.OllamaError):
        ollama.base_url()
    monkeypatch.setenv("PINPOINT_OLLAMA_URL", "http://localhost:11434/v1")
    assert ollama.base_url() == "http://localhost:11434"


# ── end to end with a fake Ollama ────────────────────────────────────────────
class FakeOllama(BaseHTTPRequestHandler):
    log = []
    reply = ["Hello", " CJ", "."]
    delay = 0.0

    def log_message(self, *a):
        pass

    def _json(self, obj):
        b = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path == "/api/version":
            return self._json({"version": "test"})
        if self.path == "/api/tags":
            return self._json({"models": [
                {"name": "llama3.1:8b", "size": int(4.9 * GB), "details": {"family": "llama"}, "capabilities": ["completion"]},
                {"name": "llama3.3:latest", "size": 42 * GB, "details": {}, "capabilities": ["completion"]}]})
        if self.path == "/api/ps":
            return self._json({"models": [{"name": "llama3.1:8b", "size": 6 * GB, "size_vram": 6 * GB}]})
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        FakeOllama.log.append((self.path, body))
        if self.path == "/api/generate":
            return self._json({"done": True})
        if self.path == "/api/chat":
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.end_headers()
            try:
                for p in FakeOllama.reply:
                    time.sleep(FakeOllama.delay)
                    self.wfile.write((json.dumps({"message": {"content": p}, "done": False}) + "\n").encode())
                    self.wfile.flush()
                self.wfile.write((json.dumps({"done": True, "eval_count": 3, "eval_duration": 100_000_000,
                                              "prompt_eval_count": 50}) + "\n").encode())
            except (BrokenPipeError, ConnectionResetError):
                FakeOllama.log.append(("client-closed", {}))


@pytest.fixture
def app(monkeypatch):
    fake = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    monkeypatch.setenv("PINPOINT_OLLAMA_URL", f"http://127.0.0.1:{fake.server_address[1]}")
    FakeOllama.log, FakeOllama.reply, FakeOllama.delay = [], ["Hello", " CJ", "."], 0.0
    from pinpoint.app import server
    ready = {}
    ev = threading.Event()

    def cb(url, appstate, httpd):
        ready.update(url=url, app=appstate, httpd=httpd)
        ev.set()
    t = threading.Thread(target=server.serve, kwargs={"port": 18765, "open_browser": False, "ready_cb": cb},
                         daemon=True)
    t.start()
    assert ev.wait(5)
    yield ready
    ready["httpd"].shutdown()
    t.join(5)
    fake.shutdown()


def call(app, path, body=None, method=None, token=True, headers=None):
    h = {"Content-Type": "application/json"}
    if token:
        h["X-PinPoint-Token"] = app["app"].token
    h.update(headers or {})
    req = urllib.request.Request(app["url"].rstrip("/") + path, method=method or ("POST" if body is not None else "GET"),
                                 data=None if body is None else json.dumps(body).encode(), headers=h)
    return urllib.request.urlopen(req, timeout=10)


def test_page_has_token_and_csp(app):
    r = call(app, "/", token=False)
    html = r.read().decode()
    assert app["app"].token in html
    assert "script-src 'self'" in r.headers["Content-Security-Policy"]


def test_api_requires_token(app):
    with pytest.raises(urllib.error.HTTPError) as e:
        call(app, "/api/status", token=False)
    assert e.value.code == 403


def test_api_rejects_other_websites(app):
    with pytest.raises(urllib.error.HTTPError) as e:
        call(app, "/api/status", headers={"Origin": "https://evil.example"})
    assert e.value.code == 403
    with pytest.raises(urllib.error.HTTPError) as e:
        call(app, "/api/status", headers={"Host": "evil.example:18765"})
    assert e.value.code in (403, 421)


def test_status_offers_only_models_that_fit(app):
    s = json.loads(call(app, "/api/status").read())
    assert s["ollama"]["running"] and s["selected"] == "llama3.1:8b"
    fits = {m["name"]: m["fit"] for m in s["models"]}
    assert fits["llama3.3:latest"] == "too_big"


def test_streaming_chat_saves_history(app):
    cid = json.loads(call(app, "/api/conversations", {}).read())["id"]
    r = call(app, "/api/chat", {"conversation_id": cid, "message": "hey"})
    events = [json.loads(l) for l in r.read().decode().splitlines() if l.strip()]
    assert [e["type"] for e in events] == ["start", "token", "token", "token", "done"]
    assert "".join(e["text"] for e in events if e["type"] == "token") == "Hello CJ."
    assert events[-1]["meta"]["tokens_per_s"] == 30.0
    convo = json.loads(call(app, f"/api/conversations/{cid}").read())
    assert [m["content"] for m in convo["messages"]] == ["hey", "Hello CJ."]
    chat_req = [b for p, b in FakeOllama.log if p == "/api/chat"][-1]
    assert chat_req["stream"] is True and chat_req["options"]["num_ctx"] == conv.NUM_CTX
    assert chat_req["messages"][0]["role"] == "system" and chat_req["messages"][-1]["content"] == "hey"


def test_no_autonomous_session_on_action_words(app):
    # The legacy app left chat and started an agent session on words like "yeah" or "make".
    cid = json.loads(call(app, "/api/conversations", {}).read())["id"]
    for text in ("yeah", "make me a game", "update yourself"):
        call(app, "/api/chat", {"conversation_id": cid, "message": text}).read()
    paths = [p for p, _ in FakeOllama.log]
    assert set(paths) <= {"/api/generate", "/api/chat"}
    req = [b for p, b in FakeOllama.log if p == "/api/chat"][-1]
    assert "tools" not in req                                # chat only, no tool calls


def test_stop_closes_the_model_stream(app):
    FakeOllama.reply, FakeOllama.delay = ["word "] * 200, 0.02
    cid = json.loads(call(app, "/api/conversations", {}).read())["id"]
    r = call(app, "/api/chat", {"conversation_id": cid, "message": "tell me a long story"})
    r.readline(); r.readline()
    r.close()                                                # what the Stop button does
    time.sleep(1.0)
    convo = json.loads(call(app, f"/api/conversations/{cid}").read())
    assert convo["messages"][-1]["role"] in ("user", "assistant")
    if convo["messages"][-1]["role"] == "assistant":
        assert convo["messages"][-1]["meta"]["stopped"] is True


def test_ollama_down_is_reported_not_crashed(app, monkeypatch):
    monkeypatch.setenv("PINPOINT_OLLAMA_URL", "http://127.0.0.1:9")
    s = json.loads(call(app, "/api/status").read())
    assert s["ollama"]["running"] is False and "isn't running" in s["ollama"]["error"]


# ── builds: sandboxed preview and save ───────────────────────────────────────
def test_preview_is_sandboxed_and_offline(app):
    html = "<!doctype html><title>Snake</title><canvas></canvas><script>1</script>"
    r = json.loads(call(app, "/api/preview", {"html": html}).read())
    resp = call(app, r["url"], token=False)
    assert resp.read().decode() == html
    csp = resp.headers["Content-Security-Policy"]
    assert csp.startswith("sandbox allow-scripts")            # opaque origin: can't reach the app or its token
    assert "allow-same-origin" not in csp and "connect-src 'none'" in csp
    assert "allow-top-navigation" not in csp and "allow-popups" not in csp


def test_preview_needs_token_to_create(app):
    with pytest.raises(urllib.error.HTTPError) as e:
        call(app, "/api/preview", {"html": "<p>x</p>"}, token=False)
    assert e.value.code == 403


def test_save_writes_only_into_output_builds(app, tmp_path):
    r = json.loads(call(app, "/api/save", {"html": "<p>hi</p>", "name": "../../evil name"}).read())
    path = r["path"]
    assert os.path.dirname(path).endswith(os.path.join("output", "builds"))
    assert ".." not in os.path.basename(path) and open(path).read() == "<p>hi</p>"


def test_model_preloads_when_ollama_appears_later(app):
    time.sleep(0.5)                                          # let the start-up preload finish first
    FakeOllama.log = []
    app["app"].model_state = {"model": "", "state": "idle", "error": "", "load_seconds": None}
    orig = FakeOllama.do_GET

    def no_loaded(self):
        if self.path == "/api/ps":
            return self._json({"models": []})
        return orig(self)
    FakeOllama.do_GET = no_loaded
    try:
        s = json.loads(call(app, "/api/status").read())
        assert s["model_state"]["state"] == "loading"
        time.sleep(0.5)
        assert any(p == "/api/generate" for p, _ in FakeOllama.log)
    finally:
        FakeOllama.do_GET = orig


# ── workspace files and sandboxed Python ─────────────────────────────────────
def test_workspace_write_read_delete(app):
    r = json.loads(call(app, "/api/workspace/write", {"path": "tools/dice.py", "content": "print(4)"}).read())
    assert r == {"path": "tools/dice.py", "replaced": False, "bytes": 8}
    w = json.loads(call(app, "/api/workspace").read())
    assert [f["path"] for f in w["files"]] == ["tools/dice.py"]
    f = json.loads(call(app, "/api/workspace/file?path=tools/dice.py").read())
    assert f["content"] == "print(4)"
    call(app, "/api/workspace/delete", {"path": "tools/dice.py"}).read()
    assert json.loads(call(app, "/api/workspace").read())["files"] == []


@pytest.mark.parametrize("bad", ["../escape.py", "/etc/passwd", "C:/Windows/x.txt", "audit/log.jsonl",
                                 "pinpoint_permissions.json", ".env", "emergency_stop.json"])
def test_workspace_refuses_unsafe_paths(app, bad):
    with pytest.raises(urllib.error.HTTPError) as e:
        call(app, "/api/workspace/write", {"path": bad, "content": "x"})
    assert e.value.code == 400


def test_workspace_needs_token(app):
    for path, body in (("/api/workspace/write", {"path": "a.txt", "content": "x"}), ("/api/run", {"code": "print(1)"})):
        with pytest.raises(urllib.error.HTTPError) as e:
            call(app, path, body, token=False)
        assert e.value.code == 403


def test_emergency_stop_blocks_writes_and_runs(app):
    from pinpoint.security import emergency_stop
    emergency_stop.engage("test", source="test")
    try:
        for path, body in (("/api/workspace/write", {"path": "a.txt", "content": "x"}),
                           ("/api/run", {"code": "print(1)"})):
            with pytest.raises(urllib.error.HTTPError) as e:
                call(app, path, body)
            assert e.value.code == 400 and "emergency stop" in json.loads(e.value.read())["error"]
    finally:
        emergency_stop.reset_for_tests()


def test_run_python_in_sandbox_or_refuse(app):
    from pinpoint import sandbox
    call(app, "/api/workspace/write", {"path": "data.txt", "content": "abc"}).read()
    code = ("import urllib.request\nprint(open('data.txt').read().upper())\nopen('made.txt','w').write('ok')\n"
            "try:\n    urllib.request.urlopen('http://example.com', timeout=3); print('NET')\n"
            "except Exception:\n    print('offline')\n")
    if not sandbox.available():
        with pytest.raises(urllib.error.HTTPError) as e:
            call(app, "/api/run", {"code": code, "filename": "t.py"})
        assert "sandbox" in json.loads(e.value.read())["error"]          # fails closed, never runs on the host
        return
    r = json.loads(call(app, "/api/run", {"code": code, "filename": "t.py"}).read())
    assert r["ok"] and r["stdout"].split() == ["ABC", "offline"] and r["files_changed"] == ["made.txt"]
    names = [f["path"] for f in json.loads(call(app, "/api/workspace").read())["files"]]
    assert "made.txt" in names and "t.py" not in names                    # Run doesn't save the script itself
