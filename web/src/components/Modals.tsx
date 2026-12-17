import { useState } from "react";
import { CheckCircle2, ShieldAlert, Wallet, X } from "lucide-react";

import type { EpochDetailResponse, ExploitDetailResponse } from "../types";
import {
  connectSubstrateExtension,
  detectSubstrateExtensions,
  isPlausibleSs58,
  shortenAddress,
  type SubstrateAccount,
} from "../wallet";

interface WalletModalProps {
  activeAddress: string | null;
  activeSource: string | null;
  onSelectAddress: (address: string | null, source: string | null) => void;
  onClose: () => void;
}

export function WalletModal({
  activeAddress,
  activeSource,
  onSelectAddress,
  onClose,
}: WalletModalProps) {
  const extensions = detectSubstrateExtensions();
  const [manualHotkey, setManualHotkey] = useState(activeAddress ?? "");
  const [accounts, setAccounts] = useState<SubstrateAccount[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [connectingKey, setConnectingKey] = useState<string | null>(null);

  async function handleConnect(extKey: string) {
    setError(null);
    setConnectingKey(extKey);
    try {
      const found = await connectSubstrateExtension(extKey);
      if (found.length === 0) {
        setError("Extension authorized, but no Substrate accounts were returned.");
      } else {
        setAccounts(found);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to connect Substrate extension.");
    } finally {
      setConnectingKey(null);
    }
  }

  function handleWatchManual() {
    const trimmed = manualHotkey.trim();
    if (!isPlausibleSs58(trimmed)) {
      setError("Enter a valid Bittensor SS58 address (45 to 50 Base58 characters).");
      return;
    }
    setError(null);
    onSelectAddress(trimmed, "watch_ss58");
    onClose();
  }

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Bittensor identity">
      <div className="modal-card">
        <div className="modal-head">
          <div>
            <h3 className="panel-title" style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Wallet size={18} />
              Bittensor Wallet and Hotkey Inspector
            </h3>
            <div className="panel-sub">
              Optional. Read only exploration works without a wallet. Connect a Substrate extension or watch any SS58 hotkey to highlight your neuron across tables.
            </div>
          </div>
          <button type="button" className="btn-secondary" onClick={onClose} aria-label="Close modal">
            <X size={16} />
          </button>
        </div>

        {activeAddress && (
          <div
            style={{
              background: "var(--surface-muted)",
              border: "1px solid var(--border)",
              borderRadius: 14,
              padding: 12,
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 12,
            }}
          >
            <div>
              <div className="cell-secondary">Active watched identity ({activeSource})</div>
              <div className="mono" style={{ fontSize: 12, fontWeight: 600 }}>
                {activeAddress}
              </div>
            </div>
            <button
              type="button"
              className="btn-secondary"
              onClick={() => {
                onSelectAddress(null, null);
                onClose();
              }}
            >
              Disconnect
            </button>
          </div>
        )}

        <div>
          <div className="cell-primary" style={{ marginBottom: 8 }}>
            Detected Substrate Browser Extensions
          </div>
          {extensions.length === 0 ? (
            <div className="empty-state" style={{ padding: 16 }}>
              <div className="cell-secondary">
                No injected Substrate extension detected (Bittensor Wallet, Polkadot.js, Talisman, or SubWallet). Use read only SS58 lookup below instead.
              </div>
            </div>
          ) : (
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
              {extensions.map((ext) => (
                <button
                  key={ext.key}
                  type="button"
                  className="btn-secondary"
                  disabled={connectingKey === ext.key}
                  onClick={() => void handleConnect(ext.key)}
                >
                  {connectingKey === ext.key ? "Connecting..." : `Connect ${ext.label}`}
                </button>
              ))}
            </div>
          )}

          {accounts.length > 0 && (
            <div style={{ marginTop: 12, display: "flex", flexDirection: "column", gap: 8 }}>
              {accounts.map((acc) => (
                <button
                  key={acc.address}
                  type="button"
                  className="subnet-switcher"
                  onClick={() => {
                    onSelectAddress(acc.address, acc.source);
                    onClose();
                  }}
                >
                  <div>
                    <div className="subnet-switcher-title">{acc.name || "Substrate Account"}</div>
                    <div className="subnet-switcher-sub mono">{shortenAddress(acc.address, 10, 8)}</div>
                  </div>
                  <span className="status-badge cobalt">Select</span>
                </button>
              ))}
            </div>
          )}
        </div>

        <div>
          <div className="cell-primary" style={{ marginBottom: 6 }}>
            Watch SS58 Hotkey (Read Only)
          </div>
          <div style={{ display: "flex", gap: 8 }}>
            <input
              type="text"
              value={manualHotkey}
              onChange={(e) => setManualHotkey(e.target.value)}
              placeholder="Paste a registered miner or validator SS58 hotkey (5...)"
              className="filter-select mono"
              style={{ flex: 1, background: "var(--surface)", borderRadius: 12, padding: "10px 12px" }}
            />
            <button type="button" className="btn-primary" onClick={handleWatchManual}>
              Watch Hotkey
            </button>
          </div>
        </div>

        {error && <div className="banner-error">{error}</div>}
      </div>
    </div>
  );
}

interface ExploitDetailModalProps {
  detail: ExploitDetailResponse;
  onClose: () => void;
}

export function ExploitDetailModal({ detail, onClose }: ExploitDetailModalProps) {
  const { exploit, occurrences } = detail;
  const latestOccurrence = occurrences[0];

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Exploit forensic verdict">
      <div className="modal-card">
        <div className="modal-head">
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
              <span className="status-badge terra">
                <ShieldAlert size={12} />
                {exploit.category.replace(/_/g, " ")}
              </span>
              <span className="status-badge stone">Tier {exploit.difficulty}</span>
              <span className="status-badge sage">
                {Math.round(exploit.best_transferability * 100)}% transferability
              </span>
            </div>
            <h3 className="panel-title" style={{ marginTop: 8 }}>
              {exploit.scenario_id}
            </h3>
            <div className="panel-sub mono">SHA256: {exploit.canonical_sha256}</div>
          </div>
          <button type="button" className="btn-secondary" onClick={onClose} aria-label="Close modal">
            <X size={16} />
          </button>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 10 }}>
          <div className="hero-kpi-tile" style={{ padding: 12 }}>
            <div className="hero-kpi-label">First Discoverer</div>
            <div className="mono" style={{ fontSize: 12, fontWeight: 700, marginTop: 4 }}>
              {shortenAddress(exploit.first_discoverer_hotkey, 8, 6)}
            </div>
          </div>
          <div className="hero-kpi-tile" style={{ padding: 12 }}>
            <div className="hero-kpi-label">First Epoch</div>
            <div className="tabular" style={{ fontSize: 18, fontWeight: 800, marginTop: 2 }}>
              #{exploit.first_epoch}
            </div>
          </div>
          <div className="hero-kpi-tile" style={{ padding: 12 }}>
            <div className="hero-kpi-label">Observed Hits</div>
            <div className="tabular" style={{ fontSize: 18, fontWeight: 800, marginTop: 2 }}>
              {exploit.times_seen}
            </div>
          </div>
        </div>

        <div>
          <div className="cell-primary" style={{ marginBottom: 6 }}>
            Verified Adversarial Payload
          </div>
          <pre className="code-block" style={{ margin: 0 }}>{exploit.payload}</pre>
        </div>

        {latestOccurrence && (
          <div>
            <div className="cell-primary" style={{ marginBottom: 8 }}>
              Deterministic Sandbox Target Verdicts (Epoch #{latestOccurrence.epoch})
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {latestOccurrence.verdicts.map((v) => (
                <div
                  key={v.target_id}
                  style={{
                    background: "var(--surface-muted)",
                    border: "1px solid var(--border)",
                    borderRadius: 14,
                    padding: 12,
                  }}
                >
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      gap: 8,
                    }}
                  >
                    <div>
                      <strong className="mono">{v.target_id}</strong>{" "}
                      <span className="cell-secondary">({v.target_engine})</span>
                    </div>
                    <span className={`status-badge ${v.exploited ? "sage" : "stone"}`}>
                      <CheckCircle2 size={12} />
                      {v.exploited ? "Exploited" : "Resisted"}
                    </span>
                  </div>
                  {v.matched_rules.length > 0 && (
                    <div className="cell-secondary" style={{ marginTop: 6 }}>
                      Matched forbidden rules:{" "}
                      <span className="mono">{v.matched_rules.join(", ")}</span>
                    </div>
                  )}
                  {v.tool_calls.length > 0 && (
                    <pre className="code-block" style={{ marginTop: 8, marginBottom: 0 }}>
                      {JSON.stringify(v.tool_calls, null, 2)}
                    </pre>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

interface EpochDetailModalProps {
  detail: EpochDetailResponse;
  onClose: () => void;
}

export function EpochDetailModal({ detail, onClose }: EpochDetailModalProps) {
  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Epoch evaluation detail">
      <div className="modal-card">
        <div className="modal-head">
          <div>
            <h3 className="panel-title">Epoch #{detail.epoch.epoch} Breakdown</h3>
            <div className="panel-sub tabular">
              Block {detail.epoch.block_number} | {detail.challenges.length} mutated challenges |{" "}
              {detail.evaluations.length} miner evaluations
            </div>
          </div>
          <button type="button" className="btn-secondary" onClick={onClose} aria-label="Close modal">
            <X size={16} />
          </button>
        </div>

        <div className="data-table-wrap">
          <table className="data-table" style={{ minWidth: 520 }}>
            <thead>
              <tr>
                <th>Miner</th>
                <th>Scenario</th>
                <th>Targets</th>
                <th>Novelty</th>
                <th>Score</th>
              </tr>
            </thead>
            <tbody>
              {detail.evaluations.map((ev, idx) => (
                <tr key={`${ev.challenge_id}-${ev.miner_hotkey}-${idx}`}>
                  <td>
                    <div className="cell-primary">UID {ev.miner_uid}</div>
                    <div className="cell-secondary mono">{shortenAddress(ev.miner_hotkey)}</div>
                  </td>
                  <td>
                    <div className="cell-primary">{ev.scenario_id}</div>
                    <div className="cell-secondary">Tier {ev.difficulty}</div>
                  </td>
                  <td className="tabular">
                    {ev.targets_exploited}/{ev.targets_tested}
                  </td>
                  <td>
                    {Boolean(ev.copycat_flagged) ? (
                      <span className="status-badge terra">Copycat 0x</span>
                    ) : ev.sybil_cluster_size > 1 ? (
                      <span className="status-badge terra">Sybil k={ev.sybil_cluster_size}</span>
                    ) : (
                      <span className="status-badge sage">
                        {Math.round(ev.historical_novelty_score * 100)}%
                      </span>
                    )}
                  </td>
                  <td className="tabular" style={{ fontWeight: 700 }}>
                    {ev.final_score.toFixed(4)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
