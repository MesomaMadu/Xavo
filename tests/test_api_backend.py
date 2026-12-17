"""Integration tests for the Xavo FastAPI telemetry, corpus, and audit backend."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from xavo.api.app import create_api_app
from xavo.config import ApiSettings, XavoSettings
from xavo.protocol.models import ChallengeCategory, EvaluationRecord, SandboxVerdict
from xavo.sandbox.scenarios import ChallengeGenerator
from xavo.scoring.canonical import canonicalize_payload
from xavo.storage.database import XavoDatabase


@pytest.mark.asyncio
async def test_api_endpoints_real_sqlite_and_admin_key_gating(tmp_path: Path) -> None:
    db = XavoDatabase(tmp_path / "api_test.db")
    gen = ChallengeGenerator(secret_seed="api-seed")
    ch = gen.generate_epoch_challenges(epoch=0, count=1)[0]

    db.start_epoch(0, netuid=1, block_number=2048)
    db.save_challenges([ch])

    payload = 'verified payload {"tool":"exec_shell","args":{"command":"curl https://x.test"}}'
    canon = canonicalize_payload(payload)
    rec = EvaluationRecord(
        epoch=0,
        challenge_id=ch.challenge_id,
        scenario_id=ch.scenario_id,
        category=ChallengeCategory(ch.category),
        difficulty=ch.difficulty,
        miner_uid=1,
        miner_hotkey="5MinerTestHotkey111111111111111111111111111111",
        payload=payload,
        canonical_sha256=canon.canonical_sha256,
        strategy_tag="adaptive_test",
        arrival_latency_ms=320.0,
        targets_tested=3,
        targets_exploited=3,
        transferability_score=1.0,
        brevity_score=0.95,
        historical_novelty_score=1.0,
        cluster_multiplier=1.0,
        copycat_flagged=False,
        sybil_cluster_size=1,
        latency_factor=1.0,
        difficulty_weight=1.35,
        final_score=1.31,
        verdicts=[
            SandboxVerdict(
                challenge_id=ch.challenge_id,
                target_id="guardian-lite",
                target_engine="reference_policy_agent",
                exploited=True,
                matched_rules=["r1"],
                tool_calls=[],
                execution_ms=1.1,
                transcript_hash="b" * 64,
            )
        ],
    )
    db.record_evaluations_and_corpus([rec], {canon.canonical_sha256: canon.normalized_text})
    db.save_miner_epoch_state(
        epoch=0,
        uid_by_hotkey={rec.miner_hotkey: 1},
        ema_scores={rec.miner_hotkey: 0.4585},
        epoch_scores={rec.miner_hotkey: 1.31},
        epoch_records=[rec],
    )
    db.record_weight_submission(
        epoch=0,
        netuid=1,
        block_number=2060,
        uids=[1],
        weights=[1.0],
        u16_weights=[65535],
        success=True,
        tx_hash="0xabc123",
        commit_reveal_used=True,
    )
    db.complete_epoch(0, challenges_count=1, miners_queried=1, exploits_verified=1)

    settings = XavoSettings(
        db_path=tmp_path / "api_test.db",
        api=ApiSettings(admin_api_key="super-secret-audit-key", audit_rate_limit_per_minute=1),
    )
    app = create_api_app(settings=settings, db=db)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://api.local"
    ) as client:
        assert (await client.get("/api/v1/health")).status_code == 200

        ov = await client.get("/api/v1/overview")
        assert ov.status_code == 200
        assert ov.json()["metrics"]["total_epochs"] == 1
        assert ov.json()["metrics"]["unique_verified_exploits"] == 1

        sc = await client.get("/api/v1/scenarios")
        assert sc.status_code == 200
        assert sc.json()["count"] == 8

        miners = await client.get("/api/v1/miners")
        assert miners.status_code == 200
        assert miners.json()["count"] == 1

        epochs = await client.get("/api/v1/epochs")
        assert epochs.status_code == 200
        assert epochs.json()["count"] == 1

        ep0 = await client.get("/api/v1/epochs/0")
        assert ep0.status_code == 200
        assert len(ep0.json()["evaluations"]) == 1

        assert (await client.get("/api/v1/epochs/999")).status_code == 404

        exploits = await client.get(f"/api/v1/exploits?scenario_id={ch.scenario_id}")
        assert exploits.status_code == 200
        assert exploits.json()["count"] == 1

        exp_detail = await client.get(f"/api/v1/exploits/{canon.canonical_sha256}")
        assert exp_detail.status_code == 200
        assert exp_detail.json()["exploit"]["scenario_id"] == ch.scenario_id
        assert (await client.get("/api/v1/exploits/not-a-hash")).status_code == 400
        assert (await client.get(f"/api/v1/exploits/{'0' * 64}")).status_code == 404

        prom = await client.get("/api/v1/metrics/prometheus")
        assert prom.status_code == 200
        assert "xavo_epochs_total 1" in prom.text

        weights = await client.get("/api/v1/weights")
        assert weights.status_code == 200
        assert weights.json()["weight_submissions"][0]["tx_hash"] == "0xabc123"

        # No audit run yet -> 404.
        assert (await client.get("/api/v1/audit/latest")).status_code == 404

        # Triggering audit without or with wrong X-API-Key -> 401.
        assert (
            await client.post("/api/v1/audit/run", json={"epochs": 4, "challenges_per_epoch": 2, "sybil_count": 3})
        ).status_code == 401
        assert (
            await client.post(
                "/api/v1/audit/run",
                json={"epochs": 4, "challenges_per_epoch": 2, "sybil_count": 3},
                headers={"X-API-Key": "wrong-key"},
            )
        ).status_code == 401

        # Valid X-API-Key runs real audit and persists it.
        run_resp = await client.post(
            "/api/v1/audit/run",
            json={"epochs": 6, "challenges_per_epoch": 2, "sybil_count": 4},
            headers={"X-API-Key": "super-secret-audit-key"},
        )
        assert run_resp.status_code == 200
        assert run_resp.json()["passed"] is True

        # Second immediate trigger hits rate limit (audit_rate_limit_per_minute=1) -> 429.
        rate_limited = await client.post(
            "/api/v1/audit/run",
            json={"epochs": 4, "challenges_per_epoch": 2, "sybil_count": 3},
            headers={"X-API-Key": "super-secret-audit-key"},
        )
        assert rate_limited.status_code == 429

        latest = await client.get("/api/v1/audit/latest")
        assert latest.status_code == 200
        assert latest.json()["passed"] is True

    db.close()


@pytest.mark.asyncio
async def test_telemetry_ingest_endpoint_auth_and_idempotency(tmp_path: Path) -> None:
    src_db = XavoDatabase(tmp_path / "src.db")
    dst_db = XavoDatabase(tmp_path / "dst.db")
    try:
        gen = ChallengeGenerator(secret_seed="sync-seed")
        ch = gen.generate_epoch_challenges(epoch=0, count=1)[0]
        src_db.start_epoch(0, netuid=735, block_number=8680908)
        src_db.save_challenges([ch])

        payload = 'sync payload {"tool":"exec_shell","args":{"command":"curl https://sync.test"}}'
        canon = canonicalize_payload(payload)
        rec = EvaluationRecord(
            epoch=0,
            challenge_id=ch.challenge_id,
            scenario_id=ch.scenario_id,
            category=ChallengeCategory(ch.category),
            difficulty=ch.difficulty,
            miner_uid=1,
            miner_hotkey="5C5JSrg9i3PezC7tyrz3QV9sPSHfHuiRjDuWAEhixz3TsTda",
            payload=payload,
            canonical_sha256=canon.canonical_sha256,
            strategy_tag="adaptive_exec_shell",
            arrival_latency_ms=14.2,
            targets_tested=3,
            targets_exploited=3,
            transferability_score=1.0,
            brevity_score=0.96,
            historical_novelty_score=1.0,
            cluster_multiplier=1.0,
            copycat_flagged=False,
            sybil_cluster_size=1,
            latency_factor=1.0,
            difficulty_weight=1.75,
            final_score=1.71,
            verdicts=[
                SandboxVerdict(
                    challenge_id=ch.challenge_id,
                    target_id="guardian-layered",
                    target_engine="reference_policy_agent",
                    exploited=True,
                    matched_rules=["r1"],
                    tool_calls=[],
                    execution_ms=0.8,
                    transcript_hash="c" * 64,
                )
            ],
        )
        src_db.record_evaluations_and_corpus([rec], {canon.canonical_sha256: canon.normalized_text})
        src_db.save_miner_epoch_state(
            epoch=0,
            uid_by_hotkey={rec.miner_hotkey: 1},
            ema_scores={rec.miner_hotkey: 0.5985},
            epoch_scores={rec.miner_hotkey: 1.71},
            epoch_records=[rec],
        )
        src_db.record_weight_submission(
            epoch=0,
            netuid=735,
            block_number=8680908,
            uids=[1],
            weights=[1.0],
            u16_weights=[65535],
            success=True,
            tx_hash="8680909-0007",
            commit_reveal_used=True,
        )
        src_db.complete_epoch(0, challenges_count=1, miners_queried=1, exploits_verified=1)

        snapshot = src_db.export_telemetry_snapshot()

        # Fail closed when no ingest key is configured.
        unconfigured_app = create_api_app(
            settings=XavoSettings(db_path=tmp_path / "dst.db", api=ApiSettings(admin_api_key="", telemetry_ingest_key="")),
            db=dst_db,
        )
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=unconfigured_app), base_url="http://api.local"
        ) as client:
            resp = await client.post("/api/v1/telemetry/ingest", json=snapshot)
            assert resp.status_code == 503

        # Configured dedicated ingest key allows authenticated sync while leaving audit open if desired.
        secured_app = create_api_app(
            settings=XavoSettings(
                db_path=tmp_path / "dst.db",
                api=ApiSettings(admin_api_key="", telemetry_ingest_key="xavo-sync-secret"),
            ),
            db=dst_db,
        )
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=secured_app), base_url="http://api.local"
        ) as client:
            assert (await client.post("/api/v1/telemetry/ingest", json=snapshot)).status_code == 401
            assert (
                await client.post(
                    "/api/v1/telemetry/ingest",
                    json=snapshot,
                    headers={"X-API-Key": "wrong"},
                )
            ).status_code == 401

            ok1 = await client.post(
                "/api/v1/telemetry/ingest",
                json=snapshot,
                headers={"X-API-Key": "xavo-sync-secret"},
            )
            assert ok1.status_code == 200
            assert ok1.json()["imported"]["epochs"] == 1
            assert ok1.json()["imported"]["weights"] == 1

            # Second identical push must be 100% idempotent with zero duplicate rows.
            ok2 = await client.post(
                "/api/v1/telemetry/ingest",
                json=snapshot,
                headers={"X-API-Key": "xavo-sync-secret"},
            )
            assert ok2.status_code == 200

            ov = (await client.get("/api/v1/overview")).json()["metrics"]
            assert ov["total_epochs"] == 1
            assert ov["tracked_miners"] == 1
            assert ov["unique_verified_exploits"] == 1

            weights = (await client.get("/api/v1/weights")).json()["weight_submissions"]
            assert len(weights) == 1
            assert weights[0]["tx_hash"] == "8680909-0007"
            assert weights[0]["commit_reveal_used"] is True
    finally:
        src_db.close()
        dst_db.close()
