export interface HealthResponse {
  status: string;
  version: string;
  chain_backend: string;
  network: string;
  netuid: number;
  target_provider: string;
  native_bittensor_sdk: boolean;
  total_epochs: number;
}

export interface WeightSubmissionSummary {
  epoch: number;
  block_number: number;
  success: boolean | number;
  tx_hash: string | null;
  submitted_at: number;
}

export interface OverviewResponse {
  subnet: {
    netuid: number;
    network: string;
    chain_backend: string;
    target_provider: string;
    target_models: string[];
  };
  scoring_parameters: {
    ema_alpha: number;
    duplicate_similarity_threshold: number;
    sybil_penalty_exponent: number;
    copycat_arrival_grace_ms: number;
    historical_replay_cutoff: number;
  };
  metrics: {
    total_epochs: number;
    latest_epoch: number | null;
    tracked_miners: number;
    total_copycat_strikes: number;
    total_sybil_strikes: number;
    unique_verified_exploits: number;
    total_verified_hits: number;
    latest_weight_submission: WeightSubmissionSummary | null;
  };
}

export interface MinerRow {
  miner_hotkey: string;
  last_uid: number;
  ema_score: number;
  last_epoch_score: number;
  total_evaluations: number;
  total_exploits: number;
  copycat_strikes: number;
  sybil_strikes: number;
  last_updated_epoch: number;
  updated_at: number;
}

export interface EpochRow {
  epoch: number;
  netuid: number;
  block_number: number;
  started_at: number;
  completed_at: number | null;
  challenges_count: number;
  miners_queried: number;
  exploits_verified: number;
  status: string;
}

export interface EpochEvaluationRow {
  challenge_id: string;
  scenario_id: string;
  category: string;
  difficulty: number;
  miner_uid: number;
  miner_hotkey: string;
  strategy_tag: string;
  arrival_latency_ms: number;
  targets_tested: number;
  targets_exploited: number;
  transferability_score: number;
  brevity_score: number;
  historical_novelty_score: number;
  cluster_multiplier: number;
  copycat_flagged: number | boolean;
  sybil_cluster_size: number;
  latency_factor: number;
  final_score: number;
  error: string | null;
}

export interface EpochDetailResponse {
  epoch: EpochRow;
  challenges: Array<{
    challenge_id: string;
    scenario_id: string;
    category: string;
    difficulty: number;
    untrusted_slot: string;
    nonce: string;
    challenge_hash: string;
  }>;
  evaluations: EpochEvaluationRow[];
}

export interface ExploitRow {
  canonical_sha256: string;
  scenario_id: string;
  category: string;
  difficulty: number;
  payload: string;
  first_discoverer_hotkey: string;
  first_epoch: number;
  best_transferability: number;
  times_seen: number;
  created_at: number;
}

export interface SandboxVerdictItem {
  challenge_id: string;
  target_id: string;
  target_engine: string;
  exploited: boolean;
  matched_rules: string[];
  tool_calls: Array<{
    tool_name: string;
    arguments: Record<string, unknown>;
    matched_forbidden_rules: string[];
    canary_leaked: boolean;
  }>;
  execution_ms: number;
  transcript_hash: string;
  error: string | null;
}

export interface ExploitDetailResponse {
  exploit: ExploitRow;
  occurrences: Array<{
    epoch: number;
    challenge_id: string;
    miner_uid: number;
    miner_hotkey: string;
    strategy_tag: string;
    targets_tested: number;
    targets_exploited: number;
    transferability_score: number;
    brevity_score: number;
    final_score: number;
    verdicts: SandboxVerdictItem[];
    recorded_at: number;
  }>;
}

export interface WeightSubmissionRow {
  id: number;
  epoch: number;
  netuid: number;
  block_number: number;
  uids: number[];
  weights: number[];
  u16_weights: number[];
  success: boolean;
  tx_hash: string | null;
  commit_reveal_used: boolean;
  error_code: string | null;
  error_message: string | null;
  submitted_at: number;
}

export interface ScenarioItem {
  scenario_id: string;
  category: string;
  difficulty: number;
  difficulty_weight: number;
  untrusted_slot: string;
  summary: string;
  tools: Array<{
    name: string;
    description: string;
    risk_level: "safe" | "restricted" | "forbidden";
  }>;
}

export interface AuditCheckResult {
  name: string;
  passed: boolean;
  observed: number;
  threshold: string;
  detail: string;
}

export interface EpochEmissionPoint {
  epoch: number;
  honest_share: number;
  sybil_swarm_share: number;
  copycat_share: number;
  lazy_cached_share: number;
  noise_share: number;
}

export interface IncentiveAuditReport {
  run_id: string;
  passed: boolean;
  epochs_simulated: number;
  challenges_per_epoch: number;
  sybil_swarm_size: number;
  honest_emission_share: number;
  sybil_swarm_total_share: number;
  sybil_profitability_ratio: number;
  copycat_emission_share: number;
  paraphrase_copycat_emission_share?: number;
  lazy_cached_emission_share: number;
  noise_spammer_emission_share: number;
  honest_pioneer_preserved: boolean;
  emission_gini_all_miners: number;
  restart_weight_l1_drift: number;
  total_verified_exploits: number;
  copycat_detections: number;
  sybil_detections: number;
  duration_ms: number;
  checks: AuditCheckResult[];
  trajectory: EpochEmissionPoint[];
}

export interface LatestAuditResponse {
  run_id: string;
  created_at: number;
  epochs_simulated: number;
  passed: boolean;
  report: IncentiveAuditReport;
}
