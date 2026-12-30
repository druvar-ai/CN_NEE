export type DeviceType = 'Router' | 'Switch' | 'Server' | 'Gateway' | 'Host';
export type OperationalStatus = 'active' | 'failed' | 'maintenance';
export type TrafficPriority = 'high' | 'medium' | 'low';
export type RoutingStrategy = 'shortest_latency' | 'ecmp' | 'capacity_aware';
export type OptimizationMethod = 'genetic_algorithm' | 'random_search' | 'greedy';

export type NavPage =
  | 'overview'
  | 'copilot'
  | 'designer'
  | 'analysis'
  | 'simulation'
  | 'failures'
  | 'evolution'
  | 'comparison'
  | 'history'
  | 'settings';

export interface NetworkNode {
  node_id: string;
  name: string;
  device_type: DeviceType;
  processing_capacity_mbps: number;
  status: OperationalStatus;
  location: string;
  cost: number;
  x: number;
  y: number;
  metadata_json: Record<string, unknown>;
}

export interface NetworkLink {
  link_id: string;
  source: string;
  target: string;
  bandwidth_mbps: number;
  latency_ms: number;
  cost: number;
  reliability: number;
  status: OperationalStatus;
}

export interface TrafficDemand {
  demand_id: string;
  source: string;
  destination: string;
  bandwidth_mbps: number;
  priority: TrafficPriority;
  packet_size_bytes: number;
  volume_gb: number;
}

export interface FailureScenarioSaved {
  scenario_id: string;
  name: string;
  scenario_type: string;
  config_json: Record<string, unknown>;
}

export interface TopologySummary {
  id: string;
  name: string;
  description: string;
  is_directed: boolean;
  is_synthetic: boolean;
  node_count: number;
  link_count: number;
  demand_count: number;
  total_cost: number;
  created_at: string;
  updated_at: string;
}

export interface Topology {
  id: string;
  name: string;
  description: string;
  is_directed: boolean;
  is_synthetic: boolean;
  metadata_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  nodes: NetworkNode[];
  links: NetworkLink[];
  demands: TrafficDemand[];
  failure_scenarios: FailureScenarioSaved[];
}

export interface TopologyValidationResult {
  valid: boolean;
  errors: string[];
  warnings: string[];
  node_count: number;
  link_count: number;
  connected_components: number;
}

export interface NodeMetricItem {
  node_id: string;
  name: string;
  device_type: string;
  status: string;
  degree: number;
  degree_centrality: number;
  betweenness_centrality: number;
  closeness_centrality: number;
  is_articulation_point: boolean;
  is_critical: boolean;
}

export interface LinkMetricItem {
  link_id: string;
  source: string;
  target: string;
  bandwidth_mbps: number;
  latency_ms: number;
  cost: number;
  reliability: number;
  status: string;
  edge_betweenness: number;
  is_bridge: boolean;
  is_critical: boolean;
}

export interface AlternativePathSummary {
  source: string;
  destination: string;
  shortest_latency_ms: number | null;
  hop_count_on_lowest_latency: number | null;
  edge_disjoint_paths: number;
  node_disjoint_paths: number;
  has_redundancy: boolean;
}

export interface NetworkAnalysisReport {
  topology_id: string;
  topology_name: string;
  is_directed: boolean;
  total_nodes: number;
  active_nodes: number;
  total_links: number;
  active_links: number;
  is_connected: boolean;
  connected_components: number;
  component_groups: string[][];
  articulation_points: string[];
  bridge_links: string[];
  critical_nodes: string[];
  critical_links: string[];
  high_centrality_nodes: string[];
  bottleneck_links: string[];
  poorly_connected_nodes: string[];
  low_redundancy_pairs: string[];
  network_diameter_hops: number | null;
  weighted_diameter_ms: number | null;
  average_shortest_path_latency_ms: number | null;
  algebraic_connectivity: number;
  min_edge_cut: number;
  node_metrics: NodeMetricItem[];
  link_metrics: LinkMetricItem[];
  alternative_paths: AlternativePathSummary[];
  findings: string[];
}

export interface LinkUtilizationResult {
  link_id: string;
  source: string;
  target: string;
  bandwidth_mbps: number;
  allocated_mbps: number;
  utilization: number;
  base_latency_ms: number;
  estimated_congestion_delay_ms: number;
  effective_latency_ms: number;
  status: string;
  congestion_level: 'healthy' | 'elevated' | 'overloaded' | 'failed';
}

export interface FlowSimulationResult {
  demand_id: string;
  source: string;
  destination: string;
  requested_mbps: number;
  delivered_mbps: number;
  unmet_mbps: number;
  delivery_ratio: number;
  priority: string;
  paths_used: string[][];
  base_latency_ms: number | null;
  estimated_congestion_delay_ms: number | null;
  estimated_end_to_end_latency_ms: number | null;
  status: 'served' | 'partial' | 'unserved';
}

export interface SimulationResult {
  topology_id: string;
  routing_strategy: RoutingStrategy;
  random_seed: number;
  simulation_mode: string;
  model_disclaimer: string;
  total_demands: number;
  served_demands: number;
  partial_demands: number;
  unserved_demands: number;
  total_requested_mbps: number;
  total_delivered_mbps: number;
  total_unmet_mbps: number;
  delivery_ratio: number;
  average_base_latency_ms: number | null;
  average_congestion_delay_ms: number | null;
  average_end_to_end_latency_ms: number | null;
  max_link_utilization: number;
  average_link_utilization: number;
  overloaded_links: string[];
  elevated_links: string[];
  node_loads_mbps: Record<string, number>;
  link_results: LinkUtilizationResult[];
  flow_results: FlowSimulationResult[];
}

export interface FailureScenarioSpec {
  scenario_id?: string;
  name: string;
  scenario_type:
    | 'single_node'
    | 'single_link'
    | 'multi_node'
    | 'multi_link'
    | 'bandwidth_reduction'
    | 'traffic_surge'
    | 'latency_increase'
    | 'combined';
  failed_nodes: string[];
  failed_links: string[];
  affected_links: string[];
  bandwidth_factor: number;
  traffic_multiplier: number;
  latency_multiplier: number;
  added_latency_ms: number;
}

export interface FailureScenarioResult {
  scenario_id: string;
  name: string;
  scenario_type: string;
  failed_nodes: string[];
  failed_links: string[];
  is_connected: boolean;
  reachable_endpoint_pairs: number;
  unreachable_endpoint_pairs: number;
  total_endpoint_pairs: number;
  total_delivered_mbps: number;
  unserved_demand_mbps: number;
  delivery_ratio: number;
  average_latency_ms: number | null;
  max_link_utilization: number;
  congestion_score: number;
  performance_degradation_pct: number;
  simulated_failover_latency_delta_ms: number | null;
  recovery_note: string;
  simulation: SimulationResult;
}

export interface FailureLabReport {
  topology_id: string;
  baseline: SimulationResult;
  scenarios_tested: number;
  worst_case_scenario: string | null;
  worst_case_delivery_ratio: number;
  average_delivery_ratio_under_failure: number;
  results: FailureScenarioResult[];
}

export interface ObjectiveWeights {
  performance: number;
  resilience: number;
  reliability: number;
  bandwidth_efficiency: number;
  cost_efficiency: number;
}

export interface OptimizationConstraints {
  max_budget?: number | null;
  budget_multiplier: number;
  min_link_bandwidth_mbps: number;
  min_delivery_ratio: number;
  require_full_connectivity: boolean;
  max_articulation_points?: number | null;
  require_two_edge_connected: boolean;
}

export interface OptimizationRequest {
  topology_id: string;
  method: OptimizationMethod;
  population_size: number;
  generations: number;
  mutation_rate: number;
  crossover_rate: number;
  elite_count: number;
  tournament_size: number;
  stagnation_limit: number;
  target_fitness?: number | null;
  random_seed: number;
  routing_strategy: RoutingStrategy;
  weights: ObjectiveWeights;
  constraints: OptimizationConstraints;
  apply_to_new_topology?: boolean;
}

export interface ObjectiveScores {
  performance_score: number;
  resilience_score: number;
  reliability_score: number;
  bandwidth_efficiency_score: number;
  cost_efficiency_score: number;
  weighted_fitness: number;
  feasible: boolean;
  constraint_violations: string[];
}

export interface GenerationHistoryPoint {
  generation: number;
  best_fitness: number;
  average_fitness: number;
  feasible_ratio: number;
  best_cost: number;
  best_latency_ms: number | null;
  best_resilience_score: number;
  evaluated_candidates: number;
}

export interface RecommendationItem {
  action: string;
  title: string;
  target_id: string;
  reasons: string[];
  original_metric: Record<string, unknown>;
  predicted_metric: Record<string, unknown>;
  absolute_improvement: Record<string, number>;
  relative_improvement_pct: Record<string, number>;
  cost_delta: number;
  trade_offs: string[];
  relevant_failure_scenario?: string | null;
}

export interface OptimizedTopologySnapshot {
  name: string;
  is_directed: boolean;
  nodes: NetworkNode[];
  links: NetworkLink[];
  demands: TrafficDemand[];
}

export interface OptimizationResult {
  job_id: string;
  initial_score: number;
  final_score: number;
  feasible: boolean;
  evaluated_candidates: number;
  runtime_seconds: number;
  initial_objective_scores: ObjectiveScores;
  objective_scores: ObjectiveScores;
  initial_metrics: Record<string, unknown>;
  final_metrics: Record<string, unknown>;
  generation_history: GenerationHistoryPoint[];
  optimized_topology: OptimizedTopologySnapshot;
  recommendations: RecommendationItem[];
  constraint_violations: string[];
}

export interface OptimizationJob {
  id: string;
  topology_id: string;
  method: string;
  status: 'pending' | 'running' | 'completed' | 'cancelled' | 'failed';
  progress: number;
  current_generation: number;
  total_generations: number;
  config: Record<string, unknown>;
  live_history: GenerationHistoryPoint[];
  error_message?: string | null;
  created_at: string;
  started_at?: string | null;
  completed_at?: string | null;
  result?: OptimizationResult | null;
}

export interface MethodBenchmarkSummary {
  method: string;
  runs: number;
  best_score: number;
  median_score: number;
  mean_score: number;
  runtime_seconds: number;
  evaluations_per_run: number;
  feasible_runs: number;
  constraint_violations: string[];
  normal_delivery_ratio: number;
  normal_avg_latency_ms: number | null;
  worst_case_delivery_ratio: number;
  final_cost: number;
  trial_scores: number[];
  trial_evaluations?: number[];
}

export interface BenchmarkComparisonReport {
  topology_id: string;
  topology_name: string;
  evaluation_budget: number;
  repeats: number;
  initial_score: number;
  winner_method: string;
  methods: MethodBenchmarkSummary[];
  notes: string;
}

export interface ComparisonJob {
  id: string;
  topology_id: string;
  status: 'pending' | 'running' | 'completed' | 'cancelled' | 'failed';
  progress: number;
  completed_steps: number;
  total_steps: number;
  status_message: string;
  config: Record<string, unknown>;
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  result: BenchmarkComparisonReport | null;
}

export type AgentGoalPreset =
  | 'balanced'
  | 'performance'
  | 'resilience'
  | 'reliability'
  | 'cost_efficient'
  | 'congestion_reduction'
  | 'custom';

export interface AgentGoalPresetInfo {
  id: AgentGoalPreset;
  label: string;
  description: string;
  weights: ObjectiveWeights;
  default_budget_multiplier: number;
  default_min_delivery_ratio: number;
}

export interface AgentDiagnosisItem {
  finding_id: string;
  category: string;
  severity: string;
  affected_elements: string[];
  metrics: Record<string, unknown>;
  threshold_used: string;
  explanation: string;
  priority: number;
}

export interface HistoricalDecision {
  policy_version: string;
  context_key: string;
  mode: 'manual' | 'disabled' | 'fallback' | 'adapted';
  heuristic_method: string;
  selected_method: string;
  heuristic_scores: Record<string, number>;
  adjusted_scores: Record<string, number>;
  default_allocations: number[];
  evidence_digest: string;
  pair_count: number;
  confidence: string;
  budget_shift: number;
  retry_samples: number;
  useful_retries: number;
  explanation: string;
  cases: Array<{
    run_id: string;
    seed: number;
    method: string;
    similarity: number;
    evaluations: number;
    locked: boolean;
    budget_shift: number;
    feasible: boolean;
    gain: number | null;
  }>;
}

export interface AgentPlan {
  history?: HistoricalDecision | null;
  plan_id: string;
  goal_preset: string;
  analysis_tools: string[];
  simulation_strategy: string;
  failure_suite_size: number;
  initial_strategy: string;
  initial_params: Record<string, unknown>;
  total_eval_budget: number;
  attempt_allocations: number[];
  validation_checks: string[];
  adaptation_rules: string[];
  termination_conditions: string[];
  rationale: string;
}

export interface AgentBudgetSummary {
  total_authorized: number;
  reserved_validation: number;
  baseline_evals: number;
  validation_evals?: number;
  attempt_evals_used: number;
  total_used: number;
  remaining: number;
  cache_hits: number;
  attempts_used: number;
  max_attempts: number;
  elapsed_seconds: number;
  time_limit_seconds: number | null;
}

export interface AgentRunSummary {
  id: string;
  topology_id: string | null;
  topology_name: string;
  goal_preset: string;
  status: string;
  outcome: string;
  current_stage: string;
  progress: number;
  current_attempt: number;
  max_attempts: number;
  active_strategy: string | null;
  best_feasible_fitness: number | null;
  eval_budget_total: number;
  evals_used: number;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface AgentRun extends AgentRunSummary {
  cache_hits: number;
  input_fingerprint: string;
  effective_config: Record<string, unknown>;
  diagnosis: AgentDiagnosisItem[];
  plan: AgentPlan | null;
  budget_summary: AgentBudgetSummary | null;
  termination_reason: string | null;
  error_message: string | null;
}

export interface AgentStep {
  sequence: number;
  stage: string;
  event_type: string;
  decision: string;
  supporting_metrics: Record<string, unknown>;
  policy_name: string;
  alternative_action: string | null;
  tool_invoked: string | null;
  duration_ms: number;
  outcome: string;
  created_at: string;
}

export interface AgentAttempt {
  attempt_number: number;
  method: string;
  seed: number;
  params: Record<string, unknown>;
  evals_allocated: number;
  evals_used: number;
  cache_hits: number;
  initial_fitness: number;
  final_fitness: number;
  feasible: boolean;
  violations: string[];
  stagnated: boolean;
  duration_ms: number;
  adaptive_decision: string;
  rationale: string;
  created_at: string;
}

export interface AgentValidationEvidence {
  passed: boolean;
  structure_valid: boolean;
  constraints_satisfied: boolean;
  cost_within_budget: boolean;
  delivery_meets_minimum: boolean;
  connectivity_satisfied: boolean;
  metrics_consistent: boolean;
  original_snapshot_unchanged: boolean;
  violations: string[];
  recomputed_fitness: number;
  reported_fitness: number;
  checks: Record<string, unknown>;
}

export interface NLProviderStatus {
  configured_provider: string;
  offline_mode: boolean;
  external_data_opt_in: boolean;
  model: string | null;
  ready: boolean;
  note: string;
}

export interface NLParseResponse {
  intent: string;
  raw_text: string;
  interpretation_source: string;
  extracted_parameters: Record<string, unknown>;
  proposed_agent_request: Record<string, unknown> | null;
  proposed_operation: Record<string, unknown> | null;
  missing_fields: string[];
  ambiguities: string[];
  unsupported_requirements: string[];
  validation_errors: string[];
  warnings: string[];
  security_blocked: boolean;
  confirmation_required: boolean;
  summary: string;
}

export interface AgentResult {
  original_topology?: AgentResult['optimized_topology'];
  run_id: string;
  recommended_feasible: boolean;
  initial_score: number;
  final_score: number;
  initial_metrics: Record<string, unknown>;
  final_metrics: Record<string, unknown>;
  initial_objective_scores: ObjectiveScores;
  final_objective_scores: ObjectiveScores;
  optimized_topology: {
    name: string;
    is_directed: boolean;
    nodes: NetworkNode[];
    links: NetworkLink[];
    demands: TrafficDemand[];
  } | null;
  best_infeasible: {
    snapshot: Record<string, unknown>;
    violations: string[];
    fitness: number;
  } | null;
  recommendations: RecommendationItem[];
  validation: AgentValidationEvidence;
  termination_reason: string;
}

export interface ExperimentMetric {
  metric_name: string;
  initial_value: number;
  optimized_value: number;
  unit: string;
  delta: number;
}

export interface Experiment {
  id: string;
  name: string;
  description: string;
  topology_id: string | null;
  topology_name: string;
  job_id: string | null;
  method: string;
  config_json: Record<string, unknown>;
  summary_json: Record<string, unknown>;
  created_at: string;
  metrics: ExperimentMetric[];
}

export interface HealthStatus {
  status: string;
  service: string;
  platform: string;
  python_version: string;
  mininet_mode: string;
  simulation_mode: string;
}
