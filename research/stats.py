"""Paired bootstrap over seeds (each seed is one paired unit: every arm ran
the identical event stream with identical model answers)."""

from __future__ import annotations

import math
import random
from typing import Dict, List


def paired_bootstrap(a: List[float], b: List[float], resamples: int = 10_000,
                     seed: int = 12345, alpha: float = 0.05) -> Dict[str, float]:
    """CI for mean(a - b). NaN pairs are dropped."""
    d = [x - y for x, y in zip(a, b) if not (math.isnan(x) or math.isnan(y))]
    if not d:
        return {"n": 0, "mean_diff": float("nan"), "lo": float("nan"), "hi": float("nan")}
    rnd = random.Random(seed)
    n = len(d)
    means = sorted(sum(d[rnd.randrange(n)] for _ in range(n)) / n for _ in range(resamples))
    lo = means[int(alpha / 2 * resamples)]
    hi = means[min(resamples - 1, int((1 - alpha / 2) * resamples))]
    return {"n": n, "mean_diff": sum(d) / n, "lo": lo, "hi": hi}


def describe(xs: List[float]) -> Dict[str, float]:
    xs = [x for x in xs if not math.isnan(x)]
    if not xs:
        return {"mean": float("nan"), "sd": float("nan"), "n": 0}
    m = sum(xs) / len(xs)
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1)) if len(xs) > 1 else 0.0
    return {"mean": m, "sd": sd, "n": len(xs)}
