"""Typed chain and metagraph snapshots mirroring Bittensor v11 data structures."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class NeuronInfo:
    """Single neuron record normalized from Bittensor v11 MetagraphNeuron."""

    uid: int
    hotkey: str
    coldkey: str
    active: bool
    validator_permit: bool
    total_stake: float
    incentive: float = 0.0
    dividends: float = 0.0
    trust: float = 0.0
    consensus: float = 0.0
    axon: str | None = None

    @property
    def axon_url(self) -> str | None:
        """Return HTTP base URL for a serving neuron, or None if not advertising an axon."""
        if not self.axon:
            return None
        endpoint = self.axon.strip()
        if not endpoint or endpoint.startswith("0.0.0.0:") or endpoint.endswith(":0"):
            return None
        if endpoint.startswith(("http://", "https://")):
            return endpoint.rstrip("/")
        return f"http://{endpoint}"


@dataclass(frozen=True)
class MetagraphSnapshot:
    """Point-in-time snapshot of a subnet metagraph at a specific block."""

    netuid: int
    block_number: int
    neurons: tuple[NeuronInfo, ...] = field(default_factory=tuple)

    def by_hotkey(self, hotkey: str) -> NeuronInfo | None:
        for neuron in self.neurons:
            if neuron.hotkey == hotkey:
                return neuron
        return None

    def by_uid(self, uid: int) -> NeuronInfo | None:
        for neuron in self.neurons:
            if neuron.uid == uid:
                return neuron
        return None

    def serving_miners(self, *, exclude_hotkey: str | None = None) -> list[NeuronInfo]:
        """Return active neurons advertising a reachable axon endpoint."""
        return [
            n
            for n in self.neurons
            if n.active and n.axon_url is not None and n.hotkey != exclude_hotkey
        ]


@dataclass(frozen=True)
class WeightSubmissionOutcome:
    """Structured result from submitting validator weights on chain."""

    success: bool
    block_number: int
    uids: list[int]
    weights: list[float]
    u16_weights: list[int]
    tx_hash: str | None = None
    commit_reveal_used: bool = False
    error_code: str | None = None
    error_message: str | None = None


@dataclass(frozen=True)
class ServeAxonOutcome:
    """Structured result from publishing a miner axon endpoint on chain."""

    success: bool
    ip: str
    port: int
    tx_hash: str | None = None
    error_code: str | None = None
    error_message: str | None = None
