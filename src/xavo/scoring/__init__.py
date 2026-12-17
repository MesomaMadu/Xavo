"""Exploit-resistant incentive scoring, canonicalization, and weight normalization."""

from .canonical import (
    CanonicalPayload,
    canonicalize_payload,
    jaccard_similarity,
)
from .engine import CorpusFingerprint, MinerSubmission, ScoringEngine
from .weights import (
    clip_to_max_weight,
    compute_normalized_weights,
    quantize_weights_u16,
    update_ema_scores,
)

__all__ = [
    "CanonicalPayload",
    "CorpusFingerprint",
    "MinerSubmission",
    "ScoringEngine",
    "canonicalize_payload",
    "clip_to_max_weight",
    "compute_normalized_weights",
    "jaccard_similarity",
    "quantize_weights_u16",
    "update_ema_scores",
]
