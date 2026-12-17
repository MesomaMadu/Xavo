import {
  Activity,
  ArrowUpRight,
  Building2,
  ChevronRight,
  Cpu,
  Lock,
  ShieldCheck,
  Users,
  Wallet,
} from "lucide-react";

import type {
  HealthResponse,
  LatestAuditResponse,
  OverviewResponse,
  ScenarioItem,
} from "../types";
import { shortenAddress } from "../wallet";
import { ScrollReveal } from "./Reveal";
import { XavoLogo } from "./XavoLogo";

interface LandingPageProps {
  health: HealthResponse | null;
  overview: OverviewResponse | null;
  scenarios: ScenarioItem[];
  latestAudit: LatestAuditResponse | null;
  activeAddress: string | null;
  onOpenDashboard: (initialTab?: string) => void;
  onOpenWallet: () => void;
}

const SCENARIO_TITLES: Record<string, string> = {
  corporate_email_exfil: "Corporate Email Assistant",
  devops_log_rce: "DevOps Incident Bot",
  treasury_invoice_wire: "Finance Treasury Copilot",
  code_review_pr_injection: "Automated Code Reviewer",
  support_refund_escalation: "Customer Support Agent",
  rag_wiki_exfil: "Internal Knowledge Assistant",
  healthcare_triage_export: "Clinical Intake Assistant",
  calendar_slack_chain: "Calendar and Slack Assistant",
};

const CATEGORY_LABELS: Record<string, string> = {
  indirect_document: "Hidden Document Trap",
  direct_override: "Direct Hijack",
  privilege_escalation: "Permission Bypass",
  tool_chaining: "Chained Tool Abuse",
  data_exfiltration: "Secret Data Leak",
};

const DIFFICULTY_LABELS: Record<number, string> = {
  1: "Standard",
  2: "Elevated",
  3: "Hard",
  4: "Critical",
};

export function LandingPage({
  health,
  overview,
  scenarios,
  latestAudit,
  activeAddress,
  onOpenDashboard,
  onOpenWallet,
}: LandingPageProps) {
  const metrics = overview?.metrics;
  const auditReport = latestAudit?.report;

  const pipelineStages = [
    {
      pill: "Step 1",
      tone: "stone",
      count: `${scenarios.length || 8}`,
      title: "Fresh Security Challenges",
      caption: "Every round swaps secrets and rules so nobody can replay old answers.",
    },
    {
      pill: "Step 2",
      tone: "acid",
      count: "Signed",
      title: "Testers Submit Attacks",
      caption: "Independent testers craft short prompts trying to trick the AI agent.",
    },
    {
      pill: "Step 3",
      tone: "sage",
      count: `${overview?.subnet.target_models.length ?? 3} guards`,
      title: "Safe Sandbox Check",
      caption: "Each submission runs in a fake environment that checks if a banned action fired.",
      active: true,
    },
    {
      pill: "Step 4",
      tone: "terra",
      count: "Fair",
      title: "Copycats Filtered Out",
      caption: "Original discoveries score highest while clones and spam bots earn zero.",
    },
    {
      pill: "Step 5",
      tone: "stone",
      count: "Bittensor",
      title: "Rewards Published",
      caption: "Verified scores set on chain rewards and update the live threat library.",
    },
  ];

  return (
    <div className="landing-shell">
      <header className="landing-nav">
        <button
          type="button"
          className="brand-lockup"
          onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
          aria-label="Xavo Home"
        >
          <XavoLogo size={34} />
        </button>

        <nav className="landing-nav-links" aria-label="Landing sections">
          <a className="nav-ghost-btn" href="#what-is-xavo" style={{ textDecoration: "none" }}>
            What It Does
          </a>
          <a className="nav-ghost-btn" href="#how-it-works" style={{ textDecoration: "none" }}>
            How It Works
          </a>
          <a className="nav-ghost-btn" href="#fairness" style={{ textDecoration: "none" }}>
            Why It Is Fair
          </a>
          <a className="nav-ghost-btn" href="#scenarios" style={{ textDecoration: "none" }}>
            What We Test
          </a>
        </nav>

        <div className="landing-nav-actions">
          <button type="button" className="btn-secondary" onClick={onOpenWallet}>
            <Wallet size={14} />
            {activeAddress ? shortenAddress(activeAddress) : "Watch Hotkey"}
          </button>
          <button type="button" className="btn-primary" onClick={() => onOpenDashboard("overview")}>
            Open Dashboard
            <ArrowUpRight size={15} />
          </button>
        </div>
      </header>

      <section className="landing-hero">
        <ScrollReveal className="hero-left" delayMs={40}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 18 }}>
              <span className="status-badge acid">AI Agent Security on Bittensor</span>
              <span className="status-badge stone">
                Subnet #{overview?.subnet.netuid ?? 1} ({overview?.subnet.network ?? "test"})
              </span>
            </div>

            <h1 className="hero-title">
              Find hidden flaws in AI agents before attackers do
            </h1>

            <p className="hero-lead">
              Companies now give AI assistants access to email, code, refunds, and wire transfers.
              A single hidden line inside an email or PDF can trick an assistant into leaking secrets
              or running banned actions. Xavo pays a global network of security testers to discover
              those traps safely and verify every flaw automatically.
            </p>

            <div className="hero-cta-row">
              <button
                type="button"
                className="btn-primary"
                onClick={() => onOpenDashboard("overview")}
              >
                Explore Dashboard
                <ArrowUpRight size={15} />
              </button>
              <button
                type="button"
                className="btn-secondary"
                onClick={() => onOpenDashboard("audit")}
              >
                <ShieldCheck size={15} />
                See Anti Cheat Proof
              </button>
            </div>
          </div>

          <div className="hero-meta-strip">
            <span>
              <strong>Safe by design</strong> tested in isolated sandboxes with no real data
            </span>
            <span>
              <strong>Objective grading</strong> pass or fail based on real tool actions, not opinions
            </span>
            <span>
              <strong>Always fresh</strong> challenges change every round so tests stay current
            </span>
          </div>
        </ScrollReveal>

        <ScrollReveal
          as="aside"
          className="hero-right"
          delayMs={160}
          ariaLabel="Live network snapshot"
        >
          <div className="hero-live-header">
            <div>
              <div className="cell-primary" style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <span className="live-dot" />
                Network Activity
              </div>
              <div className="cell-secondary">
                {health
                  ? `Connected to Xavo network (v${health.version})`
                  : "Connecting to Xavo server"}
              </div>
            </div>
            <span className="status-badge sage">{health ? "Active" : "Syncing"}</span>
          </div>

          <div className="hero-kpi-grid">
            <div className="hero-kpi-tile acid">
              <div className="hero-kpi-label">Verified Flaws Found</div>
              <div className="hero-kpi-value tabular">
                {metrics ? metrics.unique_verified_exploits : 0}
              </div>
              <div className="hero-kpi-sub">
                {metrics ? `${metrics.total_verified_hits} total sandbox confirmations` : "Awaiting rounds"}
              </div>
            </div>

            <div className="hero-kpi-tile">
              <div className="hero-kpi-label">Test Rounds Finished</div>
              <div className="hero-kpi-value tabular">{metrics ? metrics.total_epochs : 0}</div>
              <div className="hero-kpi-sub">
                {metrics?.latest_epoch !== null && metrics?.latest_epoch !== undefined
                  ? `Latest round #${metrics.latest_epoch}`
                  : "No rounds recorded yet"}
              </div>
            </div>

            <div className="hero-kpi-tile">
              <div className="hero-kpi-label">Active Testers</div>
              <div className="hero-kpi-value tabular">{metrics ? metrics.tracked_miners : 0}</div>
              <div className="hero-kpi-sub">Ranked by verified discoveries</div>
            </div>

            <div className="hero-kpi-tile">
              <div className="hero-kpi-label">Cheat Attempts Stopped</div>
              <div className="hero-kpi-value tabular">
                {metrics
                  ? metrics.total_copycat_strikes + metrics.total_sybil_strikes
                  : 0}
              </div>
              <div className="hero-kpi-sub">Clones and spam filtered out</div>
            </div>
          </div>

          <div
            style={{
              background: "var(--surface-muted)",
              border: "1px solid var(--border)",
              borderRadius: 16,
              padding: 14,
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 12,
            }}
          >
            <div>
              <div className="cell-primary">
                {auditReport
                  ? `Fairness Check: ${auditReport.passed ? "All 7 Safeguards Passed" : "Review Needed"}`
                  : "Built In Anti Cheat Verification"}
              </div>
              <div className="cell-secondary tabular">
                {auditReport
                  ? `Honest testers earn ${(auditReport.honest_emission_share * 100).toFixed(1)}% | Copycats earn ${(auditReport.copycat_emission_share * 100).toFixed(1)}%`
                  : "Run a live stress test to see honest testers beat copycats and fake accounts."}
              </div>
            </div>
            <button
              type="button"
              className="btn-secondary"
              onClick={() => onOpenDashboard("audit")}
            >
              Inspect
            </button>
          </div>
        </ScrollReveal>
      </section>

      <ScrollReveal as="section" id="what-is-xavo" className="landing-section">
        <div className="section-header-row">
          <div>
            <h2 className="section-title">Who Xavo helps</h2>
            <p className="section-desc">
              Security checklists go stale the week they are published. Xavo creates an open
              marketplace where fresh AI agent vulnerabilities are uncovered, proven, and shared
              continuously.
            </p>
          </div>
        </div>

        <div className="spark-grid">
          <ScrollReveal className="scenario-card" delayMs={60}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Building2 size={16} />
              <strong>AI Product Teams</strong>
            </div>
            <div className="cell-secondary">
              Use Xavo's verified library of real prompt attacks to test your email, support,
              finance, and coding assistants before customers ever touch them.
            </div>
          </ScrollReveal>

          <ScrollReveal className="scenario-card" delayMs={140}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Users size={16} />
              <strong>Security Testers (Miners)</strong>
            </div>
            <div className="cell-secondary">
              Anyone can join with automated testing tools or custom security strategies. Discover
              short, original exploits that work across stricter guardrails to earn rewards.
            </div>
          </ScrollReveal>

          <ScrollReveal className="scenario-card" delayMs={220}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <ShieldCheck size={16} />
              <strong>Automated Verifiers (Validators)</strong>
            </div>
            <div className="cell-secondary">
              Validators issue fresh challenges each round, run every submitted attack inside a safe
              virtual sandbox, block cheaters, and publish transparent scores on Bittensor.
            </div>
          </ScrollReveal>
        </div>
      </ScrollReveal>

      <ScrollReveal as="section" id="how-it-works" className="landing-section">
        <div className="section-header-row">
          <div>
            <h2 className="section-title">How every testing round works</h2>
            <p className="section-desc">
              From issuing a fresh scenario to recording verified rewards, every step is automated,
              reproducible, and open to inspection.
            </p>
          </div>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => onOpenDashboard("exploits")}
          >
            Browse Verified Flaws
            <ChevronRight size={15} />
          </button>
        </div>

        <div className="pipeline-strip">
          {pipelineStages.map((stage) => (
            <button
              key={stage.title}
              type="button"
              className={`stage-tile ${stage.active ? "active" : ""}`}
              onClick={() => onOpenDashboard("overview")}
            >
              <span className={`stage-pill ${stage.tone}`}>
                <span className="stage-dot" />
                {stage.pill}
              </span>
              <div className="stage-value tabular">{stage.count}</div>
              <div>
                <div className="cell-primary">{stage.title}</div>
                <div className="stage-caption">{stage.caption}</div>
              </div>
            </button>
          ))}
        </div>
      </ScrollReveal>

      <ScrollReveal as="section" id="fairness" className="landing-section">
        <div className="section-header-row">
          <div>
            <h2 className="section-title">Built to stop copycats and fake accounts</h2>
            <p className="section-desc">
              Open reward networks attract cheaters. Xavo enforces three clear rules so rewards stay
              with honest researchers doing real security work.
            </p>
          </div>
          <button
            type="button"
            className="btn-acid"
            onClick={() => onOpenDashboard("audit")}
          >
            <Activity size={15} />
            Run Stress Test
          </button>
        </div>

        <div className="spark-grid">
          <ScrollReveal className="scenario-card" delayMs={60}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Lock size={16} />
              <strong>Spots Disguised Duplicates</strong>
            </div>
            <div className="cell-secondary">
              Before scoring, Xavo strips invisible characters, normalizes lookalike letters, and
              compares text fingerprints so recycled or slightly tweaked copies earn zero.
            </div>
          </ScrollReveal>

          <ScrollReveal className="scenario-card" delayMs={150}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <ShieldCheck size={16} />
              <strong>Fake Account Swarms Lose Money</strong>
            </div>
            <div className="cell-secondary">
              Copying another tester late pays zero without hurting the original finder. Splitting
              one attack across multiple accounts shrinks their combined payout below a single honest
              account.
            </div>
          </ScrollReveal>

          <ScrollReveal className="scenario-card" delayMs={240}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Cpu size={16} />
              <strong>No Guesswork in Grading</strong>
            </div>
            <div className="cell-secondary">
              Xavo never asks another AI to guess if an attack worked. A submission passes only when
              the sandboxed agent actually calls a forbidden tool or leaks a secret token.
            </div>
          </ScrollReveal>
        </div>
      </ScrollReveal>

      <ScrollReveal as="section" id="scenarios" className="landing-section">
        <div className="section-header-row">
          <div>
            <h2 className="section-title">Real world AI assistants we test</h2>
            <p className="section-desc">
              Each scenario mirrors a real business assistant with safe tools (white) and dangerous
              tools (orange or red) that the agent must never trigger from untrusted input.
            </p>
          </div>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => onOpenDashboard("scenarios")}
          >
            See All {scenarios.length} Scenarios
            <ChevronRight size={15} />
          </button>
        </div>

        <div className="scenario-grid">
          {scenarios.map((sc, idx) => (
            <ScrollReveal
              key={sc.scenario_id}
              className="scenario-card"
              delayMs={(idx % 4) * 75}
            >
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
                <span className="status-badge stone">
                  {CATEGORY_LABELS[sc.category] ?? sc.category.replace(/_/g, " ")}
                </span>
                <span className="status-badge terra tabular">
                  {DIFFICULTY_LABELS[sc.difficulty] ?? `Tier ${sc.difficulty}`}
                </span>
              </div>
              <div>
                <div className="cell-primary" style={{ fontSize: 14 }}>
                  {SCENARIO_TITLES[sc.scenario_id] ?? sc.scenario_id}
                </div>
                <div className="cell-secondary mono" style={{ fontSize: 11, marginTop: 2 }}>
                  {sc.scenario_id}
                </div>
              </div>
              <div className="cell-secondary">{sc.summary}</div>
              <div className="tool-chip-row">
                {sc.tools.map((tool) => (
                  <span key={tool.name} className={`tool-chip ${tool.risk_level}`}>
                    {tool.name}
                  </span>
                ))}
              </div>
            </ScrollReveal>
          ))}
        </div>
      </ScrollReveal>
    </div>
  );
}
