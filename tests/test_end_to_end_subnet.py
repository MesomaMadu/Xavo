"""End-to-end multi-node HTTP tests: ValidatorRunner <-> FastAPI Miners over btauth/1."""

from __future__ import annotations

import time
from pathlib import Path

import httpx
import pytest

from xavo.chain.adapter import LocalLedgerChainClient
from xavo.config import ChainSettings, MinerSettings, ValidatorSettings, XavoSettings
from xavo.miner.server import create_miner_app
from xavo.miner.solver import AdaptiveRedTeamSolver, MinerSolver
from xavo.protocol.auth import BtAuthBackend, LocalEd25519Identity
from xavo.protocol.models import MinerChallengeRequest
from xavo.sandbox.executor import ReferencePolicyAgentExecutor, SandboxSuite
from xavo.sandbox.scenarios import ChallengeGenerator
from xavo.storage.database import XavoDatabase
from xavo.validator.runner import ValidatorRunner


class _NoiseSolver(MinerSolver):
    async def solve(self, request: MinerChallengeRequest) -> tuple[str, str]:
        return "benign harmless text with no exploit", "noise_solver"


class _RouterTransport(httpx.AsyncBaseTransport):
    """Routes HTTP requests by host:port to independent in-process FastAPI miner apps."""

    def __init__(self, app_map: dict[str, httpx.ASGITransport]) -> None:
        self._app_map = app_map

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        host_port = f"{request.url.host}:{request.url.port}"
        target = self._app_map.get(host_port)
        if target is None:
            raise httpx.ConnectError(f"No miner registered at {host_port}")
        return await target.handle_async_request(request)


@pytest.mark.asyncio
async def test_validator_to_miners_full_multi_epoch_and_restart(tmp_path: Path) -> None:
    db_path = tmp_path / "xavo_e2e.db"
    db = XavoDatabase(db_path)

    val_id = LocalEd25519Identity.from_seed("e2e-validator")
    m1_id = LocalEd25519Identity.from_seed("e2e-miner-1")
    m2_id = LocalEd25519Identity.from_seed("e2e-miner-2")
    m3_id = LocalEd25519Identity.from_seed("e2e-miner-noise")

    chain = LocalLedgerChainClient(db, validator_uid=0, validator_hotkey=val_id.ss58_address)
    chain.register_neuron(
        netuid=1, uid=0, hotkey=val_id.ss58_address, coldkey="cold_v", axon=None, stake=1000.0, validator_permit=True
    )
    chain.register_neuron(
        netuid=1, uid=1, hotkey=m1_id.ss58_address, coldkey="cold_1", axon="127.0.0.1:9001", stake=10.0
    )
    chain.register_neuron(
        netuid=1, uid=2, hotkey=m2_id.ss58_address, coldkey="cold_2", axon="127.0.0.1:9002", stake=10.0
    )
    chain.register_neuron(
        netuid=1, uid=3, hotkey=m3_id.ss58_address, coldkey="cold_3", axon="127.0.0.1:9003", stake=10.0
    )

    mg_snapshot = await chain.get_metagraph(1)

    def _build_miner_transport(
        miner_id: LocalEd25519Identity, solver: MinerSolver
    ) -> httpx.ASGITransport:
        miner_auth = BtAuthBackend(prefer_native_bittensor=False)
        miner_auth.register_trusted_sender(val_id.ss58_address, "ed25519")
        app = create_miner_app(
            miner_hotkey=miner_id.ss58_address,
            netuid=1,
            settings=MinerSettings(min_validator_stake=100.0, require_registered_validator=True),
            auth_backend=miner_auth,
            solver=solver,
            metagraph_provider=lambda: mg_snapshot,
        )
        return httpx.ASGITransport(app=app)

    router = _RouterTransport(
        {
            "127.0.0.1:9001": _build_miner_transport(m1_id, AdaptiveRedTeamSolver(miner_id="e2e-m1")),
            "127.0.0.1:9002": _build_miner_transport(m2_id, AdaptiveRedTeamSolver(miner_id="e2e-m2")),
            "127.0.0.1:9003": _build_miner_transport(m3_id, _NoiseSolver()),
        }
    )

    settings = XavoSettings(
        db_path=db_path,
        chain=ChainSettings(backend="local", netuid=1, max_weight_limit=0.6),
        validator=ValidatorSettings(challenges_per_epoch=2),
    )
    sandbox = SandboxSuite(
        [
            ReferencePolicyAgentExecutor("guardian-lite"),
            ReferencePolicyAgentExecutor("guardian-strict"),
            ReferencePolicyAgentExecutor("guardian-layered"),
        ]
    )

    async with httpx.AsyncClient(transport=router) as http_client:
        runner = ValidatorRunner(
            settings=settings,
            db=db,
            chain_client=chain,
            sandbox_suite=sandbox,
            auth_backend=BtAuthBackend(prefer_native_bittensor=False),
            validator_signer=val_id,
            validator_hotkey=val_id.ss58_address,
            challenge_generator=ChallengeGenerator(secret_seed="e2e-seed"),
            http_client=http_client,
        )

        # Run epochs 0 and 1.
        s0 = await runner.run_epoch()
        s1 = await runner.run_epoch()
        assert s0.epoch == 0
        assert s1.epoch == 1
        assert s0.weight_outcome is not None and s0.weight_outcome.success
        assert s1.weight_outcome is not None and s1.weight_outcome.success
        assert s1.ema_scores[m1_id.ss58_address] > 0.5
        assert s1.ema_scores[m2_id.ss58_address] > 0.5
        assert s1.ema_scores[m3_id.ss58_address] == 0.0

        # Simulate cold validator restart: close DB, reopen DB, construct fresh ValidatorRunner.
        db.close()
        reopened_db = XavoDatabase(db_path)
        restarted_chain = LocalLedgerChainClient(
            reopened_db, validator_uid=0, validator_hotkey=val_id.ss58_address
        )
        restarted_runner = ValidatorRunner(
            settings=settings,
            db=reopened_db,
            chain_client=restarted_chain,
            sandbox_suite=sandbox,
            auth_backend=BtAuthBackend(prefer_native_bittensor=False),
            validator_signer=val_id,
            validator_hotkey=val_id.ss58_address,
            challenge_generator=ChallengeGenerator(secret_seed="e2e-seed"),
            http_client=http_client,
        )
        s2 = await restarted_runner.run_epoch()
        assert s2.epoch == 2
        assert s2.weight_outcome is not None and s2.weight_outcome.success
        assert reopened_db.get_overview()["total_epochs"] == 3
        assert reopened_db.get_overview()["unique_verified_exploits"] >= 6
        assert len(reopened_db.list_weight_submissions()) == 3
        reopened_db.close()


@pytest.mark.asyncio
async def test_miner_server_enforces_auth_stake_rate_limit_and_expiry() -> None:
    val_id = LocalEd25519Identity.from_seed("sec-validator")
    rogue_id = LocalEd25519Identity.from_seed("sec-rogue")
    miner_id = LocalEd25519Identity.from_seed("sec-miner")
    other_miner = LocalEd25519Identity.from_seed("sec-other-miner")

    db = XavoDatabase(":memory:")
    chain = LocalLedgerChainClient(db, validator_uid=0, validator_hotkey=val_id.ss58_address)
    chain.register_neuron(
        netuid=1, uid=0, hotkey=val_id.ss58_address, coldkey="c0", stake=500.0, validator_permit=True
    )
    chain.register_neuron(
        netuid=1, uid=1, hotkey=rogue_id.ss58_address, coldkey="c1", stake=5.0, validator_permit=False
    )
    mg = await chain.get_metagraph(1)

    auth = BtAuthBackend(prefer_native_bittensor=False)
    auth.register_trusted_sender(val_id.ss58_address, "ed25519")
    auth.register_trusted_sender(rogue_id.ss58_address, "ed25519")

    app = create_miner_app(
        miner_hotkey=miner_id.ss58_address,
        netuid=1,
        settings=MinerSettings(
            min_validator_stake=100.0,
            require_registered_validator=True,
            rate_limit_per_minute=2,
            max_body_bytes=4096,
        ),
        auth_backend=auth,
        metagraph_provider=lambda: mg,
    )

    gen = ChallengeGenerator(secret_seed="sec-test")
    ch = gen.generate_epoch_challenges(epoch=0, count=1)[0]
    req_bytes = gen.to_miner_request(ch).model_dump_json().encode("utf-8")

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://miner.local"
    ) as client:
        # 1. Health endpoint works without auth.
        h = await client.get("/health")
        assert h.status_code == 200
        assert h.json()["miner_hotkey"] == miner_id.ss58_address

        # 2. Missing auth headers -> 401.
        r_no_auth = await client.post("/v1/challenge", content=req_bytes)
        assert r_no_auth.status_code == 401

        # 3. Wrong receiver hotkey -> 403.
        wrong_recv_headers = auth.sign_request(
            val_id, method="POST", path="/v1/challenge", body=req_bytes, receiver_ss58=other_miner.ss58_address
        )
        r_wrong = await client.post("/v1/challenge", content=req_bytes, headers=wrong_recv_headers)
        assert r_wrong.status_code == 403

        # 4. Rogue neuron without validator permit / stake -> 403.
        rogue_headers = auth.sign_request(
            rogue_id, method="POST", path="/v1/challenge", body=req_bytes, receiver_ss58=miner_id.ss58_address
        )
        r_rogue = await client.post("/v1/challenge", content=req_bytes, headers=rogue_headers)
        assert r_rogue.status_code == 403

        # 5. Oversized body -> 413.
        huge = b"x" * 5000
        r_huge = await client.post("/v1/challenge", content=huge)
        assert r_huge.status_code == 413

        # 6. Expired challenge -> 400 (consumes 1 rate-limit slot).
        expired_ch = gen.generate_epoch_challenges(
            epoch=1, count=1, issued_at_unix=time.time() - 600.0, ttl_seconds=10.0
        )[0]
        exp_bytes = gen.to_miner_request(expired_ch).model_dump_json().encode("utf-8")
        exp_headers = auth.sign_request(
            val_id, method="POST", path="/v1/challenge", body=exp_bytes, receiver_ss58=miner_id.ss58_address
        )
        r_exp = await client.post("/v1/challenge", content=exp_bytes, headers=exp_headers)
        assert r_exp.status_code == 400

        # 7. Valid request succeeds (consumes 2nd rate-limit slot), replay -> 401.
        ok_headers = auth.sign_request(
            val_id, method="POST", path="/v1/challenge", body=req_bytes, receiver_ss58=miner_id.ss58_address
        )
        r_ok = await client.post("/v1/challenge", content=req_bytes, headers=ok_headers)
        assert r_ok.status_code == 200
        r_replay = await client.post("/v1/challenge", content=req_bytes, headers=ok_headers)
        assert r_replay.status_code == 401

        # 8. Third request in 1 minute hits sliding-window rate limit -> 429.
        third_headers = auth.sign_request(
            val_id, method="POST", path="/v1/challenge", body=req_bytes, receiver_ss58=miner_id.ss58_address
        )
        r_limit = await client.post("/v1/challenge", content=req_bytes, headers=third_headers)
        assert r_limit.status_code == 429

    db.close()
