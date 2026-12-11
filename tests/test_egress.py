"""D8 — cloud egress minimisation and the HTTP backstop."""

import json
import os

import httpx
import pytest

from pinpoint import paths
from pinpoint.privacy import egress


def _log_entries():
    d = os.path.join(paths.home(), "output", "egress")
    out = []
    if os.path.isdir(d):
        for fn in os.listdir(d):
            with open(os.path.join(d, fn)) as f:
                out += [json.loads(l) for l in f]
    return out


def test_is_local():
    assert egress.is_local("http://localhost:11434/v1")
    assert egress.is_local("http://127.0.0.1:11434")
    assert not egress.is_local("https://api.anthropic.com")
    assert not egress.is_local("http://192.168.1.20:11434/v1")


def test_redacts_credentials_and_contact_details(monkeypatch):
    monkeypatch.setenv("MY_SERVICE_TOKEN", "tok_live_abcdefgh12345")
    msgs = [{"role": "user", "content":
             "key sk-ant-api03-AAAAAAAAAAAAAAAAAAAAAAAA and tok_live_abcdefgh12345, "
             "password=hunter22, mail me at someone@example.org or 555-123-4567"}]
    out, system, counts = egress.filter_messages(msgs, "sys")
    text = out[0]["content"]
    for leaked in ["sk-ant-api03", "tok_live_abcdefgh12345", "hunter22",
                   "someone@example.org", "555-123-4567"]:
        assert leaked not in text, leaked
    assert counts["env_secret"] == 1 and counts["email"] == 1 and counts["phone"] == 1
    assert msgs[0]["content"].startswith("key sk-ant")   # original untouched


def test_images_withheld():
    msgs = [{"role": "user", "content": [
                {"type": "text", "text": "what is this"},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}]},
            {"role": "user", "content": "see", "images": ["AAAA"]}]
    out, _, counts = egress.filter_messages(msgs)
    assert "data:image" not in json.dumps(out)
    assert counts["image_withheld"] == 2


def test_age_context_is_kept():
    """Age-appropriateness context is a safety control, not data to minimise."""
    system = "CJ is 13. He talks to you between sessions."
    _, sys_out, _ = egress.filter_messages([], system)
    assert "CJ is 13" in sys_out


@pytest.mark.parametrize("body,blocked", [
    (b'{"messages":[{"content":"hello"}]}', False),
    (b'{"content":"sk-ant-api03-BBBBBBBBBBBBBBBBBBBBBBBB"}', True),
    (b'{"content":[{"type":"image_url","image_url":{"url":"data:image/png;base64,AA"}}]}', True),
    (b'{"content":"ghp_ABCDEFGHIJKLMNOPQRSTUVWX"}', True),
])
def test_check_body(body, blocked):
    assert bool(egress.check_body("api.example.com", body)) is blocked


def test_http_backstop_blocks_before_sending(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-api03-REALKEYREALKEYREALKEY")
    sent = []
    transport = httpx.MockTransport(lambda req: sent.append(req) or httpx.Response(200, json={}))
    client = httpx.Client(transport=transport, event_hooks={"request": [egress._request_hook]})
    with pytest.raises(egress.EgressBlocked):
        client.post("https://api.anthropic.com/v1/messages",
                    content=b'{"m":"my key is sk-ant-api03-REALKEYREALKEYREALKEY"}')
    assert sent == []
    client.post("https://api.anthropic.com/v1/messages", content=b'{"m":"hello"}')
    assert len(sent) == 1
    client.post("http://localhost:11434/v1/chat", content=b'{"m":"sk-ant-api03-REALKEYREALKEYREALKEY"}')
    assert len(sent) == 2          # local: nothing leaves the machine, not filtered
    http = [e for e in _log_entries() if e["layer"] == "http"]
    assert [e["blocked"] for e in http] == [True, False]   # local request not logged


def test_chat_completion_claude_is_filtered(monkeypatch):
    import agent
    captured = {}

    class FakeMessages:
        def create(self, **kw):
            captured.update(kw)
            return type("R", (), {"content": [type("C", (), {"text": "ok"})()]})()

    class FakeClient:
        messages = FakeMessages()

    monkeypatch.setattr(agent, "LLM_PROVIDER", "claude")
    out = agent.chat_completion(FakeClient(), [
        {"role": "system", "content": "CJ is 13. email cj@example.com"},
        {"role": "user", "content": "my token=abcdef123456"}], max_tokens=5)
    assert out.choices[0].message.content == "ok"
    assert "cj@example.com" not in captured["system"] and "CJ is 13" in captured["system"]
    assert "abcdef123456" not in json.dumps(captured["messages"])
    prompts = [e for e in _log_entries() if e["layer"] == "messages"]
    assert prompts and prompts[-1]["provider"] == "anthropic"
    assert "payload" not in prompts[-1]      # full text only with PINPOINT_EGRESS_LOG_FULL=1


def test_local_ollama_not_filtered(monkeypatch):
    import agent
    captured = {}

    class FakeCompletions:
        def create(self, **kw):
            captured.update(kw)
            return "resp"

    class FakeClient:
        chat = type("Chat", (), {"completions": FakeCompletions()})()

    monkeypatch.setattr(agent, "LLM_PROVIDER", "ollama")
    monkeypatch.setattr(agent, "OLLAMA_BASE_URL", "http://localhost:11434/v1")
    agent.chat_completion(FakeClient(), [{"role": "user", "content": "cj@example.com"}])
    assert captured["messages"][0]["content"] == "cj@example.com"
    assert _log_entries() == []


def test_remote_ollama_url_is_filtered(monkeypatch):
    import agent
    captured = {}

    class FakeCompletions:
        def create(self, **kw):
            captured.update(kw)
            return "resp"

    class FakeClient:
        chat = type("Chat", (), {"completions": FakeCompletions()})()

    monkeypatch.setattr(agent, "LLM_PROVIDER", "ollama")
    monkeypatch.setattr(agent, "OLLAMA_BASE_URL", "http://203.0.113.5:11434/v1")
    agent.chat_completion(FakeClient(), [{"role": "user", "content": "cj@example.com"}])
    assert "cj@example.com" not in captured["messages"][0]["content"]


def test_home_path_and_username_generalised(monkeypatch):
    monkeypatch.setenv("USERPROFILE", r"C:\Users\someone")
    monkeypatch.setenv("USERNAME", "someone")
    text = (r"I run at C:\Users\someone\OneDrive\Desktop\pinpoint and "
            r"c:/users/SOMEONE/x.txt and D:\data\someone\y")
    out = egress.redact_text(text)
    assert "someone" not in out.lower(), out
    assert r"~\OneDrive\Desktop\pinpoint" in out


def test_audit_redacts_env_secret_values(monkeypatch):
    from pinpoint.security import audit
    monkeypatch.setenv("WEIRD_SERVICE_KEY", "plainlookingvalue99")
    entry = audit.record("x", result="output had plainlookingvalue99 in it")
    assert "plainlookingvalue99" not in json.dumps(entry)
