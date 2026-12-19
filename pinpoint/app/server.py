"""Local web server for the chat app.

Security:
- Binds to 127.0.0.1 only; nothing on the network can connect.
- Every API call needs a random token generated at start-up and embedded in the page, and
  the Host and Origin headers must be this server. Other websites open in the browser
  therefore can't drive PinPoint (no cross-site requests, no DNS rebinding).
- The page is served with a strict Content-Security-Policy, and model output is inserted
  as text, never as HTML.
- The only outbound connection is to the local Ollama server (see ollama.py).
"""

from __future__ import annotations

import json
import mimetypes
import os
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional
from urllib.parse import urlparse

from pinpoint.app import conversation as conv
from pinpoint.app import hardware, ollama, store, workspace

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
MAX_BODY = 256 * 1024
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
       "connect-src 'self'; media-src 'self'; frame-src 'self'; object-src 'none'; base-uri 'none'; "
       "frame-ancestors 'none'; form-action 'none'")


def code_version() -> str:
    """Short commit id and date of the running code, so it's obvious when a computer is behind."""
    import subprocess
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    try:
        out = subprocess.run(["git", "log", "-1", "--format=%h %cs"], cwd=root, capture_output=True,
                             text=True, timeout=4)
        return out.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


# Previews run model-written HTML. They are served with their own CSP *sandbox* (an opaque
# origin: no access to this app, its token or its cookies, even if opened in a tab) and with
# every network fetch blocked, so a preview can draw, animate and play sound but can't
# reach the internet, this app's API or the computer's files.
PREVIEW_CSP = ("sandbox allow-scripts allow-pointer-lock; default-src 'none'; "
               "script-src 'unsafe-inline' 'unsafe-eval'; style-src 'unsafe-inline'; "
               "img-src data: blob:; media-src data: blob:; font-src data:; connect-src 'none'; "
               "worker-src blob:; form-action 'none'; base-uri 'none'")
MAX_PREVIEW = 512 * 1024
MAX_PREVIEWS = 30


def save_build(html: str, name: str) -> str:
    """Writes a build to output/builds/ (only when CJ presses Save). Returns the file path."""
    import re
    from pinpoint.paths import output_dir
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "build").lower()).strip("-")[:40] or "build"
    path = output_dir("builds", f"{slug}-{time.strftime('%Y%m%d-%H%M%S')}.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    return path


class AppState:
    def __init__(self):
        self.token = secrets.token_urlsafe(32)
        self.vram_gb = hardware.DEFAULT_VRAM_GB
        self.gpu_found = None          # None until checked
        self.ram_gb = hardware.ram_gb()
        self.lock = threading.Lock()
        self.model_state = {"model": "", "state": "idle", "error": "", "load_seconds": None}
        self.models_cache: list = []
        self.shutdown_cb = None
        self.version = "unknown"
        self.previews: dict = {}

    # ── models ────────────────────────────────────────────────────────────
    def refresh_models(self) -> list:
        self.models_cache = hardware.annotate(ollama.installed_models(), self.vram_gb, self.ram_gb)
        return self.models_cache

    def current_model(self) -> str:
        chosen = store.load_settings().get("model", "")
        names = {m["name"]: m for m in self.models_cache}
        if chosen in names and names[chosen]["fit"] != "too_big":
            return chosen
        return hardware.pick_default(self.models_cache) or ""

    def warm(self, model: str) -> None:
        """Loads the model in the background so the first reply doesn't wait for it."""
        if not model:
            return
        with self.lock:
            if self.model_state["model"] == model and self.model_state["state"] in ("loading", "ready"):
                return
            self.model_state = {"model": model, "state": "loading", "error": "", "load_seconds": None}

        def run():
            try:
                secs = ollama.load(model, conv.model_options())
                with self.lock:
                    if self.model_state["model"] == model:
                        self.model_state.update(state="ready", load_seconds=round(secs, 1))
            except ollama.OllamaError as e:
                with self.lock:
                    if self.model_state["model"] == model:
                        self.model_state.update(state="error", error=str(e))
        threading.Thread(target=run, daemon=True, name="warm-model").start()

    def status(self) -> dict:
        out = {"vram_gb": self.vram_gb, "ram_gb": self.ram_gb, "gpu_found": self.gpu_found,
               "version": self.version}
        try:
            out["ollama"] = {"running": True, "version": ollama.version()}
            models = self.refresh_models()
            out["models"] = models
            out["selected"] = self.current_model()
            out["loaded"] = ollama.loaded_models()
        except ollama.OllamaError as e:
            out["ollama"] = {"running": False, "error": str(e)}
            out["models"], out["selected"], out["loaded"] = [], "", []
        with self.lock:
            ms = dict(self.model_state)
        if ms["model"] and ms["model"] != out["selected"]:
            ms = {"model": out["selected"], "state": "idle", "error": "", "load_seconds": None}
        loaded = {m["name"]: m for m in out["loaded"]}
        if out["selected"] in loaded and ms["state"] in ("idle", "error"):
            ms["state"] = "ready"
        if out["selected"] in loaded and self.gpu_found:
            ms["gpu_fraction"] = loaded[out["selected"]]["gpu_fraction"]
        out["model_state"] = ms
        # Ollama may have started after PinPoint: preload the model the first time we see it.
        if out["ollama"]["running"] and out["selected"] and out["selected"] not in loaded:
            with self.lock:
                never_tried = self.model_state["model"] != out["selected"]
            if never_tried:
                self.warm(out["selected"])
                out["model_state"] = {"model": out["selected"], "state": "loading", "error": "", "load_seconds": None}
        return out


def make_handler(app: AppState, port_ref: list):
    class Handler(BaseHTTPRequestHandler):
        server_version = "PinPoint"
        sys_version = ""

        def log_message(self, fmt, *args):      # keep the console quiet
            pass

        # ── helpers ──────────────────────────────────────────────────────
        def _allowed_host(self) -> bool:
            host = (self.headers.get("Host") or "").lower()
            return host in (f"127.0.0.1:{port_ref[0]}", f"localhost:{port_ref[0]}")

        def _same_origin(self) -> bool:
            origin = self.headers.get("Origin")
            if origin is None:
                return True
            o = urlparse(origin)
            return o.scheme == "http" and o.hostname in ("127.0.0.1", "localhost") and o.port == port_ref[0]

        def _authorised(self) -> bool:
            sent = self.headers.get("X-PinPoint-Token", "")
            return self._allowed_host() and self._same_origin() and secrets.compare_digest(sent, app.token)

        def _send(self, code: int, body: bytes, ctype: str, extra: Optional[dict] = None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj) -> None:
            self._send(code, json.dumps(obj).encode("utf-8"), "application/json; charset=utf-8")

        def _body(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                raise ValueError("request too large")
            raw = self.rfile.read(n) if n else b"{}"
            obj = json.loads(raw.decode("utf-8") or "{}")
            if not isinstance(obj, dict):
                raise ValueError("expected a JSON object")
            return obj

        # ── routes ───────────────────────────────────────────────────────
        def do_GET(self):
            if not self._allowed_host():
                return self._send(421, b"wrong host", "text/plain")
            path = urlparse(self.path).path
            if path in ("/", "/index.html"):
                with open(os.path.join(STATIC, "index.html"), encoding="utf-8") as f:
                    html = f.read().replace("__PINPOINT_TOKEN__", app.token)
                return self._send(200, html.encode("utf-8"), "text/html; charset=utf-8",
                                  {"Content-Security-Policy": CSP, "X-Frame-Options": "DENY"})
            if path.startswith("/preview/"):
                html = app.previews.get(path.rsplit("/", 1)[-1])
                if html is None:
                    return self._send(404, b"preview expired", "text/plain")
                return self._send(200, html.encode("utf-8"), "text/html; charset=utf-8",
                                  {"Content-Security-Policy": PREVIEW_CSP})
            if path.startswith("/static/"):
                name = os.path.basename(path)
                full = os.path.join(STATIC, name)
                if name and name != "index.html" and os.path.isfile(full):
                    with open(full, "rb") as f:
                        data = f.read()
                    ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
                    if ctype.startswith("text/") or ctype.endswith("javascript"):
                        ctype += "; charset=utf-8"
                    return self._send(200, data, ctype)
                return self._send(404, b"not found", "text/plain")
            if not path.startswith("/api/"):
                return self._send(404, b"not found", "text/plain")
            if not self._authorised():
                return self._json(403, {"error": "forbidden"})
            try:
                if path == "/api/status":
                    return self._json(200, app.status())
                if path == "/api/settings":
                    return self._json(200, store.load_settings())
                if path == "/api/conversations":
                    return self._json(200, store.list_conversations())
                if path.startswith("/api/conversations/"):
                    return self._json(200, store.get(path.rsplit("/", 1)[-1]))
                if path == "/api/workspace":
                    return self._json(200, {"files": workspace.list_files(), "sandbox": workspace.sandbox_status()})
                if path == "/api/workspace/file":
                    from urllib.parse import parse_qs
                    rel = (parse_qs(urlparse(self.path).query).get("path") or [""])[0]
                    return self._json(200, {"path": rel, "content": workspace.read(rel)})
            except workspace.WorkspaceError as e:
                return self._json(400, {"error": str(e)})
            except KeyError:
                return self._json(404, {"error": "not found"})
            return self._json(404, {"error": "not found"})

        def do_DELETE(self):
            if not self._authorised():
                return self._json(403, {"error": "forbidden"})
            path = urlparse(self.path).path
            if path.startswith("/api/conversations/"):
                try:
                    store.delete(path.rsplit("/", 1)[-1])
                except KeyError:
                    return self._json(404, {"error": "not found"})
                return self._json(200, {"ok": True})
            return self._json(404, {"error": "not found"})

        def do_POST(self):
            if not self._authorised():
                return self._json(403, {"error": "forbidden"})
            path = urlparse(self.path).path
            try:
                body = self._body()
            except (ValueError, json.JSONDecodeError) as e:
                return self._json(400, {"error": str(e)})
            try:
                if path == "/api/conversations":
                    return self._json(200, store.new_conversation())
                if path == "/api/settings":
                    s = store.save_settings(body)
                    if "model" in body:
                        app.refresh_models() if not app.models_cache else None
                        app.warm(app.current_model())
                    return self._json(200, s)
                if path == "/api/warm":
                    app.refresh_models()
                    app.warm(app.current_model())
                    return self._json(200, {"ok": True})
                if path == "/api/preview":
                    html = str(body.get("html", ""))
                    if not html.strip() or len(html) > MAX_PREVIEW:
                        return self._json(400, {"error": "nothing to preview, or too large"})
                    pid = secrets.token_urlsafe(16)
                    app.previews[pid] = html
                    while len(app.previews) > MAX_PREVIEWS:
                        app.previews.pop(next(iter(app.previews)))
                    return self._json(200, {"id": pid, "url": f"/preview/{pid}"})
                if path == "/api/save":
                    html = str(body.get("html", ""))
                    if not html.strip() or len(html) > MAX_PREVIEW:
                        return self._json(400, {"error": "nothing to save, or too large"})
                    return self._json(200, {"path": save_build(html, str(body.get("name", "")))})
                if path == "/api/workspace/write":
                    return self._json(200, workspace.write(str(body.get("path", "")), str(body.get("content", ""))))
                if path == "/api/workspace/delete":
                    workspace.delete(str(body.get("path", "")))
                    return self._json(200, {"ok": True})
                if path == "/api/run":
                    return self._json(200, workspace.run_python(str(body.get("code", "")),
                                                                str(body.get("filename", "") or "main.py")))
                if path == "/api/unload":
                    m = app.current_model()
                    if m:
                        ollama.unload(m)
                    with app.lock:
                        app.model_state = {"model": m, "state": "idle", "error": "", "load_seconds": None}
                    return self._json(200, {"ok": True})
                if path == "/api/quit":
                    self._json(200, {"ok": True})
                    if app.shutdown_cb:
                        threading.Thread(target=app.shutdown_cb, daemon=True).start()
                    return None
                if path == "/api/chat":
                    return self._chat(body)
            except ollama.OllamaError as e:
                return self._json(503, {"error": str(e)})
            except workspace.WorkspaceError as e:
                return self._json(400, {"error": str(e)})
            except KeyError:
                return self._json(404, {"error": "not found"})
            return self._json(404, {"error": "not found"})

        # ── streaming chat ───────────────────────────────────────────────
        def _chat(self, body: dict):
            cid = str(body.get("conversation_id", ""))
            text = str(body.get("message", "")).strip()
            if not text:
                return self._json(400, {"error": "empty message"})
            if len(text) > 20000:
                return self._json(400, {"error": "message too long"})
            convo = store.get(cid)                       # KeyError -> 404
            if not app.models_cache:
                app.refresh_models()
            model = app.current_model()
            if not model:
                return self._json(503, {"error": "No suitable model is installed. In PowerShell run: "
                                                 "ollama pull llama3.1:8b"})
            settings = store.load_settings()
            convo = store.append(cid, "user", text)
            try:
                files = [f["path"] for f in workspace.list_files()]
            except Exception:
                files = []
            messages = conv.build_messages(conv.system_prompt(settings.get("about_me", ""), files=files),
                                           convo["messages"])

            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()

            def emit(obj) -> bool:
                try:
                    self.wfile.write((json.dumps(obj) + "\n").encode("utf-8"))
                    self.wfile.flush()
                    return True
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                    return False

            t0 = time.monotonic()
            first = None
            reply = ""
            stopped = False
            stream = None
            with app.lock:
                app.model_state.update(model=model, state="ready" if app.model_state.get("state") == "ready"
                                       and app.model_state.get("model") == model else "loading")
            emit({"type": "start", "model": model, "title": convo.get("title", "")})
            try:
                stream = ollama.ChatStream(model, messages, conv.model_options())
                for piece in stream:
                    if first is None:
                        first = time.monotonic() - t0
                        with app.lock:
                            app.model_state.update(model=model, state="ready", error="")
                    reply += piece
                    if not emit({"type": "token", "text": piece}):
                        stopped = True               # the page went away or Stop was pressed
                        stream.close()
                        break
            except ollama.OllamaError as e:
                with app.lock:
                    app.model_state.update(model=model, state="error", error=str(e))
                if reply:
                    store.append(cid, "assistant", reply, {"model": model, "stopped": True, "error": str(e)})
                emit({"type": "error", "message": str(e)})
                return None
            total = time.monotonic() - t0
            st = (stream.stats if stream else {}) or {}
            ev_n, ev_ns = st.get("eval_count") or 0, st.get("eval_duration") or 0
            meta = {"model": model, "first_token_s": round(first, 2) if first is not None else None,
                    "total_s": round(total, 2), "tokens": ev_n,
                    "tokens_per_s": round(ev_n / (ev_ns / 1e9), 1) if ev_ns else None,
                    "prompt_tokens": st.get("prompt_eval_count"), "stopped": stopped}
            if reply.strip():
                store.append(cid, "assistant", reply, meta)
            elif not stopped:
                emit({"type": "error", "message": "The model returned an empty reply. Try again, or pick another model."})
                return None
            emit({"type": "done", "meta": meta})
            return None

    return Handler


def serve(port: int = 8765, open_browser: bool = True, ready_cb=None) -> None:
    app = AppState()
    port_ref = [port]
    httpd = None
    for p in range(port, port + 20):
        try:
            httpd = ThreadingHTTPServer(("127.0.0.1", p), make_handler(app, port_ref))
            port_ref[0] = p
            break
        except OSError:
            continue
    if httpd is None:
        raise SystemExit("PinPoint couldn't find a free local port (8765-8784).")
    httpd.daemon_threads = True
    url = f"http://127.0.0.1:{port_ref[0]}/"
    app.shutdown_cb = httpd.shutdown

    def startup():
        app.version = code_version()
        app.vram_gb, app.gpu_found = hardware.detect_gpu()
        try:
            app.refresh_models()
            app.warm(app.current_model())
        except ollama.OllamaError:
            pass                                    # the page shows "Ollama isn't running"
    threading.Thread(target=startup, daemon=True, name="startup").start()

    print(f"\n  PinPoint is running at {url}")
    print("  Close it with the Quit button on the page, or press Ctrl+C here.\n", flush=True)
    if open_browser:
        try:
            import webbrowser
            webbrowser.open(url)
        except Exception:
            pass
    if ready_cb:
        ready_cb(url, app, httpd)
    import signal
    if hasattr(signal, "SIGBREAK"):              # Windows: Ctrl+Break / closing the console window
        try:
            signal.signal(signal.SIGBREAK, lambda *_: threading.Thread(target=httpd.shutdown, daemon=True).start())
        except (ValueError, OSError):
            pass
    try:
        httpd.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        if store.load_settings().get("unload_on_exit", True):
            try:
                m = app.model_state.get("model") or app.current_model()
                if m:
                    ollama.unload(m)
                    print(f"  Freed GPU memory ({m}).")
            except Exception:
                pass
        print("  PinPoint closed.", flush=True)
