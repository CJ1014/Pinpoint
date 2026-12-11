"""Opt-in, local screen awareness (prototype).

What it observes, at most once per ``interval_s``, only while consent is
active:

  level 1 (default when enabled): the foreground app's name and its window
          title, with emails, phone numbers, credentials and the home path
          redacted. No pixels at all.
  level 2 (pixels=True): additionally, a *local* vision model (Ollama on
          localhost) may describe the screen. The image exists only in memory
          for that call and is then discarded; it is never written to disk and
          never sent off the machine.

What it never observes: windows whose title looks like a password, sign-in,
payment or private-browsing screen, password managers and OS security
prompts, and (by default) messaging and video-call apps, whose titles carry
other people's names and messages. For those it records only that something
was withheld, not what.

Revocation: consent is re-read before every sample, so stop/pause takes effect
before the next sample, and ``stop()`` ends the loop immediately. After
revocation the loop exits: there is no background capture.

Indicator: ``ConsoleIndicator`` (always) and ``TkIndicator`` (a small
always-on-top window with Pause and Stop buttons) show when awareness is on.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

from pinpoint.perception import consent as C


@dataclass
class Window:
    title: str
    app: str            # executable name without extension, lower-case


def foreground_window() -> Optional[Window]:
    """The focused window's title and process (Windows). Elsewhere: None."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None
        n = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        app = ""
        h = kernel32.OpenProcess(0x1000, False, pid.value)   # QUERY_LIMITED_INFORMATION
        if h:
            try:
                size = wintypes.DWORD(1024)
                pbuf = ctypes.create_unicode_buffer(1024)
                if kernel32.QueryFullProcessImageNameW(h, 0, pbuf, ctypes.byref(size)):
                    app = os.path.splitext(os.path.basename(pbuf.value))[0].lower()
            finally:
                kernel32.CloseHandle(h)
        return Window(buf.value, app)
    except Exception:
        return None


def classify(win: Window, consent: C.Consent) -> str:
    """'ok', 'excluded' (app list) or 'sensitive' (title keywords)."""
    app = (win.app or "").lower()
    if any(app == a or app.startswith(a) for a in consent.exclude_apps):
        return "excluded"
    title = (win.title or "").lower()
    if any(k in title for k in consent.sensitive_keywords):
        return "sensitive"
    return "ok"


def sensitive_foreground(provider: Optional[Callable[[], Optional[Window]]] = None) -> Optional[str]:
    """Reason not to capture right now, or None. Used by every capture path."""
    win = (provider or foreground_window)()
    if win is None:
        return None
    kind = classify(win, C.load())
    if kind != "ok":
        return f"a {'protected' if kind == 'excluded' else 'sign-in, password or payment'} window is in front"
    return None


def _redact(title: str) -> str:
    try:
        from pinpoint.privacy.egress import redact_text
        return redact_text(title)[:200]
    except Exception:
        return ""


def local_describe() -> str:
    """Level 2: describe the screen with a LOCAL vision model. In memory only."""
    import base64
    import io
    import urllib.request
    from PIL import ImageGrab
    img = ImageGrab.grab()
    img.thumbnail((1280, 720))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    del img
    b64 = base64.b64encode(buf.getvalue()).decode()
    buf.close()
    body = json.dumps({"model": os.environ.get("PINPOINT_VISION_MODEL", "qwen3-vl:8b"),
                       "stream": False,
                       "messages": [{"role": "user", "images": [b64], "content":
                                     "In one sentence, what is the person doing? Do not read out "
                                     "names, messages, numbers or anything private."}]}).encode()
    req = urllib.request.Request("http://127.0.0.1:11434/api/chat", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return _redact(json.load(r).get("message", {}).get("content", ""))


class ConsoleIndicator:
    def __init__(self, stream=None):
        self.stream = stream or sys.stdout
        self.state = "off"

    def set(self, state: str, detail: str = "") -> None:
        if state == self.state:
            return
        self.state = state
        banner = {"on": "[SCREEN AWARENESS ON] PinPoint is noting window titles",
                  "pixels": "[SCREEN AWARENESS ON] window titles + local screen descriptions",
                  "paused": "[SCREEN AWARENESS PAUSED]",
                  "off": "[SCREEN AWARENESS OFF]"}.get(state, state)
        print(f"{banner} {detail}  (stop: python scripts/pinpoint_screen.py revoke)",
              file=self.stream, flush=True)
        try:
            from pinpoint import jsonstore, paths
            jsonstore.write_json(paths.output_dir("screen_indicator.json"),
                                 {"state": state, "since": time.time()})
        except Exception:
            pass


class TkIndicator(ConsoleIndicator):
    """A small always-on-top window with Pause and Stop. The buttons are the
    human's controls: they write the consent file directly."""

    def __init__(self):
        super().__init__()
        import tkinter as tk
        self.root = tk.Tk()
        self.root.title("PinPoint screen awareness")
        self.root.attributes("-topmost", True)
        self.label = tk.Label(self.root, text="●  PinPoint can see window titles", fg="red",
                              font=("Segoe UI", 10, "bold"))
        self.label.pack(padx=8, pady=4)
        row = tk.Frame(self.root)
        row.pack(pady=4)
        self.pause_btn = tk.Button(row, text="Pause", command=self._toggle)
        self.pause_btn.pack(side="left", padx=4)
        tk.Button(row, text="Stop", command=self._stop).pack(side="left", padx=4)
        self.stop_event = threading.Event()

    def _toggle(self):
        c = C.load()
        (C.resume if c.paused else C.pause)(by="human-indicator")

    def _stop(self):
        C.revoke(by="human-indicator")
        self.stop_event.set()
        self.root.after(100, self.root.destroy)

    def set(self, state: str, detail: str = "") -> None:
        super().set(state, detail)
        try:
            text = {"on": "●  PinPoint can see window titles",
                    "pixels": "●  PinPoint can see window titles + screen (local)",
                    "paused": "‖  Screen awareness paused", "off": "○  Screen awareness off"}[state]
            self.root.after(0, lambda: self.label.config(text=text))
            self.root.after(0, lambda: self.pause_btn.config(
                text="Resume" if state == "paused" else "Pause"))
        except Exception:
            pass


class ScreenObserver:
    def __init__(self, sink: Callable[[dict], None], *,
                 window_provider: Callable[[], Optional[Window]] = foreground_window,
                 describer: Optional[Callable[[], str]] = None,
                 indicator: Optional[ConsoleIndicator] = None,
                 clock: Callable[[], float] = time.time):
        self.sink = sink
        self.provider = window_provider
        self.describer = describer if describer is not None else local_describe
        self.indicator = indicator or ConsoleIndicator()
        self.clock = clock
        self._stop = threading.Event()
        self.samples = 0

    def stop(self) -> None:
        self._stop.set()

    def tick(self) -> Optional[dict]:
        c = C.load()                          # re-read every time: revocation wins
        if not c.active:
            self.indicator.set("paused" if c.enabled else "off")
            return None
        self.indicator.set("pixels" if c.pixels else "on")
        win = self.provider()
        if win is None:
            return None
        kind = classify(win, c)
        obs = {"ts": self.clock(), "withheld": kind != "ok"}
        if kind == "ok":
            obs.update({"app": win.app, "title": _redact(win.title)})
            if c.allows_pixels():
                try:
                    obs["description"] = self.describer()
                except Exception as e:
                    obs["description_error"] = type(e).__name__
        else:
            obs["reason"] = kind               # what kind, never which window
        self.samples += 1
        self.sink(obs)
        return obs

    def run(self, max_samples: Optional[int] = None) -> int:
        while not self._stop.is_set():
            c = C.load()
            if not c.enabled:                  # revoked: leave, do not keep watching
                self.indicator.set("off")
                break
            self.tick()
            if max_samples is not None and self.samples >= max_samples:
                break
            self._stop.wait(c.interval_s)
        return self.samples


def to_kernel_event(obs: dict) -> dict:
    """Shape an observation as a kernel event line (pinpoint.kernel shadow --events)."""
    value = "withheld" if obs.get("withheld") else obs.get("app", "")
    return {"type": "perception.screen", "source": "screen-awareness",
            "payload": {"subject": "screen", "predicate": "foreground_app", "value": value,
                        **({"title": obs["title"]} if obs.get("title") else {})}}
