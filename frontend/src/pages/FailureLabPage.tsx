import { useState } from 'react';
import { Flame, ShieldAlert } from 'lucide-react';
import { TopologyGraph } from '../components/TopologyGraph';
import { api } from '../services/api';
import type {
  FailureLabReport,
  FailureScenarioResult,
  FailureScenarioSaved,
  FailureScenarioSpec,
  RoutingStrategy,
  Topology,
} from '../types/network';

interface FailureLabPageProps {
  topology: Topology | null;
}

export function FailureLabPage({ topology }: FailureLabPageProps) {
  const [selectedFailedNodes, setSelectedFailedNodes] = useState<string[]>([]);
  const [selectedFailedLinks, setSelectedFailedLinks] = useState<string[]>([]);
  const [bwFactor, setBwFactor] = useState(1.0);
  const [trafficMult, setTrafficMult] = useState(1.0);
  const [addedLatency, setAddedLatency] = useState(0.0);
  const [includeSystematic, setIncludeSystematic] = useState(true);
  const [strategy, setStrategy] = useState<RoutingStrategy>('capacity_aware');
  const [running, setRunning] = useState(false);
  const [report, setReport] = useState<FailureLabReport | null>(null);
  const [activeResult, setActiveResult] = useState<FailureScenarioResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (!topology) return null;

  const toggleNode = (nid: string) => {
    setSelectedFailedNodes((prev) =>
      prev.includes(nid) ? prev.filter((x) => x !== nid) : [...prev, nid]
    );
  };

  const toggleLink = (lid: string) => {
    setSelectedFailedLinks((prev) =>
      prev.includes(lid) ? prev.filter((x) => x !== lid) : [...prev, lid]
    );
  };

  const applySavedScenario = (sc: FailureScenarioSaved) => {
    const cfg = sc.config_json || {};
    setSelectedFailedNodes(Array.isArray(cfg.failed_nodes) ? (cfg.failed_nodes as string[]) : []);
    setSelectedFailedLinks(Array.isArray(cfg.failed_links) ? (cfg.failed_links as string[]) : []);
    setBwFactor(typeof cfg.bandwidth_factor === 'number' ? cfg.bandwidth_factor : 1.0);
    setTrafficMult(typeof cfg.traffic_multiplier === 'number' ? cfg.traffic_multiplier : 1.0);
    setAddedLatency(typeof cfg.added_latency_ms === 'number' ? cfg.added_latency_ms : 0.0);
  };

  const handleRunFailureLab = async () => {
    setRunning(true);
    setError(null);
    try {
      const customScenarios: FailureScenarioSpec[] = [];
      const hasCustom =
        selectedFailedNodes.length > 0 ||
        selectedFailedLinks.length > 0 ||
        bwFactor < 1.0 ||
        trafficMult > 1.0 ||
        addedLatency > 0;

      if (hasCustom) {
        let sType: FailureScenarioSpec['scenario_type'] = 'combined';
        if (
          selectedFailedNodes.length === 1 &&
          selectedFailedLinks.length === 0 &&
          bwFactor === 1 &&
          trafficMult === 1 &&
          addedLatency === 0
        ) {
          sType = 'single_node';
        } else if (
          selectedFailedLinks.length === 1 &&
          selectedFailedNodes.length === 0 &&
          bwFactor === 1 &&
          trafficMult === 1 &&
          addedLatency === 0
        ) {
          sType = 'single_link';
        } else if (selectedFailedNodes.length > 1 && selectedFailedLinks.length === 0) {
          sType = 'multi_node';
        } else if (selectedFailedLinks.length > 1 && selectedFailedNodes.length === 0) {
          sType = 'multi_link';
        }
        customScenarios.push({
          scenario_id: 'custom_lab_scenario',
          name: `Custom Injection (${selectedFailedNodes.length}N/${selectedFailedLinks.length}L, ${trafficMult}x load)`,
          scenario_type: sType,
          failed_nodes: selectedFailedNodes,
          failed_links: selectedFailedLinks,
          affected_links: [],
          bandwidth_factor: bwFactor,
          traffic_multiplier: trafficMult,
          latency_multiplier: 1.0,
          added_latency_ms: addedLatency,
        });
      }

      const res = await api.runFailures(topology.id, {
        routing_strategy: strategy,
        include_systematic_single_link: includeSystematic,
        max_systematic_scenarios: 25,
        custom_scenarios: customScenarios,
      });
      setReport(res);
      setActiveResult(res.results[0] || null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failure suite execution failed');
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-100">Failure Injection Laboratory</h2>
          <p className="text-xs text-slate-400">
            Inject node outages, link cuts, bandwidth throttling, traffic surges, and latency spikes.
          </p>
        </div>

        <button
          type="button"
          onClick={handleRunFailureLab}
          disabled={running}
          className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-rose-500 disabled:opacity-60"
        >
          <Flame className="h-3.5 w-3.5" />
          {running ? 'Running Scenarios...' : 'Run Failure Lab'}
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2 text-xs text-rose-300">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="space-y-4 rounded-xl border border-navy-700/80 bg-navy-850 p-4 text-xs">
          <h3 className="flex items-center gap-1.5 font-semibold text-slate-200">
            <ShieldAlert className="h-4 w-4 text-rose-400" />
            Custom Failure Parameters
          </h3>

          {topology.failure_scenarios.length > 0 && (
            <div>
              <p className="mb-1.5 text-slate-400">Saved Topology Presets</p>
              <div className="flex flex-wrap gap-1.5">
                {topology.failure_scenarios.map((sc) => (
                  <button
                    key={sc.scenario_id}
                    type="button"
                    onClick={() => applySavedScenario(sc)}
                    className="rounded border border-cyan-500/30 bg-cyan-500/10 px-2 py-1 text-[11px] text-cyan-200 hover:bg-cyan-500/20"
                  >
                    {sc.name}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div>
            <p className="mb-1.5 text-slate-400">Fail Nodes (click to toggle)</p>
            <div className="flex flex-wrap gap-1.5">
              {topology.nodes.map((n) => (
                <button
                  key={n.node_id}
                  type="button"
                  onClick={() => toggleNode(n.node_id)}
                  className={`rounded border px-2 py-1 font-mono text-[11px] ${
                    selectedFailedNodes.includes(n.node_id)
                      ? 'border-rose-500 bg-rose-500/20 text-rose-200'
                      : 'border-navy-700 bg-navy-900 text-slate-300'
                  }`}
                >
                  {n.node_id}
                </button>
              ))}
            </div>
          </div>

          <div>
            <p className="mb-1.5 text-slate-400">Fail Links (click to toggle)</p>
            <div className="flex max-h-28 flex-wrap gap-1.5 overflow-y-auto">
              {topology.links.map((l) => (
                <button
                  key={l.link_id}
                  type="button"
                  onClick={() => toggleLink(l.link_id)}
                  className={`rounded border px-2 py-1 font-mono text-[11px] ${
                    selectedFailedLinks.includes(l.link_id)
                      ? 'border-rose-500 bg-rose-500/20 text-rose-200'
                      : 'border-navy-700 bg-navy-900 text-slate-300'
                  }`}
                >
                  {l.link_id} ({l.source}-{l.target})
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2.5">
            <label className="text-slate-400">
              Bandwidth Factor (0.1–1.0)
              <input
                type="number"
                step="0.1"
                min="0.1"
                max="1.0"
                value={bwFactor}
                onChange={(e) => setBwFactor(Number(e.target.value))}
                className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
              />
            </label>
            <label className="text-slate-400">
              Traffic Surge Multiplier
              <input
                type="number"
                step="0.1"
                min="0.5"
                max="5.0"
                value={trafficMult}
                onChange={(e) => setTrafficMult(Number(e.target.value))}
                className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
              />
            </label>
            <label className="text-slate-400">
              Added Latency (ms)
              <input
                type="number"
                step="1"
                min="0"
                value={addedLatency}
                onChange={(e) => setAddedLatency(Number(e.target.value))}
                className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
              />
            </label>
            <label className="text-slate-400">
              Routing Strategy
              <select
                value={strategy}
                onChange={(e) => setStrategy(e.target.value as RoutingStrategy)}
                className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
              >
                <option value="capacity_aware">capacity_aware</option>
                <option value="ecmp">ecmp</option>
                <option value="shortest_latency">shortest_latency</option>
              </select>
            </label>
          </div>

          <label className="flex items-center gap-2 text-slate-300">
            <input
              type="checkbox"
              checked={includeSystematic}
              onChange={(e) => setIncludeSystematic(e.target.checked)}
              className="rounded border-navy-700 bg-navy-900"
            />
            Include systematic single-link failure sweep
          </label>
        </div>

        <div className="xl:col-span-2">
          <div className="mb-2 flex items-center justify-between text-xs">
            <span className="font-semibold text-slate-200">
              {activeResult
                ? `Inspecting Scenario: ${activeResult.name}`
                : 'Previewing Selected Failure Targets'}
            </span>
            {activeResult && (
              <span className="text-slate-400">{activeResult.recovery_note}</span>
            )}
          </div>
          <TopologyGraph
            nodes={topology.nodes}
            links={topology.links}
            isDirected={topology.is_directed}
            failedNodes={activeResult ? activeResult.failed_nodes : selectedFailedNodes}
            failedLinks={activeResult ? activeResult.failed_links : selectedFailedLinks}
            linkUtilizations={activeResult?.simulation.link_results || []}
            heightClass="h-[410px]"
          />
        </div>
      </div>

      {report && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
            <div className="rounded-xl border border-navy-700 bg-navy-850 p-3">
              <p className="text-[11px] text-slate-400">Scenarios Tested</p>
              <p className="mt-1 font-mono text-lg font-bold text-slate-100">
                {report.scenarios_tested}
              </p>
            </div>
            <div className="rounded-xl border border-navy-700 bg-navy-850 p-3">
              <p className="text-[11px] text-slate-400">Worst-Case Delivery</p>
              <p className="mt-1 font-mono text-lg font-bold text-rose-300">
                {(report.worst_case_delivery_ratio * 100).toFixed(1)}%
              </p>
            </div>
            <div className="rounded-xl border border-navy-700 bg-navy-850 p-3">
              <p className="text-[11px] text-slate-400">Mean Failure Delivery</p>
              <p className="mt-1 font-mono text-lg font-bold text-amber-300">
                {(report.average_delivery_ratio_under_failure * 100).toFixed(1)}%
              </p>
            </div>
            <div className="rounded-xl border border-navy-700 bg-navy-850 p-3">
              <p className="text-[11px] text-slate-400">Worst Scenario</p>
              <p className="mt-1 truncate text-xs font-semibold text-slate-200">
                {report.worst_case_scenario || '—'}
              </p>
            </div>
          </div>

          <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-4">
            <h3 className="mb-3 text-sm font-semibold text-slate-200">
              Scenario Comparison Table (click a row to inspect graph state)
            </h3>
            <div className="max-h-72 overflow-y-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-navy-700 text-slate-400">
                  <tr>
                    <th className="py-2 pr-3">Scenario</th>
                    <th className="py-2 pr-3">Connected</th>
                    <th className="py-2 pr-3">Reachable Pairs</th>
                    <th className="py-2 pr-3">Delivery</th>
                    <th className="py-2 pr-3">Unserved</th>
                    <th className="py-2 pr-3">Avg Latency</th>
                    <th className="py-2">Degradation</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-navy-800 font-mono">
                  {report.results.map((r) => (
                    <tr
                      key={r.scenario_id}
                      onClick={() => setActiveResult(r)}
                      className={`cursor-pointer transition-colors hover:bg-navy-800/70 ${
                        activeResult?.scenario_id === r.scenario_id ? 'bg-cyan-500/10' : ''
                      }`}
                    >
                      <td className="py-2 pr-3 font-sans font-medium text-slate-100">{r.name}</td>
                      <td className="py-2 pr-3 font-sans">
                        <span
                          className={`rounded px-1.5 py-0.5 text-[10px] ${
                            r.is_connected
                              ? 'bg-emerald-500/20 text-emerald-300'
                              : 'bg-rose-500/20 text-rose-300'
                          }`}
                        >
                          {r.is_connected ? 'Yes' : 'Partitioned'}
                        </span>
                      </td>
                      <td className="py-2 pr-3">
                        {r.reachable_endpoint_pairs}/{r.total_endpoint_pairs}
                      </td>
                      <td className="py-2 pr-3 text-cyan-300">
                        {(r.delivery_ratio * 100).toFixed(1)}%
                      </td>
                      <td className="py-2 pr-3 text-rose-300">
                        {r.unserved_demand_mbps.toFixed(1)} Mbps
                      </td>
                      <td className="py-2 pr-3">
                        {r.average_latency_ms != null ? `${r.average_latency_ms.toFixed(2)} ms` : '—'}
                      </td>
                      <td className="py-2 text-amber-300">
                        {r.performance_degradation_pct.toFixed(1)}%
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
