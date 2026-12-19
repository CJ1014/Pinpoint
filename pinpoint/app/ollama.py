"""Minimal Ollama client (standard library only, local endpoints only).

Only loopback addresses are accepted, so this module can never send a
conversation off the machine, whatever OLLAMA_BASE_URL says.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Dict, Iterator, List, Optional
from urllib.parse import urlparse

from pinpoint.privacy.egress import is_local

DEFAULT_URL = "http://127.0.0.1:11434"


class OllamaError(Exception):
    """Ollama is unreachable or returned an error. The message is safe to show the user."""


def base_url() -> str:
    """The Ollama server address. Accepts OLLAMA_HOST / OLLAMA_BASE_URL but only on loopback."""
    raw = os.environ.get("PINPOINT_OLLAMA_URL") or os.environ.get("OLLAMA_BASE_URL") or ""
    raw = raw.strip().rstrip("/")
    if raw.endswith("/v1"):                       # the legacy app uses the OpenAI-style path
        raw = raw[:-3]
    if not raw:
        return DEFAULT_URL
    if "://" not in raw:
        raw = "http://" + raw
    if not is_local(raw) or urlparse(raw).hostname == "0.0.0.0":
        raise OllamaError(f"Refusing a non-local Ollama address ({urlparse(raw).hostname}). "
                          "PinPoint only talks to a model on this computer.")
    return raw


def _request(path: str, body: Optional[dict] = None, timeout: float = 10.0, method: Optional[str] = None):
    url = base_url() + path
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method or ("POST" if data is not None else "GET"),
                                 headers={"Content-Type": "application/json"})
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode("utf-8", "replace")).get("error", "")
        except Exception:
            msg = ""
        raise OllamaError(msg or f"Ollama returned HTTP {e.code}") from None
    except (urllib.error.URLError, ConnectionError, TimeoutError, OSError) as e:
        raise OllamaError("Ollama isn't running. Start the Ollama app, then try again.") from e


def _json(path: str, body: Optional[dict] = None, timeout: float = 10.0) -> dict:
    with _request(path, body, timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def version() -> str:
    return _json("/api/version", timeout=3.0).get("version", "")


def installed_models() -> List[dict]:
    """Installed models: name, size (bytes), parameter_size, family, capabilities."""
    out = []
    for m in _json("/api/tags", timeout=5.0).get("models", []):
        d = m.get("details") or {}
        out.append({
            "name": m.get("name", ""),
            "size": int(m.get("size") or 0),
            "parameter_size": d.get("parameter_size", ""),
            "family": d.get("family", ""),
            "quantization": d.get("quantization_level", ""),
            "capabilities": m.get("capabilities") or [],
        })
    return out


def loaded_models() -> List[dict]:
    """Models currently in memory, with how much of each is on the GPU."""
    out = []
    for m in _json("/api/ps", timeout=5.0).get("models", []):
        size = int(m.get("size") or 0)
        vram = int(m.get("size_vram") or 0)
        out.append({"name": m.get("name", ""), "size": size, "size_vram": vram,
                    "gpu_fraction": round(vram / size, 3) if size else 0.0,
                    "context_length": m.get("context_length")})
    return out


def load(model: str, options: dict, keep_alive: str = "30m", timeout: float = 600.0) -> float:
    """Loads a model into memory (no text generated). Returns seconds taken."""
    t0 = time.monotonic()
    _json("/api/generate", {"model": model, "prompt": "", "keep_alive": keep_alive, "options": options},
          timeout=timeout)
    return time.monotonic() - t0


def unload(model: str) -> None:
    """Frees the model's GPU and RAM straight away."""
    _json("/api/generate", {"model": model, "prompt": "", "keep_alive": 0}, timeout=30.0)


class ChatStream:
    """One streaming reply. Iterate for text pieces; call close() to stop generating."""

    def __init__(self, model: str, messages: List[Dict[str, str]], options: dict,
                 keep_alive: str = "30m", timeout: float = 600.0):
        self.model = model
        self.stats: dict = {}
        self._resp = _request("/api/chat", {"model": model, "messages": messages, "stream": True,
                                            "options": options, "keep_alive": keep_alive}, timeout=timeout)

    def __iter__(self) -> Iterator[str]:
        try:
            for raw in self._resp:
                line = raw.strip()
                if not line:
                    continue
                ev = json.loads(line)
                if ev.get("error"):
                    raise OllamaError(str(ev["error"]))
                piece = (ev.get("message") or {}).get("content", "")
                if piece:
                    yield piece
                if ev.get("done"):
                    self.stats = {k: ev.get(k) for k in ("total_duration", "load_duration", "prompt_eval_count",
                                                          "prompt_eval_duration", "eval_count", "eval_duration",
                                                          "done_reason")}
                    return
        finally:
            self.close()

    def close(self) -> None:
        try:
            self._resp.close()                     # closing the connection makes Ollama stop generating
        except Exception:
            pass
