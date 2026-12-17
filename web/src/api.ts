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
} from "./types";

const API_BASE = import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") ?? "";

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const payload = (await response.json()) as { detail?: string };
      if (payload.detail) {
        detail = payload.detail;
      }
    } catch {
      // keep status text
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

export const xavoApi = {
  getHealth: () => apiFetch<HealthResponse>("/api/v1/health"),
  getOverview: () => apiFetch<OverviewResponse>("/api/v1/overview"),
  getScenarios: () =>
    apiFetch<{ count: number; scenarios: ScenarioItem[] }>("/api/v1/scenarios"),
  getMiners: (limit = 100) =>
    apiFetch<{ count: number; miners: MinerRow[] }>(`/api/v1/miners?limit=${limit}`),
  getEpochs: (limit = 50) =>
    apiFetch<{ count: number; epochs: EpochRow[] }>(`/api/v1/epochs?limit=${limit}`),
  getEpochDetail: (epoch: number) =>
    apiFetch<EpochDetailResponse>(`/api/v1/epochs/${epoch}`),
  getExploits: (params?: { category?: string; scenario_id?: string; limit?: number }) => {
    const query = new URLSearchParams();
    if (params?.category) query.set("category", params.category);
    if (params?.scenario_id) query.set("scenario_id", params.scenario_id);
    query.set("limit", String(params?.limit ?? 100));
    return apiFetch<{ count: number; exploits: ExploitRow[] }>(
      `/api/v1/exploits?${query.toString()}`,
    );
  },
  getExploitDetail: (sha256: string) =>
    apiFetch<ExploitDetailResponse>(`/api/v1/exploits/${sha256}`),
  getWeights: (limit = 50) =>
    apiFetch<{ count: number; weight_submissions: WeightSubmissionRow[] }>(
      `/api/v1/weights?limit=${limit}`,
    ),
  getLatestAudit: async (): Promise<LatestAuditResponse | null> => {
    try {
      return await apiFetch<LatestAuditResponse>("/api/v1/audit/latest");
    } catch (err) {
      if (err instanceof Error && err.message.toLowerCase().includes("no incentive audit")) {
        return null;
      }
      throw err;
    }
  },
  runAudit: (body: { epochs: number; challenges_per_epoch: number; sybil_count: number }, apiKey?: string) =>
    apiFetch<IncentiveAuditReport>("/api/v1/audit/run", {
      method: "POST",
      headers: apiKey ? { "X-API-Key": apiKey } : undefined,
      body: JSON.stringify(body),
    }),
};
