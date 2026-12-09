import { AlertOctagon, Network, RefreshCw, ShieldAlert } from 'lucide-react';
import { TopologyGraph } from '../components/TopologyGraph';
import type { NetworkAnalysisReport, Topology } from '../types/network';

interface AnalysisPageProps {
  topology: Topology | null;
  analysis: NetworkAnalysisReport | null;
  loading: boolean;
  onRunAnalysis: () => Promise<void>;
}

export function AnalysisPage({ topology, analysis, loading, onRunAnalysis }: AnalysisPageProps) {
  if (!topology) return null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-100">Graph-Theoretic Network Analysis</h2>
          <p className="text-xs text-slate-400">
            Latency-weighted centrality, articulation points, bridge links, diameter, and structural connectivity.
          </p>
        </div>
        <button
          type="button"
          onClick={onRunAnalysis}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-cyan-500 disabled:opacity-60"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          Re-Run Analysis
        </button>
      </div>

      {analysis && (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-6">
            <div className="rounded-xl border border-navy-700 bg-navy-850 p-3">
              <p className="text-[11px] text-slate-400">Connected</p>
              <p className="mt-1 font-mono text-lg font-bold text-slate-100">
                {analysis.is_connected ? 'Yes' : `No (${analysis.connected_components})`}
              </p>
            </div>
            <div className="rounded-xl border border-navy-700 bg-navy-850 p-3">
              <p className="text-[11px] text-slate-400">Articulation Pts</p>
              <p className="mt-1 font-mono text-lg font-bold text-amber-300">
                {analysis.articulation_points.length}
              </p>
            </div>
            <div className="rounded-xl border border-navy-700 bg-navy-850 p-3">
              <p className="text-[11px] text-slate-400">Bridge Links</p>
              <p className="mt-1 font-mono text-lg font-bold text-rose-300">
                {analysis.bridge_links.length}
              </p>
            </div>
            <div className="rounded-xl border border-navy-700 bg-navy-850 p-3">
              <p className="text-[11px] text-slate-400">Avg Path Latency</p>
              <p className="mt-1 font-mono text-lg font-bold text-cyan-300">
                {analysis.average_shortest_path_latency_ms != null
                  ? `${analysis.average_shortest_path_latency_ms.toFixed(2)} ms`
                  : '—'}
              </p>
            </div>
            <div className="rounded-xl border border-navy-700 bg-navy-850 p-3">
              <p className="text-[11px] text-slate-400">Weighted Diameter</p>
              <p className="mt-1 font-mono text-lg font-bold text-slate-100">
                {analysis.weighted_diameter_ms != null
                  ? `${analysis.weighted_diameter_ms.toFixed(2)} ms`
                  : '—'}
              </p>
            </div>
            <div className="rounded-xl border border-navy-700 bg-navy-850 p-3">
              <p className="text-[11px] text-slate-400">Fiedler / Min Cut</p>
              <p className="mt-1 font-mono text-lg font-bold text-emerald-300">
                {analysis.algebraic_connectivity.toFixed(3)} / {analysis.min_edge_cut}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
            <div className="xl:col-span-2">
              <TopologyGraph
                nodes={topology.nodes}
                links={topology.links}
                isDirected={topology.is_directed}
                articulationPoints={analysis.articulation_points}
                criticalNodes={analysis.critical_nodes}
                bridgeLinks={analysis.bridge_links}
                heightClass="h-[420px]"
              />
            </div>

            <div className="space-y-4">
              <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-4">
                <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                  <ShieldAlert className="h-4 w-4 text-amber-400" />
                  Structural Weakness Report
                </div>
                <ul className="mt-3 space-y-2 text-xs text-slate-300">
                  {analysis.findings.map((item, idx) => (
                    <li key={idx} className="rounded-lg bg-navy-900/70 p-2.5">
                      {item}
                    </li>
                  ))}
                </ul>
              </div>

              <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-4">
                <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                  <AlertOctagon className="h-4 w-4 text-rose-400" />
                  Bottleneck & Critical Links
                </div>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {analysis.critical_links.length === 0 && (
                    <span className="text-xs text-slate-400">None detected</span>
                  )}
                  {analysis.critical_links.map((lid) => (
                    <span
                      key={lid}
                      className="rounded border border-rose-500/30 bg-rose-500/10 px-2 py-0.5 font-mono text-xs text-rose-300"
                    >
                      {lid}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-4">
              <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-200">
                <Network className="h-4 w-4 text-cyan-400" />
                Node Centrality Metrics (Latency-Weighted)
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-navy-700 text-slate-400">
                    <tr>
                      <th className="py-2 pr-3">Node</th>
                      <th className="py-2 pr-3">Deg</th>
                      <th className="py-2 pr-3">Deg Cent</th>
                      <th className="py-2 pr-3">Betweenness</th>
                      <th className="py-2 pr-3">Closeness</th>
                      <th className="py-2">Flags</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-navy-800 font-mono">
                    {analysis.node_metrics.map((m) => (
                      <tr key={m.node_id}>
                        <td className="py-2 pr-3 font-semibold text-slate-100">{m.node_id}</td>
                        <td className="py-2 pr-3">{m.degree}</td>
                        <td className="py-2 pr-3">{m.degree_centrality.toFixed(3)}</td>
                        <td className="py-2 pr-3 text-cyan-300">{m.betweenness_centrality.toFixed(3)}</td>
                        <td className="py-2 pr-3">{m.closeness_centrality.toFixed(3)}</td>
                        <td className="py-2 font-sans">
                          {m.is_articulation_point && (
                            <span className="mr-1 rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] text-amber-300">
                              SPOF
                            </span>
                          )}
                          {m.is_critical && !m.is_articulation_point && (
                            <span className="rounded bg-blue-500/20 px-1.5 py-0.5 text-[10px] text-blue-300">
                              High Cent
                            </span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-4">
              <h3 className="mb-3 text-sm font-semibold text-slate-200">
                Alternative Path Availability
              </h3>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-navy-700 text-slate-400">
                    <tr>
                      <th className="py-2 pr-3">Pair</th>
                      <th className="py-2 pr-3">Min Latency</th>
                      <th className="py-2 pr-3">Hops</th>
                      <th className="py-2 pr-3">Edge-Disjoint</th>
                      <th className="py-2">Redundant</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-navy-800 font-mono">
                    {analysis.alternative_paths.map((p, idx) => (
                      <tr key={idx}>
                        <td className="py-2 pr-3 text-slate-100">
                          {p.source} → {p.destination}
                        </td>
                        <td className="py-2 pr-3 text-cyan-300">
                          {p.shortest_latency_ms != null ? `${p.shortest_latency_ms.toFixed(2)} ms` : '—'}
                        </td>
                        <td className="py-2 pr-3">{p.hop_count_on_lowest_latency ?? '—'}</td>
                        <td className="py-2 pr-3">{p.edge_disjoint_paths}</td>
                        <td className="py-2 font-sans">
                          <span
                            className={`rounded px-1.5 py-0.5 text-[10px] ${
                              p.has_redundancy
                                ? 'bg-emerald-500/20 text-emerald-300'
                                : 'bg-rose-500/20 text-rose-300'
                            }`}
                          >
                            {p.has_redundancy ? 'Yes' : 'Single Path'}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
