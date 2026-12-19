"""Realistic contradictions in the scenario generator (evaluation integrity)."""

import collections
import hashlib

from research import scenarios_v2 as S


def _fingerprint(profile, seed=1):
    ev = S.generate(profile, seed, 200)
    return hashlib.sha256("|".join(f"{e.id}:{e.category}:{e.correct}:{e.source}" for e in ev).encode()).hexdigest()[:16]


def test_older_profiles_unchanged():
    # Recorded before the realistic-contradiction change: earlier results stay reproducible.
    assert len(S.generate("dev", 1, 200)) == 222
    assert len(S.generate("heldout", 1, 200)) == 220
    assert len(S.generate("heldout_v3", 1, 200)) == 215
    assert S.generate("dev", 1, 200)[0].id == "e2eb1de21902"
    assert all(e.source in ("probe-a", "probe-b") for e in S.generate("dev", 7, 400) if e.category == "contradictory")


def test_realistic_contradictions_vary_and_resolve():
    sources, second_vals, truths = collections.Counter(), collections.Counter(), collections.Counter()
    for seed in range(1000, 1020):
        ev = S.generate("dev_realistic", seed, 200)
        for i, e in enumerate(ev):
            if e.category == "contradictory":
                sources[e.source] += 1
                second_vals[e.payload["value"]] += 1
                nxt = ev[i + 1]
                assert nxt.category == "contra_resolved" and nxt.source != e.source
                truths[nxt.payload["value"]] += 1
    assert len(sources) >= 4, "the dissenting source varies"
    assert second_vals["up"] > 0 and second_vals["down"] > 0, "either value can dissent"
    assert truths["up"] > 0 and truths["down"] > 0, "the dissent is sometimes right"


def test_indistinguishable_situations_get_the_same_label():
    # A lone 'down' that opens a contradiction looks exactly like an ordinary outage report.
    for seed in range(1000, 1010):
        for e in S.generate("dev_realistic", seed, 200):
            if e.category == "contra_first_down":
                assert e.need == "reason" and e.critical and e.correct in ("restart_web", "notify_cj")
