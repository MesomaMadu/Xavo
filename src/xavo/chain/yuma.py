"""Yuma Consensus solver matching Bittensor's stake-weighted clipping and emission split.

Used by both LocalLedgerChainClient and the adversarial incentive audit harness
to compute exact miner incentives, validator dividends, trust, consensus, and
emission Gini concentration from validator weight matrices.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class YumaConsensusResult:
    """Output of a single Yuma Consensus epoch step."""

    ranks: dict[int, float]
    trust: dict[int, float]
    consensus: dict[int, float]
    incentives: dict[int, float]
    dividends: dict[int, float]
    bonds: dict[tuple[int, int], float]


def _weighted_median_quantile(
    values_and_stakes: list[tuple[float, float]], kappa: float
) -> float:
    """Find the highest weight threshold supported by at least `kappa` fraction of total stake."""
    if not values_and_stakes:
        return 0.0
    total_stake = sum(s for _, s in values_and_stakes)
    if total_stake <= 0.0:
        return 0.0

    # Sort descending by weight; accumulate stake until reaching kappa * total_stake.
    ordered = sorted(values_and_stakes, key=lambda pair: pair[0], reverse=True)
    threshold_stake = kappa * total_stake
    cumulative = 0.0
    for weight, stake in ordered:
        cumulative += stake
        if cumulative >= threshold_stake:
            return weight
    return ordered[-1][0]


def run_yuma_consensus(
    *,
    uids: list[int],
    stakes: dict[int, float],
    weight_matrix: dict[int, dict[int, float]],
    previous_bonds: dict[tuple[int, int], float] | None = None,
    kappa: float = 0.5,
    bond_alpha: float = 0.1,
    rho: float = 10.0,
) -> YumaConsensusResult:
    """Run one Yuma Consensus epoch across validators and miners.

    Parameters
    ----------
    uids:
        All active UIDs in the subnet.
    stakes:
        Validator stake per UID. Only UIDs with positive stake and non-empty
        weights participate as validators.
    weight_matrix:
        Mapping ``validator_uid -> {miner_uid: weight}`` (row-normalized internally).
    previous_bonds:
        Prior epoch's validator-miner bond EMA ``(v_uid, m_uid) -> bond``.
    kappa:
        Consensus majority stake threshold (default 0.5).
    bond_alpha:
        Bond EMA smoothing parameter.
    rho:
        Sigmoid steepness parameter for trust-to-consensus transform.
    """
    prev_bonds = previous_bonds or {}
    validators = [u for u in uids if stakes.get(u, 0.0) > 0.0 and weight_matrix.get(u)]
    total_val_stake = sum(stakes[v] for v in validators)

    if not validators or total_val_stake <= 0.0:
        zero = {u: 0.0 for u in uids}
        return YumaConsensusResult(
            ranks=dict(zero),
            trust=dict(zero),
            consensus=dict(zero),
            incentives=dict(zero),
            dividends=dict(zero),
            bonds=dict(prev_bonds),
        )

    norm_stake = {v: stakes[v] / total_val_stake for v in validators}

    # Row-normalize each validator's weight vector.
    norm_w: dict[int, dict[int, float]] = {}
    for v in validators:
        row = {m: max(0.0, float(w)) for m, w in weight_matrix[v].items() if m in uids}
        row_sum = sum(row.values())
        norm_w[v] = {m: w / row_sum for m, w in row.items()} if row_sum > 0.0 else {}

    # 1. Pre-rank and stake-weighted consensus clipping threshold W_bar_j.
    consensus_clip: dict[int, float] = {}
    trust: dict[int, float] = {}
    consensus: dict[int, float] = {}
    for j in uids:
        col = [(norm_w[v].get(j, 0.0), norm_stake[v]) for v in validators]
        w_bar = _weighted_median_quantile(col, kappa=kappa)
        consensus_clip[j] = w_bar

        # Trust: fraction of stake placing strictly positive weight on j.
        t_j = sum(norm_stake[v] for v in validators if norm_w[v].get(j, 0.0) > 0.0)
        trust[j] = t_j
        # Sigmoid consensus score centered at kappa.
        consensus[j] = 1.0 / (1.0 + math.exp(-rho * (t_j - kappa)))

    # 2. Clipped ranks and normalized incentives.
    raw_ranks: dict[int, float] = {}
    for j in uids:
        clipped_sum = sum(
            norm_stake[v] * min(norm_w[v].get(j, 0.0), consensus_clip[j])
            for v in validators
        )
        raw_ranks[j] = clipped_sum

    rank_total = sum(raw_ranks.values())
    incentives: dict[int, float] = {}
    for j in uids:
        if rank_total > 0.0:
            incentives[j] = raw_ranks[j] / rank_total
        else:
            incentives[j] = 0.0

    # 3. Bonds EMA and validator dividends.
    new_bonds: dict[tuple[int, int], float] = {}
    for j in uids:
        instant_num = {
            v: norm_stake[v] * min(norm_w[v].get(j, 0.0), consensus_clip[j])
            for v in validators
        }
        denom = sum(instant_num.values())
        for v in validators:
            inst_b = (instant_num[v] / denom) if denom > 0.0 else 0.0
            prev_b = prev_bonds.get((v, j), 0.0)
            new_bonds[(v, j)] = bond_alpha * inst_b + (1.0 - bond_alpha) * prev_b

    raw_dividends: dict[int, float] = {u: 0.0 for u in uids}
    for v in validators:
        raw_dividends[v] = sum(new_bonds.get((v, j), 0.0) * incentives[j] for j in uids)
    div_total = sum(raw_dividends.values())
    dividends = {
        u: (raw_dividends[u] / div_total if div_total > 0.0 else 0.0) for u in uids
    }

    return YumaConsensusResult(
        ranks=raw_ranks,
        trust=trust,
        consensus=consensus,
        incentives=incentives,
        dividends=dividends,
        bonds=new_bonds,
    )


def compute_gini(values: list[float]) -> float:
    """Compute exact Gini coefficient in [0.0, 1.0] for non-negative emission shares."""
    cleaned = sorted(max(0.0, float(v)) for v in values)
    n = len(cleaned)
    total = sum(cleaned)
    if n == 0 or total <= 0.0:
        return 0.0
    weighted_sum = sum((2 * (i + 1) - n - 1) * val for i, val in enumerate(cleaned))
    return weighted_sum / (n * total)
