import { useCallback, useEffect, useState } from "react";

import { xavoApi } from "./api";
import { Dashboard, type DashboardTab } from "./components/Dashboard";
import { LandingPage } from "./components/LandingPage";
import { WalletModal } from "./components/Modals";
import type {
  EpochRow,
  ExploitRow,
  HealthResponse,
  IncentiveAuditReport,
  LatestAuditResponse,
  MinerRow,
  OverviewResponse,
  ScenarioItem,
  WeightSubmissionRow,
} from "./types";

type AppView = "landing" | "dashboard";

function readInitialView(): AppView {
  if (typeof window !== "undefined" && window.location.hash.startsWith("#/dashboard")) {
    return "dashboard";
  }
  return "landing";
}

export function App() {
  const [view, setView] = useState<AppView>(readInitialView);
  const [activeTab, setActiveTab] = useState<DashboardTab>("overview");
  const [autoPoll, setAutoPoll] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [overview, setOverview] = useState<OverviewResponse | null>(null);
  const [miners, setMiners] = useState<MinerRow[]>([]);
  const [epochs, setEpochs] = useState<EpochRow[]>([]);
  const [exploits, setExploits] = useState<ExploitRow[]>([]);
  const [weights, setWeights] = useState<WeightSubmissionRow[]>([]);
  const [scenarios, setScenarios] = useState<ScenarioItem[]>([]);
  const [latestAudit, setLatestAudit] = useState<LatestAuditResponse | null>(null);

  const [walletModalOpen, setWalletModalOpen] = useState(false);
  const [activeAddress, setActiveAddress] = useState<string | null>(() =>
    localStorage.getItem("xavo_watched_ss58"),
  );
  const [activeSource, setActiveSource] = useState<string | null>(() =>
    localStorage.getItem("xavo_watched_source"),
  );

  const fetchAll = useCallback(async () => {
    setLoading(true);
    try {
      const [h, ov, m, ep, ex, w, sc, aud] = await Promise.all([
        xavoApi.getHealth(),
        xavoApi.getOverview(),
        xavoApi.getMiners(100),
        xavoApi.getEpochs(50),
        xavoApi.getExploits({ limit: 150 }),
        xavoApi.getWeights(50),
        xavoApi.getScenarios(),
        xavoApi.getLatestAudit(),
      ]);
      setHealth(h);
      setOverview(ov);
      setMiners(m.miners);
      setEpochs(ep.epochs);
      setExploits(ex.exploits);
      setWeights(w.weight_submissions);
      setScenarios(sc.scenarios);
      setLatestAudit(aud);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reach Xavo backend API.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchAll();
  }, [fetchAll]);

  useEffect(() => {
    if (!autoPoll) return;
    const timer = window.setInterval(() => {
      void fetchAll();
    }, 8000);
    return () => window.clearInterval(timer);
  }, [autoPoll, fetchAll]);

  function handleSelectAddress(address: string | null, source: string | null) {
    setActiveAddress(address);
    setActiveSource(source);
    if (address && source) {
      localStorage.setItem("xavo_watched_ss58", address);
      localStorage.setItem("xavo_watched_source", source);
    } else {
      localStorage.removeItem("xavo_watched_ss58");
      localStorage.removeItem("xavo_watched_source");
    }
  }

  function handleOpenDashboard(tab?: string) {
    const validTabs: DashboardTab[] = [
      "overview",
      "exploits",
      "miners",
      "epochs",
      "weights",
      "audit",
      "scenarios",
    ];
    if (tab && validTabs.includes(tab as DashboardTab)) {
      setActiveTab(tab as DashboardTab);
    }
    setView("dashboard");
    window.location.hash = "#/dashboard";
  }

  function handleBackToLanding() {
    setView("landing");
    window.location.hash = "";
  }

  function handleAuditCompleted(report: IncentiveAuditReport) {
    setLatestAudit({
      run_id: report.run_id,
      created_at: Date.now() / 1000,
      epochs_simulated: report.epochs_simulated,
      passed: report.passed,
      report,
    });
  }

  return (
    <>
      {view === "landing" ? (
        <LandingPage
          health={health}
          overview={overview}
          scenarios={scenarios}
          latestAudit={latestAudit}
          activeAddress={activeAddress}
          onOpenDashboard={handleOpenDashboard}
          onOpenWallet={() => setWalletModalOpen(true)}
        />
      ) : (
        <Dashboard
          activeTab={activeTab}
          onChangeTab={setActiveTab}
          onBackToLanding={handleBackToLanding}
          health={health}
          overview={overview}
          miners={miners}
          epochs={epochs}
          exploits={exploits}
          weights={weights}
          scenarios={scenarios}
          latestAudit={latestAudit}
          autoPoll={autoPoll}
          onToggleAutoPoll={() => setAutoPoll((v) => !v)}
          loading={loading}
          error={error}
          onRefresh={() => void fetchAll()}
          onAuditCompleted={handleAuditCompleted}
          activeAddress={activeAddress}
          onOpenWallet={() => setWalletModalOpen(true)}
        />
      )}

      {walletModalOpen && (
        <WalletModal
          activeAddress={activeAddress}
          activeSource={activeSource}
          onSelectAddress={handleSelectAddress}
          onClose={() => setWalletModalOpen(false)}
        />
      )}
    </>
  );
}
