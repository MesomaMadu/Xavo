"""Contract tests verifying BittensorChainClient against exact Bittensor v11.3.12 APIs."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pytest

from xavo.chain.adapter import BittensorChainClient
from xavo.config import ChainSettings


@dataclass
class _FakeBalance:
    """Matches Bittensor v11 Balance where subnet alpha raises on .tao and exposes .amount/.alpha."""

    amount: float
    netuid: int = 1

    @property
    def alpha(self) -> float:
        return self.amount

    @property
    def tao(self) -> float:
        if self.netuid != 0:
            raise ValueError(f"This balance is subnet-{self.netuid} alpha, not TAO.")
        return self.amount


@dataclass
class _FakeNeuron:
    uid: int
    hotkey: str
    coldkey: str
    active: bool
    validator_permit: bool
    total_stake: _FakeBalance
    incentive: float = 0.0
    dividends: float = 0.0
    trust: float = 0.0
    consensus: float = 0.0
    axon: str | None = None


@dataclass
class _FakePlan:
    op: str
    ok: bool = True
    violations: list[str] = field(default_factory=list)
    extras: dict[str, Any] = field(default_factory=dict)


@dataclass
class _FakeChainError:
    code: str
    message: str

    def __str__(self) -> str:
        return self.message


@dataclass
class _FakeExtrinsicResult:
    success: bool
    message: str = ""
    block_hash: str | None = None
    extrinsic_id: str | None = None
    error: _FakeChainError | None = None
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class _FakeSetWeights:
    netuid: int
    uids: list[int]
    weights: list[float]
    version_key: int = 0


@dataclass
class _FakeServeAxon:
    netuid: int
    ip: str
    port: int
    protocol: int = 4
    version: int = 1


class _FakeHotkey:
    def __init__(self, ss58: str) -> None:
        self.ss58_address = ss58


class _FakeWallet:
    def __init__(self, name: str, hotkey: str, path: str) -> None:
        self.name = name
        self.hotkey_name = hotkey
        self.path = path
        self.hotkey = _FakeHotkey("5FakeValidatorHotkey11111111111111111111111111")


class _FakeSubnetsNamespace:
    def __init__(self, neurons: list[_FakeNeuron] | None) -> None:
        self._neurons = neurons
        self.calls: list[tuple[int, bool]] = []

    async def metagraph(self, netuid: int, *, commitments: bool = True) -> list[_FakeNeuron] | None:
        self.calls.append((netuid, commitments))
        return self._neurons


class _FakeAsyncClient:
    def __init__(
        self,
        *,
        block_num: int,
        neurons: list[_FakeNeuron] | None,
        plan_fn: Any = None,
        execute_fn: Any = None,
    ) -> None:
        self._block_num = block_num
        self.subnets = _FakeSubnetsNamespace(neurons)
        self._plan_fn = plan_fn
        self._execute_fn = execute_fn

    async def block(self) -> int:
        return self._block_num

    async def plan(self, intent: Any, wallet: Any) -> _FakePlan:
        if self._plan_fn is not None:
            return self._plan_fn(intent, wallet)  # type: ignore[no-any-return]
        return _FakePlan(op="ok")

    async def execute(self, intent: Any, wallet: Any) -> _FakeExtrinsicResult:
        if self._execute_fn is not None:
            return self._execute_fn(intent, wallet)  # type: ignore[no-any-return]
        return _FakeExtrinsicResult(success=True, extrinsic_id="1000-1")


class _FakeBtModule:
    Wallet = _FakeWallet
    SetWeights = _FakeSetWeights
    ServeAxon = _FakeServeAxon

    def __init__(self, client_factory: Any) -> None:
        self._client_factory = client_factory
        self.networks_connected: list[str] = []

    def Subtensor(self, network: str) -> Any:
        self.networks_connected.append(network)
        factory = self._client_factory

        class _Ctx:
            async def __aenter__(self) -> _FakeAsyncClient:
                return factory()  # type: ignore[no-any-return]

            async def __aexit__(self, *args: object) -> None:
                return None

        return _Ctx()


@pytest.mark.asyncio
async def test_bittensor_v11_metagraph_and_missing_subnet_error() -> None:
    neurons = [
        _FakeNeuron(
            uid=0,
            hotkey="5Val",
            coldkey="5ColdVal",
            active=True,
            validator_permit=True,
            total_stake=_FakeBalance(250.5),
            axon=None,
        ),
        _FakeNeuron(
            uid=1,
            hotkey="5Miner",
            coldkey="5ColdM",
            active=True,
            validator_permit=False,
            total_stake=_FakeBalance(12.0),
            axon="203.0.113.10:8091",
        ),
    ]
    fake_client = _FakeAsyncClient(block_num=51234, neurons=neurons)
    bt_mod = _FakeBtModule(lambda: fake_client)
    cfg = ChainSettings(backend="bittensor", network="test", netuid=42)

    adapter = BittensorChainClient(cfg, bt_module=bt_mod)
    assert await adapter.get_block_number() == 51234

    mg = await adapter.get_metagraph(42)
    assert mg.netuid == 42
    assert mg.block_number == 51234
    assert len(mg.neurons) == 2
    assert mg.neurons[0].total_stake == pytest.approx(250.5)
    assert mg.neurons[1].axon_url == "http://203.0.113.10:8091"
    assert fake_client.subnets.calls == [(42, False)]

    # Subnet returning None must raise explicit RuntimeError.
    none_bt = _FakeBtModule(lambda: _FakeAsyncClient(block_num=10, neurons=None))
    none_adapter = BittensorChainClient(cfg, bt_module=none_bt)
    with pytest.raises(RuntimeError, match="does not exist"):
        await none_adapter.get_metagraph(999)


@pytest.mark.asyncio
async def test_bittensor_v11_set_weights_commit_reveal_retry_and_policy_block() -> None:
    attempts = {"count": 0}

    def execute_with_retry(intent: Any, wallet: Any) -> _FakeExtrinsicResult:
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise ConnectionError("transient ws drop")
        return _FakeExtrinsicResult(
            success=True,
            extrinsic_id="60000-4",
            data={"reveal_round": 987654},
        )

    bt_mod = _FakeBtModule(
        lambda: _FakeAsyncClient(
            block_num=60000,
            neurons=[],
            plan_fn=lambda i, w: _FakePlan(op="set_weights", ok=True, extras={"reveal_round": 987654}),
            execute_fn=execute_with_retry,
        )
    )
    cfg = ChainSettings(
        backend="bittensor",
        network="test",
        netuid=7,
        max_chain_retries=3,
        retry_backoff_seconds=0.01,
    )
    adapter = BittensorChainClient(cfg, bt_module=bt_mod)

    # UID 1 has 0.0 weight (dropped during u16 quantization); UIDs 2 and 3 keep exact aligned floats.
    outcome = await adapter.set_weights(netuid=7, uids=[1, 2, 3], weights=[0.0, 0.25, 0.75], version_key=100)
    assert attempts["count"] == 2
    assert outcome.success is True
    assert outcome.commit_reveal_used is True
    assert outcome.tx_hash == "60000-4"
    assert outcome.uids == [2, 3]
    assert outcome.weights == pytest.approx([0.25, 0.75])
    assert outcome.u16_weights[-1] == 65535

    # Policy violation in plan() must fail fast without invoking execute().
    executed = {"called": False}

    def should_not_run(intent: Any, wallet: Any) -> _FakeExtrinsicResult:
        executed["called"] = True
        return _FakeExtrinsicResult(success=True)

    blocked_bt = _FakeBtModule(
        lambda: _FakeAsyncClient(
            block_num=60001,
            neurons=[],
            plan_fn=lambda i, w: _FakePlan(op="set_weights", ok=False, violations=["rate limit exceeded"]),
            execute_fn=should_not_run,
        )
    )
    blocked_adapter = BittensorChainClient(cfg, bt_module=blocked_bt)
    blocked = await blocked_adapter.set_weights(netuid=7, uids=[2], weights=[1.0])
    assert blocked.success is False
    assert blocked.error_code == "POLICY_VIOLATION"
    assert executed["called"] is False


@pytest.mark.asyncio
async def test_bittensor_v11_serve_axon_contract() -> None:
    captured: dict[str, Any] = {}

    def exec_fn(intent: Any, wallet: Any) -> _FakeExtrinsicResult:
        captured["intent"] = intent
        return _FakeExtrinsicResult(success=True, block_hash="0xdeadbeef")

    bt_mod = _FakeBtModule(
        lambda: _FakeAsyncClient(block_num=100, neurons=[], execute_fn=exec_fn)
    )
    cfg = ChainSettings(backend="bittensor", network="test", netuid=11)
    adapter = BittensorChainClient(cfg, bt_module=bt_mod)

    outcome = await adapter.serve_axon(netuid=11, ip="203.0.113.5", port=8091)
    assert outcome.success is True
    assert outcome.tx_hash == "0xdeadbeef"
    assert captured["intent"] == _FakeServeAxon(netuid=11, ip="203.0.113.5", port=8091, protocol=4, version=1)
