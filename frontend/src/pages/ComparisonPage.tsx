import { useEffect, useMemo, useState } from 'react';
import { BarChart3, GitCompare, Play, Square } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { TopologyGraph } from '../components/TopologyGraph';
import { api } from '../services/api';
import type {
  BenchmarkComparisonReport,
  ComparisonJob,
  OptimizationJob,
  Topology,
} from '../types/network';

interface ComparisonPageProps {
  topology: Topology | null;
  latestJob: OptimizationJob | null;
}

export function ComparisonPage({ topology, latestJob }: ComparisonPageProps) {
  const [budget, setBudget] = useState(120);
  const [repeats, setRepeats] = useState(2);
  const [budgetMultiplier, setBudgetMultiplier] = useState(1.6);
  const [minDeliveryRatio, setMinDeliveryRatio] = useState(0.9);
  const [runningBenchmark, setRunningBenchmark] = useState(false);
  const [comparisonJob, setComparisonJob] = useState<ComparisonJob | null>(null);
  const [benchmark, setBenchmark] = useState<BenchmarkComparisonReport | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!comparisonJob || (comparisonJob.status !== 'pending' && comparisonJob.status !== 'running')) {
      return;
    }
    let stopped = false;
    let pending = false;
    const timer = window.setInterval(async () => {
      if (pending) return;
      pending = true;
      try {
        const updated = await api.getComparisonJob(comparisonJob.id);
        if (stopped) return;
        setError(null);
        setComparisonJob(updated);
        if (updated.status === 'completed' && updated.result) {
          setBenchmark(updated.result);
          setRunningBenchmark(false);
        } else if (updated.status === 'failed') {
          setError(updated.error_message || 'Comparison job failed');
          setRunningBenchmark(false);
        } else if (updated.status === 'cancelled') {
          setRunningBenchmark(false);
        }
      } catch {
        if (!stopped) setError('Comparison status unavailable. Retrying...');
      } finally {
        pending = false;
      }
    }, 500);
    return () => { stopped = true; window.clearInterval(timer); };
  }, [comparisonJob]);

  const hasWinner = benchmark?.methods.some((method) => method.feasible_runs > 0);
  const result = latestJob?.topology_id === topology?.id ? latestJob?.result : null;

  const { addedLinkIds, upgradedLinkIds } = useMemo(() => {
    if (!topology || !result) return { addedLinkIds: [], upgradedLinkIds: [] };
    const initPairs = new Map(
      topology.links.map((l) => [
        [l.source, l.target].sort().join('--'),
        l.bandwidth_mbps,
      ])
    );
    const added: string[] = [];
    const upgraded: string[] = [];
    for (const lk of result.optimized_topology.links) {
      const key = [lk.source, lk.target].sort().join('--');
      const oldBw = initPairs.get(key);
      if (oldBw === undefined) {
        added.push(lk.link_id);
      } else if (lk.bandwidth_mbps > oldBw) {
        upgraded.push(lk.link_id);
      }
    }
    return { addedLinkIds: added, upgradedLinkIds: upgraded };
  }, [topology, result]);

  if (!topology) return null;

  const handleRunBenchmark = async () => {
    setRunningBenchmark(true);
    setError(null);
    setBenchmark(null);
    try {
      const job = await api.startComparisonJob({
        topology_id: topology.id,
        evaluation_budget: Number(budget),
        repeats: Number(repeats),
        base_seed: 42,
        routing_strategy: 'capacity_aware',
        weights: {
          performance: 0.25,
          resilience: 0.25,
          reliability: 0.2,
          bandwidth_efficiency: 0.15,
          cost_efficiency: 0.15,
        },
        constraints: {
          budget_multiplier: Number(budgetMultiplier),
          min_link_bandwidth_mbps: 100,
          min_delivery_ratio: Number(minDeliveryRatio),
          require_full_connectivity: true,
          require_two_edge_connected: false,
        },
      });
      setComparisonJob(job);
      if (job.status === 'completed' && job.result) {
        setBenchmark(job.result);
        setRunningBenchmark(false);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Benchmark failed');
      setRunningBenchmark(false);
    }
  };

  const handleCancelBenchmark = async () => {
    if (!comparisonJob) return;
    try {
      const updated = await api.cancelComparisonJob(comparisonJob.id);
      setComparisonJob(updated);
      if (updated.status === 'completed' && updated.result) setBenchmark(updated.result);
      if (updated.status === 'cancelled' || updated.status === 'failed' || updated.status === 'completed') {
        setRunningBenchmark(false);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Cancel failed');
    }
  };

  const initM = (result?.initial_metrics || {}) as Record<string, number | boolean | null>;
  const finM = (result?.final_metrics || {}) as Record<string, number | boolean | null>;

  const objectiveChartData = result
    ? [
        {
          metric: 'Performance',
          Initial: result.initial_objective_scores.performance_score,
          Optimized: result.objective_scores.performance_score,
        },
        {
          metric: 'Resilience',
          Initial: result.initial_objective_scores.resilience_score,
          Optimized: result.objective_scores.resilience_score,
        },
        {
          metric: 'Reliability',
          Initial: result.initial_objective_scores.reliability_score,
          Optimized: result.objective_scores.reliability_score,
        },
        {
          metric: 'BW Efficiency',
          Initial: result.initial_objective_scores.bandwidth_efficiency_score,
          Optimized: result.objective_scores.bandwidth_efficiency_score,
        },
        {
          metric: 'Cost Efficiency',
          Initial: result.initial_objective_scores.cost_efficiency_score,
          Optimized: result.objective_scores.cost_efficiency_score,
        },
      ]
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-100">
            Before / After & Method Benchmark Comparison
          </h2>
          <p className="text-xs text-slate-400">
            Side-by-side initial vs optimized topology inspection and empirical Random vs Greedy vs GA benchmark.
          </p>
        </div>
      </div>

      {result ? (
        <>
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div>
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                Original Topology (Score: {result.initial_score.toFixed(4)})
              </h3>
              <TopologyGraph
                nodes={topology.nodes}
                links={topology.links}
                isDirected={topology.is_directed}
                heightClass="h-[360px]"
              />
            </div>
            <div>
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-cyan-300">
                {result.feasible ? 'Optimized Topology' : 'Infeasible candidate (not recommended)'} (Score: {result.final_score.toFixed(4)})
              </h3>
              <TopologyGraph
                nodes={result.optimized_topology.nodes}
                links={result.optimized_topology.links}
                isDirected={result.optimized_topology.is_directed}
                recommendedLinkIds={result.feasible ? addedLinkIds : []}
                upgradedLinkIds={result.feasible ? upgradedLinkIds : []}
                heightClass="h-[360px]"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-4">
              <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-200">
                <GitCompare className="h-4 w-4 text-cyan-400" />
                Quantitative Metric Comparison
              </h3>
              <table className="w-full text-left text-xs">
                <thead className="border-b border-navy-700 text-slate-400">
                  <tr>
                    <th className="py-2">Metric</th>
                    <th className="py-2">Initial</th>
                    <th className="py-2">Optimized</th>
                    <th className="py-2">Delta</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-navy-800 font-mono">
                  {[
                    [
                      'Weighted Fitness',
                      result.initial_score,
                      result.final_score,
                      '',
                    ],
                    [
                      'Avg E2E Latency',
                      Number(initM.avg_end_to_end_latency_ms || 0),
                      Number(finM.avg_end_to_end_latency_ms || 0),
                      'ms',
                    ],
                    [
                      'Max Link Util',
                      Number(initM.max_link_utilization || 0) * 100,
                      Number(finM.max_link_utilization || 0) * 100,
                      '%',
                    ],
                    [
                      'Worst Failure Delivery',
                      Number(initM.worst_case_failure_delivery_ratio || 0) * 100,
                      Number(finM.worst_case_failure_delivery_ratio || 0) * 100,
                      '%',
                    ],
                    [
                      'Articulation Points',
                      Number(initM.articulation_points || 0),
                      Number(finM.articulation_points || 0),
                      '',
                    ],
                    [
                      'Infrastructure Cost',
                      Number(initM.total_cost || 0),
                      Number(finM.total_cost || 0),
                      'units',
                    ],
                  ].map(([label, v0, v1, unit]) => {
                    const n0 = Number(v0);
                    const n1 = Number(v1);
                    const delta = n1 - n0;
                    return (
                      <tr key={String(label)}>
                        <td className="py-2 font-sans text-slate-200">{label}</td>
                        <td className="py-2">
                          {n0.toFixed(2)} {unit}
                        </td>
                        <td className="py-2 text-cyan-300">
                          {n1.toFixed(2)} {unit}
                        </td>
                        <td className="py-2 text-slate-300">
                          {delta >= 0 ? `+${delta.toFixed(2)}` : delta.toFixed(2)} {unit}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-4">
              <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-200">
                <BarChart3 className="h-4 w-4 text-cyan-400" />
                Normalized Objective Scores
              </h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={objectiveChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e2c4a" />
                    <XAxis dataKey="metric" stroke="#94a3b8" fontSize={11} />
                    <YAxis domain={[0, 1]} stroke="#94a3b8" fontSize={11} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#0b1120',
                        borderColor: '#1e2c4a',
                        fontSize: '12px',
                      }}
                    />
                    <Legend />
                    <Bar dataKey="Initial" fill="#64748b" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="Optimized" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </>
      ) : (
        <div className="rounded-xl border border-navy-700 bg-navy-850 p-6 text-center text-xs text-slate-400">
          Run an optimization job in the Evolution Engine tab to view side-by-side before/after topologies.
        </div>
      )}

      {/* Multi-Method Benchmark Section */}
      <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-slate-100">
              Optimization Method Benchmark (Random Search vs Greedy vs Genetic Algorithm)
            </h3>
            <p className="text-xs text-slate-400">
              All three methods run on identical topology, constraints, failure scenarios, and fitness evaluation limit.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <label className="flex items-center gap-1.5 text-slate-300">
              Budget
              <input
                type="number"
                min="24"
                max="1000"
                value={budget}
                onChange={(e) => setBudget(Number(e.target.value))}
                className="w-16 rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
              />
            </label>
            <label className="flex items-center gap-1.5 text-slate-300">
              Repeats
              <input
                type="number"
                min="1"
                max="5"
                value={repeats}
                onChange={(e) => setRepeats(Number(e.target.value))}
                className="w-12 rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
              />
            </label>
            <label className="flex items-center gap-1.5 text-slate-300">
              Cost Mult
              <input
                type="number"
                step="0.1"
                min="1.0"
                max="5.0"
                value={budgetMultiplier}
                onChange={(e) => setBudgetMultiplier(Number(e.target.value))}
                className="w-14 rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
              />
            </label>
            <label className="flex items-center gap-1.5 text-slate-300">
              Min Deliv
              <input
                type="number"
                step="0.05"
                min="0.1"
                max="1.0"
                value={minDeliveryRatio}
                onChange={(e) => setMinDeliveryRatio(Number(e.target.value))}
                className="w-14 rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
              />
            </label>
            {runningBenchmark ? (
              <button
                type="button"
                onClick={handleCancelBenchmark}
                className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3.5 py-1.5 font-semibold text-white hover:bg-rose-500"
              >
                <Square className="h-3.5 w-3.5" />
                Cancel Benchmark
              </button>
            ) : (
              <button
                type="button"
                onClick={handleRunBenchmark}
                className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-1.5 font-semibold text-white hover:bg-blue-500"
              >
                <Play className="h-3.5 w-3.5" />
                Run Benchmark
              </button>
            )}
          </div>
        </div>

        {comparisonJob && (comparisonJob.status === 'pending' || comparisonJob.status === 'running' || comparisonJob.status === 'cancelled') && (
          <div className="mt-3 space-y-1.5 rounded border border-navy-700 bg-navy-900/70 px-3 py-2 text-xs">
            <div className="flex items-center justify-between text-slate-300">
              <span>
                Status: <span className="font-mono text-cyan-300">{comparisonJob.status.toUpperCase()}</span>
                {comparisonJob.status_message ? ` · ${comparisonJob.status_message}` : ''}
              </span>
              <span className="font-mono text-slate-400">
                {comparisonJob.completed_steps}/{comparisonJob.total_steps} trials ({Math.round(Math.max(0, Math.min(1, comparisonJob.progress)) * 100)}%)
              </span>
            </div>
            <div className="h-1.5 w-full overflow-hidden rounded-full bg-navy-950">
              <div
                className="h-full bg-gradient-to-r from-cyan-500 to-blue-500 transition-all"
                style={{ width: `${Math.round(Math.max(0, Math.min(1, comparisonJob.progress)) * 100)}%` }}
              />
            </div>
          </div>
        )}

        {error && (
          <div className="mt-3 rounded border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
            {error}
          </div>
        )}

        {benchmark && (
          <div className="mt-4 space-y-3">
            <div className="rounded-lg border border-cyan-500/25 bg-navy-900/70 px-3 py-2 text-xs text-slate-300">
              Initial Baseline Score:{' '}
              <span className="font-mono text-slate-100">{benchmark.initial_score.toFixed(4)}</span> ·
              {hasWinner ? 'Empirical Winner: ' : 'No feasible method found'}
              <span className="font-mono font-semibold text-cyan-300">
                {hasWinner && benchmark.winner_method}
              </span>{' '}
              · {benchmark.notes}
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-navy-700 text-slate-400">
                  <tr>
                    <th className="py-2 pr-3">Method</th>
                    <th className="py-2 pr-3">Best Score</th>
                    <th className="py-2 pr-3">Median Score</th>
                    <th className="py-2 pr-3">Avg Runtime</th>
                    <th className="py-2 pr-3">Evals / Run</th>
                    <th className="py-2 pr-3">Feasible</th>
                    <th className="py-2 pr-3">Normal Deliv.</th>
                    <th className="py-2">Worst Failure Deliv.</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-navy-800 font-mono">
                  {benchmark.methods.map((m) => (
                    <tr key={m.method}>
                      <td className="py-2 pr-3 font-sans font-semibold text-slate-100">
                        {m.method}
                      </td>
                      <td className="py-2 pr-3 text-cyan-300">{m.best_score.toFixed(4)}</td>
                      <td className="py-2 pr-3">{m.median_score.toFixed(4)}</td>
                      <td className="py-2 pr-3">{m.runtime_seconds.toFixed(3)}s</td>
                      <td className="py-2 pr-3">{m.evaluations_per_run}</td>
                      <td className="py-2 pr-3">
                        {m.feasible_runs}/{m.runs}
                      </td>
                      <td className="py-2 pr-3">
                        {(m.normal_delivery_ratio * 100).toFixed(1)}%
                      </td>
                      <td className="py-2 text-emerald-300">
                        {(m.worst_case_delivery_ratio * 100).toFixed(1)}%
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
