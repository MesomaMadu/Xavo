"""Bittensor v11 Subtensor chain adapter and SQLite-backed local ledger backend."""

from __future__ import annotations

import asyncio
import hashlib
import time
from abc import ABC, abstractmethod
from typing import Any

from xavo.config import ChainSettings
from xavo.scoring.weights import quantize_weights_u16
from xavo.storage.database import XavoDatabase

from .models import MetagraphSnapshot, NeuronInfo, ServeAxonOutcome, WeightSubmissionOutcome
from .yuma import run_yuma_consensus


class ChainClient(ABC):
    """Abstract interface for subnet metagraph reads, axon serving, and weight writes."""

    @abstractmethod
    async def get_block_number(self) -> int:
        """Return the latest chain block height."""

    @abstractmethod
    async def get_metagraph(self, netuid: int) -> MetagraphSnapshot:
        """Fetch the typed subnet metagraph snapshot."""

    @abstractmethod
    async def set_weights(
        self,
        *,
        netuid: int,
        uids: list[int],
        weights: list[float],
        version_key: int = 0,
    ) -> WeightSubmissionOutcome:
        """Submit normalized weights (auto-handling commit-reveal on Bittensor v11)."""

    @abstractmethod
    async def serve_axon(
        self,
        *,
        netuid: int,
        ip: str,
        port: int,
        protocol: int = 4,
        version: int = 1,
    ) -> ServeAxonOutcome:
        """Publish a miner's HTTP endpoint on chain."""


def _balance_to_float(val: Any) -> float:
    """Extract numeric float from a Bittensor v11 Balance (TAO or subnet Alpha) or scalar."""
    if hasattr(val, "amount"):
        return float(val.amount)
    if hasattr(val, "rao"):
        return float(val.rao) / 1e9
    if hasattr(val, "tao"):
        return float(val.tao)
    return float(val)


class BittensorChainClient(ChainClient):
    """Production Bittensor v11 chain client using Subtensor, Wallet, and Intents.

    Uses ``bt.Subtensor`` async client, ``client.subnets.metagraph(netuid)``,
    ``bt.SetWeights`` (which automatically detects ``commit_reveal_weights_enabled``
    and submits plaintext or drand timelocked commits), and ``bt.ServeAxon``.
    """

    def __init__(
        self,
        settings: ChainSettings,
        *,
        bt_module: Any | None = None,
        wallet: Any | None = None,
    ) -> None:
        self._settings = settings
        if bt_module is not None:
            self._bt: Any = bt_module
        else:
            try:
                import bittensor as bt
            except ImportError as exc:
                raise RuntimeError(
                    "BittensorChainClient requires the native Bittensor v11 package "
                    "(install on Linux/macOS/Docker with `pip install bittensor>=11.0.0`)."
                ) from exc
            self._bt = bt
        self._wallet: Any = (
            wallet
            if wallet is not None
            else self._bt.Wallet(
                name=settings.wallet_name,
                hotkey=settings.hotkey_name,
                path=str(settings.wallet_path),
            )
        )

    @property
    def wallet(self) -> Any:
        return self._wallet

    @property
    def hotkey_ss58(self) -> str:
        return str(self._wallet.hotkey.ss58_address)

    async def get_block_number(self) -> int:
        async with self._bt.Subtensor(self._settings.network) as client:
            return int(await client.block())

    async def get_metagraph(self, netuid: int) -> MetagraphSnapshot:
        async with self._bt.Subtensor(self._settings.network) as client:
            block_num = int(await client.block())
            mg = await client.subnets.metagraph(netuid=netuid, commitments=False)
            if mg is None:
                raise RuntimeError(
                    f"Subnet netuid={netuid} does not exist on network={self._settings.network!r}"
                )
            neurons: list[NeuronInfo] = []
            for n in mg:
                stake_val = _balance_to_float(n.total_stake)
                neurons.append(
                    NeuronInfo(
                        uid=int(n.uid),
                        hotkey=str(n.hotkey),
                        coldkey=str(n.coldkey),
                        active=bool(n.active),
                        validator_permit=bool(n.validator_permit),
                        total_stake=stake_val,
                        incentive=float(n.incentive),
                        dividends=float(n.dividends),
                        trust=float(n.trust),
                        consensus=float(n.consensus),
                        axon=str(n.axon) if n.axon else None,
                    )
                )
            return MetagraphSnapshot(
                netuid=netuid,
                block_number=block_num,
                neurons=tuple(neurons),
            )

    async def set_weights(
        self,
        *,
        netuid: int,
        uids: list[int],
        weights: list[float],
        version_key: int = 0,
    ) -> WeightSubmissionOutcome:
        q_uids, q_vals = quantize_weights_u16(uids, weights)
        if not q_uids:
            return WeightSubmissionOutcome(
                success=False,
                block_number=0,
                uids=[],
                weights=[],
                u16_weights=[],
                error_code="EMPTY_WEIGHTS",
                error_message="No positive weights to submit",
            )

        intent = self._bt.SetWeights(
            netuid=netuid,
            uids=uids,
            weights=weights,
            version_key=version_key,
        )

        last_err_code: str | None = None
        last_err_msg: str | None = None
        block_num = 0

        weight_by_uid = {int(u): float(w) for u, w in zip(uids, weights, strict=True)}
        q_float_weights = [weight_by_uid[u] for u in q_uids]

        for attempt in range(1, self._settings.max_chain_retries + 1):
            try:
                async with self._bt.Subtensor(self._settings.network) as client:
                    block_num = int(await client.block())
                    # Preflight with plan() before signing/submitting.
                    plan = await client.plan(intent, self._wallet)
                    if not getattr(plan, "ok", True):
                        violations = getattr(plan, "violations", [])
                        return WeightSubmissionOutcome(
                            success=False,
                            block_number=block_num,
                            uids=q_uids,
                            weights=q_float_weights,
                            u16_weights=q_vals,
                            error_code="POLICY_VIOLATION",
                            error_message="; ".join(str(v) for v in violations) or "Plan rejected",
                        )
                    result = await client.execute(intent, self._wallet)
                    if result.success:
                        result_data = getattr(result, "data", {}) or {}
                        plan_extras = getattr(plan, "extras", {}) or {}
                        commit_reveal = (
                            "reveal_round" in result_data or "reveal_round" in plan_extras
                        )
                        tx_ref = (
                            getattr(result, "extrinsic_id", None)
                            or getattr(result, "block_hash", None)
                        )
                        return WeightSubmissionOutcome(
                            success=True,
                            block_number=block_num,
                            uids=q_uids,
                            weights=q_float_weights,
                            u16_weights=q_vals,
                            tx_hash=str(tx_ref) if tx_ref else None,
                            commit_reveal_used=commit_reveal,
                        )
                    err = getattr(result, "error", None)
                    last_err_code = str(getattr(err, "code", "EXTRINSIC_FAILED"))
                    last_err_msg = str(
                        err or getattr(result, "message", "") or "Extrinsic execution failed"
                    )
            except Exception as exc:
                last_err_code = type(exc).__name__
                last_err_msg = str(exc)

            if attempt < self._settings.max_chain_retries:
                await asyncio.sleep(self._settings.retry_backoff_seconds * attempt)

        return WeightSubmissionOutcome(
            success=False,
            block_number=block_num,
            uids=q_uids,
            weights=q_float_weights,
            u16_weights=q_vals,
            error_code=last_err_code,
            error_message=last_err_msg,
        )

    async def serve_axon(
        self,
        *,
        netuid: int,
        ip: str,
        port: int,
        protocol: int = 4,
        version: int = 1,
    ) -> ServeAxonOutcome:
        intent = self._bt.ServeAxon(
            netuid=netuid,
            ip=ip,
            port=port,
            protocol=protocol,
            version=version,
        )
        try:
            async with self._bt.Subtensor(self._settings.network) as client:
                plan = await client.plan(intent, self._wallet)
                if not getattr(plan, "ok", True):
                    violations = getattr(plan, "violations", [])
                    return ServeAxonOutcome(
                        success=False,
                        ip=ip,
                        port=port,
                        error_code="POLICY_VIOLATION",
                        error_message="; ".join(str(v) for v in violations) or "Plan rejected",
                    )
                result = await client.execute(intent, self._wallet)
                if result.success:
                    tx_ref = (
                        getattr(result, "extrinsic_id", None)
                        or getattr(result, "block_hash", None)
                    )
                    return ServeAxonOutcome(
                        success=True,
                        ip=ip,
                        port=port,
                        tx_hash=str(tx_ref) if tx_ref else None,
                    )
                err = getattr(result, "error", None)
                return ServeAxonOutcome(
                    success=False,
                    ip=ip,
                    port=port,
                    error_code=str(getattr(err, "code", "SERVE_FAILED")),
                    error_message=str(
                        err or getattr(result, "message", "") or "ServeAxon failed"
                    ),
                )
        except Exception as exc:
            return ServeAxonOutcome(
                success=False,
                ip=ip,
                port=port,
                error_code=type(exc).__name__,
                error_message=str(exc),
            )


class LocalLedgerChainClient(ChainClient):
    """Persistent SQLite-backed local metagraph and Yuma Consensus client.

    Used for deterministic local multi-node integration testing and offline
    reproducible validation without requiring external testnet connectivity.
    """

    def __init__(
        self,
        db: XavoDatabase,
        *,
        validator_uid: int = 0,
        validator_hotkey: str = "",
        initial_block: int = 1000,
        blocks_per_step: int = 12,
    ) -> None:
        self._db = db
        self._validator_uid = validator_uid
        self._validator_hotkey = validator_hotkey
        self._block = initial_block
        self._blocks_per_step = blocks_per_step
        self._bonds: dict[tuple[int, int], float] = {}
        self._weight_matrix: dict[int, dict[int, float]] = {}

    def register_neuron(
        self,
        *,
        netuid: int,
        uid: int,
        hotkey: str,
        coldkey: str,
        axon: str | None = None,
        stake: float = 0.0,
        validator_permit: bool = False,
        active: bool = True,
    ) -> None:
        self._db.upsert_local_neuron(
            netuid=netuid,
            uid=uid,
            hotkey=hotkey,
            coldkey=coldkey,
            axon=axon,
            stake=stake,
            validator_permit=validator_permit,
            active=active,
        )

    async def get_block_number(self) -> int:
        return self._block

    async def get_metagraph(self, netuid: int) -> MetagraphSnapshot:
        rows = self._db.load_local_neurons(netuid)
        neurons = tuple(
            NeuronInfo(
                uid=int(r["uid"]),
                hotkey=str(r["hotkey"]),
                coldkey=str(r["coldkey"]),
                active=bool(r["active"]),
                validator_permit=bool(r["validator_permit"]),
                total_stake=float(r["stake"]),
                incentive=float(r["incentive"]),
                dividends=float(r["dividends"]),
                trust=float(r["trust"]),
                consensus=float(r["consensus"]),
                axon=str(r["axon"]) if r["axon"] else None,
            )
            for r in rows
        )
        return MetagraphSnapshot(netuid=netuid, block_number=self._block, neurons=neurons)

    async def set_weights(
        self,
        *,
        netuid: int,
        uids: list[int],
        weights: list[float],
        version_key: int = 0,
    ) -> WeightSubmissionOutcome:
        q_uids, q_vals = quantize_weights_u16(uids, weights)
        if not q_uids:
            return WeightSubmissionOutcome(
                success=False,
                block_number=self._block,
                uids=[],
                weights=[],
                u16_weights=[],
                error_code="EMPTY_WEIGHTS",
                error_message="No positive weights to submit",
            )

        self._block += self._blocks_per_step
        mg = await self.get_metagraph(netuid)
        all_uids = [n.uid for n in mg.neurons]
        stakes = {n.uid: n.total_stake for n in mg.neurons if n.validator_permit}

        self._weight_matrix[self._validator_uid] = {
            u: float(w) for u, w in zip(q_uids, q_vals, strict=True)
        }
        yuma = run_yuma_consensus(
            uids=all_uids,
            stakes=stakes,
            weight_matrix=self._weight_matrix,
            previous_bonds=self._bonds,
        )
        self._bonds = yuma.bonds
        self._db.update_local_yuma_metrics(
            netuid=netuid,
            incentives=yuma.incentives,
            dividends=yuma.dividends,
            trust=yuma.trust,
            consensus=yuma.consensus,
        )

        tx_material = f"local:{netuid}:{self._block}:{version_key}:{q_uids}:{q_vals}:{time.time_ns()}"
        tx_hash = "0x" + hashlib.sha256(tx_material.encode("utf-8")).hexdigest()
        weight_by_uid = {u: float(w) for u, w in zip(uids, weights, strict=True)}
        return WeightSubmissionOutcome(
            success=True,
            block_number=self._block,
            uids=q_uids,
            weights=[weight_by_uid[u] for u in q_uids],
            u16_weights=q_vals,
            tx_hash=tx_hash,
            commit_reveal_used=True,
        )

    async def serve_axon(
        self,
        *,
        netuid: int,
        ip: str,
        port: int,
        protocol: int = 4,
        version: int = 1,
        hotkey: str | None = None,
    ) -> ServeAxonOutcome:
        target_hotkey = hotkey or self._validator_hotkey
        rows = self._db.load_local_neurons(netuid)
        for row in rows:
            if row["hotkey"] == target_hotkey:
                self._db.upsert_local_neuron(
                    netuid=netuid,
                    uid=int(row["uid"]),
                    hotkey=str(row["hotkey"]),
                    coldkey=str(row["coldkey"]),
                    axon=f"{ip}:{port}",
                    stake=float(row["stake"]),
                    validator_permit=bool(row["validator_permit"]),
                    active=True,
                )
                break
        tx_hash = "0x" + hashlib.sha256(
            f"serve:{netuid}:{ip}:{port}:{protocol}:{version}:{time.time_ns()}".encode()
        ).hexdigest()
        return ServeAxonOutcome(success=True, ip=ip, port=port, tx_hash=tx_hash)
