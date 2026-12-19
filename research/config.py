"""Versioned experiment configs and their hashes."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
import sys
from typing import Any, Dict

HERE = os.path.dirname(os.path.abspath(__file__))


def load(path_or_name: str) -> Dict[str, Any]:
    path = path_or_name
    if not os.path.exists(path):
        path = os.path.join(HERE, "configs", path_or_name)
        if not path.endswith(".json"):
            path += ".json"
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    for key in ("name", "version"):
        if key not in cfg:
            raise ValueError(f"config {path} has no {key!r}")
    return cfg


def config_hash(cfg: Dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:16]


def git_commit() -> str:
    try:
        root = os.path.dirname(HERE)
        out = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"], capture_output=True,
                             text=True, timeout=10).stdout.strip()
        dirty = subprocess.run(["git", "-C", root, "status", "--porcelain"], capture_output=True,
                               text=True, timeout=10).stdout.strip()
        return out + ("-dirty" if dirty else "") if out else "unknown"
    except Exception:
        return "unknown"


def provenance(cfg: Dict[str, Any]) -> Dict[str, Any]:
    return {"config_name": cfg["name"], "config_version": cfg["version"],
            "config_hash": config_hash(cfg), "git_commit": git_commit(),
            "python": sys.version.split()[0], "platform": platform.platform(),
            "machine": platform.machine()}
