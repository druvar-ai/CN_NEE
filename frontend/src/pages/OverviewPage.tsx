import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Cpu,
  Dna,
  GitBranch,
  Network,
  Server,
  ShieldCheck,
} from 'lucide-react';
import { MetricCard } from '../components/MetricCard';
import { TopologyGraph } from '../components/TopologyGraph';
import type {
  NavPage,
  NetworkAnalysisReport,
  OptimizationJob,
  SimulationResult,
  Topology,
  TopologySummary,
} from '../types/network';

interface OverviewPageProps {
  topology: Topology | null;
  topologies: TopologySummary[];
  analysis: NetworkAnalysisReport | null;
  simulation: SimulationResult | null;
  latestJob: OptimizationJob | null;
  onSelectTopology: (id: string) => void;
  onNavigate: (page: NavPage) => void;
}

export function OverviewPage({
  topology,
  topologies,
  analysis,
  simulation,
  latestJob,
  onSelectTopology,
  onNavigate,
}: OverviewPageProps) {
  if (!topology) {
    return (
      <div className="rounded-xl border border-navy-700 bg-navy-850 p-8 text-center">
        <Network className="mx-auto h-10 w-10 text-cyan-400" />
        <h2 className="mt-3 text-lg font-semibold text-slate-100">No Topology Selected</h2>
        <p className="mt-1 text-sm text-slate-400">
          Select a sample topology or create a new network in the Topology Designer.
        </p>
      </div>
    );
  }

  const bestScore = latestJob?.result ? latestJob.result.final_score.toFixed(4) : '—';
  const optStatus = latestJob ? `${latestJob.status.toUpperCase()} (${latestJob.method})` : 'Idle';

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-xl font-bold text-slate-100">{topology.name}</h2>
            {topology.is_synthetic && (
              <span className="rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-0.5 text-[11px] font-medium text-cyan-300">
                Synthetic Dataset
              </span>
            )}
          </div>
          <p className="mt-1 text-xs text-slate-400">{topology.description}</p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => onNavigate('designer')}
            className="rounded-lg border border-navy-700 bg-navy-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-cyan-500/50"
          >
            Edit Topology
          </button>
          <button
            type="button"
            onClick={() => onNavigate('evolution')}
            className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-cyan-500 to-blue-600 px-3.5 py-1.5 text-xs font-semibold text-white shadow hover:opacity-95"
          >
            <Dna className="h-3.5 w-3.5" /> Run Evolution Engine
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard
          label="Total Nodes"
          value={topology.nodes.length}
          subtitle={`${analysis?.active_nodes ?? topology.nodes.length} active devices`}
          icon={Server}
          accent="cyan"
        />
        <MetricCard
          label="Total Links"
          value={topology.links.length}
          subtitle={`${topology.demands.length} configured traffic demands`}
          icon={GitBranch}
          accent="blue"
        />
        <MetricCard
          label="Connectivity"
          value={analysis ? (analysis.is_connected ? 'Connected' : 'Partitioned') : '—'}
          subtitle={
            analysis
              ? `${analysis.connected_components} component(s) · min cut ${analysis.min_edge_cut}`
              : 'Analyzing...'
          }
          icon={ShieldCheck}
          accent={analysis?.is_connected ? 'emerald' : 'rose'}
        />
        <MetricCard
          label="Avg Est. Latency"
          value={
            simulation?.average_end_to_end_latency_ms != null
              ? `${simulation.average_end_to_end_latency_ms.toFixed(2)} ms`
              : '—'
          }
          subtitle={
            simulation?.average_base_latency_ms != null
              ? `Base ${simulation.average_base_latency_ms.toFixed(2)} ms + Queue ${(
                  simulation.average_congestion_delay_ms ?? 0
                ).toFixed(2)} ms`
              : 'Deterministic flow model'
          }
          icon={Activity}
          accent="cyan"
        />
        <MetricCard
          label="Max Link Utilization"
          value={simulation ? `${(simulation.max_link_utilization * 100).toFixed(1)}%` : '—'}
          subtitle={
            simulation
              ? `${simulation.overloaded_links.length} overloaded · ${simulation.elevated_links.length} elevated`
              : 'Run traffic simulation'
          }
          icon={Activity}
          accent={
            simulation && simulation.max_link_utilization >= 0.95
              ? 'rose'
              : simulation && simulation.max_link_utilization >= 0.7
                ? 'amber'
                : 'emerald'
          }
        />
        <MetricCard
          label="Critical Nodes (SPOFs)"
          value={analysis ? analysis.critical_nodes.length : '—'}
          subtitle={
            analysis?.articulation_points.length
              ? `Articulation: ${analysis.articulation_points.join(', ')}`
              : 'No articulation points'
          }
          icon={AlertTriangle}
          accent={analysis && analysis.articulation_points.length > 0 ? 'amber' : 'emerald'}
        />
        <MetricCard
          label="Best Opt. Score"
          value={bestScore}
          subtitle={
            latestJob?.result
              ? `Initial ${latestJob.result.initial_score.toFixed(4)} → Final ${latestJob.result.final_score.toFixed(4)}`
              : 'No optimization completed yet'
          }
          icon={Dna}
          accent="cyan"
        />
        <MetricCard
          label="Latest Opt. Status"
          value={optStatus}
          subtitle={
            latestJob
              ? `Gen ${latestJob.current_generation}/${latestJob.total_generations}`
              : 'Ready to launch'
          }
          icon={Cpu}
          accent="blue"
        />
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <div className="mb-2 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-200">
              Live Topology & Utilization Snapshot
            </h3>
            <span className="text-xs text-slate-400">
              {simulation ? `Routing: ${simulation.routing_strategy}` : 'Structural view'}
            </span>
          </div>
          <TopologyGraph
            nodes={topology.nodes}
            links={topology.links}
            isDirected={topology.is_directed}
            articulationPoints={analysis?.articulation_points || []}
            criticalNodes={analysis?.critical_nodes || []}
            bridgeLinks={analysis?.bridge_links || []}
            linkUtilizations={simulation?.link_results || []}
            heightClass="h-[400px]"
          />
        </div>

        <div className="space-y-4">
          <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-4">
            <h3 className="text-sm font-semibold text-slate-200">Structural Findings</h3>
            <ul className="mt-3 space-y-2 text-xs text-slate-300">
              {(analysis?.findings || ['Run analysis to inspect graph weaknesses.']).map((f, i) => (
                <li key={i} className="flex items-start gap-2 rounded-lg bg-navy-900/70 p-2.5">
                  <span className="mt-0.5 h-1.5 w-1.5 shrink-0 rounded-full bg-cyan-400" />
                  <span>{f}</span>
                </li>
              ))}
            </ul>
          </div>

          <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-4">
            <h3 className="text-sm font-semibold text-slate-200">Available Topologies</h3>
            <div className="mt-3 space-y-2">
              {topologies.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => onSelectTopology(t.id)}
                  className={`flex w-full items-center justify-between rounded-lg border px-3 py-2 text-left text-xs transition-colors ${
                    t.id === topology.id
                      ? 'border-cyan-500/50 bg-cyan-500/10 text-cyan-200'
                      : 'border-navy-700 bg-navy-900/60 text-slate-300 hover:border-navy-600'
                  }`}
                >
                  <div>
                    <p className="font-medium">{t.name}</p>
                    <p className="text-[11px] text-slate-400">
                      {t.node_count} nodes · {t.link_count} links · Cost {t.total_cost.toFixed(0)}
                    </p>
                  </div>
                  <ArrowRight className="h-3.5 w-3.5 text-slate-400" />
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
