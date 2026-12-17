"""Unit tests for the Yuma Consensus solver and Gini concentration metric."""

from __future__ import annotations

import pytest

from xavo.chain.yuma import compute_gini, run_yuma_consensus


def test_yuma_single_validator_normalizes_incentives() -> None:
    res = run_yuma_consensus(
        uids=[0, 1, 2],
        stakes={0: 100.0},
        weight_matrix={0: {1: 0.75, 2: 0.25}},
    )
    assert res.incentives[0] == 0.0
    assert res.incentives[1] == pytest.approx(0.75)
    assert res.incentives[2] == pytest.approx(0.25)
    assert res.dividends[0] == pytest.approx(1.0)


def test_yuma_clips_minority_outlier_validator() -> None:
    # Majority validators (80% stake combined) back miner 1; rogue validator (20%) backs miner 2.
    res = run_yuma_consensus(
        uids=[0, 1, 2, 3, 4],
        stakes={0: 40.0, 1: 40.0, 2: 20.0},
        weight_matrix={
            0: {3: 1.0},
            1: {3: 1.0},
            2: {4: 1.0},
        },
        kappa=0.5,
    )
    # Miner 4 only has 20% stake support (< kappa=0.5), so consensus clip W_bar_4 == 0.0.
    assert res.incentives[3] == pytest.approx(1.0)
    assert res.incentives[4] == pytest.approx(0.0)
    # Rogue validator earns zero dividends for disagreeing with consensus.
    assert res.dividends[2] == pytest.approx(0.0)
    assert res.dividends[0] + res.dividends[1] == pytest.approx(1.0)


def test_gini_bounds() -> None:
    assert compute_gini([1.0, 1.0, 1.0, 1.0]) == pytest.approx(0.0)
    assert compute_gini([0.0, 0.0, 0.0, 1.0]) == pytest.approx(0.75)
    assert compute_gini([]) == 0.0
