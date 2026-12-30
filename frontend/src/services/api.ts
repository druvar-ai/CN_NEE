import type {
  AgentAttempt,
  AgentGoalPreset,
  AgentGoalPresetInfo,
  AgentResult,
  AgentRun,
  AgentRunSummary,
  AgentStep,
  BenchmarkComparisonReport,
  NLParseResponse,
  NLProviderStatus,
  ComparisonJob,
  Experiment,
  FailureLabReport,
  FailureScenarioSpec,
  HealthStatus,
  NetworkAnalysisReport,
  NetworkLink,
  NetworkNode,
  ObjectiveWeights,
  OptimizationConstraints,
  OptimizationJob,
  OptimizationRequest,
  RoutingStrategy,
  SimulationResult,
  Topology,
  TopologySummary,
  TopologyValidationResult,
  TrafficDemand,
} from '../types/network';

const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers || {}),
    },
    ...init,
  });

  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const errBody = await res.json();
      if (typeof errBody?.detail === 'string') {
        detail = errBody.detail;
      } else if (Array.isArray(errBody?.detail)) {
        detail = errBody.detail
          .map((e: { loc?: unknown[]; msg?: string }) => {
            const loc = Array.isArray(e.loc) ? e.loc.slice(1).join('.') : '';
            return loc ? `${loc}: ${e.msg || 'Invalid value'}` : e.msg || 'Invalid value';
          })
          .join('; ');
      } else if (errBody?.detail) {
        detail = JSON.stringify(errBody.detail);
      }
    } catch {
      // ignore json parse error
    }
    throw new Error(detail);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

export const api = {
  getHealth: () => request<HealthStatus>('/health'),

  listTopologies: () => request<TopologySummary[]>('/topology'),
  getTopology: (id: string) => request<Topology>(`/topology/${id}`),
  createTopology: (payload: {
    name: string;
    description?: string;
    is_directed?: boolean;
    is_synthetic?: boolean;
    nodes: Partial<NetworkNode>[];
    links: Partial<NetworkLink>[];
    demands?: Partial<TrafficDemand>[];
  }) => request<Topology>('/topology', { method: 'POST', body: JSON.stringify(payload) }),
  importTopology: (payload: unknown) =>
    request<Topology>('/topology/import', { method: 'POST', body: JSON.stringify(payload) }),
  exportTopology: (id: string) => request<Record<string, unknown>>(`/topology/${id}/export`),
  deleteTopology: (id: string) => request<void>(`/topology/${id}`, { method: 'DELETE' }),
  seedSamples: () => request<TopologySummary[]>('/topology/seed-samples?force=true', { method: 'POST' }),
  validateTopology: (id: string) =>
    request<TopologyValidationResult>(`/topology/${id}/validate`, { method: 'POST' }),

  addNode: (topologyId: string, node: NetworkNode) =>
    request<NetworkNode>(`/topology/${topologyId}/nodes`, {
      method: 'POST',
      body: JSON.stringify(node),
    }),
  updateNode: (topologyId: string, nodeId: string, patch: Partial<NetworkNode>) =>
    request<NetworkNode>(`/topology/${topologyId}/nodes/${nodeId}`, {
      method: 'PUT',
      body: JSON.stringify(patch),
    }),
  deleteNode: (topologyId: string, nodeId: string) =>
    request<void>(`/topology/${topologyId}/nodes/${nodeId}`, { method: 'DELETE' }),

  addLink: (topologyId: string, link: NetworkLink) =>
    request<NetworkLink>(`/topology/${topologyId}/links`, {
      method: 'POST',
      body: JSON.stringify(link),
    }),
  updateLink: (topologyId: string, linkId: string, patch: Partial<NetworkLink>) =>
    request<NetworkLink>(`/topology/${topologyId}/links/${linkId}`, {
      method: 'PUT',
      body: JSON.stringify(patch),
    }),
  deleteLink: (topologyId: string, linkId: string) =>
    request<void>(`/topology/${topologyId}/links/${linkId}`, { method: 'DELETE' }),

  addDemand: (topologyId: string, demand: TrafficDemand) =>
    request<TrafficDemand>(`/topology/${topologyId}/demands`, {
      method: 'POST',
      body: JSON.stringify(demand),
    }),
  deleteDemand: (topologyId: string, demandId: string) =>
    request<void>(`/topology/${topologyId}/demands/${demandId}`, { method: 'DELETE' }),

  analyzeTopology: (topologyId: string) =>
    request<NetworkAnalysisReport>(`/analysis/${topologyId}`, { method: 'POST' }),

  runSimulation: (
    topologyId: string,
    payload: {
      routing_strategy: RoutingStrategy;
      random_seed?: number;
      traffic_scale?: number;
      queue_factor_ms?: number;
      allow_path_splitting?: boolean;
    }
  ) =>
    request<SimulationResult>(`/simulation/${topologyId}`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  runFailures: (
    topologyId: string,
    payload: {
      routing_strategy: RoutingStrategy;
      random_seed?: number;
      include_systematic_single_link?: boolean;
      max_systematic_scenarios?: number;
      custom_scenarios?: FailureScenarioSpec[];
    }
  ) =>
    request<FailureLabReport>(`/simulation/${topologyId}/failures`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  startOptimization: (payload: OptimizationRequest) =>
    request<OptimizationJob>('/optimization', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listOptimizationJobs: () => request<OptimizationJob[]>('/optimization'),
  getOptimizationJob: (jobId: string) => request<OptimizationJob>(`/optimization/${jobId}`),
  cancelOptimizationJob: (jobId: string) =>
    request<OptimizationJob>(`/optimization/${jobId}/cancel`, { method: 'POST' }),

  compareMethods: (payload: {
    topology_id: string;
    evaluation_budget: number;
    repeats: number;
    base_seed: number;
    routing_strategy: RoutingStrategy;
    weights: ObjectiveWeights;
    constraints: OptimizationConstraints;
  }) =>
    request<BenchmarkComparisonReport>('/optimization/compare', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  startComparisonJob: (payload: {
    topology_id: string;
    evaluation_budget: number;
    repeats: number;
    base_seed: number;
    routing_strategy: RoutingStrategy;
    weights: ObjectiveWeights;
    constraints: OptimizationConstraints;
  }) =>
    request<ComparisonJob>('/optimization/compare/jobs', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listComparisonJobs: () => request<ComparisonJob[]>('/optimization/compare/jobs'),
  getComparisonJob: (jobId: string) => request<ComparisonJob>(`/optimization/compare/jobs/${jobId}`),
  cancelComparisonJob: (jobId: string) =>
    request<ComparisonJob>(`/optimization/compare/jobs/${jobId}/cancel`, { method: 'POST' }),

  listExperiments: () => request<Experiment[]>('/experiments'),
  saveExperiment: (payload: { name: string; description: string; job_id: string }) =>
    request<Experiment>('/experiments', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  deleteExperiment: (id: string) => request<void>(`/experiments/${id}`, { method: 'DELETE' }),

  listAgentPresets: () => request<AgentGoalPresetInfo[]>('/agent/presets'),
  startAgentRun: (payload: {
    topology_id: string;
    goal_preset: AgentGoalPreset;
    weights?: ObjectiveWeights;
    constraints?: OptimizationConstraints;
    routing_strategy?: RoutingStrategy;
    evaluation_budget?: number;
    max_attempts?: number;
    random_seed?: number;
    time_limit_seconds?: number;
    auto_select_strategy?: boolean;
    use_history?: boolean;
    history_run_ids?: string[];
    preferred_method?: 'genetic_algorithm' | 'greedy' | 'random_search';
  }) =>
    request<AgentRun>('/agent/runs', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listAgentRuns: (limit = 20, offset = 0) =>
    request<AgentRunSummary[]>(`/agent/runs?limit=${limit}&offset=${offset}`),
  getAgentRun: (runId: string) => request<AgentRun>(`/agent/runs/${runId}`),
  getAgentSteps: (runId: string) => request<AgentStep[]>(`/agent/runs/${runId}/steps`),
  getAgentAttempts: (runId: string) => request<AgentAttempt[]>(`/agent/runs/${runId}/attempts`),
  cancelAgentRun: (runId: string) =>
    request<AgentRun>(`/agent/runs/${runId}/cancel`, { method: 'POST' }),
  getAgentResult: (runId: string) => request<AgentResult>(`/agent/runs/${runId}/result`),
  getAgentReportJson: (runId: string) => request<Record<string, unknown>>(`/agent/runs/${runId}/report?format=json`),
  getAgentReportMarkdownUrl: (runId: string) => `${API_BASE}/agent/runs/${runId}/report?format=markdown`,

  getNLStatus: () => request<NLProviderStatus>('/agent/nl/status'),
  parseNLCommand: (payload: { text: string; topology_id?: string | null; run_id?: string | null; use_llm?: boolean }) =>
    request<NLParseResponse>('/agent/nl/parse', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  executeNLCommand: (payload: {
    intent: string;
    confirmed: boolean;
    topology_id?: string | null;
    run_id?: string | null;
    agent_request?: Record<string, unknown> | null;
    operation_params?: Record<string, unknown>;
  }) =>
    request<AgentRun | Record<string, unknown>>('/agent/nl/execute', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
};
