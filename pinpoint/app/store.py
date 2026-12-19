"""Conversation history and settings, saved as plain JSON under PINPOINT_HOME/app_data.

Nothing from the legacy app (memory.json, the knowledge file, inner state, session
goals) is read here, so old session goals can't leak into a conversation. The only
standing context is the "About me" note, which CJ writes and can see.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from typing import Dict, List, Optional

from pinpoint.paths import home

_LOCK = threading.Lock()
_ID = re.compile(r"^[a-f0-9]{32}$")

DEFAULT_SETTINGS = {
    "model": "",                 # chosen model; empty = pick automatically
    "about_me": "",              # CJ's own note, added to the system prompt
    "unload_on_exit": True,      # free GPU memory when PinPoint closes
    "speak_replies": False,      # read replies aloud (browser voice)
}


def data_dir() -> str:
    d = os.path.join(home(), "app_data")
    os.makedirs(os.path.join(d, "conversations"), exist_ok=True)
    return d


def _write_json(path: str, obj) -> None:
    tmp = f"{path}.{uuid.uuid4().hex}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)                       # atomic: a crash never leaves half a file


def _read_json(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


# ── settings ──────────────────────────────────────────────────────────────────
def load_settings() -> dict:
    s = _read_json(os.path.join(data_dir(), "settings.json"), {})
    return {**DEFAULT_SETTINGS, **{k: v for k, v in s.items() if k in DEFAULT_SETTINGS}}


def save_settings(changes: dict) -> dict:
    with _LOCK:
        s = load_settings()
        for k, v in changes.items():
            if k not in DEFAULT_SETTINGS:
                continue
            if isinstance(DEFAULT_SETTINGS[k], bool):
                v = bool(v)
            elif isinstance(DEFAULT_SETTINGS[k], str):
                v = str(v)[:4000]
            s[k] = v
        _write_json(os.path.join(data_dir(), "settings.json"), s)
        return s


# ── conversations ─────────────────────────────────────────────────────────────
def _path(cid: str) -> str:
    if not _ID.match(cid or ""):
        raise KeyError("bad conversation id")
    return os.path.join(data_dir(), "conversations", cid + ".json")


def new_conversation() -> dict:
    now = time.time()
    c = {"id": uuid.uuid4().hex, "title": "New chat", "created": now, "updated": now, "messages": []}
    with _LOCK:
        _write_json(_path(c["id"]), c)
    return c


def get(cid: str) -> dict:
    c = _read_json(_path(cid), None)
    if c is None:
        raise KeyError("no such conversation")
    return c


def list_conversations() -> List[dict]:
    out = []
    folder = os.path.join(data_dir(), "conversations")
    for name in os.listdir(folder):
        if name.endswith(".json") and _ID.match(name[:-5]):
            c = _read_json(os.path.join(folder, name), None)
            if c:
                out.append({"id": c["id"], "title": c.get("title", ""), "updated": c.get("updated", 0),
                            "count": len(c.get("messages", []))})
    return sorted(out, key=lambda c: -c["updated"])


def delete(cid: str) -> None:
    with _LOCK:
        try:
            os.remove(_path(cid))
        except FileNotFoundError:
            pass


def append(cid: str, role: str, content: str, meta: Optional[Dict] = None) -> dict:
    with _LOCK:
        c = get(cid)
        msg = {"role": role, "content": content, "time": time.time()}
        if meta:
            msg["meta"] = meta
        c["messages"].append(msg)
        c["updated"] = msg["time"]
        if c.get("title") in ("", "New chat") and role == "user":
            t = " ".join(content.split())
            c["title"] = (t[:48] + "…") if len(t) > 48 else t
        _write_json(_path(cid), c)
        return c
