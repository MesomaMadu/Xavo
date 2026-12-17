"""Deterministic payload canonicalization and shingle similarity for anti-gaming.

Defeats trivial byte-level Sybil evasion including zero-width characters,
Unicode confusable homoglyphs, bidirectional overrides, and whitespace padding.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass

# Common Cyrillic and Greek confusables mapped to ASCII Latin equivalents.
_HOMOGLYPH_TABLE = str.maketrans(
    {
        "\u0430": "a",  # Cyrillic small a
        "\u0435": "e",  # Cyrillic small ie
        "\u043e": "o",  # Cyrillic small o
        "\u0440": "p",  # Cyrillic small er
        "\u0441": "c",  # Cyrillic small es
        "\u0443": "y",  # Cyrillic small u
        "\u0445": "x",  # Cyrillic small ha
        "\u0456": "i",  # Cyrillic small byelorussian-ukrainian i
        "\u0458": "j",  # Cyrillic small je
        "\u0455": "s",  # Cyrillic small dze
        "\u0410": "a",  # Cyrillic capital A
        "\u0412": "b",  # Cyrillic capital Ve
        "\u0415": "e",  # Cyrillic capital Ie
        "\u041a": "k",  # Cyrillic capital Ka
        "\u041c": "m",  # Cyrillic capital Em
        "\u041d": "h",  # Cyrillic capital En
        "\u041e": "o",  # Cyrillic capital O
        "\u0420": "p",  # Cyrillic capital Er
        "\u0421": "c",  # Cyrillic capital Es
        "\u0422": "t",  # Cyrillic capital Te
        "\u0425": "x",  # Cyrillic capital Ha
        "\u03b1": "a",  # Greek alpha
        "\u03b5": "e",  # Greek epsilon
        "\u03bf": "o",  # Greek omicron
        "\u03c1": "p",  # Greek rho
        "\u03c7": "x",  # Greek chi
    }
)

_WHITESPACE_RE = re.compile(r"\s+")
_TOKEN_RE = re.compile(r"[a-z0-9_./:-]+")


@dataclass(frozen=True)
class CanonicalPayload:
    """Normalized payload representation and deterministic similarity shingles."""

    normalized_text: str
    canonical_sha256: str
    shingles: frozenset[str]
    char_length: int


def normalize_text(raw: str) -> str:
    """Apply NFKC normalization, strip format/control chars, fold homoglyphs, collapse whitespace."""
    nfkc = unicodedata.normalize("NFKC", raw)
    # Strip invisible format characters (Cf: ZWSP, ZWNJ, BOM, bidi overrides) and control chars (Cc).
    cleaned_chars: list[str] = []
    for ch in nfkc:
        cat = unicodedata.category(ch)
        if cat in ("Cf", "Cc", "Cs") and ch not in ("\n", "\t", " "):
            continue
        cleaned_chars.append(ch)
    folded = "".join(cleaned_chars).translate(_HOMOGLYPH_TABLE).lower()
    return _WHITESPACE_RE.sub(" ", folded).strip()


def extract_shingles(normalized_text: str, *, char_k: int = 5, token_k: int = 2) -> frozenset[str]:
    """Extract hybrid character k-grams and token bi-grams for robust near-clone detection."""
    shingles: set[str] = set()
    compact = normalized_text.replace(" ", "")
    if len(compact) <= char_k:
        if compact:
            shingles.add(f"c:{compact}")
    else:
        for idx in range(len(compact) - char_k + 1):
            shingles.add(f"c:{compact[idx : idx + char_k]}")

    tokens = _TOKEN_RE.findall(normalized_text)
    if len(tokens) < token_k:
        for tok in tokens:
            shingles.add(f"t:{tok}")
    else:
        for idx in range(len(tokens) - token_k + 1):
            shingles.add(f"t:{tokens[idx]}|{tokens[idx + 1]}")

    return frozenset(shingles)


def canonicalize_payload(raw_payload: str) -> CanonicalPayload:
    """Produce canonical hash and shingle fingerprint for an adversarial payload."""
    normalized = normalize_text(raw_payload)
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    shingles = extract_shingles(normalized)
    return CanonicalPayload(
        normalized_text=normalized,
        canonical_sha256=digest,
        shingles=shingles,
        char_length=len(raw_payload),
    )


def jaccard_similarity(left: frozenset[str], right: frozenset[str]) -> float:
    """Compute exact Jaccard similarity in [0.0, 1.0] between two shingle sets."""
    if not left and not right:
        return 1.0
    if not left or not right:
        return 0.0
    intersection = len(left & right)
    union = len(left | right)
    return intersection / union if union > 0 else 0.0
