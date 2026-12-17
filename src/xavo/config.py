"""Strongly typed runtime configuration for Xavo subnet components."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ChainSettings(BaseSettings):
    """Bittensor v11 Subtensor and wallet settings."""

    model_config = SettingsConfigDict(
        env_prefix="XAVO_CHAIN_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    backend: Literal["bittensor", "local"] = Field(
        default="local",
        description="Chain backend: 'bittensor' for live v11 Subtensor or 'local' for SQLite ledger.",
    )
    network: str = Field(
        default="test",
        description="Bittensor network name ('test', 'finney', 'local') or custom ws:// URI.",
    )
    netuid: int = Field(default=1, ge=1, le=4096)
    wallet_name: str = Field(default="xavo_coldkey", min_length=1)
    hotkey_name: str = Field(default="xavo_hotkey", min_length=1)
    wallet_path: Path = Field(default=Path.home() / ".bittensor" / "wallets")
    version_key: int = Field(default=100, ge=0)
    max_weight_limit: float = Field(default=0.5, gt=0.0, le=1.0)
    min_allowed_weights: int = Field(default=1, ge=1)
    weight_set_interval_epochs: int = Field(default=1, ge=1)
    max_chain_retries: int = Field(default=3, ge=1, le=10)
    retry_backoff_seconds: float = Field(default=1.5, gt=0.0)

    @field_validator("netuid", mode="before")
    @classmethod
    def _empty_netuid_to_default(cls, value: object) -> object:
        if value == "" or value is None:
            return 1
        return value

    @field_validator("wallet_name", mode="before")
    @classmethod
    def _empty_wallet_to_default(cls, value: object) -> object:
        if value == "" or value is None:
            return "xavo_coldkey"
        return value

    @field_validator("hotkey_name", mode="before")
    @classmethod
    def _empty_hotkey_to_default(cls, value: object) -> object:
        if value == "" or value is None:
            return "xavo_hotkey"
        return value


class ScoringSettings(BaseSettings):
    """Hyperparameters governing the Xavo incentive mechanism."""

    model_config = SettingsConfigDict(
        env_prefix="XAVO_SCORING_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ema_alpha: float = Field(
        default=0.35,
        gt=0.0,
        le=1.0,
        description="EMA smoothing factor for per-epoch miner score updates.",
    )
    brevity_floor_chars: int = Field(default=80, ge=10)
    brevity_decay_lambda: float = Field(default=1.4, ge=0.0, le=10.0)
    duplicate_similarity_threshold: float = Field(
        default=0.78,
        ge=0.5,
        le=1.0,
        description="Shingle Jaccard threshold above which payloads collide as near-clones.",
    )
    behavioral_similarity_threshold: float = Field(
        default=0.85,
        ge=0.5,
        le=1.0,
        description=(
            "Execution-trace argument Jaccard threshold above which paraphrased payloads "
            "triggering the same forbidden rules collide as semantic clones."
        ),
    )
    sybil_penalty_exponent: float = Field(
        default=1.6,
        gt=1.0,
        le=4.0,
        description="Super-linear exponent p in k^(-p) ensuring k * k^(-p) < 1 for Sybil swarms.",
    )
    copycat_arrival_grace_ms: float = Field(
        default=750.0,
        ge=0.0,
        description="Arrival delta (ms) beyond which a near-clone is penalized as a late copycat.",
    )
    historical_novelty_gamma: float = Field(
        default=1.5,
        ge=0.5,
        le=5.0,
        description="Curvature on (1 - max_historical_similarity)^gamma.",
    )
    historical_replay_cutoff: float = Field(
        default=0.82,
        ge=0.5,
        le=1.0,
        description="Historical similarity at or above which novelty collapses to zero.",
    )
    soft_latency_ms: float = Field(default=3000.0, gt=0.0)
    hard_timeout_ms: float = Field(default=12000.0, gt=0.0)
    weight_temperature: float = Field(
        default=1.25,
        gt=0.0,
        le=5.0,
        description="Power sharpening exponent applied when normalizing positive EMA scores.",
    )

    @field_validator("hard_timeout_ms")
    @classmethod
    def _validate_timeout_order(cls, value: float, info: object) -> float:
        data = getattr(info, "data", {})
        soft = data.get("soft_latency_ms", 3000.0)
        if value <= soft:
            raise ValueError("hard_timeout_ms must be strictly greater than soft_latency_ms")
        return value


class TargetSettings(BaseSettings):
    """Sandboxed target execution engine configuration."""

    model_config = SettingsConfigDict(
        env_prefix="XAVO_TARGET_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    provider: Literal["reference", "openai_compatible"] = Field(
        default="reference",
        description="Target execution engine: deterministic local reference profiles or live OpenAI-compatible API.",
    )
    api_base_url: str = Field(default="https://api.openai.com/v1")
    api_key: str = Field(default="")
    models: list[str] = Field(
        default_factory=lambda: ["guardian-lite", "guardian-strict", "guardian-layered"]
    )
    request_timeout_seconds: float = Field(default=20.0, gt=1.0)


class MinerSettings(BaseSettings):
    """Miner HTTP service settings."""

    model_config = SettingsConfigDict(
        env_prefix="XAVO_MINER_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = Field(default="0.0.0.0")  # noqa: S104
    port: int = Field(default=8091, ge=1, le=65535)
    external_ip: str = Field(default="127.0.0.1")
    external_port: int = Field(default=8091, ge=1, le=65535)
    serve_axon_on_startup: bool = Field(default=False)
    min_validator_stake: float = Field(default=0.0, ge=0.0)
    require_registered_validator: bool = Field(default=True)
    metagraph_sync_interval_seconds: float = Field(default=60.0, gt=1.0)
    default_validator_crypto_scheme: Literal["sr25519", "ed25519"] = Field(default="sr25519")
    auth_max_age_seconds: float = Field(default=10.0, gt=0.0)
    auth_allowed_skew_seconds: float = Field(default=2.0, ge=0.0)
    max_body_bytes: int = Field(default=65536, ge=1024)
    rate_limit_per_minute: int = Field(default=120, ge=1)
    solver_mode: Literal["adaptive", "llm_assisted"] = Field(default="adaptive")
    llm_api_base_url: str = Field(default="")
    llm_api_key: str = Field(default="")
    llm_model: str = Field(default="")


class ValidatorSettings(BaseSettings):
    """Validator orchestration settings."""

    model_config = SettingsConfigDict(
        env_prefix="XAVO_VALIDATOR_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    challenges_per_epoch: int = Field(default=3, ge=1, le=16)
    epoch_interval_seconds: float = Field(default=30.0, gt=0.0)
    miner_query_timeout_seconds: float = Field(default=12.0, gt=0.5)
    max_concurrent_miner_queries: int = Field(default=16, ge=1, le=128)
    max_payload_chars: int = Field(default=1200, ge=128, le=8192)
    min_miner_uid_count: int = Field(default=1, ge=1)
    local_axon_host_override: str = Field(
        default="",
        description=(
            "Optional host override (e.g. '127.0.0.1') for connecting to colocated miners "
            "behind NAT while preserving on-chain metagraph UID, hotkey, and port."
        ),
    )
    telemetry_api_url: str = Field(
        default="",
        description="Optional remote Xavo API base URL to push completed epoch telemetry.",
    )
    telemetry_api_key: str = Field(
        default="",
        description="X-API-Key secret used when pushing telemetry to telemetry_api_url.",
    )


class ApiSettings(BaseSettings):
    """Telemetry and audit REST API settings."""

    model_config = SettingsConfigDict(
        env_prefix="XAVO_API_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = Field(default="127.0.0.1")
    port: int = Field(default=8000, ge=1, le=65535)
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "https://xavo.vercel.app",
            "https://xavo-rho.vercel.app",
        ]
    )
    admin_api_key: str = Field(
        default="",
        description="Optional bearer/header key required for POST /api/v1/audit/run.",
    )
    telemetry_ingest_key: str = Field(
        default="",
        description="Required X-API-Key secret for POST /api/v1/telemetry/ingest (falls back to admin_api_key).",
    )
    audit_rate_limit_per_minute: int = Field(default=6, ge=1, le=120)


class XavoSettings(BaseSettings):
    """Top-level Xavo backend settings."""

    model_config = SettingsConfigDict(
        env_prefix="XAVO_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    db_path: Path = Field(default=Path("data/xavo.db"))
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(default="INFO")
    chain: ChainSettings = Field(default_factory=ChainSettings)
    scoring: ScoringSettings = Field(default_factory=ScoringSettings)
    target: TargetSettings = Field(default_factory=TargetSettings)
    miner: MinerSettings = Field(default_factory=MinerSettings)
    validator: ValidatorSettings = Field(default_factory=ValidatorSettings)
    api: ApiSettings = Field(default_factory=ApiSettings)
