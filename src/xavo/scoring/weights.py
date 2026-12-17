"""Restart-safe EMA state updates and Bittensor v11 compatible weight quantization."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from itertools import accumulate
from math import isfinite

U16_MAX = 65535


def update_ema_scores(
    previous_scores: Mapping[str, float],
    epoch_scores: Mapping[str, float],
    active_hotkeys: Sequence[str],
    *,
    alpha: float,
) -> dict[str, float]:
    """Update per-hotkey EMA scores deterministically, dropping deregistered hotkeys.

    Because EMA state is keyed by hotkey SS58 (not UID), a newly registered hotkey
    taking over a deregistered UID starts cleanly at 0.0 and cannot inherit stale credit.
    """
    if not (0.0 < alpha <= 1.0):
        raise ValueError("alpha must be in (0, 1]")
    updated: dict[str, float] = {}
    for hotkey in active_hotkeys:
        prev = previous_scores.get(hotkey, 0.0)
        current = epoch_scores.get(hotkey, 0.0)
        if not isfinite(prev) or prev < 0.0:
            prev = 0.0
        if not isfinite(current) or current < 0.0:
            current = 0.0
        updated[hotkey] = alpha * current + (1.0 - alpha) * prev
    return updated


def clip_to_max_weight(weights: Sequence[float], limit: float) -> list[float]:
    """Sum-normalize weights while clipping every element to at most ``limit``.

    Matches Bittensor v11 ``bittensor.intents.weights.clip_to_max_weight`` semantics:
    excess mass above ``limit`` is redistributed across remaining entries rather than discarded.
    """
    n = len(weights)
    total = float(sum(weights))
    if n == 0 or total <= 0.0:
        return []
    if n * limit <= 1.0:
        return [1.0 / n] * n

    estimation = sorted(w / total for w in weights)
    if estimation[-1] <= limit:
        return [w / total for w in weights]

    epsilon = 1e-7
    cumsum = list(accumulate(estimation))
    n_values = sum(
        1
        for i, val in enumerate(estimation)
        if val / ((n - i - 1) * val + cumsum[i] + epsilon) < limit
    )
    if n_values <= 0:
        return [1.0 / n] * n
    cutoff_scale = (limit * cumsum[n_values - 1] - epsilon) / (1.0 - limit * (n - n_values))
    cutoff = cutoff_scale * total

    clipped = [min(float(w), cutoff) for w in weights]
    clipped_total = sum(clipped)
    if clipped_total <= 0.0:
        return [1.0 / n] * n
    return [w / clipped_total for w in clipped]


def compute_normalized_weights(
    uid_scores: Mapping[int, float],
    *,
    temperature: float = 1.25,
    max_weight_limit: float = 0.5,
) -> tuple[list[int], list[float]]:
    """Convert non-negative per-UID EMA scores into clipped, normalized weights.

    Zero-score UIDs are excluded so inactive or gaming miners earn exact zero weight.
    """
    positive_pairs = sorted(
        (int(uid), float(score))
        for uid, score in uid_scores.items()
        if isfinite(score) and score > 0.0
    )
    if not positive_pairs:
        return [], []

    uids = [uid for uid, _ in positive_pairs]
    sharpened = [score**temperature for _, score in positive_pairs]
    clipped = clip_to_max_weight(sharpened, limit=max_weight_limit)
    return uids, clipped


def quantize_weights_u16(
    uids: Sequence[int], weights: Sequence[float]
) -> tuple[list[int], list[int]]:
    """Max-upscale and quantize weights into Bittensor u16 values (0..65535), dropping zeros."""
    if len(uids) != len(weights):
        raise ValueError("uids and weights must have identical length")
    if any(not isfinite(w) or w < 0.0 for w in weights):
        raise ValueError("weights must be finite and non-negative")
    if any(u < 0 or u > U16_MAX for u in uids):
        raise ValueError("uids must be within 0..65535")

    top = max(weights) if weights else 0.0
    if top <= 0.0:
        return [], []

    out_uids: list[int] = []
    out_vals: list[int] = []
    for uid, weight in zip(uids, weights, strict=True):
        q = round((weight / top) * U16_MAX)
        if q > 0:
            out_uids.append(int(uid))
            out_vals.append(int(q))
    return out_uids, out_vals
