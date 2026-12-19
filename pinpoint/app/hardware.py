"""Which installed models this computer can run well.

Rule of thumb for a quantised model in Ollama: the weights file, plus the context
cache (about 1 GB at 8K context for an 8B model), plus a compute buffer, plus what
Windows itself keeps on the GPU. If that fits in video memory the model runs fully on
the GPU and replies quickly. If not, Ollama puts the remainder in system RAM and
runs that part on the CPU, which is several times slower, and very large models make
the whole computer swap.

The live truth is what Ollama reports once a model is loaded (``gpu_fraction``);
the app shows both.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from typing import List, Optional

GB = 1024 ** 3
# Default hardware: RTX 5060 Laptop GPU (8 GB) and 32 GB RAM. Overridable, and
# replaced by nvidia-smi's figure when it can be read.
DEFAULT_VRAM_GB = 8.0
DEFAULT_RAM_GB = 32.0
GPU_HEADROOM_GB = 2.2        # context cache + compute buffer + what Windows keeps on the GPU

# General conversation models first; coding, vision and uncensored variants are not defaults.
PREFERRED = ("llama3.1", "qwen3", "gemma3", "qwen2.5", "llama3.2", "mistral", "phi4", "gemma2")
NOT_DEFAULT = ("coder", "uncensored", "embed", "-vl", "vision", "llava")


def detect_gpu() -> tuple:
    """(video memory in GB, whether an NVIDIA GPU was actually found).

    Ollama's own "size_vram" figure isn't proof of a GPU: on a machine without one it
    still reports the model's memory there, so the app only says "on GPU" when
    nvidia-smi confirms a GPU exists."""
    env = os.environ.get("PINPOINT_VRAM_GB")
    if env:
        try:
            return float(env), True
        except ValueError:
            pass
    exe = shutil.which("nvidia-smi")
    if exe:
        try:
            out = subprocess.run([exe, "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
                                 capture_output=True, text=True, timeout=4)
            vals = [float(x) for x in out.stdout.split() if x.replace(".", "", 1).isdigit()]
            if vals:
                return round(max(vals) / 1024, 1), True
        except Exception:
            pass
    return DEFAULT_VRAM_GB, False


def ram_gb() -> float:
    env = os.environ.get("PINPOINT_RAM_GB")
    try:
        return float(env) if env else DEFAULT_RAM_GB
    except ValueError:
        return DEFAULT_RAM_GB


def classify(size_bytes: int, vram_gb: float, ram: float) -> dict:
    """fit: 'gpu' (runs fully on the GPU), 'partial' (runs, slower) or 'too_big' (not offered)."""
    size_gb = size_bytes / GB
    if size_gb + GPU_HEADROOM_GB <= vram_gb:
        return {"fit": "gpu", "note": "Fits on your GPU: fast"}
    if size_gb <= vram_gb * 1.6 and size_gb <= ram * 0.4:
        return {"fit": "partial", "note": "Part runs on the CPU: works, but slower"}
    return {"fit": "too_big", "note": f"Too big for this computer ({size_gb:.0f} GB): would make it lag"}


def is_chat_model(m: dict) -> bool:
    caps = m.get("capabilities") or []
    name = m.get("name", "").lower()
    return ("completion" in caps if caps else True) and "embed" not in name


def annotate(models: List[dict], vram_gb: float, ram: float) -> List[dict]:
    out = []
    for m in models:
        if not is_chat_model(m):
            continue
        out.append({**m, **classify(m.get("size", 0), vram_gb, ram)})
    rank = {"gpu": 0, "partial": 1, "too_big": 2}
    return sorted(out, key=lambda m: (rank[m["fit"]], m["name"]))


def pick_default(models: List[dict]) -> Optional[str]:
    """Best conversational model that fits on the GPU; otherwise the smallest that runs."""
    fits = [m for m in models if m["fit"] == "gpu"]
    general = [m for m in fits if not any(t in m["name"].lower() for t in NOT_DEFAULT)]
    for pool in (general, fits):
        for pref in PREFERRED:
            for m in pool:
                if m["name"].lower().startswith(pref):
                    return m["name"]
        if pool:
            return max(pool, key=lambda m: m["size"])["name"]
    partial = [m for m in models if m["fit"] == "partial"]
    return min(partial, key=lambda m: m["size"])["name"] if partial else None
