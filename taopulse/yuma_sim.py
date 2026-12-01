"""Local Bittensor Yuma Consensus & Weight-Copying Attack Simulator.

Lets subnet architects stress-test incentive designs locally before burning TAO:
- Stake-weighted consensus clipping (kappa)
- Miner rank, trust, and normalized incentive distribution
- Validator bond EMA updates (standard vs Liquid Alpha)
- Commit-Reveal weight-copying attack simulation comparing honest vs copier ROI
"""

from __future__ import annotations

import random
from typing import Any


def _normalize(vec: list[float]) -> list[float]:
    total = sum(max(0.0, v) for v in vec)
    if total <= 0:
        return [0.0 for _ in vec]
    return [max(0.0, v) / total for v in vec]


def _weighted_quantile(values: list[float], weights: list[float], q: float) -> float:
    """Stake-weighted consensus threshold C_j = quantile(W_ij, S_i, 1 - kappa)."""
    pairs = sorted(zip(values, weights), key=lambda x: x[0])
    cum = 0.0
    total_w = sum(weights)
    if total_w <= 0:
        return 0.0
    target = max(0.0, min(1.0, q)) * total_w
    for val, w in pairs:
        cum += w
        if cum >= target:
            return val
    return pairs[-1][0] if pairs else 0.0


def simulate_yuma_epoch(
    stakes: list[float],
    weights_matrix: list[list[float]],
    prev_bonds: list[list[float]] | None = None,
    kappa: float = 0.5,
    bond_alpha: float = 0.1,
    liquid_alpha: bool = True,
    alpha_high: float = 0.3,
    alpha_low: float = 0.05,
) -> dict[str, Any]:
    """Run one deterministic Yuma Consensus step across V validators and M miners."""
    n_val = len(stakes)
    n_min = len(weights_matrix[0]) if weights_matrix else 0
    s_norm = _normalize(stakes)
    w_norm = [_normalize(row) for row in weights_matrix]

    # 1. Consensus C_j per miner: stake-weighted (1 - kappa) quantile
    consensus: list[float] = []
    for j in range(n_min):
        col = [w_norm[i][j] for i in range(n_val)]
        consensus.append(_weighted_quantile(col, s_norm, 1.0 - kappa))

    # 2. Clipped weights W_bar_ij = min(W_ij, C_j)
    w_clipped = [[min(w_norm[i][j], consensus[j]) for j in range(n_min)] for i in range(n_val)]

    # 3. Miner rank R_j = sum_i S_i * W_bar_ij & incentive I_j = norm(R)
    ranks = [sum(s_norm[i] * w_clipped[i][j] for i in range(n_val)) for j in range(n_min)]
    incentives = _normalize(ranks)

    # 4. Validator bonds delta B_ij = S_i * W_bar_ij normalized per miner column
    delta_b = [[0.0] * n_min for _ in range(n_val)]
    for j in range(n_min):
        col_sum = sum(s_norm[i] * w_clipped[i][j] for i in range(n_val))
        if col_sum > 0:
            for i in range(n_val):
                delta_b[i][j] = (s_norm[i] * w_clipped[i][j]) / col_sum

    if prev_bonds is None:
        bonds = delta_b
    else:
        bonds = [[0.0] * n_min for _ in range(n_val)]
        for i in range(n_val):
            for j in range(n_min):
                if liquid_alpha:
                    # Liquid Alpha speeds bond formation when validator aligns with consensus
                    closeness = 1.0 - min(1.0, abs(w_norm[i][j] - consensus[j]) * 4.0)
                    a = alpha_low + (alpha_high - alpha_low) * closeness
                else:
                    a = bond_alpha
                bonds[i][j] = a * delta_b[i][j] + (1.0 - a) * prev_bonds[i][j]

    # 5. Validator dividends D_i = norm(sum_j B_ij * I_j)
    raw_div = [sum(bonds[i][j] * incentives[j] for j in range(n_min)) for i in range(n_val)]
    dividends = _normalize(raw_div)

    return {
        "consensus": [round(x, 6) for x in consensus],
        "incentives": [round(x, 6) for x in incentives],
        "dividends": [round(x, 6) for x in dividends],
        "bonds": bonds,
    }


def run_weight_copying_stress_test(
    num_miners: int = 8,
    copier_stake_pct: float = 25.0,
    commit_reveal_delay: int = 2,
    liquid_alpha: bool = True,
    kappa: float = 0.5,
    epochs: int = 12,
    seed: int = 42,
) -> dict[str, Any]:
    """Compare honest validators vs a weight-copying validator over multiple epochs.

    Models miner quality drift across epochs: with Commit-Reveal enabled (delay > 0),
    the weight-copier can only copy stale weights from `t - commit_reveal_delay`,
    losing bond alignment when Liquid Alpha is active.
    """
    rng = random.Random(seed)
    copier_s = max(5.0, min(60.0, copier_stake_pct))
    honest_each = (100.0 - copier_s) / 3.0
    stakes = [honest_each, honest_each, honest_each, copier_s]
    val_names = ["Honest_Val_A", "Honest_Val_B", "Honest_Val_C", "Weight_Copier"]

    # Base miner qualities with gradual epoch drift
    qualities = [0.15 + 0.85 * ((i + 1) / num_miners) for i in range(num_miners)]
    history_honest_avg: list[list[float]] = []

    prev_bonds = None
    epoch_trace = []

    for ep in range(epochs):
        # Drift miner scores (simulating top miners rotating / new models beating old ones)
        qualities = [max(0.05, q + rng.uniform(-0.18, 0.18)) for q in qualities]
        if ep % 3 == 0:
            # Periodic leader shift (e.g., miner upgrades model)
            idx_boost = (ep // 3) % num_miners
            qualities[idx_boost] = min(1.5, qualities[idx_boost] + 0.55)

        honest_rows = []
        for _ in range(3):
            noisy = [max(0.01, q * (1.0 + rng.uniform(-0.06, 0.06))) for q in qualities]
            honest_rows.append(_normalize(noisy))

        avg_honest = _normalize([sum(r[j] for r in honest_rows) / 3.0 for j in range(num_miners)])
        history_honest_avg.append(avg_honest)

        # Copier copies honest consensus from (ep - commit_reveal_delay)
        if commit_reveal_delay <= 0 or ep == 0:
            copier_w = avg_honest[:]
        else:
            src_idx = max(0, ep - commit_reveal_delay)
            copier_w = history_honest_avg[src_idx][:]

        w_mat = honest_rows + [copier_w]
        res = simulate_yuma_epoch(
            stakes=stakes,
            weights_matrix=w_mat,
            prev_bonds=prev_bonds,
            kappa=kappa,
            liquid_alpha=liquid_alpha,
        )
        prev_bonds = res["bonds"]

        honest_div_sum = sum(res["dividends"][:3])
        copier_div = res["dividends"][3]
        honest_yield_per_stake = honest_div_sum / (100.0 - copier_s)
        copier_yield_per_stake = copier_div / copier_s
        copier_penalty_pct = round((1.0 - (copier_yield_per_stake / honest_yield_per_stake)) * 100.0, 2) if honest_yield_per_stake > 0 else 0.0

        epoch_trace.append({
            "epoch": ep + 1,
            "honest_dividends_pct": round(honest_div_sum * 100.0, 2),
            "copier_dividend_pct": round(copier_div * 100.0, 2),
            "copier_penalty_pct": copier_penalty_pct,
            "top_miner_incentive_pct": round(max(res["incentives"]) * 100.0, 2),
            "incentives": [round(x * 100.0, 2) for x in res["incentives"]],
        })

    final = epoch_trace[-1]
    avg_penalty = round(sum(e["copier_penalty_pct"] for e in epoch_trace[max(1, commit_reveal_delay):]) / max(1, len(epoch_trace) - max(1, commit_reveal_delay)), 2)
    protection_grade = "A" if avg_penalty >= 15.0 else ("B" if avg_penalty >= 8.0 else ("C" if avg_penalty >= 3.0 else "F"))

    return {
        "config": {
            "num_miners": num_miners,
            "copier_stake_pct": copier_s,
            "commit_reveal_delay": commit_reveal_delay,
            "liquid_alpha": liquid_alpha,
            "kappa": kappa,
            "epochs": epochs,
        },
        "validators": [
            {"name": val_names[i], "stake_pct": round(stakes[i], 2), "final_dividend_pct": round(res["dividends"][i] * 100.0, 2)}
            for i in range(4)
        ],
        "summary": {
            "copier_expected_fair_pct": round(copier_s, 2),
            "copier_actual_final_pct": final["copier_dividend_pct"],
            "avg_copier_penalty_pct": avg_penalty,
            "protection_grade": protection_grade,
            "verdict": (
                "STRONG DEFENSE: Commit-Reveal + Liquid Alpha significantly penalizes stale weight-copying."
                if protection_grade in ("A", "B")
                else "VULNERABLE: Enable Commit-Reveal (delay >= 2) and Liquid Alpha to deter weight-copying."
            ),
        },
        "final_miner_incentives_pct": final["incentives"],
        "epochs": epoch_trace,
    }
