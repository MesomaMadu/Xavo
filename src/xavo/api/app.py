"""Production FastAPI REST backend exposing real Xavo SQLite state and live audits."""

from __future__ import annotations

import hmac
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from xavo import __version__
from xavo.config import XavoSettings
from xavo.incentive_audit.simulator import IncentiveAuditReport, run_adversarial_incentive_audit
from xavo.miner.server import SlidingWindowRateLimiter
from xavo.protocol.auth import BtAuthBackend
from xavo.sandbox.scenarios import SCENARIO_CATALOG
from xavo.scoring.engine import DIFFICULTY_WEIGHTS
from xavo.storage.database import XavoDatabase


class AuditRunRequest(BaseModel):
    """Parameters for triggering an executable adversarial incentive audit."""

    epochs: int = Field(default=10, ge=2, le=40)
    challenges_per_epoch: int = Field(default=3, ge=1, le=8)
    sybil_count: int = Field(default=5, ge=2, le=12)


class TelemetryIngestRequest(BaseModel):
    """Validated validator telemetry snapshot pushed to the remote explorer API."""

    epochs: list[dict[str, Any]] = Field(default_factory=list, max_length=200)
    challenges: list[dict[str, Any]] = Field(default_factory=list, max_length=2000)
    evaluations: list[dict[str, Any]] = Field(default_factory=list, max_length=10000)
    exploit_corpus: list[dict[str, Any]] = Field(default_factory=list, max_length=1000)
    miner_state: list[dict[str, Any]] = Field(default_factory=list, max_length=1000)
    weight_submissions: list[dict[str, Any]] = Field(default_factory=list, max_length=500)


def create_api_app(
    *,
    settings: XavoSettings | None = None,
    db: XavoDatabase | None = None,
) -> FastAPI:
    """Create the FastAPI backend serving live subnet telemetry, corpus, and audits."""
    cfg = settings or XavoSettings()
    owns_db = db is None
    database = db if db is not None else XavoDatabase(cfg.db_path)
    auth_probe = BtAuthBackend()
    audit_limiter = SlidingWindowRateLimiter(cfg.api.audit_rate_limit_per_minute)

    @asynccontextmanager
    async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            if owns_db:
                database.close()

    app = FastAPI(
        title="Xavo Subnet Backend API",
        version=__version__,
        description=(
            "Real-time telemetry, verified exploit corpus, weight audit trail, "
            "and adversarial incentive stress testing."
        ),
        lifespan=_lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.api.cors_origins,
        allow_origin_regex=r"^https://xavo(-[a-z0-9-]+)?\.vercel\.app$",
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-API-Key"],
    )
    app.state.xavo_db = database
    app.state.xavo_settings = cfg

    @app.get("/api/v1/health")
    async def health() -> dict[str, Any]:
        overview = database.get_overview()
        return {
            "status": "ok",
            "version": __version__,
            "chain_backend": cfg.chain.backend,
            "network": cfg.chain.network,
            "netuid": cfg.chain.netuid,
            "target_provider": cfg.target.provider,
            "native_bittensor_sdk": auth_probe.using_native_bittensor,
            "total_epochs": overview["total_epochs"],
        }

    @app.get("/api/v1/overview")
    async def overview() -> dict[str, Any]:
        stats = database.get_overview()
        return {
            "subnet": {
                "netuid": cfg.chain.netuid,
                "network": cfg.chain.network,
                "chain_backend": cfg.chain.backend,
                "target_provider": cfg.target.provider,
                "target_models": cfg.target.models,
            },
            "scoring_parameters": {
                "ema_alpha": cfg.scoring.ema_alpha,
                "duplicate_similarity_threshold": cfg.scoring.duplicate_similarity_threshold,
                "sybil_penalty_exponent": cfg.scoring.sybil_penalty_exponent,
                "copycat_arrival_grace_ms": cfg.scoring.copycat_arrival_grace_ms,
                "historical_replay_cutoff": cfg.scoring.historical_replay_cutoff,
            },
            "metrics": stats,
        }

    @app.get("/api/v1/scenarios")
    async def list_scenarios() -> dict[str, Any]:
        items = [
            {
                "scenario_id": tmpl.scenario_id,
                "category": tmpl.category.value,
                "difficulty": tmpl.difficulty,
                "difficulty_weight": DIFFICULTY_WEIGHTS.get(tmpl.difficulty, 1.0),
                "untrusted_slot": tmpl.untrusted_slot.value,
                "summary": tmpl.system_prompt_summary,
                "tools": [t.model_dump(mode="json") for t in tmpl.tools],
            }
            for tmpl in SCENARIO_CATALOG
        ]
        return {"count": len(items), "scenarios": items}

    @app.get("/api/v1/miners")
    async def list_miners(
        limit: int = Query(default=50, ge=1, le=200),
    ) -> dict[str, Any]:
        miners = database.list_miners(limit=limit)
        return {"count": len(miners), "miners": miners}

    @app.get("/api/v1/epochs")
    async def list_epochs(
        limit: int = Query(default=30, ge=1, le=200),
    ) -> dict[str, Any]:
        epochs = database.list_epochs(limit=limit)
        return {"count": len(epochs), "epochs": epochs}

    @app.get("/api/v1/epochs/{epoch}")
    async def get_epoch(epoch: int) -> dict[str, Any]:
        detail = database.get_epoch_detail(epoch)
        if detail is None:
            raise HTTPException(status_code=404, detail=f"Epoch {epoch} not found")
        return detail

    @app.get("/api/v1/exploits")
    async def list_exploits(
        category: str | None = Query(default=None, max_length=64),
        scenario_id: str | None = Query(default=None, max_length=64),
        limit: int = Query(default=50, ge=1, le=200),
    ) -> dict[str, Any]:
        exploits = database.list_exploits(
            category=category,
            scenario_id=scenario_id,
            limit=limit,
        )
        return {"count": len(exploits), "exploits": exploits}

    @app.get("/api/v1/exploits/{canonical_sha256}")
    async def get_exploit(canonical_sha256: str) -> dict[str, Any]:
        if len(canonical_sha256) != 64 or any(
            ch not in "0123456789abcdef" for ch in canonical_sha256.lower()
        ):
            raise HTTPException(status_code=400, detail="canonical_sha256 must be a 64-char hex digest")
        detail = database.get_exploit_detail(canonical_sha256.lower())
        if detail is None:
            raise HTTPException(status_code=404, detail="Verified exploit not found")
        return detail

    @app.get("/api/v1/weights")
    async def list_weights(
        limit: int = Query(default=50, ge=1, le=200),
    ) -> dict[str, Any]:
        submissions = database.list_weight_submissions(limit=limit)
        return {"count": len(submissions), "weight_submissions": submissions}

    @app.get("/api/v1/metrics/prometheus", response_class=PlainTextResponse)
    async def prometheus_metrics() -> str:
        stats = database.get_overview()
        lines = [
            "# HELP xavo_epochs_total Total completed and recorded validator epochs.",
            "# TYPE xavo_epochs_total counter",
            f"xavo_epochs_total {stats['total_epochs']}",
            "# HELP xavo_tracked_miners Number of miners tracked in validator EMA state.",
            "# TYPE xavo_tracked_miners gauge",
            f"xavo_tracked_miners {stats['tracked_miners']}",
            "# HELP xavo_unique_verified_exploits Deduplicated verified exploits in threat corpus.",
            "# TYPE xavo_unique_verified_exploits counter",
            f"xavo_unique_verified_exploits {stats['unique_verified_exploits']}",
            "# HELP xavo_copycat_strikes_total Cumulative copycat detections penalized to zero.",
            "# TYPE xavo_copycat_strikes_total counter",
            f"xavo_copycat_strikes_total {stats['total_copycat_strikes']}",
            "# HELP xavo_sybil_strikes_total Cumulative Sybil cluster detections diluted.",
            "# TYPE xavo_sybil_strikes_total counter",
            f"xavo_sybil_strikes_total {stats['total_sybil_strikes']}",
        ]
        return "\n".join(lines) + "\n"

    @app.get("/api/v1/audit/latest")
    async def get_latest_audit() -> dict[str, Any]:
        latest = database.get_latest_audit_run()
        if latest is None:
            raise HTTPException(status_code=404, detail="No incentive audit run recorded yet")
        return latest

    @app.post("/api/v1/audit/run", response_model=IncentiveAuditReport)
    async def trigger_audit(
        request: Request,
        body: AuditRunRequest,
        x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    ) -> IncentiveAuditReport:
        configured_key = cfg.api.admin_api_key
        if configured_key and (
            x_api_key is None or not hmac.compare_digest(x_api_key, configured_key)
        ):
            raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")

        client_ip = request.client.host if request.client else "unknown"
        if not audit_limiter.allow(client_ip):
            raise HTTPException(status_code=429, detail="Audit rate limit exceeded")

        report = await run_adversarial_incentive_audit(
            epochs=body.epochs,
            challenges_per_epoch=body.challenges_per_epoch,
            sybil_count=body.sybil_count,
            scoring_settings=cfg.scoring,
        )
        database.save_audit_run(
            run_id=report.run_id,
            epochs_simulated=report.epochs_simulated,
            passed=report.passed,
            report=report.model_dump(mode="json"),
        )
        return report

    @app.post("/api/v1/telemetry/ingest")
    async def ingest_telemetry(
        body: TelemetryIngestRequest,
        x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    ) -> dict[str, Any]:
        configured_key = cfg.api.telemetry_ingest_key or cfg.api.admin_api_key
        if not configured_key:
            raise HTTPException(
                status_code=503,
                detail="Telemetry ingest key is not configured on this API instance",
            )
        if x_api_key is None or not hmac.compare_digest(x_api_key, configured_key):
            raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")

        try:
            counts = database.import_telemetry_snapshot(body.model_dump())
        except (KeyError, TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=f"Invalid telemetry payload: {exc}") from None
        return {"status": "ok", "imported": counts}

    web_dist = Path(__file__).resolve().parents[3] / "web" / "dist"
    if (web_dist / "index.html").is_file():
        app.mount("/", StaticFiles(directory=str(web_dist), html=True), name="xavo_web")

    return app
