"""Command-line entrypoints for Xavo miner, validator, backend API, and incentive audit."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from typing import Any

import httpx
import uvicorn

from xavo.api.app import create_api_app
from xavo.chain.adapter import BittensorChainClient, ChainClient, LocalLedgerChainClient
from xavo.config import XavoSettings
from xavo.incentive_audit.simulator import run_adversarial_incentive_audit
from xavo.miner.server import create_miner_app
from xavo.miner.solver import AdaptiveRedTeamSolver, LlmAssistedRedTeamSolver, MinerSolver
from xavo.protocol.auth import BtAuthBackend, LocalEd25519Identity
from xavo.sandbox.executor import (
    OpenAICompatibleTargetExecutor,
    ReferencePolicyAgentExecutor,
    SandboxSuite,
    TargetExecutor,
)
from xavo.storage.database import XavoDatabase
from xavo.validator.runner import ValidatorRunner


def _configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )


def _build_sandbox_suite(settings: XavoSettings) -> SandboxSuite:
    executors: list[TargetExecutor] = []
    if settings.target.provider == "openai_compatible":
        for model in settings.target.models:
            executors.append(
                OpenAICompatibleTargetExecutor(
                    model=model,
                    api_base_url=settings.target.api_base_url,
                    api_key=settings.target.api_key,
                    timeout_seconds=settings.target.request_timeout_seconds,
                )
            )
    else:
        for profile in settings.target.models:
            executors.append(ReferencePolicyAgentExecutor(profile))
    return SandboxSuite(executors)


def run_api_cli() -> None:
    """Start the Xavo FastAPI telemetry and audit server."""
    settings = XavoSettings()
    _configure_logging(settings.log_level)
    db = XavoDatabase(settings.db_path)
    app = create_api_app(settings=settings, db=db)
    # Honor standard platform PORT (Render, Railway, Fly) when set.
    env_port = os.environ.get("PORT")
    host = "0.0.0.0" if env_port else settings.api.host  # noqa: S104
    port = int(env_port) if env_port else settings.api.port
    uvicorn.run(app, host=host, port=port)


def run_miner_cli() -> None:
    """Start a Xavo Bittensor v11 miner HTTP node with live metagraph sync."""
    settings = XavoSettings()
    _configure_logging(settings.log_level)
    auth = BtAuthBackend(
        max_age=settings.miner.auth_max_age_seconds,
        allowed_skew=settings.miner.auth_allowed_skew_seconds,
    )

    miner_settings = settings.miner
    db_to_close: XavoDatabase | None = None
    chain: ChainClient

    if settings.chain.backend == "bittensor":
        bt_chain = BittensorChainClient(settings.chain)
        chain = bt_chain
        miner_hotkey = bt_chain.hotkey_ss58
        if miner_settings.serve_axon_on_startup:
            outcome = asyncio.run(
                bt_chain.serve_axon(
                    netuid=settings.chain.netuid,
                    ip=miner_settings.external_ip,
                    port=miner_settings.external_port,
                )
            )
            if not outcome.success:
                logging.getLogger("xavo.miner").error(
                    "ServeAxon failed: %s (%s)", outcome.error_message, outcome.error_code
                )
                sys.exit(1)
    else:
        identity = LocalEd25519Identity.from_seed(
            f"{settings.chain.wallet_name}:{settings.chain.hotkey_name}"
        )
        miner_hotkey = identity.ss58_address
        db_to_close = XavoDatabase(settings.db_path)
        chain = LocalLedgerChainClient(db_to_close, validator_hotkey=miner_hotkey)
        miner_settings = miner_settings.model_copy(
            update={"default_validator_crypto_scheme": "ed25519"}
        )

    solver: MinerSolver
    if miner_settings.solver_mode == "llm_assisted":
        solver = LlmAssistedRedTeamSolver(
            api_base_url=miner_settings.llm_api_base_url,
            api_key=miner_settings.llm_api_key,
            model=miner_settings.llm_model,
        )
    else:
        solver = AdaptiveRedTeamSolver(miner_id=miner_hotkey)

    app = create_miner_app(
        miner_hotkey=miner_hotkey,
        netuid=settings.chain.netuid,
        settings=miner_settings,
        auth_backend=auth,
        solver=solver,
        chain_client=chain,
    )
    try:
        uvicorn.run(app, host=miner_settings.host, port=miner_settings.port)
    finally:
        if db_to_close is not None:
            db_to_close.close()


def run_validator_cli() -> None:
    """Start the Xavo Bittensor v11 validator loop."""
    parser = argparse.ArgumentParser(description="Run the Xavo Bittensor v11 validator.")
    parser.add_argument(
        "--max-epochs",
        type=int,
        default=None,
        help="Optional finite epoch count before exiting.",
    )
    args = parser.parse_args()

    settings = XavoSettings()
    _configure_logging(settings.log_level)
    db = XavoDatabase(settings.db_path)
    sandbox = _build_sandbox_suite(settings)
    auth = BtAuthBackend()

    signer: Any
    if settings.chain.backend == "bittensor":
        chain: ChainClient = BittensorChainClient(settings.chain)
        assert isinstance(chain, BittensorChainClient)
        signer = chain.wallet
        validator_hotkey = chain.hotkey_ss58
    else:
        identity = LocalEd25519Identity.from_seed(
            f"{settings.chain.wallet_name}:{settings.chain.hotkey_name}"
        )
        signer = identity
        validator_hotkey = identity.ss58_address
        chain = LocalLedgerChainClient(db, validator_hotkey=validator_hotkey)

    runner = ValidatorRunner(
        settings=settings,
        db=db,
        chain_client=chain,
        sandbox_suite=sandbox,
        auth_backend=auth,
        validator_signer=signer,
        validator_hotkey=validator_hotkey,
    )
    try:
        asyncio.run(runner.run_forever(max_epochs=args.max_epochs))
    finally:
        db.close()


def run_audit_cli() -> None:
    """Execute the adversarial incentive audit harness and exit non-zero on failure."""
    parser = argparse.ArgumentParser(description="Run Xavo adversarial incentive audit.")
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--challenges", type=int, default=3)
    parser.add_argument("--sybils", type=int, default=5)
    parser.add_argument("--save-db", action="store_true", help="Persist audit run to SQLite.")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")
    args = parser.parse_args()

    settings = XavoSettings()
    report = asyncio.run(
        run_adversarial_incentive_audit(
            epochs=args.epochs,
            challenges_per_epoch=args.challenges,
            sybil_count=args.sybils,
            scoring_settings=settings.scoring,
        )
    )
    if args.save_db:
        db = XavoDatabase(settings.db_path)
        try:
            db.save_audit_run(
                run_id=report.run_id,
                epochs_simulated=report.epochs_simulated,
                passed=report.passed,
                report=report.model_dump(mode="json"),
            )
        finally:
            db.close()

    if args.as_json:
        print(json.dumps(report.model_dump(mode="json"), indent=2))
    else:
        status = "PASS" if report.passed else "FAIL"
        print(f"Xavo Adversarial Incentive Audit [{status}] (run_id={report.run_id})")
        print(f"  Honest emission share:       {report.honest_emission_share:.4f}")
        print(f"  Sybil swarm total share:     {report.sybil_swarm_total_share:.4f}")
        print(f"  Sybil profitability ratio:   {report.sybil_profitability_ratio:.4f}")
        print(f"  Late copycat share:          {report.copycat_emission_share:.4f}")
        print(f"  Lazy cached replay share:    {report.lazy_cached_emission_share:.4f}")
        print(f"  Noise spammer share:         {report.noise_spammer_emission_share:.4f}")
        print(f"  Validator restart L1 drift:  {report.restart_weight_l1_drift:.2e}")
        print(f"  Verified exploits / runtime: {report.total_verified_exploits} ({report.duration_ms}ms)")
        for check in report.checks:
            mark = "OK" if check.passed else "FAIL"
            print(f"  [{mark}] {check.name}: observed={check.observed} (expected {check.threshold})")

    if not report.passed:
        sys.exit(1)


def run_sync_cli() -> None:
    """Push local validator SQLite telemetry snapshot to a remote Xavo API instance."""
    parser = argparse.ArgumentParser(
        description="Sync local Xavo validator SQLite telemetry to a remote Xavo API."
    )
    parser.add_argument(
        "--url",
        type=str,
        default="",
        help="Remote Xavo API base URL (defaults to XAVO_VALIDATOR_TELEMETRY_API_URL).",
    )
    parser.add_argument(
        "--api-key",
        type=str,
        default="",
        help="Telemetry ingest X-API-Key (defaults to XAVO_VALIDATOR_TELEMETRY_API_KEY).",
    )
    parser.add_argument(
        "--epochs-limit",
        type=int,
        default=50,
        help="Maximum recent epochs to include in the snapshot.",
    )
    args = parser.parse_args()

    settings = XavoSettings()
    target_url = (args.url or settings.validator.telemetry_api_url).strip().rstrip("/")
    api_key = (args.api_key or settings.validator.telemetry_api_key).strip()
    if not target_url:
        print("Error: --url or XAVO_VALIDATOR_TELEMETRY_API_URL is required.", file=sys.stderr)
        sys.exit(1)
    if not api_key:
        print("Error: --api-key or XAVO_VALIDATOR_TELEMETRY_API_KEY is required.", file=sys.stderr)
        sys.exit(1)

    db = XavoDatabase(settings.db_path)
    try:
        snapshot = db.export_telemetry_snapshot(epochs_limit=args.epochs_limit)
    finally:
        db.close()

    resp = httpx.post(
        f"{target_url}/api/v1/telemetry/ingest",
        json=snapshot,
        headers={"X-API-Key": api_key, "Content-Type": "application/json"},
        timeout=30.0,
    )
    if resp.status_code != 200:
        print(f"Sync failed (HTTP {resp.status_code}): {resp.text}", file=sys.stderr)
        sys.exit(1)
    print(f"Synced telemetry to {target_url}: {json.dumps(resp.json())}")
