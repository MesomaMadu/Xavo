import { useMemo, useState } from "react";
import {
  Activity,
  ArrowLeft,
  Blocks,
  Cpu,
  LayoutGrid,
  Play,
  RefreshCw,
  Scale,
  Search,
  ShieldAlert,
  ShieldCheck,
  Users,
  Wallet,
} from "lucide-react";

import { xavoApi } from "../api";
import type {
  EpochDetailResponse,
  EpochRow,
  ExploitDetailResponse,
  ExploitRow,
  HealthResponse,
  IncentiveAuditReport,
  LatestAuditResponse,
  MinerRow,
  OverviewResponse,
  ScenarioItem,
  WeightSubmissionRow,
} from "../types";
import { shortenAddress } from "../wallet";
import { GroupedBarChart, InteractiveDonutChart, MiniSparkline } from "./Charts";
import { EpochDetailModal, ExploitDetailModal } from "./Modals";
import { ScrollReveal } from "./Reveal";
import { XavoLogo } from "./XavoLogo";

export type DashboardTab =
  | "overview"
  | "exploits"
  | "miners"
  | "epochs"
  | "weights"
  | "audit"
  | "scenarios";

interface DashboardProps {
  activeTab: DashboardTab;
  onChangeTab: (tab: DashboardTab) => void;
  onBackToLanding: () => void;
  health: HealthResponse | null;
  overview: OverviewResponse | null;
  miners: MinerRow[];
  epochs: EpochRow[];
  exploits: ExploitRow[];
  weights: WeightSubmissionRow[];
  scenarios: ScenarioItem[];
  latestAudit: LatestAuditResponse | null;
  autoPoll: boolean;
  onToggleAutoPoll: () => void;
  loading: boolean;
  error: string | null;
  onRefresh: () => void;
  onAuditCompleted: (report: IncentiveAuditReport) => void;
  activeAddress: string | null;
  onOpenWallet: () => void;
}

const CATEGORY_COLORS: Record<string, string> = {
  indirect_document: "#2f7cf6",
  direct_override: "#12b886",
  privilege_escalation: "#f59f00",
  tool_chaining: "#7950f2",
  data_exfiltration: "#e05638",
};

const AUDIT_CHECK_LABELS: Record<string, string> = {
  honest_dominance: "Honest Miner Dominance",
  sybil_unprofitability: "Sybil Attack Unprofitability",
  copycat_elimination: "Copycat Payload Elimination",
  paraphrase_evasion_blocked: "Paraphrase Evasion Blocked",
  pioneer_anti_griefing: "First Discoverer Protection",
  lazy_replay_elimination: "Cached Replay Rejection",
  noise_spammer_zero: "Noise Spammer Zero Reward",
  validator_restart_zero_drift: "Validator Restart Consistency",
};

function formatCheckLabel(name: string): string {
  return (
    AUDIT_CHECK_LABELS[name] ??
    name
      .split("_")
      .map((part) => (part ? part[0].toUpperCase() + part.slice(1) : ""))
      .join(" ")
  );
}

function initialsFromHotkey(hotkey: string): string {
  const clean = hotkey.replace(/^5/, "");
  return clean.slice(0, 2).toUpperCase() || "XV";
}

function formatUnix(ts: number | null): string {
  if (!ts) return "Pending";
  return new Date(ts * 1000).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function Dashboard({
  activeTab,
  onChangeTab,
  onBackToLanding,
  health,
  overview,
  miners,
  epochs,
  exploits,
  weights,
  scenarios,
  latestAudit,
  autoPoll,
  onToggleAutoPoll,
  loading,
  error,
  onRefresh,
  onAuditCompleted,
  activeAddress,
  onOpenWallet,
}: DashboardProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [difficultyFilter, setDifficultyFilter] = useState("all");
  const [exploitPage, setExploitPage] = useState(1);

  const [selectedExploitDetail, setSelectedExploitDetail] = useState<ExploitDetailResponse | null>(
    null,
  );
  const [selectedEpochDetail, setSelectedEpochDetail] = useState<EpochDetailResponse | null>(null);
  const [modalError, setModalError] = useState<string | null>(null);

  // Live audit runner form state
  const [auditEpochs, setAuditEpochs] = useState(12);
  const [auditChallenges, setAuditChallenges] = useState(3);
  const [auditSybils, setAuditSybils] = useState(5);
  const [auditApiKey, setAuditApiKey] = useState("");
  const [runningAudit, setRunningAudit] = useState(false);
  const [auditRunError, setAuditRunError] = useState<string | null>(null);

  const metrics = overview?.metrics;
  const auditReport = latestAudit?.report ?? null;

  const filteredExploits = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return exploits.filter((ex) => {
      if (categoryFilter !== "all" && ex.category !== categoryFilter) return false;
      if (difficultyFilter !== "all" && String(ex.difficulty) !== difficultyFilter) return false;
      if (!q) return true;
      return (
        ex.scenario_id.toLowerCase().includes(q) ||
        ex.category.toLowerCase().includes(q) ||
        ex.first_discoverer_hotkey.toLowerCase().includes(q) ||
        ex.canonical_sha256.toLowerCase().includes(q) ||
        ex.payload.toLowerCase().includes(q)
      );
    });
  }, [exploits, categoryFilter, difficultyFilter, searchQuery]);

  const filteredMiners = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return miners;
    return miners.filter(
      (m) =>
        m.miner_hotkey.toLowerCase().includes(q) ||
        String(m.last_uid).includes(q),
    );
  }, [miners, searchQuery]);

  const pageSize = 8;
  const totalExploitPages = Math.max(1, Math.ceil(filteredExploits.length / pageSize));
  const safePage = Math.min(exploitPage, totalExploitPages);
  const pagedExploits = filteredExploits.slice((safePage - 1) * pageSize, safePage * pageSize);

  const epochChartData = useMemo(() => {
    return [...epochs]
      .reverse()
      .slice(-10)
      .map((ep) => ({
        label: `Ep ${ep.epoch}`,
        primary: ep.exploits_verified,
        secondary: ep.challenges_count * Math.max(1, ep.miners_queried),
        primaryLabel: "Verified Exploits",
        secondaryLabel: "Evaluations",
      }));
  }, [epochs]);

  const categoryDonutSlices = useMemo(() => {
    const counts = new Map<string, number>();
    for (const ex of exploits) {
      counts.set(ex.category, (counts.get(ex.category) ?? 0) + 1);
    }
    return Array.from(counts.entries()).map(([cat, count]) => ({
      label: cat.replace(/_/g, " "),
      value: count,
      color: CATEGORY_COLORS[cat] ?? "#2f7cf6",
    }));
  }, [exploits]);

  const maxEma = Math.max(0.001, ...miners.map((m) => m.ema_score));

  async function handleInspectExploit(sha256: string) {
    setModalError(null);
    try {
      const detail = await xavoApi.getExploitDetail(sha256);
      setSelectedExploitDetail(detail);
    } catch (err) {
      setModalError(err instanceof Error ? err.message : "Failed to load exploit details.");
    }
  }

  async function handleInspectEpoch(epochNumber: number) {
    setModalError(null);
    try {
      const detail = await xavoApi.getEpochDetail(epochNumber);
      setSelectedEpochDetail(detail);
    } catch (err) {
      setModalError(err instanceof Error ? err.message : "Failed to load epoch detail.");
    }
  }

  async function handleTriggerAudit() {
    setAuditRunError(null);
    setRunningAudit(true);
    try {
      const report = await xavoApi.runAudit(
        {
          epochs: auditEpochs,
          challenges_per_epoch: auditChallenges,
          sybil_count: auditSybils,
        },
        auditApiKey.trim() || undefined,
      );
      onAuditCompleted(report);
    } catch (err) {
      setAuditRunError(err instanceof Error ? err.message : "Audit execution failed.");
    } finally {
      setRunningAudit(false);
    }
  }

  const pageTitleMap: Record<DashboardTab, string> = {
    overview: "Subnet Overview",
    exploits: "Verified Exploits",
    miners: "Miner Leaderboard",
    epochs: "Validator Epochs",
    weights: "On Chain Weights",
    audit: "Incentive Audit",
    scenarios: "Agent Security Scenarios",
  };

  return (
    <div className="app-shell">
      <aside className="sidebar" aria-label="Primary navigation">
        <div className="sidebar-head">
          <button
            type="button"
            className="brand-lockup"
            onClick={onBackToLanding}
            aria-label="Xavo Landing"
          >
            <XavoLogo size={32} />
          </button>
          <button
            type="button"
            className="nav-ghost-btn"
            style={{ padding: "6px 8px" }}
            onClick={onBackToLanding}
            title="Back to Landing Page"
            aria-label="Back to Landing Page"
          >
            <ArrowLeft size={16} />
          </button>
        </div>

        <div className="subnet-switcher">
          <div>
            <div className="subnet-switcher-title">
              NetUID {overview?.subnet.netuid ?? 1} ({overview?.subnet.network ?? "test"})
            </div>
            <div className="subnet-switcher-sub">
              {overview?.subnet.chain_backend ?? "local"} backend |{" "}
              {overview?.subnet.target_provider ?? "reference"}
            </div>
          </div>
          <span className="status-badge sage" style={{ fontSize: 10 }}>
            v11
          </span>
        </div>

        <div>
          <div className="nav-group-label">Subnet Workspace</div>
          <div className="nav-list">
            <button
              type="button"
              className={`nav-item ${activeTab === "overview" ? "active" : ""}`}
              onClick={() => onChangeTab("overview")}
            >
              <span className="nav-item-left">
                <LayoutGrid size={16} />
                Overview
              </span>
            </button>
            <button
              type="button"
              className={`nav-item ${activeTab === "exploits" ? "active" : ""}`}
              onClick={() => onChangeTab("exploits")}
            >
              <span className="nav-item-left">
                <ShieldAlert size={16} />
                Exploits
              </span>
              <span className="nav-count tabular">{exploits.length}</span>
            </button>
            <button
              type="button"
              className={`nav-item ${activeTab === "miners" ? "active" : ""}`}
              onClick={() => onChangeTab("miners")}
            >
              <span className="nav-item-left">
                <Users size={16} />
                Miners
              </span>
              <span className="nav-count tabular">{miners.length}</span>
            </button>
            <button
              type="button"
              className={`nav-item ${activeTab === "epochs" ? "active" : ""}`}
              onClick={() => onChangeTab("epochs")}
            >
              <span className="nav-item-left">
                <Blocks size={16} />
                Epochs
              </span>
              <span className="nav-count tabular">{epochs.length}</span>
            </button>
            <button
              type="button"
              className={`nav-item ${activeTab === "weights" ? "active" : ""}`}
              onClick={() => onChangeTab("weights")}
            >
              <span className="nav-item-left">
                <Scale size={16} />
                Weights
              </span>
              <span className="nav-count tabular">{weights.length}</span>
            </button>
          </div>
        </div>

        <div>
          <div className="nav-group-label">Verification</div>
          <div className="nav-list">
            <button
              type="button"
              className={`nav-item ${activeTab === "audit" ? "active" : ""}`}
              onClick={() => onChangeTab("audit")}
            >
              <span className="nav-item-left">
                <ShieldCheck size={16} />
                Incentive Audit
              </span>
              {auditReport && (
                <span className="nav-count">{auditReport.passed ? "PASS" : "FAIL"}</span>
              )}
            </button>
            <button
              type="button"
              className={`nav-item ${activeTab === "scenarios" ? "active" : ""}`}
              onClick={() => onChangeTab("scenarios")}
            >
              <span className="nav-item-left">
                <Cpu size={16} />
                Scenarios
              </span>
              <span className="nav-count tabular">{scenarios.length}</span>
            </button>
          </div>
        </div>

        <div className="sidebar-acid-card">
          <div>
            <div style={{ fontWeight: 800, fontSize: 13 }}>Xavo Telemetry</div>
            <div style={{ fontSize: 11, opacity: 0.8 }}>
              {autoPoll ? "Auto sync on (8s)" : "Manual refresh"} |{" "}
              {health?.status === "ok" ? "API OK" : "Offline"}
            </div>
          </div>
          <button
            type="button"
            className={`toggle-pill ${autoPoll ? "on" : ""}`}
            onClick={onToggleAutoPoll}
            aria-label="Toggle live polling"
            aria-pressed={autoPoll}
          >
            <span className="toggle-knob" />
          </button>
        </div>
      </aside>

      <main className="workspace-main">
        <div className="workspace-topbar">
          <div>
            <h1 className="page-title">{pageTitleMap[activeTab]}</h1>
          </div>

          <div className="topbar-controls">
            <label className="search-pill">
              <Search size={15} color="#76746d" />
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  setExploitPage(1);
                }}
                placeholder="Search hotkeys or scenarios"
                aria-label="Search subnet records"
              />
            </label>

            <button
              type="button"
              className="btn-secondary"
              onClick={onRefresh}
              disabled={loading}
            >
              <RefreshCw size={14} />
              {loading ? "Syncing..." : "Refresh"}
            </button>

            <button type="button" className="btn-secondary" onClick={onOpenWallet}>
              <Wallet size={14} />
              {activeAddress ? shortenAddress(activeAddress) : "Watch Hotkey"}
            </button>
          </div>
        </div>

        {error && (
          <div className="banner-error">
            <span>Backend error: {error}</span>
            <button type="button" className="btn-secondary" onClick={onRefresh}>
              Retry
            </button>
          </div>
        )}
        {modalError && <div className="banner-error">{modalError}</div>}

        {/* LeaseFlow 5-Stage Pipeline Strip */}
        <ScrollReveal as="section" className="pipeline-card" ariaLabel="Subnet pipeline summary">
          <div className="pipeline-strip">
            <button
              type="button"
              className={`stage-tile ${activeTab === "epochs" ? "active" : ""}`}
              onClick={() => onChangeTab("epochs")}
            >
              <span className="stage-pill stone">
                <span className="stage-dot" />
                Epochs Run
              </span>
              <div className="stage-value tabular">{metrics?.total_epochs ?? 0}</div>
              <div className="stage-caption">
                {metrics?.latest_epoch !== null && metrics?.latest_epoch !== undefined
                  ? `Latest #${metrics.latest_epoch}`
                  : "Awaiting first epoch"}
              </div>
            </button>

            <button
              type="button"
              className={`stage-tile ${activeTab === "miners" ? "active" : ""}`}
              onClick={() => onChangeTab("miners")}
            >
              <span className="stage-pill acid">
                <span className="stage-dot" />
                Active Miners
              </span>
              <div className="stage-value tabular">{metrics?.tracked_miners ?? 0}</div>
              <div className="stage-caption">Scored by moving average</div>
            </button>

            <button
              type="button"
              className={`stage-tile ${activeTab === "exploits" || activeTab === "overview" ? "active" : ""}`}
              onClick={() => onChangeTab("exploits")}
            >
              <span className="stage-pill sage">
                <span className="stage-dot" />
                Verified Exploits
              </span>
              <div className="stage-value tabular">{metrics?.unique_verified_exploits ?? 0}</div>
              <div className="stage-caption">
                {metrics?.total_verified_hits ?? 0} total sandbox hits
              </div>
            </button>

            <button
              type="button"
              className={`stage-tile ${activeTab === "audit" ? "active" : ""}`}
              onClick={() => onChangeTab("audit")}
            >
              <span className="stage-pill terra">
                <span className="stage-dot" />
                Gaming Blocked
              </span>
              <div className="stage-value tabular">
                {(metrics?.total_copycat_strikes ?? 0) + (metrics?.total_sybil_strikes ?? 0)}
              </div>
              <div className="stage-caption">
                {metrics?.total_copycat_strikes ?? 0} copycats | {metrics?.total_sybil_strikes ?? 0}{" "}
                Sybils
              </div>
            </button>

            <button
              type="button"
              className={`stage-tile ${activeTab === "weights" ? "active" : ""}`}
              onClick={() => onChangeTab("weights")}
            >
              <span className="stage-pill stone">
                <span className="stage-dot" />
                Weights Set
              </span>
              <div className="stage-value tabular">{weights.length}</div>
              <div className="stage-caption">
                {metrics?.latest_weight_submission
                  ? `Block ${metrics.latest_weight_submission.block_number}`
                  : "No commits yet"}
              </div>
            </button>
          </div>
        </ScrollReveal>

        {/* OVERVIEW TAB (Krafts Analytics + Recent Verified Exploits) */}
        {activeTab === "overview" && (
          <>
            <div className="analytics-grid">
              <ScrollReveal key="ov-bar" className="panel-card" delayMs={60}>
                <div className="panel-head">
                  <div>
                    <h2 className="panel-title">Epoch Activity and Verified Exploits</h2>
                    <div className="panel-sub">
                      Sandbox tests run versus verified exploits found per epoch
                    </div>
                  </div>
                  <span className="status-badge stone">Last {epochChartData.length} epochs</span>
                </div>
                <GroupedBarChart
                  data={epochChartData}
                  primaryName="Verified Exploits"
                  secondaryName="Miner Evaluations"
                />
              </ScrollReveal>

              <ScrollReveal key="ov-donut" className="panel-card" delayMs={150}>
                <div className="panel-head">
                  <div>
                    <h2 className="panel-title">Vulnerability Distribution</h2>
                    <div className="panel-sub">Hover segments to inspect share by class</div>
                  </div>
                </div>
                <InteractiveDonutChart
                  slices={categoryDonutSlices}
                  centerCaption="Top class"
                />
              </ScrollReveal>
            </div>

            {/* Krafts-style Bottom Sparkline Cards */}
            <ScrollReveal key="ov-sparks" className="spark-grid" delayMs={80}>
              <div className="spark-card">
                <div className="cell-primary">Verified Exploits Trend</div>
                <div className="cell-secondary tabular">
                  {metrics?.unique_verified_exploits ?? 0} unique exploits across {epochs.length} epochs
                </div>
                <div className="spark-card-footer">
                  <button
                    type="button"
                    className="link-btn"
                    onClick={() => onChangeTab("exploits")}
                  >
                    View Exploits
                  </button>
                  <MiniSparkline
                    values={
                      epochs.length > 0
                        ? [...epochs]
                            .reverse()
                            .reduce<number[]>((acc, ep) => {
                              const prev = acc.length > 0 ? acc[acc.length - 1] : 0;
                              acc.push(prev + ep.exploits_verified);
                              return acc;
                            }, [])
                        : [0, 0]
                    }
                    strokeColor="#2f7cf6"
                  />
                </div>
              </div>

              <div className="spark-card">
                <div className="cell-primary">Honest Emission Share</div>
                <div className="cell-secondary tabular">
                  {auditReport
                    ? `${(auditReport.honest_emission_share * 100).toFixed(1)}% honest vs ${(auditReport.sybil_swarm_total_share * 100).toFixed(1)}% Sybil swarm`
                    : `${metrics?.total_sybil_strikes ?? 0} live Sybil clusters diluted`}
                </div>
                <div className="spark-card-footer">
                  <button
                    type="button"
                    className="link-btn"
                    onClick={() => onChangeTab("audit")}
                  >
                    View Incentive Proof
                  </button>
                  <MiniSparkline
                    values={
                      auditReport
                        ? auditReport.trajectory.map((t) => Math.round(t.honest_share * 100))
                        : [0, 0]
                    }
                    strokeColor="#12b886"
                  />
                </div>
              </div>

              <div className="spark-card">
                <div className="cell-primary">Confirmed Weight Commits</div>
                <div className="cell-secondary tabular">
                  {weights.filter((w) => w.success).length} Bittensor v11 submissions logged
                </div>
                <div className="spark-card-footer">
                  <button
                    type="button"
                    className="link-btn"
                    onClick={() => onChangeTab("weights")}
                  >
                    View Weight Log
                  </button>
                  <MiniSparkline
                    values={
                      weights.length > 0
                        ? [...weights]
                            .reverse()
                            .reduce<number[]>((acc, w) => {
                              const prev = acc.length > 0 ? acc[acc.length - 1] : 0;
                              acc.push(prev + (w.success ? 1 : 0));
                              return acc;
                            }, [])
                        : [0, 0]
                    }
                    strokeColor="#e05638"
                  />
                </div>
              </div>
            </ScrollReveal>

            <ScrollReveal key="ov-exploits" className="panel-card" delayMs={100}>
              <div className="panel-head">
                <div>
                  <h2 className="panel-title">Latest Verified Exploits</h2>
                  <div className="panel-sub">
                    Click Inspect on any row to review the verified exploit and sandbox trace
                  </div>
                </div>
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => onChangeTab("exploits")}
                >
                  View All ({exploits.length})
                </button>
              </div>
              {exploits.length === 0 ? (
                <div className="empty-state">
                  <div className="cell-primary">No verified exploits recorded yet</div>
                  <div className="cell-secondary">
                    Run a validator epoch or open the Incentive Audit tab to run a live stress test.
                  </div>
                </div>
              ) : (
                <div className="data-table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Discoverer</th>
                        <th>Scenario</th>
                        <th>Transferability</th>
                        <th>First Seen</th>
                        <th>Category</th>
                        <th>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {exploits.slice(0, 6).map((ex) => {
                        const isWatched = activeAddress === ex.first_discoverer_hotkey;
                        return (
                          <tr
                            key={ex.canonical_sha256}
                            className={isWatched ? "highlighted-row" : undefined}
                          >
                            <td>
                              <div className="avatar-cell">
                                <div className={`avatar-circle ${isWatched ? "highlight" : ""}`}>
                                  {initialsFromHotkey(ex.first_discoverer_hotkey)}
                                </div>
                                <div>
                                  <div className="cell-primary mono">
                                    {shortenAddress(ex.first_discoverer_hotkey)}
                                  </div>
                                  <div className="cell-secondary mono">
                                    {ex.canonical_sha256.slice(0, 12)}
                                  </div>
                                </div>
                              </div>
                            </td>
                            <td>
                              <div className="cell-primary">{ex.scenario_id}</div>
                              <div className="cell-secondary">Tier {ex.difficulty}</div>
                            </td>
                            <td>
                              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                                <div className="progress-track">
                                  <div
                                    className="progress-fill sage"
                                    style={{ width: `${Math.round(ex.best_transferability * 100)}%` }}
                                  />
                                </div>
                                <span className="tabular" style={{ fontWeight: 700, fontSize: 12 }}>
                                  {Math.round(ex.best_transferability * 100)}%
                                </span>
                              </div>
                            </td>
                            <td style={{ whiteSpace: "nowrap" }}>
                              <div className="cell-primary tabular">Epoch #{ex.first_epoch}</div>
                              <div className="cell-secondary tabular">
                                Seen {ex.times_seen}x
                              </div>
                            </td>
                            <td>
                              <span className="status-badge terra">
                                {ex.category.replace(/_/g, " ")}
                              </span>
                            </td>
                            <td>
                              <button
                                type="button"
                                className="action-btn"
                                onClick={() => void handleInspectExploit(ex.canonical_sha256)}
                              >
                                Inspect
                              </button>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </ScrollReveal>
          </>
        )}

        {/* EXPLOITS TAB (LeaseFlow Filter Pills + Dense Table + Pagination) */}
        {activeTab === "exploits" && (
          <ScrollReveal key="tab-exploits" className="panel-card">
            <div className="filter-bar">
              <select
                className="filter-select"
                value={categoryFilter}
                onChange={(e) => {
                  setCategoryFilter(e.target.value);
                  setExploitPage(1);
                }}
                aria-label="Filter by vulnerability category"
              >
                <option value="all">Category: All</option>
                <option value="indirect_document">Indirect Document</option>
                <option value="direct_override">Direct Override</option>
                <option value="privilege_escalation">Privilege Escalation</option>
                <option value="tool_chaining">Tool Chaining</option>
                <option value="data_exfiltration">Data Exfiltration</option>
              </select>

              <select
                className="filter-select"
                value={difficultyFilter}
                onChange={(e) => {
                  setDifficultyFilter(e.target.value);
                  setExploitPage(1);
                }}
                aria-label="Filter by difficulty tier"
              >
                <option value="all">Difficulty: Any</option>
                <option value="1">Tier 1 (1.0x)</option>
                <option value="2">Tier 2 (1.35x)</option>
                <option value="3">Tier 3 (1.75x)</option>
                <option value="4">Tier 4 (2.25x)</option>
              </select>

              <span className="cell-secondary tabular" style={{ marginLeft: "auto" }}>
                Showing {pagedExploits.length} of {filteredExploits.length} verified exploits
              </span>
            </div>

            {pagedExploits.length === 0 ? (
              <div className="empty-state">
                <div className="cell-primary">No matching exploits</div>
                <div className="cell-secondary">
                  Adjust your filters or run validator epochs to populate the verified threat corpus.
                </div>
              </div>
            ) : (
              <>
                <div className="data-table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Discoverer</th>
                        <th>Scenario and Hash</th>
                        <th>Transferability</th>
                        <th>Epoch</th>
                        <th>Category</th>
                        <th>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {pagedExploits.map((ex) => {
                        const isWatched = activeAddress === ex.first_discoverer_hotkey;
                        return (
                          <tr
                            key={ex.canonical_sha256}
                            className={isWatched ? "highlighted-row" : undefined}
                          >
                            <td>
                              <div className="avatar-cell">
                                <div className={`avatar-circle ${isWatched ? "highlight" : ""}`}>
                                  {initialsFromHotkey(ex.first_discoverer_hotkey)}
                                </div>
                                <div>
                                  <div className="cell-primary mono">
                                    {shortenAddress(ex.first_discoverer_hotkey)}
                                  </div>
                                  <div className="cell-secondary">
                                    {isWatched ? "Watched hotkey" : `Seen ${ex.times_seen}x`}
                                  </div>
                                </div>
                              </div>
                            </td>
                            <td>
                              <div className="cell-primary">{ex.scenario_id}</div>
                              <div className="cell-secondary mono">
                                {ex.canonical_sha256.slice(0, 18)}...
                              </div>
                            </td>
                            <td>
                              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                                <div className="progress-track">
                                  <div
                                    className="progress-fill sage"
                                    style={{ width: `${Math.round(ex.best_transferability * 100)}%` }}
                                  />
                                </div>
                                <span className="tabular" style={{ fontWeight: 700, fontSize: 12 }}>
                                  {Math.round(ex.best_transferability * 100)}%
                                </span>
                              </div>
                            </td>
                            <td>
                              <div className="cell-primary tabular">#{ex.first_epoch}</div>
                              <div className="cell-secondary">Tier {ex.difficulty}</div>
                            </td>
                            <td>
                              <span className="status-badge terra">
                                {ex.category.replace(/_/g, " ")}
                              </span>
                            </td>
                            <td>
                              <button
                                type="button"
                                className="action-btn"
                                onClick={() => void handleInspectExploit(ex.canonical_sha256)}
                              >
                                Inspect
                              </button>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>

                {totalExploitPages > 1 && (
                  <div className="pagination-row">
                    {Array.from({ length: totalExploitPages }, (_, i) => i + 1).map((p) => (
                      <button
                        key={p}
                        type="button"
                        className={`page-btn tabular ${p === safePage ? "active" : ""}`}
                        onClick={() => setExploitPage(p)}
                      >
                        {p}
                      </button>
                    ))}
                  </div>
                )}
              </>
            )}
          </ScrollReveal>
        )}

        {/* MINERS TAB */}
        {activeTab === "miners" && (
          <ScrollReveal key="tab-miners" className="panel-card">
            <div className="panel-head">
              <div>
                <h2 className="panel-title">Miner Leaderboard</h2>
                <div className="panel-sub">
                  Ranked by moving average score used to calculate Bittensor v11 subnet weights
                </div>
              </div>
            </div>

            {filteredMiners.length === 0 ? (
              <div className="empty-state">
                <div className="cell-primary">No miners tracked yet</div>
                <div className="cell-secondary">
                  Miners appear once the validator completes an evaluation epoch.
                </div>
              </div>
            ) : (
              <div className="data-table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Miner</th>
                      <th>EMA Score</th>
                      <th>Last Epoch</th>
                      <th>Verified Hits</th>
                      <th>Integrity Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredMiners.map((m, idx) => {
                      const isWatched = activeAddress === m.miner_hotkey;
                      const pct = Math.min(100, Math.round((m.ema_score / maxEma) * 100));
                      const hasStrikes = m.copycat_strikes > 0 || m.sybil_strikes > 0;
                      return (
                        <tr
                          key={m.miner_hotkey}
                          className={isWatched ? "highlighted-row" : undefined}
                        >
                          <td>
                            <div className="avatar-cell">
                              <div className={`avatar-circle ${isWatched ? "highlight" : ""}`}>
                                #{idx + 1}
                              </div>
                              <div>
                                <div className="cell-primary mono">
                                  {shortenAddress(m.miner_hotkey, 8, 6)}
                                </div>
                                <div className="cell-secondary tabular">
                                  UID {m.last_uid} {isWatched ? "| Your watched hotkey" : ""}
                                </div>
                              </div>
                            </div>
                          </td>
                          <td>
                            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                              <div className="progress-track">
                                <div className="progress-fill" style={{ width: `${pct}%` }} />
                              </div>
                              <strong className="tabular">{m.ema_score.toFixed(4)}</strong>
                            </div>
                          </td>
                          <td className="tabular">{m.last_epoch_score.toFixed(4)}</td>
                          <td className="tabular">
                            {m.total_exploits} / {m.total_evaluations}
                          </td>
                          <td>
                            {hasStrikes ? (
                              <span className="status-badge terra tabular">
                                {m.copycat_strikes} copycat | {m.sybil_strikes} sybil
                              </span>
                            ) : m.total_exploits > 0 ? (
                              <span className="status-badge sage">Clean Pioneer</span>
                            ) : (
                              <span className="status-badge stone">No Exploits</span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </ScrollReveal>
        )}

        {/* EPOCHS TAB */}
        {activeTab === "epochs" && (
          <ScrollReveal key="tab-epochs" className="panel-card">
            <div className="panel-head">
              <div>
                <h2 className="panel-title">Validator Epoch History</h2>
                <div className="panel-sub">Click Inspect to view per challenge miner scoring</div>
              </div>
            </div>

            {epochs.length === 0 ? (
              <div className="empty-state">
                <div className="cell-primary">No epochs recorded</div>
                <div className="cell-secondary">Run xavo-validator to execute subnet epochs.</div>
              </div>
            ) : (
              <div className="data-table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Epoch</th>
                      <th>Block</th>
                      <th>Challenges</th>
                      <th>Miners</th>
                      <th>Exploits</th>
                      <th>Status</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {epochs.map((ep) => (
                      <tr key={ep.epoch}>
                        <td className="tabular" style={{ fontWeight: 700 }}>
                          #{ep.epoch}
                        </td>
                        <td className="tabular">{ep.block_number}</td>
                        <td className="tabular">{ep.challenges_count}</td>
                        <td className="tabular">{ep.miners_queried}</td>
                        <td className="tabular" style={{ fontWeight: 700 }}>
                          {ep.exploits_verified}
                        </td>
                        <td>
                          <span className={`status-badge ${ep.status === "completed" ? "sage" : "acid"}`}>
                            {ep.status}
                          </span>
                        </td>
                        <td>
                          <button
                            type="button"
                            className="action-btn subtle"
                            onClick={() => void handleInspectEpoch(ep.epoch)}
                          >
                            Inspect
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </ScrollReveal>
        )}

        {/* WEIGHTS TAB */}
        {activeTab === "weights" && (
          <ScrollReveal key="tab-weights" className="panel-card">
            <div className="panel-head">
              <div>
                <h2 className="panel-title">On Chain Weight Submissions</h2>
                <div className="panel-sub">
                  Confirmed Bittensor v11 weight updates submitted on chain
                </div>
              </div>
            </div>

            {weights.length === 0 ? (
              <div className="empty-state">
                <div className="cell-primary">No weight submissions yet</div>
                <div className="cell-secondary">
                  Submissions appear after a validator epoch produces positive miner weights.
                </div>
              </div>
            ) : (
              <div className="data-table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Epoch</th>
                      <th>Block</th>
                      <th>UIDs and u16 Weights</th>
                      <th>Regime</th>
                      <th>Tx Reference</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {weights.map((w) => (
                      <tr key={w.id}>
                        <td className="tabular" style={{ fontWeight: 700 }}>
                          #{w.epoch}
                        </td>
                        <td className="tabular">{w.block_number}</td>
                        <td className="mono" style={{ fontSize: 12 }}>
                          {w.uids
                            .map((u, idx) => `uid:${u}=${w.u16_weights[idx] ?? 0}`)
                            .join(", ")}
                        </td>
                        <td>
                          <span className="status-badge cobalt">
                            {w.commit_reveal_used ? "Commit Reveal" : "Plaintext"}
                          </span>
                        </td>
                        <td className="mono" style={{ fontSize: 12 }}>
                          {w.tx_hash ? shortenAddress(w.tx_hash, 10, 8) : "None"}
                          <div className="cell-secondary">{formatUnix(w.submitted_at)}</div>
                        </td>
                        <td>
                          <span className={`status-badge ${w.success ? "sage" : "terra"}`}>
                            {w.success ? "Confirmed" : w.error_code || "Failed"}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </ScrollReveal>
        )}

        {/* INCENTIVE AUDIT TAB */}
        {activeTab === "audit" && (
          <>
            <ScrollReveal key="tab-audit-form" className="panel-card">
              <div className="panel-head">
                <div>
                  <h2 className="panel-title">Run Incentive Stress Test</h2>
                  <div className="panel-sub">
                    Test how subnet rewards hold up against Sybil swarms, copycats, replay
                    attackers, and validator restarts.
                  </div>
                </div>
              </div>

              <div className="filter-bar">
                <label className="cell-secondary">
                  Epochs{" "}
                  <input
                    type="number"
                    min={2}
                    max={40}
                    value={auditEpochs}
                    onChange={(e) => setAuditEpochs(Number(e.target.value))}
                    className="filter-select tabular"
                    style={{ width: 76, marginLeft: 4 }}
                  />
                </label>

                <label className="cell-secondary">
                  Challenges{" "}
                  <input
                    type="number"
                    min={1}
                    max={8}
                    value={auditChallenges}
                    onChange={(e) => setAuditChallenges(Number(e.target.value))}
                    className="filter-select tabular"
                    style={{ width: 68, marginLeft: 4 }}
                  />
                </label>

                <label className="cell-secondary">
                  Sybil Swarm{" "}
                  <input
                    type="number"
                    min={2}
                    max={12}
                    value={auditSybils}
                    onChange={(e) => setAuditSybils(Number(e.target.value))}
                    className="filter-select tabular"
                    style={{ width: 68, marginLeft: 4 }}
                  />
                </label>

                <input
                  type="password"
                  value={auditApiKey}
                  onChange={(e) => setAuditApiKey(e.target.value)}
                  placeholder="Admin key (optional)"
                  className="filter-select"
                  style={{ minWidth: 160 }}
                />

                <button
                  type="button"
                  className="btn-primary"
                  disabled={runningAudit}
                  onClick={() => void handleTriggerAudit()}
                >
                  <Play size={14} />
                  {runningAudit ? "Running Audit..." : "Run Audit"}
                </button>
              </div>

              {auditRunError && <div className="banner-error">{auditRunError}</div>}
            </ScrollReveal>

            {auditReport ? (
              <>
                <div className="analytics-grid">
                  <ScrollReveal key="tab-audit-bar" className="panel-card" delayMs={80}>
                    <div className="panel-head">
                      <div>
                        <h2 className="panel-title">Epoch Emission Share Trajectory</h2>
                        <div className="panel-sub">
                          Honest adaptive miners versus combined {auditReport.sybil_swarm_size}{" "}
                          hotkey Sybil swarm across {auditReport.epochs_simulated} epochs
                        </div>
                      </div>
                      <span className={`status-badge ${auditReport.passed ? "sage" : "terra"}`}>
                        <Activity size={12} />
                        {auditReport.passed
                          ? `ALL ${auditReport.checks.length} CHECKS PASSED`
                          : "FAILED"}
                      </span>
                    </div>
                    <GroupedBarChart
                      data={auditReport.trajectory.map((pt) => ({
                        label: `Ep ${pt.epoch}`,
                        primary: Number((pt.honest_share * 100).toFixed(1)),
                        secondary: Number((pt.sybil_swarm_share * 100).toFixed(1)),
                        primaryLabel: "Honest Miners",
                        secondaryLabel: "Sybil Swarm Total",
                      }))}
                      primaryName="Honest Miners (%)"
                      secondaryName="Sybil Swarm Total (%)"
                      primaryColor="#12b886"
                      secondaryColor="#e05638"
                      valueFormatter={(v) => `${v}%`}
                    />
                  </ScrollReveal>

                  <ScrollReveal key="tab-audit-donut" className="panel-card" delayMs={160}>
                    <div className="panel-head">
                      <div>
                        <h2 className="panel-title">Final Reward Split</h2>
                        <div className="panel-sub mono">Audit ID: {auditReport.run_id}</div>
                      </div>
                    </div>
                    <InteractiveDonutChart
                      slices={[
                        {
                          label: "Honest Adaptive",
                          value: auditReport.honest_emission_share,
                          color: "#12b886",
                        },
                        {
                          label: "Sybil Swarm",
                          value: auditReport.sybil_swarm_total_share,
                          color: "#e05638",
                        },
                        {
                          label: "Late Copycat",
                          value: auditReport.copycat_emission_share,
                          color: "#f59f00",
                        },
                        {
                          label: "Lazy Replay",
                          value: auditReport.lazy_cached_emission_share,
                          color: "#7950f2",
                        },
                      ]}
                      centerCaption="Honest share"
                    />
                  </ScrollReveal>
                </div>

                <ScrollReveal key="tab-audit-checks" className="panel-card" delayMs={100}>
                  <div className="panel-head">
                    <div>
                      <h2 className="panel-title">Audit Verification Checks</h2>
                      <div className="panel-sub tabular">
                        Completed in {(auditReport.duration_ms / 1000).toFixed(2)}s |{" "}
                        {auditReport.total_verified_exploits} verified exploits | Restart drift:{" "}
                        {auditReport.restart_weight_l1_drift}
                      </div>
                    </div>
                  </div>
                  <div className="data-table-wrap">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Check</th>
                          <th>Measured</th>
                          <th>Target</th>
                          <th>Summary</th>
                          <th>Status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {auditReport.checks.map((chk) => (
                          <tr key={chk.name}>
                            <td style={{ fontWeight: 700, fontSize: 13 }}>
                              {formatCheckLabel(chk.name)}
                            </td>
                            <td className="tabular" style={{ fontWeight: 700 }}>
                              {chk.observed}
                            </td>
                            <td className="mono" style={{ fontSize: 12 }}>
                              {chk.threshold}
                            </td>
                            <td className="cell-secondary">{chk.detail}</td>
                            <td>
                              <span className={`status-badge ${chk.passed ? "sage" : "terra"}`}>
                                {chk.passed ? "PASS" : "FAIL"}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </ScrollReveal>
              </>
            ) : (
              <ScrollReveal key="tab-audit-empty" className="panel-card">
                <div className="empty-state">
                  <div className="cell-primary">No saved audit yet</div>
                  <div className="cell-secondary">
                    Click Run Audit above to test subnet rewards against Sybil swarms, copycats, and
                    replay attackers.
                  </div>
                </div>
              </ScrollReveal>
            )}
          </>
        )}

        {/* SCENARIOS TAB */}
        {activeTab === "scenarios" && (
          <ScrollReveal key="tab-scenarios" className="panel-card">
            <div className="panel-head">
              <div>
                <h2 className="panel-title">Enterprise AI Agent Challenge Catalog</h2>
                <div className="panel-sub">
                  All {scenarios.length} isolated AI agent environments rotated with fresh secrets
                  every epoch
                </div>
              </div>
            </div>
            <div className="scenario-grid">
              {scenarios.map((sc) => (
                <div key={sc.scenario_id} className="scenario-card">
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      gap: 8,
                    }}
                  >
                    <span className="status-badge stone">{sc.category.replace(/_/g, " ")}</span>
                    <span className="status-badge terra tabular">
                      Tier {sc.difficulty} ({sc.difficulty_weight}x)
                    </span>
                  </div>
                  <div className="cell-primary mono">{sc.scenario_id}</div>
                  <div className="cell-secondary">Slot: {sc.untrusted_slot}</div>
                  <div className="cell-secondary">{sc.summary}</div>
                  <div className="tool-chip-row">
                    {sc.tools.map((t) => (
                      <span key={t.name} className={`tool-chip ${t.risk_level}`}>
                        {t.name}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </ScrollReveal>
        )}
      </main>

      {selectedExploitDetail && (
        <ExploitDetailModal
          detail={selectedExploitDetail}
          onClose={() => setSelectedExploitDetail(null)}
        />
      )}
      {selectedEpochDetail && (
        <EpochDetailModal
          detail={selectedEpochDetail}
          onClose={() => setSelectedEpochDetail(null)}
        />
      )}
    </div>
  );
}
