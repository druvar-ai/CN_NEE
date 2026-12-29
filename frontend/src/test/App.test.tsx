import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from '../App';
import type {
  NetworkAnalysisReport,
  OptimizationJob,
  SimulationResult,
  Topology,
  TopologySummary,
} from '../types/network';

const mockTopology: Topology = {
  id: 'topo-1',
  name: 'Small Campus Network (Synthetic)',
  description: 'Synthetic test topology',
  is_directed: false,
  is_synthetic: true,
  metadata_json: {},
  created_at: '2026-12-09T10:00:00Z',
  updated_at: '2026-12-09T10:00:00Z',
  nodes: [
    {
      node_id: 'GW1',
      name: 'Gateway 1',
      device_type: 'Gateway',
      processing_capacity_mbps: 10000,
      status: 'active',
      location: 'NOC',
      cost: 2000,
      x: 50,
      y: 100,
      metadata_json: {},
    },
    {
      node_id: 'R1',
      name: 'Router 1',
      device_type: 'Router',
      processing_capacity_mbps: 10000,
      status: 'active',
      location: 'Core',
      cost: 2500,
      x: 250,
      y: 100,
      metadata_json: {},
    },
  ],
  links: [
    {
      link_id: 'L1',
      source: 'GW1',
      target: 'R1',
      bandwidth_mbps: 1000,
      latency_ms: 2.5,
      cost: 700,
      reliability: 0.999,
      status: 'active',
    },
  ],
  demands: [
    {
      demand_id: 'D1',
      source: 'GW1',
      destination: 'R1',
      bandwidth_mbps: 300,
      priority: 'high',
      packet_size_bytes: 1500,
      volume_gb: 10,
    },
  ],
  failure_scenarios: [],
};

const mockSummaries: TopologySummary[] = [
  {
    id: 'topo-1',
    name: mockTopology.name,
    description: mockTopology.description,
    is_directed: false,
    is_synthetic: true,
    node_count: 2,
    link_count: 1,
    demand_count: 1,
    total_cost: 5200,
    created_at: '2026-12-09T10:00:00Z',
    updated_at: '2026-12-09T10:00:00Z',
  },
];

const mockAnalysis: NetworkAnalysisReport = {
  topology_id: 'topo-1',
  topology_name: mockTopology.name,
  is_directed: false,
  total_nodes: 2,
  active_nodes: 2,
  total_links: 1,
  active_links: 1,
  is_connected: true,
  connected_components: 1,
  component_groups: [['GW1', 'R1']],
  articulation_points: [],
  bridge_links: ['L1'],
  critical_nodes: [],
  critical_links: ['L1'],
  high_centrality_nodes: [],
  bottleneck_links: ['L1'],
  poorly_connected_nodes: ['GW1', 'R1'],
  low_redundancy_pairs: ['GW1-R1'],
  network_diameter_hops: 1,
  weighted_diameter_ms: 2.5,
  average_shortest_path_latency_ms: 2.5,
  algebraic_connectivity: 2.0,
  min_edge_cut: 1,
  node_metrics: [
    {
      node_id: 'GW1',
      name: 'Gateway 1',
      device_type: 'Gateway',
      status: 'active',
      degree: 1,
      degree_centrality: 1.0,
      betweenness_centrality: 0.0,
      closeness_centrality: 0.4,
      is_articulation_point: false,
      is_critical: false,
    },
  ],
  link_metrics: [],
  alternative_paths: [],
  findings: ['Detected 1 bridge link(s): L1'],
};

const mockSimulation: SimulationResult = {
  topology_id: 'topo-1',
  routing_strategy: 'capacity_aware',
  random_seed: 42,
  simulation_mode: 'deterministic_flow_model',
  model_disclaimer: 'Deterministic graph flow model.',
  total_demands: 1,
  served_demands: 1,
  partial_demands: 0,
  unserved_demands: 0,
  total_requested_mbps: 300,
  total_delivered_mbps: 300,
  total_unmet_mbps: 0,
  delivery_ratio: 1.0,
  average_base_latency_ms: 2.5,
  average_congestion_delay_ms: 1.07,
  average_end_to_end_latency_ms: 3.57,
  max_link_utilization: 0.3,
  average_link_utilization: 0.3,
  overloaded_links: [],
  elevated_links: [],
  node_loads_mbps: { GW1: 300, R1: 300 },
  link_results: [
    {
      link_id: 'L1',
      source: 'GW1',
      target: 'R1',
      bandwidth_mbps: 1000,
      allocated_mbps: 300,
      utilization: 0.3,
      base_latency_ms: 2.5,
      estimated_congestion_delay_ms: 1.07,
      effective_latency_ms: 3.57,
      status: 'active',
      congestion_level: 'healthy',
    },
  ],
  flow_results: [
    {
      demand_id: 'D1',
      source: 'GW1',
      destination: 'R1',
      requested_mbps: 300,
      delivered_mbps: 300,
      unmet_mbps: 0,
      delivery_ratio: 1.0,
      priority: 'high',
      paths_used: [['GW1', 'R1']],
      base_latency_ms: 2.5,
      estimated_congestion_delay_ms: 1.07,
      estimated_end_to_end_latency_ms: 3.57,
      status: 'served',
    },
  ],
};

const mockCompletedJob: OptimizationJob = {
  id: 'job-1',
  topology_id: 'topo-1',
  method: 'genetic_algorithm',
  status: 'completed',
  progress: 1.0,
  current_generation: 5,
  total_generations: 5,
  config: {},
  live_history: [],
  created_at: '2026-12-09T10:05:00Z',
  result: {
    job_id: 'job-1',
    initial_score: 0.62,
    final_score: 0.84,
    feasible: true,
    evaluated_candidates: 50,
    runtime_seconds: 0.42,
    initial_objective_scores: {
      performance_score: 0.6,
      resilience_score: 0.5,
      reliability_score: 0.55,
      bandwidth_efficiency_score: 0.7,
      cost_efficiency_score: 0.75,
      weighted_fitness: 0.62,
      feasible: true,
      constraint_violations: [],
    },
    objective_scores: {
      performance_score: 0.82,
      resilience_score: 0.9,
      reliability_score: 0.88,
      bandwidth_efficiency_score: 0.8,
      cost_efficiency_score: 0.72,
      weighted_fitness: 0.84,
      feasible: true,
      constraint_violations: [],
    },
    initial_metrics: {
      avg_end_to_end_latency_ms: 3.57,
      max_link_utilization: 0.3,
      worst_case_failure_delivery_ratio: 0.0,
      articulation_points: 0,
      total_cost: 5200,
    },
    final_metrics: {
      avg_end_to_end_latency_ms: 2.4,
      max_link_utilization: 0.25,
      worst_case_failure_delivery_ratio: 1.0,
      articulation_points: 0,
      total_cost: 5900,
    },
    generation_history: [
      {
        generation: 1,
        best_fitness: 0.7,
        average_fitness: 0.64,
        feasible_ratio: 1.0,
        best_cost: 5500,
        best_latency_ms: 2.8,
        best_resilience_score: 0.75,
        evaluated_candidates: 15,
      },
      {
        generation: 5,
        best_fitness: 0.84,
        average_fitness: 0.78,
        feasible_ratio: 1.0,
        best_cost: 5900,
        best_latency_ms: 2.4,
        best_resilience_score: 0.9,
        evaluated_candidates: 50,
      },
    ],
    optimized_topology: {
      name: 'Small Campus Network (Optimized)',
      is_directed: false,
      nodes: mockTopology.nodes,
      links: [
        ...mockTopology.links,
        {
          link_id: 'L_GW1_R1_2',
          source: 'GW1',
          target: 'R1',
          bandwidth_mbps: 1000,
          latency_ms: 2.0,
          cost: 700,
          reliability: 0.999,
          status: 'active',
        },
      ],
      demands: mockTopology.demands,
    },
    recommendations: [
      {
        action: 'ADD_LINK',
        title: 'ADD LINK GW1–R1 (1000 Mbps)',
        target_id: 'L_GW1_R1_2',
        reasons: ['Eliminates single-link bridge L1.'],
        original_metric: {},
        predicted_metric: {},
        absolute_improvement: {},
        relative_improvement_pct: {},
        cost_delta: 700,
        trade_offs: ['Increases infrastructure cost by 700 units.'],
      },
    ],
    constraint_violations: [],
  },
};

function installMockFetch(failAddNode = false, job = mockCompletedJob) {
  globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method || 'GET';

    if (url.includes('/agent/')) return new Response('[]', { status: 200 });
    if (url.endsWith('/health')) {
      return new Response(
        JSON.stringify({
          status: 'healthy',
          service: 'Network Evolution Engine',
          platform: 'Windows',
          python_version: '3.12.14',
          mininet_mode: 'optional_wsl2_only',
          simulation_mode: 'deterministic_graph_flow_model',
        }),
        { status: 200 }
      );
    }
    if (url.endsWith('/topology') && method === 'GET') {
      return new Response(JSON.stringify(mockSummaries), { status: 200 });
    }
    if (url.endsWith('/topology/topo-1') && method === 'GET') {
      return new Response(JSON.stringify(mockTopology), { status: 200 });
    }
    if (url.endsWith('/topology/topo-1/nodes') && method === 'POST') {
      if (failAddNode) {
        return new Response(JSON.stringify({ detail: "Node 'GW1' already exists in topology." }), {
          status: 400,
        });
      }
      return new Response(
        JSON.stringify({
          node_id: 'R2',
          name: 'Router 2',
          device_type: 'Router',
          processing_capacity_mbps: 10000,
          status: 'active',
          location: 'Designer',
          cost: 1500,
          x: 300,
          y: 120,
          metadata_json: {},
        }),
        { status: 201 }
      );
    }
    if (url.endsWith('/topology/topo-1/nodes/GW1') && method === 'PUT') {
      return new Response(
        JSON.stringify({
          ...mockTopology.nodes[0],
          name: 'Gateway Updated',
        }),
        { status: 200 }
      );
    }
    if (url.includes('/analysis/')) {
      return new Response(JSON.stringify(mockAnalysis), { status: 200 });
    }
    if (url.includes('/simulation/topo-1/failures')) {
      return new Response(
        JSON.stringify({
          topology_id: 'topo-1',
          baseline: mockSimulation,
          scenarios_tested: 1,
          worst_case_scenario: 'Single Link Failure: L1',
          worst_case_delivery_ratio: 0.0,
          average_delivery_ratio_under_failure: 0.0,
          results: [
            {
              scenario_id: 'fail_l1',
              name: 'Single Link Failure: L1',
              scenario_type: 'single_link',
              failed_nodes: [],
              failed_links: ['L1'],
              is_connected: false,
              reachable_endpoint_pairs: 0,
              unreachable_endpoint_pairs: 1,
              total_endpoint_pairs: 1,
              total_delivered_mbps: 0,
              unserved_demand_mbps: 300,
              delivery_ratio: 0.0,
              average_latency_ms: null,
              max_link_utilization: 0.0,
              congestion_score: 0.0,
              performance_degradation_pct: 70.0,
              simulated_failover_latency_delta_ms: null,
              recovery_note: 'Simulated steady-state estimate.',
              simulation: mockSimulation,
            },
          ],
        }),
        { status: 200 }
      );
    }
    if (url.includes('/simulation/')) {
      return new Response(JSON.stringify(mockSimulation), { status: 200 });
    }
    if (url.endsWith('/optimization') && method === 'GET') {
      return new Response(JSON.stringify([job]), { status: 200 });
    }
    if (url.endsWith('/experiments') && method === 'GET') {
      return new Response(
        JSON.stringify([
          {
            id: 'exp-1',
            name: 'Saved Audit Run',
            description: 'Test experiment',
            topology_id: 'topo-1',
            topology_name: mockTopology.name,
            job_id: 'job-1',
            method: 'genetic_algorithm',
            config_json: {},
            summary_json: { initial_score: 0.62, final_score: 0.84 },
            created_at: '2026-12-09T10:10:00Z',
            metrics: [
              {
                metric_name: 'Weighted Fitness',
                initial_value: 0.62,
                optimized_value: 0.84,
                unit: 'score',
                delta: 0.22,
              },
            ],
          },
        ]),
        { status: 200 }
      );
    }
    return new Response(JSON.stringify({}), { status: 200 });
  }) as unknown as typeof fetch;
}

describe('Network Evolution Engine Frontend', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('withholds legacy recommendations on infeasible jobs', async () => {
    installMockFetch(false, {
      ...mockCompletedJob,
      result: {
        ...mockCompletedJob.result!,
        feasible: false,
        constraint_violations: ['Test budget exceeded'],
      },
    });
    render(<App />);
    await screen.findByRole('heading', { name: mockTopology.name });
    fireEvent.click(screen.getByRole('button', { name: 'Evolution Engine' }));
    expect(await screen.findByText(/No feasible recommendation.*Test budget exceeded/)).toBeInTheDocument();
    expect(screen.queryByText(/RECOMMENDATION: ADD LINK/i)).not.toBeInTheDocument();
  });

  it('renders overview metrics, sidebar navigation, and all 10 views', async () => {
    installMockFetch();
    render(<App />);

    await waitFor(() => {
      expect(
        screen.getByRole('heading', { name: 'Small Campus Network (Synthetic)' })
      ).toBeInTheDocument();
    });
    expect(screen.getAllByText('Connected').length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText('0.8400')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /AI Optimization Copilot/i }));
    expect(await screen.findByRole('button', { name: /Run AI Optimization/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Topology Designer/i }));
    expect(await screen.findByRole('heading', { name: /Interactive Topology Designer/i })).toBeInTheDocument();

    // Navigate to Network Analysis and verify findings
    fireEvent.click(screen.getByRole('button', { name: /Network Analysis/i }));
    await waitFor(() => {
      expect(screen.getByText('Graph-Theoretic Network Analysis')).toBeInTheDocument();
      expect(screen.getByText(/Detected 1 bridge link/i)).toBeInTheDocument();
    });

    // Navigate to Traffic Simulation and run simulation
    fireEvent.click(screen.getByRole('button', { name: /Traffic Simulation/i }));
    await waitFor(() => {
      expect(screen.getByText('Traffic Flow Simulation')).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole('button', { name: /Run Simulation/i }));
    await waitFor(() => {
      expect(screen.getByText('Flow Delivery Results')).toBeInTheDocument();
    });

    // Navigate to Failure Laboratory and run suite
    fireEvent.click(screen.getByRole('button', { name: /Failure Laboratory/i }));
    await waitFor(() => {
      expect(screen.getByText('Failure Injection Laboratory')).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole('button', { name: /Run Failure Lab/i }));
    await waitFor(() => {
      expect(screen.getAllByText(/Single Link Failure: L1/i).length).toBeGreaterThanOrEqual(1);
    });

    // Navigate to Evolution Engine and verify progress + recommendation display
    fireEvent.click(screen.getByRole('button', { name: 'Evolution Engine' }));
    await waitFor(() => {
      expect(screen.getByText(/RECOMMENDATION: ADD LINK GW1–R1/i)).toBeInTheDocument();
    });

    // Navigate to Optimization Comparison and verify Before / After headings
    fireEvent.click(screen.getByRole('button', { name: /Optimization Comparison/i }));
    await waitFor(() => {
      expect(screen.getByText(/Original Topology \(Score: 0.6200\)/i)).toBeInTheDocument();
      expect(screen.getByText(/Optimized Topology \(Score: 0.8400\)/i)).toBeInTheDocument();
    });

    // Navigate to Experiment History and Settings
    fireEvent.click(screen.getByRole('button', { name: /Experiment History/i }));
    await waitFor(() => {
      expect(screen.getByText('Saved Audit Run')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Settings/i }));
    await waitFor(() => {
      expect(screen.getByText('System & Simulation Settings')).toBeInTheDocument();
      expect(screen.getByText('3.12.14')).toBeInTheDocument();
    });
  });

  it('handles topology node addition and surfaces API validation errors', async () => {
    installMockFetch(true);
    render(<App />);

    await waitFor(() => {
      expect(
        screen.getByRole('heading', { name: 'Small Campus Network (Synthetic)' })
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Topology Designer/i }));
    await waitFor(() => {
      expect(screen.getByText('Interactive Topology Designer')).toBeInTheDocument();
    });

    fireEvent.change(screen.getByPlaceholderText('ID (e.g. R3)'), { target: { value: 'GW1' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add Node' }));

    await waitFor(() => {
      expect(screen.getByText(/Node 'GW1' already exists in topology/i)).toBeInTheDocument();
    });
  });
});
