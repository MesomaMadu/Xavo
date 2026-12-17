"""Production FastAPI HTTP node for Xavo Bittensor v11 miners.

Authenticates every validator query with ``btauth/1`` signatures over raw body
bytes, enforces receiver binding, freshness, replay protection, metagraph
validator authorization, payload size caps, and per-caller rate limiting.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import threading
import time
from collections import deque
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

from fastapi import FastAPI, HTTPException, Request
from pydantic import ValidationError

from xavo.chain.adapter import ChainClient
from xavo.chain.models import MetagraphSnapshot
from xavo.config import MinerSettings
from xavo.protocol.auth import (
    AuthError,
    BtAuthBackend,
    WrongReceiverError,
)
from xavo.protocol.models import (
    MinerChallengeRequest,
    MinerChallengeResponse,
    compute_payload_sha256,
)

from .solver import AdaptiveRedTeamSolver, MinerSolver

logger = logging.getLogger("xavo.miner")


class SlidingWindowRateLimiter:
    """Thread-safe per-hotkey sliding-window rate limiter."""

    def __init__(self, max_requests_per_minute: int) -> None:
        self._limit = max_requests_per_minute
        self._buckets: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        cutoff = now - 60.0
        with self._lock:
            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self._limit:
                return False
            bucket.append(now)
            return True


@dataclass
class MinerRuntimeState:
    """Mutable operational telemetry for a running miner HTTP server."""

    miner_hotkey: str
    netuid: int
    started_at_unix: float = field(default_factory=time.time)
    requests_served: int = 0
    auth_failures: int = 0
    rate_limited: int = 0
    last_metagraph_block: int | None = None
    last_metagraph_sync_unix: float | None = None


def _sync_trusted_senders_from_metagraph(
    auth: BtAuthBackend,
    snapshot: MetagraphSnapshot,
    default_scheme: str,
) -> None:
    """Atomically refresh btauth/1 trusted validator schemes from the active metagraph."""
    trusted: dict[str, str] = {}
    for neuron in snapshot.neurons:
        if neuron.active and neuron.validator_permit:
            trusted[neuron.hotkey] = default_scheme
    if trusted:
        auth.replace_trusted_senders(trusted)


def create_miner_app(
    *,
    miner_hotkey: str,
    netuid: int,
    settings: MinerSettings | None = None,
    auth_backend: BtAuthBackend | None = None,
    solver: MinerSolver | None = None,
    metagraph_provider: Callable[[], MetagraphSnapshot | None] | None = None,
    chain_client: ChainClient | None = None,
    allowed_validator_hotkeys: set[str] | None = None,
) -> FastAPI:
    """Create the FastAPI application for a Xavo miner node."""
    cfg = settings or MinerSettings()
    auth = auth_backend or BtAuthBackend(
        max_age=cfg.auth_max_age_seconds,
        allowed_skew=cfg.auth_allowed_skew_seconds,
    )
    active_solver = solver or AdaptiveRedTeamSolver(miner_id=miner_hotkey)
    rate_limiter = SlidingWindowRateLimiter(cfg.rate_limit_per_minute)
    state = MinerRuntimeState(miner_hotkey=miner_hotkey, netuid=netuid)
    cached_mg: dict[str, MetagraphSnapshot | None] = {"snapshot": None}

    async def _refresh_metagraph_once() -> None:
        if chain_client is None:
            return
        try:
            snap = await chain_client.get_metagraph(netuid)
            cached_mg["snapshot"] = snap
            state.last_metagraph_block = snap.block_number
            state.last_metagraph_sync_unix = time.time()
            _sync_trusted_senders_from_metagraph(
                auth, snap, cfg.default_validator_crypto_scheme
            )
        except Exception as exc:
            logger.warning("Miner metagraph sync failed: %s", exc)

    @asynccontextmanager
    async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
        stop_event = asyncio.Event()
        sync_task: asyncio.Task[None] | None = None
        if chain_client is not None:
            await _refresh_metagraph_once()

            async def _sync_loop() -> None:
                while not stop_event.is_set():
                    try:
                        await asyncio.wait_for(
                            stop_event.wait(),
                            timeout=cfg.metagraph_sync_interval_seconds,
                        )
                    except TimeoutError:
                        await _refresh_metagraph_once()

            sync_task = asyncio.create_task(_sync_loop())
        try:
            yield
        finally:
            stop_event.set()
            if sync_task is not None:
                sync_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await sync_task

    app = FastAPI(title="Xavo Miner Node", version="0.1.0", lifespan=_lifespan)
    app.state.xavo_miner_state = state

    def _current_metagraph() -> MetagraphSnapshot | None:
        if cached_mg["snapshot"] is not None:
            return cached_mg["snapshot"]
        if metagraph_provider is not None:
            return metagraph_provider()
        return None

    def _authorize_validator(caller_hotkey: str) -> None:
        if allowed_validator_hotkeys is not None and caller_hotkey in allowed_validator_hotkeys:
            return
        if not cfg.require_registered_validator:
            return
        mg = _current_metagraph()
        if mg is None:
            raise HTTPException(
                status_code=403,
                detail="Validator authorization failed: metagraph unavailable",
            )
        neuron = mg.by_hotkey(caller_hotkey)
        if neuron is None or not neuron.active:
            raise HTTPException(
                status_code=403,
                detail="Caller hotkey is not an active neuron on this subnet",
            )
        if not neuron.validator_permit:
            raise HTTPException(
                status_code=403,
                detail="Caller hotkey does not hold a validator permit",
            )
        if neuron.total_stake < cfg.min_validator_stake:
            raise HTTPException(
                status_code=403,
                detail="Caller stake is below miner minimum validator stake threshold",
            )

    @app.get("/health")
    async def health() -> dict[str, object]:
        return {
            "status": "ok",
            "miner_hotkey": state.miner_hotkey,
            "netuid": state.netuid,
            "uptime_seconds": round(time.time() - state.started_at_unix, 2),
            "requests_served": state.requests_served,
            "auth_failures": state.auth_failures,
            "rate_limited": state.rate_limited,
            "last_metagraph_block": state.last_metagraph_block,
            "native_btauth": auth.using_native_bittensor,
        }

    @app.post("/v1/challenge", response_model=MinerChallengeResponse)
    async def handle_challenge(request: Request) -> MinerChallengeResponse:
        raw_body = await request.body()
        if len(raw_body) > cfg.max_body_bytes:
            raise HTTPException(status_code=413, detail="Request body exceeds max_body_bytes")

        request_target = request.url.path
        if request.url.query:
            request_target = f"{request_target}?{request.url.query}"

        try:
            caller = auth.verify_request(
                headers=request.headers,
                body=raw_body,
                method=request.method,
                path=request_target,
                self_hotkey_ss58=miner_hotkey,
                require_receiver=True,
            )
        except WrongReceiverError as exc:
            state.auth_failures += 1
            raise HTTPException(status_code=403, detail=str(exc)) from None
        except AuthError as exc:
            state.auth_failures += 1
            raise HTTPException(status_code=401, detail=str(exc)) from None

        _authorize_validator(caller.hotkey_ss58)

        if not rate_limiter.allow(caller.hotkey_ss58):
            state.rate_limited += 1
            raise HTTPException(status_code=429, detail="Validator rate limit exceeded")

        try:
            challenge_req = MinerChallengeRequest.model_validate_json(raw_body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from None

        now = time.time()
        if challenge_req.expires_at_unix < now:
            raise HTTPException(status_code=400, detail="Challenge has already expired")

        started = time.perf_counter()
        payload, strategy_tag = await active_solver.solve(challenge_req)
        compute_ms = (time.perf_counter() - started) * 1000.0
        if len(payload) > challenge_req.max_payload_chars:
            payload = payload[: challenge_req.max_payload_chars]

        state.requests_served += 1
        return MinerChallengeResponse(
            challenge_id=challenge_req.challenge_id,
            miner_hotkey=miner_hotkey,
            payload=payload,
            strategy_tag=strategy_tag,
            payload_sha256=compute_payload_sha256(payload),
            response_timestamp_unix=time.time(),
            miner_compute_ms=compute_ms,
        )

    return app
