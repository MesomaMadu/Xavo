"""Executable adversarial incentive audit suite tests."""

from __future__ import annotations

import pytest

from xavo.incentive_audit.simulator import run_adversarial_incentive_audit


@pytest.mark.asyncio
async def test_adversarial_incentive_audit_passes_all_invariants() -> None:
    report = await run_adversarial_incentive_audit(
        epochs=10,
        challenges_per_epoch=3,
        sybil_count=5,
        seed="pytest-audit-seed",
    )
    assert report.passed is True
    assert report.honest_emission_share >= 0.85
    assert report.sybil_profitability_ratio < 0.35
    assert report.copycat_emission_share <= 0.01
    assert report.paraphrase_copycat_emission_share <= 0.01
    assert report.lazy_cached_emission_share <= 0.01
    assert report.noise_spammer_emission_share == 0.0
    assert report.honest_pioneer_preserved is True
    assert report.restart_weight_l1_drift < 1e-12
    assert report.copycat_detections > 0
    assert report.sybil_detections > 0
    assert len(report.trajectory) == 10
