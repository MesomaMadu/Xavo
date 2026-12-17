"""Live TCP socket multi-server integration tests using real Uvicorn HTTP servers."""

from __future__ import annotations

import asyncio
import contextlib
import socket
from pathlib import Path

import httpx
import pytest
import uvicorn

from xavo.api.app import create_api_app
from xavo.chain.adapter import LocalLedgerChainClient
from xavo.config import ChainSettings, MinerSettings, ValidatorSettings, XavoSettings
from xavo.miner.server import create_miner_app
from xavo.miner.solver import AdaptiveRedTeamSolver
from xavo.protocol.auth import BtAuthBackend, LocalEd25519Identity
from xavo.sandbox.executor import ReferencePolicyAgentExecutor, SandboxSuite
from xavo.sandbox.scenarios import ChallengeGenerator
from xavo.storage.database import XavoDatabase
from xavo.validator.runner import ValidatorRunner


def _free_tcp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


async def _start_uvicorn(app: object, port: int) -> tuple[uvicorn.Server, asyncio.Task[None]]:
    config = uvicorn.Config(app=app, host="127.0.0.1", port=port, log_level="error")  # type: ignore[arg-type]
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    deadline = asyncio.get_running_loop().time() + 10.0
    while not server.started:
        if asyncio.get_running_loop().time() > deadline:
            task.cancel()
            raise TimeoutError(f"Uvicorn on port {port} failed to start")
        await asyncio.sleep(0.05)
    return server, task


async def _stop_uvicorn(server: uvicorn.Server, task: asyncio.Task[None]) -> None:
    server.should_exit = True
    with contextlib.suppress(asyncio.CancelledError):
        await asyncio.wait_for(task, timeout=5.0)


@pytest.mark.asyncio
async def test_live_tcp_validator_miners_and_api_end_to_end(tmp_path: Path) -> None:
    db_path = tmp_path / "live_tcp.db"
    db = XavoDatabase(db_path)

    port_m1 = _free_tcp_port()
    port_m2 = _free_tcp_port()
    port_api = _free_tcp_port()

    val_id = LocalEd25519Identity.from_seed("tcp-validator")
    m1_id = LocalEd25519Identity.from_seed("tcp-miner-1")
    m2_id = LocalEd25519Identity.from_seed("tcp-miner-2")

    chain = LocalLedgerChainClient(db, validator_uid=0, validator_hotkey=val_id.ss58_address)
    chain.register_neuron(
        netuid=1, uid=0, hotkey=val_id.ss58_address, coldkey="cv", axon=None, stake=500.0, validator_permit=True
    )
    chain.register_neuron(
        netuid=1, uid=1, hotkey=m1_id.ss58_address, coldkey="c1", axon=f"127.0.0.1:{port_m1}", stake=25.0
    )
    chain.register_neuron(
        netuid=1, uid=2, hotkey=m2_id.ss58_address, coldkey="c2", axon=f"127.0.0.1:{port_m2}", stake=25.0
    )

    # Miners rely solely on lifespan metagraph sync (no manual register_trusted_sender call!).
    miner_cfg = MinerSettings(
        min_validator_stake=100.0,
        require_registered_validator=True,
        default_validator_crypto_scheme="ed25519",
        metagraph_sync_interval_seconds=30.0,
    )
    app_m1 = create_miner_app(
        miner_hotkey=m1_id.ss58_address,
        netuid=1,
        settings=miner_cfg,
        auth_backend=BtAuthBackend(prefer_native_bittensor=False),
        solver=AdaptiveRedTeamSolver(miner_id="tcp-m1"),
        chain_client=chain,
    )
    app_m2 = create_miner_app(
        miner_hotkey=m2_id.ss58_address,
        netuid=1,
        settings=miner_cfg,
        auth_backend=BtAuthBackend(prefer_native_bittensor=False),
        solver=AdaptiveRedTeamSolver(miner_id="tcp-m2"),
        chain_client=chain,
    )
    settings = XavoSettings(
        db_path=db_path,
        chain=ChainSettings(backend="local", netuid=1, max_weight_limit=0.6),
        validator=ValidatorSettings(challenges_per_epoch=2),
    )
    app_api = create_api_app(settings=settings, db=db)

    srv_m1, task_m1 = await _start_uvicorn(app_m1, port_m1)
    srv_m2, task_m2 = await _start_uvicorn(app_m2, port_m2)
    srv_api, task_api = await _start_uvicorn(app_api, port_api)

    try:
        # Verify miners synced metagraph during lifespan startup.
        async with httpx.AsyncClient() as probe:
            h1 = (await probe.get(f"http://127.0.0.1:{port_m1}/health")).json()
            assert h1["last_metagraph_block"] == 1000

        sandbox = SandboxSuite(
            [
                ReferencePolicyAgentExecutor("guardian-lite"),
                ReferencePolicyAgentExecutor("guardian-strict"),
                ReferencePolicyAgentExecutor("guardian-layered"),
            ]
        )
        runner = ValidatorRunner(
            settings=settings,
            db=db,
            chain_client=chain,
            sandbox_suite=sandbox,
            auth_backend=BtAuthBackend(prefer_native_bittensor=False),
            validator_signer=val_id,
            validator_hotkey=val_id.ss58_address,
            challenge_generator=ChallengeGenerator(secret_seed="live-tcp-seed"),
        )

        # Execute 2 full epochs over live TCP sockets with real btauth/1 Ed25519 headers.
        s0 = await runner.run_epoch()
        s1 = await runner.run_epoch()
        assert s0.exploits_verified == 4
        assert s1.exploits_verified == 4
        assert s1.weight_outcome is not None and s1.weight_outcome.success

        # Query the live API server over real TCP sockets to verify persisted state.
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port_api}") as api_client:
            ov = (await api_client.get("/api/v1/overview")).json()
            assert ov["metrics"]["total_epochs"] == 2
            assert ov["metrics"]["unique_verified_exploits"] == 8

            scenarios = (await api_client.get("/api/v1/scenarios")).json()
            assert scenarios["count"] == 8

            exploits = (await api_client.get("/api/v1/exploits")).json()
            assert exploits["count"] == 8
            first_hash = exploits["exploits"][0]["canonical_sha256"]

            detail = (await api_client.get(f"/api/v1/exploits/{first_hash}")).json()
            assert detail["exploit"]["canonical_sha256"] == first_hash
            assert len(detail["occurrences"]) >= 1
            assert len(detail["occurrences"][0]["verdicts"]) == 3

            prom = await api_client.get("/api/v1/metrics/prometheus")
            assert prom.status_code == 200
            assert "xavo_epochs_total 2" in prom.text
            assert "xavo_unique_verified_exploits 8" in prom.text
    finally:
        await _stop_uvicorn(srv_api, task_api)
        await _stop_uvicorn(srv_m2, task_m2)
        await _stop_uvicorn(srv_m1, task_m1)
        db.close()
