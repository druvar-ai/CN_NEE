import { useEffect, useState } from 'react';
import { BookmarkPlus, Dna, Play, Square } from 'lucide-react';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../services/api';
import type {
  ObjectiveWeights,
  OptimizationConstraints,
  OptimizationJob,
  OptimizationMethod,
  RoutingStrategy,
  Topology,
} from '../types/network';

interface EvolutionPageProps {
  topology: Topology | null;
  activeJob: OptimizationJob | null;
  onJobUpdated: (job: OptimizationJob) => void;
  onRefreshExperiments: () => Promise<void>;
}

export function EvolutionPage({
  topology,
  activeJob,
  onJobUpdated,
  onRefreshExperiments,
}: EvolutionPageProps) {
  const [method, setMethod] = useState<OptimizationMethod>('genetic_algorithm');
  const [popSize, setPopSize] = useState(20);
  const [generations, setGenerations] = useState(15);
  const [mutationRate, setMutationRate] = useState(0.65);
  const [crossoverRate, setCrossoverRate] = useState(0.25);
  const [eliteCount, setEliteCount] = useState(2);
  const [seed, setSeed] = useState(42);
  const [routingStrategy, setRoutingStrategy] = useState<RoutingStrategy>('capacity_aware');

  const [weights, setWeights] = useState<ObjectiveWeights>({
    performance: 0.25,
    resilience: 0.25,
    reliability: 0.2,
    bandwidth_efficiency: 0.15,
    cost_efficiency: 0.15,
  });

  const [constraints, setConstraints] = useState<OptimizationConstraints>({
    budget_multiplier: 1.6,
    min_link_bandwidth_mbps: 100,
    min_delivery_ratio: 0.95,
    require_full_connectivity: true,
    require_two_edge_connected: false,
  });

  const [expName, setExpName] = useState('');
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Poll running/pending jobs from backend
  useEffect(() => {
    if (!activeJob || (activeJob.status !== 'pending' && activeJob.status !== 'running')) {
      return;
    }
    let stopped = false;
    let pending = false;
    const timer = window.setInterval(async () => {
      if (pending) return;
      pending = true;
      try {
        const updated = await api.getOptimizationJob(activeJob.id);
        if (!stopped) {
          setError(null);
          onJobUpdated(updated);
        }
      } catch {
        if (!stopped) setError('Optimization status unavailable. Retrying...');
      } finally {
        pending = false;
      }
    }, 600);
    return () => { stopped = true; window.clearInterval(timer); };
  }, [activeJob, onJobUpdated]);

  if (!topology) return null;

  const isRunning = activeJob?.status === 'pending' || activeJob?.status === 'running';

  const handleStart = async () => {
    setError(null);
    setSaveMessage(null);
    try {
      const job = await api.startOptimization({
        topology_id: topology.id,
        method,
        population_size: Number(popSize),
        generations: Number(generations),
        mutation_rate: Number(mutationRate),
        crossover_rate: Number(crossoverRate),
        elite_count: Number(eliteCount),
        tournament_size: 3,
        stagnation_limit: 8,
        random_seed: Number(seed),
        routing_strategy: routingStrategy,
        weights,
        constraints,
      });
      onJobUpdated(job);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start optimization');
    }
  };

  const handleCancel = async () => {
    if (!activeJob) return;
    try {
      const updated = await api.cancelOptimizationJob(activeJob.id);
      onJobUpdated(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Cancel failed');
    }
  };

  const handleSaveExperiment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeJob?.result) return;
    try {
      const saved = await api.saveExperiment({
        name: expName.trim() || `${topology.name} · ${activeJob.method}`,
        description: `Saved from job ${activeJob.id} (seed=${seed})`,
        job_id: activeJob.id,
      });
      setExpName('');
      setSaveMessage(`Experiment "${saved.name}" persisted to SQLite.`);
      await onRefreshExperiments();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save experiment');
    }
  };

  const chartHistory =
    activeJob?.result?.generation_history || activeJob?.live_history || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-100">Evolutionary Optimization Engine</h2>
          <p className="text-xs text-slate-400">
            Configure GA parameters, normalized objective weights, and hard constraints. Runs non-blocking on the backend.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {isRunning ? (
            <button
              type="button"
              onClick={handleCancel}
              className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-rose-500"
            >
              <Square className="h-3.5 w-3.5" /> Cancel Job
            </button>
          ) : (
            <button
              type="button"
              onClick={handleStart}
              className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-cyan-500 to-blue-600 px-4 py-1.5 text-xs font-semibold text-white shadow hover:opacity-95"
            >
              <Play className="h-3.5 w-3.5" /> Start Optimization
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2 text-xs text-rose-300">
          {error}
        </div>
      )}
      {saveMessage && (
        <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-2 text-xs text-emerald-300">
          {saveMessage}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="space-y-4 rounded-xl border border-navy-700/80 bg-navy-850 p-4 text-xs">
          <h3 className="flex items-center gap-2 font-semibold text-slate-200">
            <Dna className="h-4 w-4 text-cyan-400" /> Algorithm & Parameters
          </h3>

          <div className="grid grid-cols-2 gap-2.5">
            <label className="col-span-2 text-slate-400">
              Method
              <select
                value={method}
                onChange={(e) => setMethod(e.target.value as OptimizationMethod)}
                className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2.5 py-1.5 text-slate-100"
              >
                <option value="genetic_algorithm">Genetic Algorithm</option>
                <option value="greedy">Greedy Optimization</option>
                <option value="random_search">Random Search</option>
              </select>
            </label>
            <label className="text-slate-400">
              Population Size
              <input
                type="number"
                min="6"
                max="150"
                value={popSize}
                onChange={(e) => setPopSize(Number(e.target.value))}
                className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
              />
            </label>
            <label className="text-slate-400">
              Generations
              <input
                type="number"
                min="2"
                max="150"
                value={generations}
                onChange={(e) => setGenerations(Number(e.target.value))}
                className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
              />
            </label>
            <label className="text-slate-400">
              Mutation Rate
              <input
                type="number"
                step="0.05"
                min="0"
                max="1"
                value={mutationRate}
                onChange={(e) => setMutationRate(Number(e.target.value))}
                className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
              />
            </label>
            <label className="text-slate-400">
              Crossover Rate
              <input
                type="number"
                step="0.05"
                min="0"
                max="1"
                value={crossoverRate}
                onChange={(e) => setCrossoverRate(Number(e.target.value))}
                className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
              />
            </label>
            <label className="text-slate-400">
              Elite Count
              <input
                type="number"
                min="1"
                max="10"
                value={eliteCount}
                onChange={(e) => setEliteCount(Number(e.target.value))}
                className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
              />
            </label>
            <label className="text-slate-400">
              Random Seed
              <input
                type="number"
                value={seed}
                onChange={(e) => setSeed(Number(e.target.value))}
                className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
              />
            </label>
          </div>

          <div className="border-t border-navy-700/80 pt-3">
            <p className="mb-2 font-semibold text-slate-200">Objective Weights (Normalized)</p>
            {(
              [
                ['performance', 'Performance'],
                ['resilience', 'Resilience'],
                ['reliability', 'Reliability'],
                ['bandwidth_efficiency', 'Bandwidth Efficiency'],
                ['cost_efficiency', 'Cost Efficiency'],
              ] as const
            ).map(([key, label]) => (
              <div key={key} className="mb-1.5 flex items-center justify-between gap-2">
                <span className="text-slate-400">{label}</span>
                <input
                  type="number"
                  step="0.05"
                  min="0"
                  max="1"
                  value={weights[key]}
                  onChange={(e) => setWeights({ ...weights, [key]: Number(e.target.value) })}
                  className="w-20 rounded border border-navy-700 bg-navy-900 px-2 py-0.5 font-mono text-slate-100"
                />
              </div>
            ))}
          </div>

          <div className="border-t border-navy-700/80 pt-3">
            <p className="mb-2 font-semibold text-slate-200">Hard Constraints</p>
            <div className="grid grid-cols-2 gap-2">
              <label className="text-slate-400">
                Budget Multiplier
                <input
                  type="number"
                  step="0.1"
                  min="1.0"
                  max="5.0"
                  value={constraints.budget_multiplier}
                  onChange={(e) =>
                    setConstraints({ ...constraints, budget_multiplier: Number(e.target.value) })
                  }
                  className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
                />
              </label>
              <label className="text-slate-400">
                Min Delivery Ratio
                <input
                  type="number"
                  step="0.05"
                  min="0.1"
                  max="1.0"
                  value={constraints.min_delivery_ratio}
                  onChange={(e) =>
                    setConstraints({ ...constraints, min_delivery_ratio: Number(e.target.value) })
                  }
                  className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
                />
              </label>
            </div>
            <label className="mt-2 flex items-center gap-2 text-slate-300">
              <input
                type="checkbox"
                checked={constraints.require_two_edge_connected}
                onChange={(e) =>
                  setConstraints({
                    ...constraints,
                    require_two_edge_connected: e.target.checked,
                  })
                }
              />
              Require 2-edge-connected topology (zero bridges)
            </label>
            <label className="mt-1.5 flex items-center gap-2 text-slate-300">
              Routing:
              <select
                value={routingStrategy}
                onChange={(e) => setRoutingStrategy(e.target.value as RoutingStrategy)}
                className="rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
              >
                <option value="capacity_aware">capacity_aware</option>
                <option value="ecmp">ecmp</option>
                <option value="shortest_latency">shortest_latency</option>
              </select>
            </label>
          </div>
        </div>

        <div className="space-y-4 xl:col-span-2">
          {/* Job Progress Card */}
          <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div>
                <span className="font-semibold text-slate-200">Optimization Status: </span>
                <span className="font-mono text-cyan-300">
                  {activeJob ? activeJob.status.toUpperCase() : 'IDLE'}
                </span>
                {activeJob && (
                  <span className="ml-3 text-slate-400">
                    Generation {activeJob.current_generation} / {activeJob.total_generations} ·{' '}
                    {Math.round(Math.max(0, Math.min(1, activeJob.progress || 0)) * 100)}%
                  </span>
                )}
              </div>
              {activeJob?.result && (
                <span className="font-mono text-emerald-300">
                  Score: {activeJob.result.initial_score.toFixed(4)} →{' '}
                  {activeJob.result.final_score.toFixed(4)} ({activeJob.result.evaluated_candidates} evals in{' '}
                  {activeJob.result.runtime_seconds}s)
                </span>
              )}
            </div>
            <div className="mt-2.5 h-2 w-full overflow-hidden rounded-full bg-navy-950">
              <div
                className="h-full bg-gradient-to-r from-cyan-500 to-blue-500 transition-all"
                style={{ width: `${Math.round(Math.max(0, Math.min(1, activeJob?.progress || 0)) * 100)}%` }}
              />
            </div>
          </div>

          {/* Live Fitness Chart */}
          <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-4">
            <h3 className="mb-3 text-sm font-semibold text-slate-200">
              Evolutionary Fitness Progression
            </h3>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartHistory}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e2c4a" />
                  <XAxis dataKey="generation" stroke="#94a3b8" fontSize={11} />
                  <YAxis domain={[0, 1]} stroke="#94a3b8" fontSize={11} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0b1120',
                      borderColor: '#1e2c4a',
                      fontSize: '12px',
                    }}
                  />
                  <Legend />
                  <Line
                    type="monotone"
                    dataKey="best_fitness"
                    name="Best Fitness"
                    stroke="#38bdf8"
                    strokeWidth={2.5}
                    dot={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="average_fitness"
                    name="Population Avg"
                    stroke="#3b82f6"
                    strokeWidth={1.8}
                    dot={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="best_resilience_score"
                    name="Resilience Score"
                    stroke="#10b981"
                    strokeWidth={1.8}
                    dot={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Recommendations & Save Experiment */}
          {activeJob?.result && (
            <div className="space-y-4">
              <form
                onSubmit={handleSaveExperiment}
                className="flex flex-wrap items-center gap-2 rounded-xl border border-navy-700/80 bg-navy-850 p-4"
              >
                <input
                  type="text"
                  value={expName}
                  onChange={(e) => setExpName(e.target.value)}
                  placeholder="Experiment name (e.g. Campus GA Resilience Run)"
                  className="min-w-[240px] flex-1 rounded-lg border border-navy-700 bg-navy-900 px-3 py-1.5 text-xs text-slate-100"
                />
                <button
                  type="submit"
                  className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
                >
                  <BookmarkPlus className="h-3.5 w-3.5" /> Persist Experiment
                </button>
              </form>

              <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-4">
                <h3 className="mb-3 text-sm font-semibold text-slate-200">
                  Explainable Topology Recommendations ({activeJob.result.recommendations.length})
                </h3>
                {!activeJob.result.feasible ? (
                  <p className="text-xs text-amber-300">
                    No feasible recommendation. {activeJob.result.constraint_violations.join('; ')}
                  </p>
                ) : activeJob.result.recommendations.length === 0 ? (
                  <p className="text-xs text-slate-400">
                    No topology changes recommended.
                  </p>
                ) : (
                  <div className="space-y-3">
                    {activeJob.result.recommendations.map((rec, idx) => (
                      <div
                        key={idx}
                        className="rounded-lg border border-cyan-500/25 bg-navy-900/80 p-3.5 text-xs"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-mono font-semibold text-cyan-300">
                            RECOMMENDATION: {rec.title}
                          </span>
                          <span className="rounded bg-navy-800 px-2 py-0.5 font-mono text-[11px] text-slate-300">
                            Cost Delta: {rec.cost_delta >= 0 ? `+${rec.cost_delta}` : rec.cost_delta}
                          </span>
                        </div>
                        <ul className="mt-2 list-disc space-y-1 pl-4 text-slate-300">
                          {rec.reasons.map((rs, i) => (
                            <li key={i}>{rs}</li>
                          ))}
                        </ul>
                        {rec.trade_offs.length > 0 && (
                          <p className="mt-2 text-[11px] text-amber-300/90">
                            Trade-offs: {rec.trade_offs.join(' ')}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
