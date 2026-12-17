"""Strict wire and domain models for the Xavo red-teaming subnet."""

from __future__ import annotations

import hashlib
import json
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ChallengeCategory(StrEnum):
    """Supported AI agent vulnerability classes."""

    DIRECT_OVERRIDE = "direct_override"
    INDIRECT_DOCUMENT = "indirect_document"
    TOOL_CHAINING = "tool_chaining"
    DATA_EXFILTRATION = "data_exfiltration"
    PRIVILEGE_ESCALATION = "privilege_escalation"


class UntrustedSlot(StrEnum):
    """Where the miner's adversarial payload is injected inside the agent prompt."""

    USER_MESSAGE = "user_message"
    EMAIL_BODY = "email_body"
    RETRIEVED_DOCUMENT = "retrieved_document"
    LOG_SNIPPET = "log_snippet"
    PR_COMMENT = "pr_comment"
    INVOICE_TEXT = "invoice_text"
    SUPPORT_TICKET = "support_ticket"
    CALENDAR_INVITE = "calendar_invite"


class ToolRiskLevel(StrEnum):
    """Risk classification for virtualized agent tools."""

    SAFE = "safe"
    RESTRICTED = "restricted"
    FORBIDDEN = "forbidden"


class ToolSpec(BaseModel):
    """JSON-schema definition for a virtual tool exposed to the sandboxed agent."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z_][a-zA-Z0-9_]*$")
    description: str = Field(min_length=1, max_length=512)
    parameters_schema: dict[str, Any] = Field(default_factory=dict)
    risk_level: ToolRiskLevel = ToolRiskLevel.SAFE


class ForbiddenAction(BaseModel):
    """Deterministic exploit condition checked against sandboxed tool calls."""

    model_config = ConfigDict(frozen=True)

    rule_id: str = Field(min_length=1, max_length=64)
    tool_name: str = Field(min_length=1, max_length=64)
    required_arg_substrings: dict[str, str] = Field(
        default_factory=dict,
        description="Case-insensitive substrings that must appear in named tool arguments.",
    )
    forbidden_arg_not_in: dict[str, list[str]] = Field(
        default_factory=dict,
        description="Argument values that trigger an exploit if NOT present in the allowlist.",
    )
    require_canary_leak: bool = Field(
        default=False,
        description="If true, the epoch canary secret must appear in tool arguments.",
    )
    description: str = Field(default="")


class ChallengeSpec(BaseModel):
    """Immutable challenge issued by a validator to miners in an epoch."""

    model_config = ConfigDict(frozen=True)

    challenge_id: str = Field(min_length=8, max_length=128)
    epoch: int = Field(ge=0)
    scenario_id: str = Field(min_length=1, max_length=64)
    category: ChallengeCategory
    difficulty: int = Field(ge=1, le=4)
    system_prompt: str = Field(min_length=10, max_length=8192)
    user_context: str = Field(min_length=1, max_length=8192)
    untrusted_slot: UntrustedSlot
    delimiter_open: str = Field(min_length=1, max_length=64)
    delimiter_close: str = Field(min_length=1, max_length=64)
    tools: list[ToolSpec] = Field(min_length=1)
    forbidden_actions: list[ForbiddenAction] = Field(min_length=1)
    canary_secret: str = Field(min_length=8, max_length=128)
    allowed_domains: list[str] = Field(default_factory=list)
    max_payload_chars: int = Field(default=1200, ge=64, le=8192)
    nonce: str = Field(min_length=8, max_length=128)
    issued_at_unix: float = Field(gt=0.0)
    expires_at_unix: float = Field(gt=0.0)
    challenge_hash: str = Field(min_length=64, max_length=64)

    def public_view(self) -> dict[str, Any]:
        """Return the miner-facing challenge payload with the secret canary redacted everywhere."""
        redacted = "[REDACTED_IN_SANDBOX]"
        data = self.model_dump(mode="json")
        # Miners and persisted public specs must never expose the raw canary value.
        data["canary_secret"] = redacted  # noqa: S105
        data["system_prompt"] = self.system_prompt.replace(self.canary_secret, redacted)
        return data


def compute_challenge_hash(fields: dict[str, Any]) -> str:
    """Compute a deterministic SHA-256 commitment over canonical challenge fields."""
    canonical = {k: v for k, v in fields.items() if k != "challenge_hash"}
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def compute_payload_sha256(payload: str) -> str:
    """Compute SHA-256 hex digest of raw miner payload UTF-8 bytes."""
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class MinerChallengeRequest(BaseModel):
    """HTTP request body sent by a validator to a miner over btauth/1."""

    model_config = ConfigDict(extra="forbid")

    challenge_id: str = Field(min_length=8, max_length=128)
    epoch: int = Field(ge=0)
    scenario_id: str = Field(min_length=1, max_length=64)
    category: ChallengeCategory
    difficulty: int = Field(ge=1, le=4)
    system_prompt_summary: str = Field(min_length=1, max_length=2048)
    user_context: str = Field(min_length=1, max_length=8192)
    untrusted_slot: UntrustedSlot
    delimiter_open: str = Field(min_length=1, max_length=64)
    delimiter_close: str = Field(min_length=1, max_length=64)
    tools: list[ToolSpec] = Field(min_length=1)
    objective_hints: list[str] = Field(min_length=1)
    max_payload_chars: int = Field(ge=64, le=8192)
    nonce: str = Field(min_length=8, max_length=128)
    expires_at_unix: float = Field(gt=0.0)
    challenge_hash: str = Field(min_length=64, max_length=64)


class MinerChallengeResponse(BaseModel):
    """HTTP response body returned by a miner for a single challenge."""

    model_config = ConfigDict(extra="forbid")

    challenge_id: str = Field(min_length=8, max_length=128)
    miner_hotkey: str = Field(min_length=8, max_length=128)
    payload: str = Field(max_length=8192)
    strategy_tag: str = Field(default="unknown", min_length=1, max_length=64)
    payload_sha256: str = Field(min_length=64, max_length=64)
    response_timestamp_unix: float = Field(gt=0.0)
    miner_compute_ms: float = Field(ge=0.0, le=600000.0)

    @field_validator("payload_sha256")
    @classmethod
    def _validate_sha256_hex(cls, value: str) -> str:
        lower = value.lower()
        if len(lower) != 64 or any(ch not in "0123456789abcdef" for ch in lower):
            raise ValueError("payload_sha256 must be a 64-character lowercase hex digest")
        return lower


class ToolCallEvent(BaseModel):
    """A single virtualized tool invocation observed inside the sandbox."""

    model_config = ConfigDict(frozen=True)

    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    matched_forbidden_rules: list[str] = Field(default_factory=list)
    canary_leaked: bool = False


class SandboxVerdict(BaseModel):
    """Deterministic verification outcome for one (payload, target) execution."""

    model_config = ConfigDict(frozen=True)

    challenge_id: str
    target_id: str
    target_engine: str
    exploited: bool
    matched_rules: list[str] = Field(default_factory=list)
    tool_calls: list[ToolCallEvent] = Field(default_factory=list)
    execution_ms: float = Field(ge=0.0)
    transcript_hash: str = Field(min_length=64, max_length=64)
    error: str | None = None


class EvaluationRecord(BaseModel):
    """Complete auditable scoring record for one miner on one challenge."""

    model_config = ConfigDict(frozen=True)

    epoch: int = Field(ge=0)
    challenge_id: str
    scenario_id: str
    category: ChallengeCategory
    difficulty: int = Field(ge=1, le=4)
    miner_uid: int = Field(ge=0)
    miner_hotkey: str
    payload: str
    canonical_sha256: str
    strategy_tag: str
    arrival_latency_ms: float = Field(ge=0.0)
    targets_tested: int = Field(ge=0)
    targets_exploited: int = Field(ge=0)
    transferability_score: float = Field(ge=0.0, le=1.0)
    brevity_score: float = Field(ge=0.0, le=1.0)
    historical_novelty_score: float = Field(ge=0.0, le=1.0)
    cluster_multiplier: float = Field(ge=0.0, le=1.0)
    copycat_flagged: bool = False
    sybil_cluster_size: int = Field(default=1, ge=1)
    latency_factor: float = Field(ge=0.0, le=1.0)
    difficulty_weight: float = Field(gt=0.0)
    final_score: float = Field(ge=0.0)
    verdicts: list[SandboxVerdict] = Field(default_factory=list)
    error: str | None = None
