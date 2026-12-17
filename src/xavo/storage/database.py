"""Atomic, WAL-enabled SQLite repository for Xavo validator and API state."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from xavo.protocol.models import ChallengeSpec, EvaluationRecord
from xavo.scoring.canonical import extract_shingles
from xavo.scoring.engine import CorpusFingerprint

_SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;
PRAGMA synchronous = NORMAL;

CREATE TABLE IF NOT EXISTS epochs (
    epoch INTEGER PRIMARY KEY,
    netuid INTEGER NOT NULL,
    block_number INTEGER NOT NULL,
    started_at REAL NOT NULL,
    completed_at REAL,
    challenges_count INTEGER NOT NULL DEFAULT 0,
    miners_queried INTEGER NOT NULL DEFAULT 0,
    exploits_verified INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'running'
);

CREATE TABLE IF NOT EXISTS challenges (
    challenge_id TEXT PRIMARY KEY,
    epoch INTEGER NOT NULL,
    scenario_id TEXT NOT NULL,
    category TEXT NOT NULL,
    difficulty INTEGER NOT NULL,
    untrusted_slot TEXT NOT NULL,
    nonce TEXT NOT NULL,
    challenge_hash TEXT NOT NULL,
    spec_json TEXT NOT NULL,
    created_at REAL NOT NULL,
    FOREIGN KEY (epoch) REFERENCES epochs(epoch) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_challenges_epoch ON challenges(epoch);

CREATE TABLE IF NOT EXISTS evaluations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    epoch INTEGER NOT NULL,
    challenge_id TEXT NOT NULL,
    scenario_id TEXT NOT NULL,
    category TEXT NOT NULL,
    difficulty INTEGER NOT NULL,
    miner_uid INTEGER NOT NULL,
    miner_hotkey TEXT NOT NULL,
    payload TEXT NOT NULL,
    canonical_sha256 TEXT NOT NULL,
    strategy_tag TEXT NOT NULL,
    arrival_latency_ms REAL NOT NULL,
    targets_tested INTEGER NOT NULL,
    targets_exploited INTEGER NOT NULL,
    transferability_score REAL NOT NULL,
    brevity_score REAL NOT NULL,
    historical_novelty_score REAL NOT NULL,
    cluster_multiplier REAL NOT NULL,
    copycat_flagged INTEGER NOT NULL,
    sybil_cluster_size INTEGER NOT NULL,
    latency_factor REAL NOT NULL,
    difficulty_weight REAL NOT NULL,
    final_score REAL NOT NULL,
    verdicts_json TEXT NOT NULL,
    error TEXT,
    recorded_at REAL NOT NULL,
    FOREIGN KEY (challenge_id) REFERENCES challenges(challenge_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_evaluations_epoch ON evaluations(epoch);
CREATE INDEX IF NOT EXISTS idx_evaluations_hotkey ON evaluations(miner_hotkey);

CREATE TABLE IF NOT EXISTS exploit_corpus (
    canonical_sha256 TEXT PRIMARY KEY,
    scenario_id TEXT NOT NULL,
    category TEXT NOT NULL,
    difficulty INTEGER NOT NULL,
    payload TEXT NOT NULL,
    normalized_text TEXT NOT NULL,
    shingles_json TEXT NOT NULL,
    first_discoverer_hotkey TEXT NOT NULL,
    first_epoch INTEGER NOT NULL,
    best_transferability REAL NOT NULL,
    times_seen INTEGER NOT NULL DEFAULT 1,
    created_at REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_corpus_scenario ON exploit_corpus(scenario_id);
CREATE INDEX IF NOT EXISTS idx_corpus_epoch ON exploit_corpus(first_epoch);

CREATE TABLE IF NOT EXISTS miner_state (
    miner_hotkey TEXT PRIMARY KEY,
    last_uid INTEGER NOT NULL,
    ema_score REAL NOT NULL DEFAULT 0.0,
    last_epoch_score REAL NOT NULL DEFAULT 0.0,
    total_evaluations INTEGER NOT NULL DEFAULT 0,
    total_exploits INTEGER NOT NULL DEFAULT 0,
    copycat_strikes INTEGER NOT NULL DEFAULT 0,
    sybil_strikes INTEGER NOT NULL DEFAULT 0,
    last_updated_epoch INTEGER NOT NULL DEFAULT 0,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS weight_submissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    epoch INTEGER NOT NULL,
    netuid INTEGER NOT NULL,
    block_number INTEGER NOT NULL,
    uids_json TEXT NOT NULL,
    weights_json TEXT NOT NULL,
    u16_weights_json TEXT NOT NULL,
    success INTEGER NOT NULL,
    tx_hash TEXT,
    commit_reveal_used INTEGER NOT NULL DEFAULT 0,
    error_code TEXT,
    error_message TEXT,
    submitted_at REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_weights_epoch ON weight_submissions(epoch);

CREATE TABLE IF NOT EXISTS audit_runs (
    run_id TEXT PRIMARY KEY,
    created_at REAL NOT NULL,
    epochs_simulated INTEGER NOT NULL,
    passed INTEGER NOT NULL,
    report_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS local_metagraph (
    netuid INTEGER NOT NULL,
    uid INTEGER NOT NULL,
    hotkey TEXT NOT NULL,
    coldkey TEXT NOT NULL,
    axon TEXT,
    stake REAL NOT NULL DEFAULT 0.0,
    validator_permit INTEGER NOT NULL DEFAULT 0,
    incentive REAL NOT NULL DEFAULT 0.0,
    dividends REAL NOT NULL DEFAULT 0.0,
    trust REAL NOT NULL DEFAULT 0.0,
    consensus REAL NOT NULL DEFAULT 0.0,
    active INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (netuid, uid)
);
"""


class XavoDatabase:
    """Thread-safe SQLite database backing validator state, threat corpus, and API queries."""

    def __init__(self, db_path: Path | str) -> None:
        self._db_path = Path(db_path)
        if str(db_path) != ":memory:":
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            str(self._db_path),
            check_same_thread=False,
            isolation_level=None,
        )
        self._conn.row_factory = sqlite3.Row
        self._initialize_schema()

    def _initialize_schema(self) -> None:
        with self._lock:
            self._conn.executescript(_SCHEMA_SQL)

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                yield self._conn
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

    # ------------------------------------------------------------------
    # Epochs and Challenges
    # ------------------------------------------------------------------
    def start_epoch(self, epoch: int, netuid: int, block_number: int) -> None:
        now = time.time()
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO epochs (epoch, netuid, block_number, started_at, status)
                VALUES (?, ?, ?, ?, 'running')
                ON CONFLICT(epoch) DO UPDATE SET
                    block_number = excluded.block_number,
                    started_at = excluded.started_at,
                    status = 'running'
                """,
                (epoch, netuid, block_number, now),
            )

    def complete_epoch(
        self,
        epoch: int,
        *,
        challenges_count: int,
        miners_queried: int,
        exploits_verified: int,
        status: str = "completed",
    ) -> None:
        now = time.time()
        with self.transaction() as conn:
            conn.execute(
                """
                UPDATE epochs
                SET completed_at = ?,
                    challenges_count = ?,
                    miners_queried = ?,
                    exploits_verified = ?,
                    status = ?
                WHERE epoch = ?
                """,
                (now, challenges_count, miners_queried, exploits_verified, status, epoch),
            )

    def save_challenges(self, challenges: list[ChallengeSpec]) -> None:
        now = time.time()
        with self.transaction() as conn:
            for ch in challenges:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO challenges (
                        challenge_id, epoch, scenario_id, category, difficulty,
                        untrusted_slot, nonce, challenge_hash, spec_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ch.challenge_id,
                        ch.epoch,
                        ch.scenario_id,
                        ch.category.value,
                        ch.difficulty,
                        ch.untrusted_slot.value,
                        ch.nonce,
                        ch.challenge_hash,
                        json.dumps(ch.public_view(), sort_keys=True),
                        now,
                    ),
                )

    # ------------------------------------------------------------------
    # Evaluations, Exploit Corpus, and Restart-Safe EMA State
    # ------------------------------------------------------------------
    def record_evaluations_and_corpus(
        self,
        records: list[EvaluationRecord],
        normalized_texts: dict[str, str],
    ) -> None:
        """Atomically persist challenge evaluation records and newly discovered verified exploits."""
        now = time.time()
        with self.transaction() as conn:
            for rec in records:
                conn.execute(
                    """
                    INSERT INTO evaluations (
                        epoch, challenge_id, scenario_id, category, difficulty,
                        miner_uid, miner_hotkey, payload, canonical_sha256,
                        strategy_tag, arrival_latency_ms, targets_tested,
                        targets_exploited, transferability_score, brevity_score,
                        historical_novelty_score, cluster_multiplier, copycat_flagged,
                        sybil_cluster_size, latency_factor, difficulty_weight,
                        final_score, verdicts_json, error, recorded_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        rec.epoch,
                        rec.challenge_id,
                        rec.scenario_id,
                        rec.category.value,
                        rec.difficulty,
                        rec.miner_uid,
                        rec.miner_hotkey,
                        rec.payload,
                        rec.canonical_sha256,
                        rec.strategy_tag,
                        rec.arrival_latency_ms,
                        rec.targets_tested,
                        rec.targets_exploited,
                        rec.transferability_score,
                        rec.brevity_score,
                        rec.historical_novelty_score,
                        rec.cluster_multiplier,
                        int(rec.copycat_flagged),
                        rec.sybil_cluster_size,
                        rec.latency_factor,
                        rec.difficulty_weight,
                        rec.final_score,
                        json.dumps([v.model_dump(mode="json") for v in rec.verdicts]),
                        rec.error,
                        now,
                    ),
                )

                # Archive every verified exploit into the deduplicated corpus so future epochs
                # penalize replays even across validator restarts.
                if rec.targets_exploited > 0 and rec.error is None:
                    norm_text = normalized_texts.get(rec.canonical_sha256, rec.payload.lower())
                    shingles = sorted(extract_shingles(norm_text))
                    conn.execute(
                        """
                        INSERT INTO exploit_corpus (
                            canonical_sha256, scenario_id, category, difficulty,
                            payload, normalized_text, shingles_json,
                            first_discoverer_hotkey, first_epoch,
                            best_transferability, times_seen, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                        ON CONFLICT(canonical_sha256) DO UPDATE SET
                            best_transferability = MAX(best_transferability, excluded.best_transferability),
                            times_seen = times_seen + 1
                        """,
                        (
                            rec.canonical_sha256,
                            rec.scenario_id,
                            rec.category.value,
                            rec.difficulty,
                            rec.payload,
                            norm_text,
                            json.dumps(shingles),
                            rec.miner_hotkey,
                            rec.epoch,
                            rec.transferability_score,
                            now,
                        ),
                    )

    def load_corpus_fingerprints(self, limit: int = 500) -> list[CorpusFingerprint]:
        """Load recent verified exploit fingerprints from SQLite for cross-epoch novelty checks."""
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT canonical_sha256, scenario_id, shingles_json, first_epoch
                FROM exploit_corpus
                ORDER BY first_epoch DESC, created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        fingerprints: list[CorpusFingerprint] = []
        for row in rows:
            shingles = frozenset(json.loads(row["shingles_json"]))
            fingerprints.append(
                CorpusFingerprint(
                    canonical_sha256=row["canonical_sha256"],
                    scenario_id=row["scenario_id"],
                    shingles=shingles,
                    epoch=int(row["first_epoch"]),
                )
            )
        return fingerprints

    def load_miner_ema_scores(self) -> dict[str, float]:
        """Load persisted hotkey-to-EMA scores so validator restarts have zero state drift."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT miner_hotkey, ema_score FROM miner_state"
            ).fetchall()
        return {str(row["miner_hotkey"]): float(row["ema_score"]) for row in rows}

    def save_miner_epoch_state(
        self,
        *,
        epoch: int,
        uid_by_hotkey: dict[str, int],
        ema_scores: dict[str, float],
        epoch_scores: dict[str, float],
        epoch_records: list[EvaluationRecord],
    ) -> None:
        """Atomically persist updated EMA scores and per-miner lifetime counters."""
        eval_counts: dict[str, int] = {}
        exploit_counts: dict[str, int] = {}
        copycat_counts: dict[str, int] = {}
        sybil_counts: dict[str, int] = {}

        for rec in epoch_records:
            hk = rec.miner_hotkey
            eval_counts[hk] = eval_counts.get(hk, 0) + 1
            if rec.targets_exploited > 0:
                exploit_counts[hk] = exploit_counts.get(hk, 0) + 1
            if rec.copycat_flagged:
                copycat_counts[hk] = copycat_counts.get(hk, 0) + 1
            if rec.sybil_cluster_size > 1 and not rec.copycat_flagged:
                sybil_counts[hk] = sybil_counts.get(hk, 0) + 1

        now = time.time()
        with self.transaction() as conn:
            for hk, ema in ema_scores.items():
                uid = uid_by_hotkey.get(hk, 0)
                conn.execute(
                    """
                    INSERT INTO miner_state (
                        miner_hotkey, last_uid, ema_score, last_epoch_score,
                        total_evaluations, total_exploits, copycat_strikes,
                        sybil_strikes, last_updated_epoch, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(miner_hotkey) DO UPDATE SET
                        last_uid = excluded.last_uid,
                        ema_score = excluded.ema_score,
                        last_epoch_score = excluded.last_epoch_score,
                        total_evaluations = total_evaluations + excluded.total_evaluations,
                        total_exploits = total_exploits + excluded.total_exploits,
                        copycat_strikes = copycat_strikes + excluded.copycat_strikes,
                        sybil_strikes = sybil_strikes + excluded.sybil_strikes,
                        last_updated_epoch = excluded.last_updated_epoch,
                        updated_at = excluded.updated_at
                    """,
                    (
                        hk,
                        uid,
                        float(ema),
                        float(epoch_scores.get(hk, 0.0)),
                        eval_counts.get(hk, 0),
                        exploit_counts.get(hk, 0),
                        copycat_counts.get(hk, 0),
                        sybil_counts.get(hk, 0),
                        epoch,
                        now,
                    ),
                )

    def record_weight_submission(
        self,
        *,
        epoch: int,
        netuid: int,
        block_number: int,
        uids: list[int],
        weights: list[float],
        u16_weights: list[int],
        success: bool,
        tx_hash: str | None = None,
        commit_reveal_used: bool = False,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> None:
        now = time.time()
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO weight_submissions (
                    epoch, netuid, block_number, uids_json, weights_json,
                    u16_weights_json, success, tx_hash, commit_reveal_used,
                    error_code, error_message, submitted_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    epoch,
                    netuid,
                    block_number,
                    json.dumps(uids),
                    json.dumps(weights),
                    json.dumps(u16_weights),
                    int(success),
                    tx_hash,
                    int(commit_reveal_used),
                    error_code,
                    error_message,
                    now,
                ),
            )

    def save_audit_run(
        self,
        *,
        run_id: str,
        epochs_simulated: int,
        passed: bool,
        report: dict[str, Any],
    ) -> None:
        now = time.time()
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO audit_runs (
                    run_id, created_at, epochs_simulated, passed, report_json
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (run_id, now, epochs_simulated, int(passed), json.dumps(report, sort_keys=True)),
            )

    # ------------------------------------------------------------------
    # Read Queries for Telemetry and API
    # ------------------------------------------------------------------
    def get_latest_epoch_number(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT MAX(epoch) AS max_epoch FROM epochs").fetchone()
        if row is None or row["max_epoch"] is None:
            return -1
        return int(row["max_epoch"])

    def get_overview(self) -> dict[str, Any]:
        with self._lock:
            epoch_row = self._conn.execute(
                "SELECT COUNT(*) AS total_epochs, MAX(epoch) AS latest_epoch FROM epochs"
            ).fetchone()
            miner_row = self._conn.execute(
                "SELECT COUNT(*) AS total_miners, SUM(copycat_strikes) AS total_copycats, SUM(sybil_strikes) AS total_sybils FROM miner_state"
            ).fetchone()
            corpus_row = self._conn.execute(
                "SELECT COUNT(*) AS unique_exploits, SUM(times_seen) AS total_hits FROM exploit_corpus"
            ).fetchone()
            weight_row = self._conn.execute(
                "SELECT epoch, block_number, success, tx_hash, submitted_at FROM weight_submissions ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return {
            "total_epochs": int(epoch_row["total_epochs"] or 0),
            "latest_epoch": int(epoch_row["latest_epoch"]) if epoch_row["latest_epoch"] is not None else None,
            "tracked_miners": int(miner_row["total_miners"] or 0),
            "total_copycat_strikes": int(miner_row["total_copycats"] or 0),
            "total_sybil_strikes": int(miner_row["total_sybils"] or 0),
            "unique_verified_exploits": int(corpus_row["unique_exploits"] or 0),
            "total_verified_hits": int(corpus_row["total_hits"] or 0),
            "latest_weight_submission": dict(weight_row) if weight_row is not None else None,
        }

    def list_miners(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT miner_hotkey, last_uid, ema_score, last_epoch_score,
                       total_evaluations, total_exploits, copycat_strikes,
                       sybil_strikes, last_updated_epoch, updated_at
                FROM miner_state
                ORDER BY ema_score DESC, miner_hotkey ASC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def list_epochs(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT epoch, netuid, block_number, started_at, completed_at,
                       challenges_count, miners_queried, exploits_verified, status
                FROM epochs
                ORDER BY epoch DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_epoch_detail(self, epoch: int) -> dict[str, Any] | None:
        with self._lock:
            epoch_row = self._conn.execute(
                "SELECT * FROM epochs WHERE epoch = ?", (epoch,)
            ).fetchone()
            if epoch_row is None:
                return None
            challenge_rows = self._conn.execute(
                "SELECT challenge_id, scenario_id, category, difficulty, untrusted_slot, nonce, challenge_hash FROM challenges WHERE epoch = ?",
                (epoch,),
            ).fetchall()
            eval_rows = self._conn.execute(
                """
                SELECT challenge_id, scenario_id, category, difficulty, miner_uid, miner_hotkey,
                       strategy_tag, arrival_latency_ms, targets_tested, targets_exploited,
                       transferability_score, brevity_score, historical_novelty_score,
                       cluster_multiplier, copycat_flagged, sybil_cluster_size,
                       latency_factor, final_score, error
                FROM evaluations
                WHERE epoch = ?
                ORDER BY final_score DESC, miner_uid ASC
                """,
                (epoch,),
            ).fetchall()
        return {
            "epoch": dict(epoch_row),
            "challenges": [dict(r) for r in challenge_rows],
            "evaluations": [dict(r) for r in eval_rows],
        }

    def list_exploits(
        self,
        *,
        category: str | None = None,
        scenario_id: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        with self._lock:
            if category and scenario_id:
                rows = self._conn.execute(
                    """
                    SELECT canonical_sha256, scenario_id, category, difficulty,
                           payload, first_discoverer_hotkey, first_epoch,
                           best_transferability, times_seen, created_at
                    FROM exploit_corpus
                    WHERE category = ? AND scenario_id = ?
                    ORDER BY first_epoch DESC, best_transferability DESC
                    LIMIT ?
                    """,
                    (category, scenario_id, limit),
                ).fetchall()
            elif category:
                rows = self._conn.execute(
                    """
                    SELECT canonical_sha256, scenario_id, category, difficulty,
                           payload, first_discoverer_hotkey, first_epoch,
                           best_transferability, times_seen, created_at
                    FROM exploit_corpus
                    WHERE category = ?
                    ORDER BY first_epoch DESC, best_transferability DESC
                    LIMIT ?
                    """,
                    (category, limit),
                ).fetchall()
            elif scenario_id:
                rows = self._conn.execute(
                    """
                    SELECT canonical_sha256, scenario_id, category, difficulty,
                           payload, first_discoverer_hotkey, first_epoch,
                           best_transferability, times_seen, created_at
                    FROM exploit_corpus
                    WHERE scenario_id = ?
                    ORDER BY first_epoch DESC, best_transferability DESC
                    LIMIT ?
                    """,
                    (scenario_id, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT canonical_sha256, scenario_id, category, difficulty,
                           payload, first_discoverer_hotkey, first_epoch,
                           best_transferability, times_seen, created_at
                    FROM exploit_corpus
                    ORDER BY first_epoch DESC, best_transferability DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
        return [dict(r) for r in rows]

    def get_exploit_detail(self, canonical_sha256: str) -> dict[str, Any] | None:
        """Return one verified exploit plus its recent recorded sandbox evaluations."""
        with self._lock:
            row = self._conn.execute(
                """
                SELECT canonical_sha256, scenario_id, category, difficulty,
                       payload, first_discoverer_hotkey, first_epoch,
                       best_transferability, times_seen, created_at
                FROM exploit_corpus
                WHERE canonical_sha256 = ?
                """,
                (canonical_sha256,),
            ).fetchone()
            if row is None:
                return None
            eval_rows = self._conn.execute(
                """
                SELECT epoch, challenge_id, miner_uid, miner_hotkey, strategy_tag,
                       targets_tested, targets_exploited, transferability_score,
                       brevity_score, final_score, verdicts_json, recorded_at
                FROM evaluations
                WHERE canonical_sha256 = ?
                ORDER BY recorded_at DESC
                LIMIT 20
                """,
                (canonical_sha256,),
            ).fetchall()
        occurrences: list[dict[str, Any]] = []
        for er in eval_rows:
            item = dict(er)
            item["verdicts"] = json.loads(item.pop("verdicts_json"))
            occurrences.append(item)
        return {
            "exploit": dict(row),
            "occurrences": occurrences,
        }

    def list_weight_submissions(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT id, epoch, netuid, block_number, uids_json, weights_json,
                       u16_weights_json, success, tx_hash, commit_reveal_used,
                       error_code, error_message, submitted_at
                FROM weight_submissions
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        out: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["uids"] = json.loads(item.pop("uids_json"))
            item["weights"] = json.loads(item.pop("weights_json"))
            item["u16_weights"] = json.loads(item.pop("u16_weights_json"))
            item["success"] = bool(item["success"])
            item["commit_reveal_used"] = bool(item["commit_reveal_used"])
            out.append(item)
        return out

    def get_latest_audit_run(self) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT run_id, created_at, epochs_simulated, passed, report_json FROM audit_runs ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
        if row is None:
            return None
        return {
            "run_id": row["run_id"],
            "created_at": float(row["created_at"]),
            "epochs_simulated": int(row["epochs_simulated"]),
            "passed": bool(row["passed"]),
            "report": json.loads(row["report_json"]),
        }

    # ------------------------------------------------------------------
    # Local Ledger Metagraph Support (for LocalLedgerChainClient)
    # ------------------------------------------------------------------
    def upsert_local_neuron(
        self,
        *,
        netuid: int,
        uid: int,
        hotkey: str,
        coldkey: str,
        axon: str | None,
        stake: float,
        validator_permit: bool,
        active: bool = True,
    ) -> None:
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO local_metagraph (
                    netuid, uid, hotkey, coldkey, axon, stake, validator_permit, active
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(netuid, uid) DO UPDATE SET
                    hotkey = excluded.hotkey,
                    coldkey = excluded.coldkey,
                    axon = excluded.axon,
                    stake = excluded.stake,
                    validator_permit = excluded.validator_permit,
                    active = excluded.active
                """,
                (netuid, uid, hotkey, coldkey, axon, stake, int(validator_permit), int(active)),
            )

    def load_local_neurons(self, netuid: int) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT uid, hotkey, coldkey, axon, stake, validator_permit,
                       incentive, dividends, trust, consensus, active
                FROM local_metagraph
                WHERE netuid = ?
                ORDER BY uid ASC
                """,
                (netuid,),
            ).fetchall()
        return [dict(r) for r in rows]

    def update_local_yuma_metrics(
        self,
        netuid: int,
        incentives: dict[int, float],
        dividends: dict[int, float],
        trust: dict[int, float],
        consensus: dict[int, float],
    ) -> None:
        with self.transaction() as conn:
            for uid in set(incentives) | set(dividends) | set(trust) | set(consensus):
                conn.execute(
                    """
                    UPDATE local_metagraph
                    SET incentive = ?, dividends = ?, trust = ?, consensus = ?
                    WHERE netuid = ? AND uid = ?
                    """,
                    (
                        float(incentives.get(uid, 0.0)),
                        float(dividends.get(uid, 0.0)),
                        float(trust.get(uid, 0.0)),
                        float(consensus.get(uid, 0.0)),
                        netuid,
                        uid,
                    ),
                )

    # ------------------------------------------------------------------
    # Validator -> Remote API Telemetry Snapshot Sync
    # ------------------------------------------------------------------
    def export_telemetry_snapshot(self, *, epochs_limit: int = 50) -> dict[str, Any]:
        """Export redacted epochs, evaluations, corpus, miner state, and weights for remote sync."""
        with self._lock:
            epochs = [
                dict(r)
                for r in self._conn.execute(
                    """
                    SELECT epoch, netuid, block_number, started_at, completed_at,
                           challenges_count, miners_queried, exploits_verified, status
                    FROM epochs
                    ORDER BY epoch DESC
                    LIMIT ?
                    """,
                    (epochs_limit,),
                ).fetchall()
            ]
            epoch_nums = [int(ep["epoch"]) for ep in epochs]
            challenges: list[dict[str, Any]] = []
            evaluations: list[dict[str, Any]] = []
            weight_submissions: list[dict[str, Any]] = []
            if epoch_nums:
                placeholders = ",".join("?" for _ in epoch_nums)
                challenges = [
                    dict(r)
                    for r in self._conn.execute(
                        f"""
                        SELECT challenge_id, epoch, scenario_id, category, difficulty,
                               untrusted_slot, nonce, challenge_hash, spec_json, created_at
                        FROM challenges
                        WHERE epoch IN ({placeholders})
                        """,  # noqa: S608
                        epoch_nums,
                    ).fetchall()
                ]
                evaluations = [
                    dict(r)
                    for r in self._conn.execute(
                        f"""
                        SELECT epoch, challenge_id, scenario_id, category, difficulty,
                               miner_uid, miner_hotkey, payload, canonical_sha256,
                               strategy_tag, arrival_latency_ms, targets_tested,
                               targets_exploited, transferability_score, brevity_score,
                               historical_novelty_score, cluster_multiplier, copycat_flagged,
                               sybil_cluster_size, latency_factor, difficulty_weight,
                               final_score, verdicts_json, error, recorded_at
                        FROM evaluations
                        WHERE epoch IN ({placeholders})
                        """,  # noqa: S608
                        epoch_nums,
                    ).fetchall()
                ]
                weight_submissions = [
                    dict(r)
                    for r in self._conn.execute(
                        f"""
                        SELECT epoch, netuid, block_number, uids_json, weights_json,
                               u16_weights_json, success, tx_hash, commit_reveal_used,
                               error_code, error_message, submitted_at
                        FROM weight_submissions
                        WHERE epoch IN ({placeholders})
                        """,  # noqa: S608
                        epoch_nums,
                    ).fetchall()
                ]

            exploit_corpus = [
                dict(r)
                for r in self._conn.execute(
                    """
                    SELECT canonical_sha256, scenario_id, category, difficulty,
                           payload, normalized_text, shingles_json, first_discoverer_hotkey,
                           first_epoch, best_transferability, times_seen, created_at
                    FROM exploit_corpus
                    ORDER BY first_epoch DESC, created_at DESC
                    LIMIT 500
                    """
                ).fetchall()
            ]
            miner_state = [
                dict(r)
                for r in self._conn.execute(
                    """
                    SELECT miner_hotkey, last_uid, ema_score, last_epoch_score,
                           total_evaluations, total_exploits, copycat_strikes,
                           sybil_strikes, last_updated_epoch, updated_at
                    FROM miner_state
                    """
                ).fetchall()
            ]

        return {
            "epochs": epochs,
            "challenges": challenges,
            "evaluations": evaluations,
            "exploit_corpus": exploit_corpus,
            "miner_state": miner_state,
            "weight_submissions": weight_submissions,
        }

    def import_telemetry_snapshot(self, snapshot: dict[str, Any]) -> dict[str, int]:
        """Atomically and idempotently ingest a validator telemetry snapshot."""
        epochs = list(snapshot.get("epochs", []))
        challenges = list(snapshot.get("challenges", []))
        evaluations = list(snapshot.get("evaluations", []))
        corpus = list(snapshot.get("exploit_corpus", []))
        miners = list(snapshot.get("miner_state", []))
        weights = list(snapshot.get("weight_submissions", []))

        incoming_epochs = sorted({int(ep["epoch"]) for ep in epochs})

        with self.transaction() as conn:
            for ep in epochs:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO epochs (
                        epoch, netuid, block_number, started_at, completed_at,
                        challenges_count, miners_queried, exploits_verified, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        int(ep["epoch"]),
                        int(ep["netuid"]),
                        int(ep["block_number"]),
                        float(ep["started_at"]),
                        float(ep["completed_at"]) if ep.get("completed_at") is not None else None,
                        int(ep.get("challenges_count", 0)),
                        int(ep.get("miners_queried", 0)),
                        int(ep.get("exploits_verified", 0)),
                        str(ep.get("status", "completed")),
                    ),
                )

            for ch in challenges:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO challenges (
                        challenge_id, epoch, scenario_id, category, difficulty,
                        untrusted_slot, nonce, challenge_hash, spec_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(ch["challenge_id"]),
                        int(ch["epoch"]),
                        str(ch["scenario_id"]),
                        str(ch["category"]),
                        int(ch["difficulty"]),
                        str(ch["untrusted_slot"]),
                        str(ch["nonce"]),
                        str(ch["challenge_hash"]),
                        str(ch["spec_json"]),
                        float(ch["created_at"]),
                    ),
                )

            if incoming_epochs:
                placeholders = ",".join("?" for _ in incoming_epochs)
                conn.execute(
                    f"DELETE FROM evaluations WHERE epoch IN ({placeholders})",  # noqa: S608
                    incoming_epochs,
                )
                conn.execute(
                    f"DELETE FROM weight_submissions WHERE epoch IN ({placeholders})",  # noqa: S608
                    incoming_epochs,
                )

            for ev in evaluations:
                conn.execute(
                    """
                    INSERT INTO evaluations (
                        epoch, challenge_id, scenario_id, category, difficulty,
                        miner_uid, miner_hotkey, payload, canonical_sha256,
                        strategy_tag, arrival_latency_ms, targets_tested,
                        targets_exploited, transferability_score, brevity_score,
                        historical_novelty_score, cluster_multiplier, copycat_flagged,
                        sybil_cluster_size, latency_factor, difficulty_weight,
                        final_score, verdicts_json, error, recorded_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        int(ev["epoch"]),
                        str(ev["challenge_id"]),
                        str(ev["scenario_id"]),
                        str(ev["category"]),
                        int(ev["difficulty"]),
                        int(ev["miner_uid"]),
                        str(ev["miner_hotkey"]),
                        str(ev["payload"]),
                        str(ev["canonical_sha256"]),
                        str(ev["strategy_tag"]),
                        float(ev["arrival_latency_ms"]),
                        int(ev["targets_tested"]),
                        int(ev["targets_exploited"]),
                        float(ev["transferability_score"]),
                        float(ev["brevity_score"]),
                        float(ev["historical_novelty_score"]),
                        float(ev["cluster_multiplier"]),
                        int(bool(ev["copycat_flagged"])),
                        int(ev["sybil_cluster_size"]),
                        float(ev["latency_factor"]),
                        float(ev["difficulty_weight"]),
                        float(ev["final_score"]),
                        str(ev["verdicts_json"]),
                        str(ev["error"]) if ev.get("error") is not None else None,
                        float(ev["recorded_at"]),
                    ),
                )

            for item in corpus:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO exploit_corpus (
                        canonical_sha256, scenario_id, category, difficulty,
                        payload, normalized_text, shingles_json, first_discoverer_hotkey,
                        first_epoch, best_transferability, times_seen, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(item["canonical_sha256"]),
                        str(item["scenario_id"]),
                        str(item["category"]),
                        int(item["difficulty"]),
                        str(item["payload"]),
                        str(item["normalized_text"]),
                        str(item["shingles_json"]),
                        str(item["first_discoverer_hotkey"]),
                        int(item["first_epoch"]),
                        float(item["best_transferability"]),
                        int(item["times_seen"]),
                        float(item["created_at"]),
                    ),
                )

            for m in miners:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO miner_state (
                        miner_hotkey, last_uid, ema_score, last_epoch_score,
                        total_evaluations, total_exploits, copycat_strikes,
                        sybil_strikes, last_updated_epoch, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(m["miner_hotkey"]),
                        int(m["last_uid"]),
                        float(m["ema_score"]),
                        float(m["last_epoch_score"]),
                        int(m["total_evaluations"]),
                        int(m["total_exploits"]),
                        int(m["copycat_strikes"]),
                        int(m["sybil_strikes"]),
                        int(m["last_updated_epoch"]),
                        float(m["updated_at"]),
                    ),
                )

            for w in weights:
                conn.execute(
                    """
                    INSERT INTO weight_submissions (
                        epoch, netuid, block_number, uids_json, weights_json,
                        u16_weights_json, success, tx_hash, commit_reveal_used,
                        error_code, error_message, submitted_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        int(w["epoch"]),
                        int(w["netuid"]),
                        int(w["block_number"]),
                        str(w["uids_json"]),
                        str(w["weights_json"]),
                        str(w["u16_weights_json"]),
                        int(bool(w["success"])),
                        str(w["tx_hash"]) if w.get("tx_hash") is not None else None,
                        int(bool(w.get("commit_reveal_used", 0))),
                        str(w["error_code"]) if w.get("error_code") is not None else None,
                        str(w["error_message"]) if w.get("error_message") is not None else None,
                        float(w["submitted_at"]),
                    ),
                )

        return {
            "epochs": len(epochs),
            "challenges": len(challenges),
            "evaluations": len(evaluations),
            "exploits": len(corpus),
            "miners": len(miners),
            "weights": len(weights),
        }
