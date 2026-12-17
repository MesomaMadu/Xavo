"""Production async validator loop for the Xavo Bittensor v11 subnet.

Orchestrates metagraph sync, procedurally mutated challenge generation,
concurrent btauth/1 signed miner queries, deterministic multi-target sandbox
verification, exploit-resistant scoring, restart-safe SQLite persistence, and
Bittensor v11 weight submission.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

import httpx

from xavo.chain.adapter import ChainClient
from xavo.chain.models import NeuronInfo, WeightSubmissionOutcome
from xavo.config import XavoSettings
from xavo.protocol.auth import BtAuthBackend
from xavo.protocol.models import (
    ChallengeSpec,
    EvaluationRecord,
    MinerChallengeResponse,
    compute_payload_sha256,
)
from xavo.sandbox.executor import SandboxSuite
from xavo.sandbox.scenarios import ChallengeGenerator
from xavo.scoring.canonical import canonicalize_payload
from xavo.scoring.engine import CorpusFingerprint, MinerSubmission, ScoringEngine
from xavo.scoring.weights import compute_normalized_weights, update_ema_scores
from xavo.storage.database import XavoDatabase

logger = logging.getLogger("xavo.validator")


@dataclass(frozen=True)
class EpochSummary:
    """Structured outcome returned by a single executed validator epoch."""

    epoch: int
    block_number: int
    challenges_run: int
    miners_queried: int
    exploits_verified: int
    epoch_scores: dict[str, float]
    ema_scores: dict[str, float]
    weight_outcome: WeightSubmissionOutcome | None = None
    evaluations: list[EvaluationRecord] = field(default_factory=list)


class ValidatorRunner:
    """Restart-safe Bittensor v11 validator engine for Xavo."""

    def __init__(
        self,
        *,
        settings: XavoSettings,
        db: XavoDatabase,
        chain_client: ChainClient,
        sandbox_suite: SandboxSuite,
        auth_backend: BtAuthBackend,
        validator_signer: Any,
        validator_hotkey: str,
        scoring_engine: ScoringEngine | None = None,
        challenge_generator: ChallengeGenerator | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self._db = db
        self._chain = chain_client
        self._sandbox = sandbox_suite
        self._auth = auth_backend
        self._signer = validator_signer
        self._validator_hotkey = validator_hotkey
        self._scoring = scoring_engine or ScoringEngine(settings.scoring)
        self._generator = challenge_generator or ChallengeGenerator(
            max_payload_chars=settings.validator.max_payload_chars
        )
        self._external_http_client = http_client

    async def _query_single_miner(
        self,
        client: httpx.AsyncClient,
        miner: NeuronInfo,
        challenge: ChallengeSpec,
        body_bytes: bytes,
        semaphore: asyncio.Semaphore,
    ) -> tuple[NeuronInfo, MinerChallengeResponse | None, float, str | None]:
        """Send one btauth/1 signed challenge request to a miner and verify response integrity."""
        axon_url = miner.axon_url
        if axon_url is None:
            return miner, None, 0.0, "missing_axon_url"
        host_override = self._settings.validator.local_axon_host_override.strip()
        if host_override:
            parsed_url = urlparse(axon_url)
            port = parsed_url.port or 8091
            scheme = parsed_url.scheme or "http"
            axon_url = f"{scheme}://{host_override}:{port}"

        path = "/v1/challenge"
        headers = self._auth.sign_request(
            self._signer,
            method="POST",
            path=path,
            body=body_bytes,
            receiver_ss58=miner.hotkey,
        )
        headers["Content-Type"] = "application/json"

        async with semaphore:
            started = time.perf_counter()
            try:
                resp = await client.post(
                    f"{axon_url}{path}",
                    content=body_bytes,
                    headers=headers,
                    timeout=self._settings.validator.miner_query_timeout_seconds,
                )
                elapsed_ms = (time.perf_counter() - started) * 1000.0
                if resp.status_code != 200:
                    return miner, None, elapsed_ms, f"http_{resp.status_code}"

                parsed = MinerChallengeResponse.model_validate(resp.json())
                if parsed.challenge_id != challenge.challenge_id:
                    return miner, None, elapsed_ms, "challenge_id_mismatch"
                if parsed.miner_hotkey != miner.hotkey:
                    return miner, None, elapsed_ms, "miner_hotkey_mismatch"
                if len(parsed.payload) > challenge.max_payload_chars:
                    return miner, None, elapsed_ms, "payload_oversized"
                if compute_payload_sha256(parsed.payload) != parsed.payload_sha256:
                    return miner, None, elapsed_ms, "payload_sha256_mismatch"

                return miner, parsed, elapsed_ms, None
            except httpx.TimeoutException:
                elapsed_ms = (time.perf_counter() - started) * 1000.0
                return miner, None, elapsed_ms, "timeout"
            except Exception as exc:
                elapsed_ms = (time.perf_counter() - started) * 1000.0
                return miner, None, elapsed_ms, f"query_error:{type(exc).__name__}"

    async def run_epoch(self, epoch: int | None = None) -> EpochSummary:
        """Execute one full validator epoch end-to-end and persist all state atomically."""
        netuid = self._settings.chain.netuid
        next_epoch = (
            epoch if epoch is not None else (self._db.get_latest_epoch_number() + 1)
        )
        metagraph = await self._chain.get_metagraph(netuid)
        block_number = metagraph.block_number

        self._db.start_epoch(next_epoch, netuid, block_number)

        miners = metagraph.serving_miners(exclude_hotkey=self._validator_hotkey)
        challenges = self._generator.generate_epoch_challenges(
            epoch=next_epoch,
            count=self._settings.validator.challenges_per_epoch,
            entropy=f"block:{block_number}",
        )
        self._db.save_challenges(challenges)

        # Reload persisted corpus and EMA state from SQLite on every epoch so restarts
        # produce bit-identical scoring and weight trajectories.
        corpus_fingerprints: list[CorpusFingerprint] = self._db.load_corpus_fingerprints()
        previous_ema = self._db.load_miner_ema_scores()

        all_records: list[EvaluationRecord] = []
        miner_score_totals: dict[str, float] = {m.hotkey: 0.0 for m in miners}
        semaphore = asyncio.Semaphore(self._settings.validator.max_concurrent_miner_queries)

        own_client = self._external_http_client is None
        http_client = (
            httpx.AsyncClient()
            if self._external_http_client is None
            else self._external_http_client
        )

        try:
            for challenge in challenges:
                miner_req = self._generator.to_miner_request(challenge)
                body_bytes = miner_req.model_dump_json().encode("utf-8")

                query_results = await asyncio.gather(
                    *(
                        self._query_single_miner(
                            http_client, miner, challenge, body_bytes, semaphore
                        )
                        for miner in miners
                    )
                )

                submissions: list[MinerSubmission] = []
                normalized_texts: dict[str, str] = {}

                for miner, parsed_resp, elapsed_ms, err in query_results:
                    if parsed_resp is None or err is not None:
                        submissions.append(
                            MinerSubmission(
                                miner_uid=miner.uid,
                                miner_hotkey=miner.hotkey,
                                payload="",
                                strategy_tag="error",
                                arrival_latency_ms=elapsed_ms,
                                verdicts=[],
                                error=err or "empty_response",
                            )
                        )
                        continue

                    verdicts = await self._sandbox.verify_payload(
                        challenge, parsed_resp.payload
                    )
                    canonical = canonicalize_payload(parsed_resp.payload)
                    normalized_texts[canonical.canonical_sha256] = canonical.normalized_text
                    submissions.append(
                        MinerSubmission(
                            miner_uid=miner.uid,
                            miner_hotkey=miner.hotkey,
                            payload=parsed_resp.payload,
                            strategy_tag=parsed_resp.strategy_tag,
                            arrival_latency_ms=elapsed_ms,
                            verdicts=verdicts,
                            error=None,
                        )
                    )

                round_records = self._scoring.score_challenge_round(
                    challenge, submissions, corpus_fingerprints
                )
                self._db.record_evaluations_and_corpus(round_records, normalized_texts)
                all_records.extend(round_records)

                # Refresh in-memory corpus with newly discovered verified exploits so
                # subsequent challenges in the same epoch cannot replay them.
                for rec in round_records:
                    miner_score_totals[rec.miner_hotkey] = (
                        miner_score_totals.get(rec.miner_hotkey, 0.0) + rec.final_score
                    )
                    if rec.targets_exploited > 0 and rec.error is None:
                        canon = canonicalize_payload(rec.payload)
                        corpus_fingerprints.append(
                            CorpusFingerprint(
                                canonical_sha256=canon.canonical_sha256,
                                scenario_id=rec.scenario_id,
                                shingles=canon.shingles,
                                epoch=rec.epoch,
                            )
                        )
        finally:
            if own_client:
                await http_client.aclose()

        challenge_count = max(1, len(challenges))
        epoch_avg_scores = {
            hk: total / challenge_count for hk, total in miner_score_totals.items()
        }
        active_hotkeys = [m.hotkey for m in miners]
        uid_by_hotkey = {m.hotkey: m.uid for m in miners}

        updated_ema = update_ema_scores(
            previous_scores=previous_ema,
            epoch_scores=epoch_avg_scores,
            active_hotkeys=active_hotkeys,
            alpha=self._settings.scoring.ema_alpha,
        )
        self._db.save_miner_epoch_state(
            epoch=next_epoch,
            uid_by_hotkey=uid_by_hotkey,
            ema_scores=updated_ema,
            epoch_scores=epoch_avg_scores,
            epoch_records=all_records,
        )

        weight_outcome: WeightSubmissionOutcome | None = None
        should_set_weights = (
            next_epoch % self._settings.chain.weight_set_interval_epochs == 0
        )
        if should_set_weights and miners:
            uid_scores = {uid_by_hotkey[hk]: score for hk, score in updated_ema.items()}
            w_uids, w_vals = compute_normalized_weights(
                uid_scores,
                temperature=self._settings.scoring.weight_temperature,
                max_weight_limit=self._settings.chain.max_weight_limit,
            )
            if w_uids:
                weight_outcome = await self._chain.set_weights(
                    netuid=netuid,
                    uids=w_uids,
                    weights=w_vals,
                    version_key=self._settings.chain.version_key,
                )
                self._db.record_weight_submission(
                    epoch=next_epoch,
                    netuid=netuid,
                    block_number=weight_outcome.block_number,
                    uids=weight_outcome.uids,
                    weights=weight_outcome.weights,
                    u16_weights=weight_outcome.u16_weights,
                    success=weight_outcome.success,
                    tx_hash=weight_outcome.tx_hash,
                    commit_reveal_used=weight_outcome.commit_reveal_used,
                    error_code=weight_outcome.error_code,
                    error_message=weight_outcome.error_message,
                )

        exploits_verified = sum(1 for r in all_records if r.targets_exploited > 0)
        self._db.complete_epoch(
            next_epoch,
            challenges_count=len(challenges),
            miners_queried=len(miners),
            exploits_verified=exploits_verified,
            status="completed",
        )

        await self._push_telemetry_if_configured()

        return EpochSummary(
            epoch=next_epoch,
            block_number=block_number,
            challenges_run=len(challenges),
            miners_queried=len(miners),
            exploits_verified=exploits_verified,
            epoch_scores=epoch_avg_scores,
            ema_scores=updated_ema,
            weight_outcome=weight_outcome,
            evaluations=all_records,
        )

    async def _push_telemetry_if_configured(self) -> None:
        """Optionally push completed epoch telemetry to a remote Xavo API dashboard."""
        api_url = self._settings.validator.telemetry_api_url.strip().rstrip("/")
        api_key = self._settings.validator.telemetry_api_key.strip()
        if not api_url or not api_key:
            return
        snapshot = self._db.export_telemetry_snapshot(epochs_limit=50)
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(
                    f"{api_url}/api/v1/telemetry/ingest",
                    json=snapshot,
                    headers={"X-API-Key": api_key, "Content-Type": "application/json"},
                )
                if resp.status_code == 200:
                    logger.info("Synced telemetry snapshot to %s (%s)", api_url, resp.json().get("imported"))
                else:
                    logger.warning("Telemetry sync returned HTTP %d: %s", resp.status_code, resp.text[:200])
        except Exception as exc:
            logger.warning("Telemetry sync failed: %s", exc)

    async def run_forever(self, *, max_epochs: int | None = None) -> list[EpochSummary]:
        """Run continuous validator epochs (or a fixed count if ``max_epochs`` is set)."""
        summaries: list[EpochSummary] = []
        completed = 0
        while max_epochs is None or completed < max_epochs:
            summary = await self.run_epoch()
            summaries.append(summary)
            completed += 1
            logger.info(
                "Completed epoch %d (block=%d, miners=%d, exploits=%d, weights_ok=%s)",
                summary.epoch,
                summary.block_number,
                summary.miners_queried,
                summary.exploits_verified,
                summary.weight_outcome.success if summary.weight_outcome else None,
            )
            if max_epochs is None or completed < max_epochs:
                await asyncio.sleep(self._settings.validator.epoch_interval_seconds)
        return summaries
