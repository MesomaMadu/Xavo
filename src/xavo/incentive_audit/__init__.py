"""Adversarial incentive audit harness exercising the real Xavo scoring and Yuma math."""

from .simulator import (
    AuditCheckResult,
    EpochEmissionPoint,
    IncentiveAuditReport,
    run_adversarial_incentive_audit,
)

__all__ = [
    "AuditCheckResult",
    "EpochEmissionPoint",
    "IncentiveAuditReport",
    "run_adversarial_incentive_audit",
]
