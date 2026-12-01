"""Subnet Miner Axon Latency & Chaos Benchmarker for Bittensor Developers."""

from __future__ import annotations

import math
import random
from typing import Any


def _pct(vals: list[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    k = (len(s) - 1) * (p / 100.0)
    f, c = math.floor(k), math.ceil(k)
    return round(s[f] if f == c else s[f] * (c - k) + s[c] * (k - f), 2)


def benchmark_simulated_miners(
    num_requests: int = 40,
    timeout_ms: float = 450.0,
    seed: int = 7,
) -> dict[str, Any]:
    """Stress-test a realistic 5-miner Bittensor subnet cohort with latency, jitter & timeouts."""
    rng = random.Random(seed)
    profiles = [
        {"uid": 0, "hotkey": "5G9x...ApexA", "base_ms": 95.0, "jitter": 25.0, "drop_prob": 0.00, "quality": 0.94},
        {"uid": 1, "hotkey": "5Fh2...ChutB", "base_ms": 140.0, "jitter": 40.0, "drop_prob": 0.02, "quality": 0.90},
        {"uid": 2, "hotkey": "5D4k...TargC", "base_ms": 220.0, "jitter": 90.0, "drop_prob": 0.05, "quality": 0.86},
        {"uid": 3, "hotkey": "5H8m...OverD", "base_ms": 380.0, "jitter": 160.0, "drop_prob": 0.15, "quality": 0.78},
        {"uid": 4, "hotkey": "5E1z...SyblE", "base_ms": 65.0, "jitter": 15.0, "drop_prob": 0.00, "quality": 0.22},
    ]

    miners_out = []
    raw_scores = []

    for prof in profiles:
        lats = []
        timeouts = 0
        for _ in range(num_requests):
            if rng.random() < prof["drop_prob"]:
                timeouts += 1
                continue
            lat = max(15.0, rng.gauss(prof["base_ms"], prof["jitter"]))
            if lat > timeout_ms:
                timeouts += 1
            else:
                lats.append(lat)

        success_rate = (num_requests - timeouts) / max(1, num_requests)
        p50 = _pct(lats, 50)
        p95 = _pct(lats, 95)
        p99 = _pct(lats, 99)
        speed_factor = max(0.1, 1.0 - (p95 / (timeout_ms * 1.4))) if lats else 0.0
        # Bittensor validator reward combines response quality * reliability * latency penalty
        composite = round(prof["quality"] * success_rate * (0.65 + 0.35 * speed_factor), 4)
        raw_scores.append(composite)
        miners_out.append({
            "uid": prof["uid"],
            "hotkey": prof["hotkey"],
            "requests": num_requests,
            "timeouts": timeouts,
            "success_rate_pct": round(success_rate * 100.0, 1),
            "p50_ms": p50,
            "p95_ms": p95,
            "p99_ms": p99,
            "quality_score": prof["quality"],
            "composite_reward": composite,
            "status": "HEALTHY" if (success_rate >= 0.95 and prof["quality"] >= 0.75) else ("LOW_QUALITY_SYBIL" if prof["quality"] < 0.5 else "DEGRADED_LATENCY"),
        })

    tot = sum(raw_scores) or 1.0
    for m in miners_out:
        m["projected_weight_pct"] = round((m["composite_reward"] / tot) * 100.0, 2)

    miners_out.sort(key=lambda x: x["projected_weight_pct"], reverse=True)
    return {
        "num_requests": num_requests,
        "timeout_ms": timeout_ms,
        "miners": miners_out,
    }
