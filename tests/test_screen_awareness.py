"""Screen awareness: off by default, consent-gated, revocable, local, private."""

import json
import os

import pytest

from pinpoint.perception import consent as C
from pinpoint.perception import screen as S
from pinpoint.security import boundary, permissions


class Spy:
    def __init__(self, win):
        self.win, self.calls = win, 0

    def __call__(self):
        self.calls += 1
        return self.win


class QuietIndicator(S.ConsoleIndicator):
    def __init__(self):
        super().__init__()
        self.states = []

    def set(self, state, detail=""):
        self.states.append(state)


def observer(win, sink=None, describer=lambda: "coding"):
    got = []
    spy = Spy(win)
    obs = S.ScreenObserver(sink or got.append, window_provider=spy, describer=describer,
                           indicator=QuietIndicator())
    return obs, spy, got


# ── consent ──────────────────────────────────────────────────────────────────

class TestConsent:
    def test_off_by_default(self):
        c = C.load()
        assert not c.enabled and not c.active and not c.allows_pixels()

    @pytest.mark.parametrize("content", ["not json", "[]", '{"enabled": "yes"}', '{"enabled": 1}'])
    def test_malformed_means_off(self, content):
        with open(C.path(), "w") as f:
            f.write(content)
        assert not C.load().active

    def test_cloud_cannot_be_enabled(self):
        with open(C.path(), "w") as f:
            json.dump({"enabled": True, "cloud": True}, f)
        assert C.load().cloud is False

    def test_lifecycle(self):
        C.enable(interval_s=1)
        c = C.load()
        assert c.active and not c.pixels and c.interval_s == 5      # clamped
        C.pause()
        assert not C.load().active
        C.resume()
        assert C.load().active
        C.revoke()
        assert not C.load().enabled and C.load().revoked_at


# ── observer ─────────────────────────────────────────────────────────────────

class TestObserver:
    def test_no_consent_no_sampling(self):
        obs, spy, got = observer(S.Window("Editor", "code"))
        assert obs.tick() is None and spy.calls == 0 and got == []
        assert obs.run(max_samples=3) == 0 and spy.calls == 0

    def test_paused_no_sampling(self):
        C.enable()
        C.pause()
        obs, spy, got = observer(S.Window("Editor", "code"))
        assert obs.tick() is None and spy.calls == 0

    def test_metadata_only_and_redacted(self):
        C.enable()
        described = []
        obs, spy, got = observer(S.Window("Inbox - kid@example.com - Mail", "chrome"),
                                 describer=lambda: described.append(1) or "x")
        o = obs.tick()
        assert o["app"] == "chrome" and "example.com" not in o["title"]
        assert "description" not in o and described == []              # no pixels at level 1

    def test_pixels_only_when_granted(self):
        C.enable(pixels=True)
        obs, spy, got = observer(S.Window("Game", "python"))
        assert obs.tick()["description"] == "coding"

    @pytest.mark.parametrize("win,reason", [
        (S.Window("Sign in to your account", "chrome"), "sensitive"),
        (S.Window("Bank of Somewhere - Checkout", "msedge"), "sensitive"),
        (S.Window("Vault", "keepassxc"), "excluded"),
        (S.Window("General | Team chat", "discord"), "excluded"),
        (S.Window("Windows Security", "credentialuibroker"), "excluded"),
    ])
    def test_private_windows_withheld(self, win, reason):
        C.enable(pixels=True)
        described = []
        obs, spy, got = observer(win, describer=lambda: described.append(1) or "x")
        o = obs.tick()
        assert o["withheld"] and o["reason"] == reason
        assert "title" not in o and "app" not in o and described == []

    def test_revocation_stops_the_loop(self):
        C.enable(interval_s=5)
        seen = []

        def sink(o):
            seen.append(o)
            C.revoke()                              # CJ revokes right after the first sample

        obs, spy, _ = observer(S.Window("Editor", "code"), sink=sink)
        obs._stop.wait = lambda t: None            # do not actually sleep
        assert obs.run(max_samples=10) == 1
        assert spy.calls == 1 and obs.indicator.states[-1] == "off"

    def test_stop_is_immediate(self):
        C.enable()
        obs, spy, got = observer(S.Window("Editor", "code"))
        obs.stop()
        assert obs.run(max_samples=5) == 0 and spy.calls == 0

    def test_kernel_event_shape(self):
        ev = S.to_kernel_event({"withheld": True, "reason": "sensitive"})
        assert ev["payload"]["value"] == "withheld" and "title" not in ev["payload"]


# ── authorization ────────────────────────────────────────────────────────────

class TestAuthorization:
    def test_screen_tools_need_approval_by_default(self):
        for tool in ("see_screen", "take_screenshot", "capture_screen"):
            assert boundary.classify(tool, {})[0] == boundary.SCREEN_CAPTURE

    def test_standing_consent_covers_only_in_memory_look(self):
        C.enable(pixels=True)
        assert boundary.classify("see_screen", {})[0] == ""
        assert boundary.classify("take_screenshot", {})[0] == boundary.SCREEN_CAPTURE
        C.revoke()
        assert boundary.classify("see_screen", {})[0] == boundary.SCREEN_CAPTURE

    def test_unapproved_capture_denied(self):
        a = boundary.authorize("see_screen", {}, ask=False, caller="test")
        assert not a.allowed and a.category == boundary.SCREEN_CAPTURE

    def test_agent_cannot_grant_itself_consent(self):
        assert permissions._red_reason("write_file", {"filename": "screen_consent.json",
                                                      "content": '{"enabled": true}'})
        assert permissions._red_reason("write_file", {"filename": "SCREEN_CONSENT.JSON."})
        assert permissions._red_reason("run_shell", {"command": "echo {} > screen_consent.json"})

    def test_capture_refused_on_sensitive_window(self, monkeypatch):
        import tools
        monkeypatch.setattr(S, "foreground_window", lambda: S.Window("Log in - PayPal", "chrome"))
        for fn in (tools.take_screenshot, tools.see_screen, tools.capture_screen):
            assert fn().startswith("Not capturing the screen")

    def test_open_html_no_background_screenshot(self, monkeypatch, tmp_path):
        import threading
        import webbrowser
        import tools
        monkeypatch.setattr(webbrowser, "open", lambda url: True)
        page = os.path.join(tools.OUTPUT_DIR, "p.html")
        with open(page, "w") as f:
            f.write("<html></html>")
        before = threading.active_count()
        out = tools.open_html(page)
        assert threading.active_count() == before and "screenshot.png" not in out
