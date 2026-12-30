import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Download,
  History,
  Play,
  ShieldCheck,
  Square,
} from 'lucide-react';
import { HistoryEvidence } from '../components/HistoryEvidence';
import { NaturalLanguagePanel } from '../components/NaturalLanguagePanel';
import { TopologyGraph } from '../components/TopologyGraph';
import { api } from '../services/api';
import type {
  AgentAttempt,
  AgentGoalPreset,
  AgentGoalPresetInfo,
  AgentResult,
  AgentRun,
  AgentRunSummary,
  AgentStep,
  RoutingStrategy,
  Topology,
} from '../types/network';

interface CopilotPageProps {
  topology: Topology | null;
}

const TERMINAL_STATES = new Set([
  'COMPLETED',
  'NO_FEASIBLE_SOLUTION_FOUND',
  'CANCELLED',
  'FAILED',
]);

export function CopilotPage({ topology }: CopilotPageProps) {
  const [presets, setPresets] = useState<AgentGoalPresetInfo[]>([]);
  const [goalPreset, setGoalPreset] = useState<AgentGoalPreset>('balanced');
  const [budgetMultiplier, setBudgetMultiplier] = useState(1.6);
  const [minDeliveryRatio, setMinDeliveryRatio] = useState(0.95);
  const [evalBudget, setEvalBudget] = useState(120);
  const [maxAttempts, setMaxAttempts] = useState(3);
  const [seed, setSeed] = useState(42);
  const [routingStrategy, setRoutingStrategy] = useState<RoutingStrategy>('capacity_aware');
  const [useHistory, setUseHistory] = useState(true);
  const [method, setMethod] = useState<'auto' | 'greedy' | 'genetic_algorithm'>('auto');
  const [requireTwoEdge, setRequireTwoEdge] = useState(false);

  const [runs, setRuns] = useState<AgentRunSummary[]>([]);
  const [activeRun, setActiveRun] = useState<AgentRun | null>(null);
  const [steps, setSteps] = useState<AgentStep[]>([]);
  const [attempts, setAttempts] = useState<AgentAttempt[]>([]);
  const [result, setResult] = useState<AgentResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const requestId = useRef(0);
  const loadRunDetails = useCallback(async (runId: string) => {
    const id = ++requestId.current;
    try {
      const r = await api.getAgentRun(runId);
      const finished = r.status === 'COMPLETED' || r.status === 'NO_FEASIBLE_SOLUTION_FOUND';
      const [st, att, report] = await Promise.all([
        api.getAgentSteps(runId),
        api.getAgentAttempts(runId),
        finished ? api.getAgentResult(runId) : null,
      ]);
      if (id !== requestId.current) return;
      setActiveRun(r);
      setSteps(st);
      setAttempts(att);
      setResult(report);
      setError(null);
    } catch (err) {
      if (id === requestId.current) setError(err instanceof Error ? err.message : 'Run details unavailable');
    }
  }, []);

  const refreshHistory = useCallback(async () => {
    try {
      const list = await api.listAgentRuns(20, 0);
      setRuns(list);
    } catch {
      setError('Agent history unavailable. Please retry.');
    }
  }, []);

  useEffect(() => {
    api.listAgentPresets().then(setPresets).catch(() => setError('Unable to load preset defaults.'));
    refreshHistory();
  }, [refreshHistory]);

  // Poll active non-terminal run
  useEffect(() => {
    if (!activeRun || TERMINAL_STATES.has(activeRun.status)) return;
    let stopped = false;
    const poll = async () => {
      await loadRunDetails(activeRun.id);
      if (!stopped) {
        void refreshHistory();
        timer = window.setTimeout(poll, 600);
      }
    };
    let timer = window.setTimeout(poll, 600);
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, [activeRun, loadRunDetails, refreshHistory]);

  const handleStart = async () => {
    if (!topology) return;
    requestId.current++;
    setSubmitting(true);
    setError(null);
    setResult(null);
    setSteps([]);
    setAttempts([]);
    try {
      const preset = presets.find((p) => p.id === goalPreset);
      const run = await api.startAgentRun({
        topology_id: topology.id,
        goal_preset: goalPreset,
        weights: preset?.weights,
        constraints: {
          budget_multiplier: Number(budgetMultiplier),
          min_link_bandwidth_mbps: 100,
          min_delivery_ratio: Number(minDeliveryRatio),
          require_full_connectivity: true,
          require_two_edge_connected: requireTwoEdge,
        },
        routing_strategy: routingStrategy,
        evaluation_budget: Number(evalBudget),
        max_attempts: Number(maxAttempts),
        random_seed: Number(seed),
        auto_select_strategy: method === 'auto',
        preferred_method: method === 'auto' ? undefined : method,
        use_history: useHistory && method === 'auto',
      });
      setActiveRun(run);
      await refreshHistory();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start AI Optimization');
    } finally {
      setSubmitting(false);
    }
  };

  const handleCancel = async () => {
    if (!activeRun) return;
    try {
      const updated = await api.cancelAgentRun(activeRun.id);
      requestId.current++;
      if (updated.status === 'COMPLETED' || updated.status === 'NO_FEASIBLE_SOLUTION_FOUND') {
        await loadRunDetails(updated.id);
      } else {
        setActiveRun(updated);
      }
      refreshHistory();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Cancel failed');
    }
  };

  const handleDownloadJson = async () => {
    if (!activeRun) return;
    try {
      const report = await api.getAgentReportJson(activeRun.id);
      const blob = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `nee_agent_report_${activeRun.id.slice(0, 8)}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Report download failed');
    }
  };

  const isRunning = Boolean(activeRun && !TERMINAL_STATES.has(activeRun.status));

  const original = result?.original_topology;
  const { addedLinkIds, upgradedLinkIds } = useMemo(() => {
    if (!original || !result?.optimized_topology) return { addedLinkIds: [], upgradedLinkIds: [] };
    const initPairs = new Map(
      original.links.map((l) => [JSON.stringify(original.is_directed ? [l.source, l.target] : [l.source, l.target].sort()), l.bandwidth_mbps])
    );
    const added: string[] = [];
    const upgraded: string[] = [];
    for (const lk of result.optimized_topology.links) {
      const key = JSON.stringify(original.is_directed ? [lk.source, lk.target] : [lk.source, lk.target].sort());
      const oldBw = initPairs.get(key);
      if (oldBw === undefined) added.push(lk.link_id);
      else if (lk.bandwidth_mbps > oldBw) upgraded.push(lk.link_id);
    }
    return { addedLinkIds: added, upgradedLinkIds: upgraded };
  }, [original, result]);

  if (!topology) {
    return (
      <div className="rounded-xl border border-navy-700 bg-navy-850 p-6 text-xs text-slate-400">
        Select or create a network topology to launch the AI Optimization Copilot.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-xl font-bold text-slate-100">
            <Bot className="h-5 w-5 text-cyan-400" />
            AI Optimization Copilot
          </h2>
          <p className="text-xs text-slate-400">
            Single-command offline autonomous optimization: Analyze → Diagnose → Plan → Select Strategy → Optimize → Adapt → Validate → Report.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {isRunning ? (
            <button
              type="button"
              onClick={handleCancel}
              className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-4 py-2 text-xs font-semibold text-white hover:bg-rose-500"
            >
              <Square className="h-3.5 w-3.5" /> Cancel Run
            </button>
          ) : (
            <button
              type="button"
              disabled={submitting}
              onClick={handleStart}
              className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-cyan-500 to-blue-600 px-4 py-2 text-xs font-semibold text-white shadow hover:opacity-95 disabled:opacity-60"
            >
              <Play className="h-3.5 w-3.5" /> {submitting ? 'Starting...' : 'Run AI Optimization'}
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2 text-xs text-rose-300">
          {error}
        </div>
      )}

      <NaturalLanguagePanel
        topologyId={topology.id}
        activeRunId={activeRun?.id ?? null}
        onAgentRunStarted={(run) => {
          setActiveRun(run);
          setSteps([]);
          setAttempts([]);
          setResult(null);
          refreshHistory();
        }}
      />

      {/* Config + Preview */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="space-y-3 rounded-xl border border-navy-700/80 bg-navy-850 p-4 text-xs">
          <h3 className="font-semibold text-slate-200">Goal & Constraints</h3>
          <p className="text-[11px] text-slate-400">
            Target: <span className="font-semibold text-slate-200">{topology.name}</span> ({topology.nodes.length}N / {topology.links.length}L)
          </p>

          <label className="block text-slate-400">
            Goal Preset
            <select
              value={goalPreset}
              onChange={(e) => {
                const next = e.target.value as AgentGoalPreset;
                setGoalPreset(next);
                const info = presets.find((p) => p.id === next);
                if (info) {
                  setBudgetMultiplier(info.default_budget_multiplier);
                  setMinDeliveryRatio(info.default_min_delivery_ratio);
                }
              }}
              className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2.5 py-1.5 text-slate-100"
            >
              {(presets.length > 0
                ? presets
                : [
                    { id: 'balanced', label: 'Balanced Optimization' },
                    { id: 'performance', label: 'Performance Optimization' },
                    { id: 'resilience', label: 'Maximum Resilience' },
                    { id: 'reliability', label: 'Reliability Improvement' },
                    { id: 'cost_efficient', label: 'Cost-Efficient Optimization' },
                    { id: 'congestion_reduction', label: 'Congestion Reduction' },
                    { id: 'custom', label: 'Custom Objectives' },
                  ]
              ).map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
            </select>
          </label>

          <div className="grid grid-cols-2 gap-2.5">
            <label className="text-slate-400">
              Budget Multiplier
              <input
                type="number"
                step="0.05"
                min="1.0"
                max="5.0"
                value={budgetMultiplier}
                onChange={(e) => setBudgetMultiplier(Number(e.target.value))}
                className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
              />
            </label>
            <label className="text-slate-400">
              Min Delivery
              <input
                type="number"
                step="0.05"
                min="0.1"
                max="1.0"
                value={minDeliveryRatio}
                onChange={(e) => setMinDeliveryRatio(Number(e.target.value))}
                className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
              />
            </label>
            <label className="text-slate-400">
              Eval Budget
              <input
                type="number"
                min="30"
                max="2000"
                value={evalBudget}
                onChange={(e) => setEvalBudget(Number(e.target.value))}
                className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
              />
            </label>
            <label className="text-slate-400">
              Max Attempts
              <input
                type="number"
                min="1"
                max="5"
                value={maxAttempts}
                onChange={(e) => setMaxAttempts(Number(e.target.value))}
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
            <label className="text-slate-400">
              Routing
              <select
                value={routingStrategy}
                onChange={(e) => setRoutingStrategy(e.target.value as RoutingStrategy)}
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
              checked={requireTwoEdge}
              onChange={(e) => setRequireTwoEdge(e.target.checked)}
            />
            Require 2-edge-connected topology
          </label>
          <div className="space-y-2 border-t border-navy-700 pt-3">
            <label className="block text-slate-400">
              Search method
              <select
                value={method}
                onChange={(event) => setMethod(event.target.value as typeof method)}
                className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1.5 text-slate-100"
              >
                <option value="auto">Automatic</option>
                <option value="greedy">Greedy (locked)</option>
                <option value="genetic_algorithm">Genetic algorithm (locked)</option>
              </select>
            </label>
            <label className="flex items-center gap-2 text-slate-200">
              <input type="checkbox" checked={method === 'auto' && useHistory} disabled={method !== 'auto'}
                onChange={(event) => setUseHistory(event.target.checked)} />
              Use local experiment history
            </label>
            <p className="leading-relaxed text-slate-400">
              {method !== 'auto'
                ? 'This method stays fixed. Run both methods with matching settings and seeds to collect paired evidence.'
                : useHistory
                  ? 'Use comparable validated runs to guide the opening method and retry budget.'
                  : 'Use the original planning rules. This run will still be saved locally.'}
            </p>
          </div>
        </div>

        <div className="xl:col-span-2">
          <TopologyGraph
            nodes={topology.nodes}
            links={topology.links}
            isDirected={topology.is_directed}
            heightClass="h-[300px]"
          />
        </div>
      </div>

      {/* Live Execution Status */}
      {activeRun && (
        <div className="space-y-4">
          <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-4 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-3">
                <span className="font-semibold text-slate-200">Status:</span>
                <span
                  className={`rounded-full px-2.5 py-0.5 font-mono text-[11px] font-semibold ${
                    activeRun.status === 'COMPLETED'
                      ? 'bg-emerald-500/20 text-emerald-300'
                      : activeRun.status === 'NO_FEASIBLE_SOLUTION_FOUND'
                        ? 'bg-amber-500/20 text-amber-300'
                        : activeRun.status === 'FAILED' || activeRun.status === 'CANCELLED'
                          ? 'bg-rose-500/20 text-rose-300'
                          : 'bg-cyan-500/20 text-cyan-300'
                  }`}
                >
                  {activeRun.outcome === 'timed_out' ? 'TIMED OUT' : activeRun.status}
                </span>
                <span className="text-slate-400">
                  Attempt {activeRun.current_attempt}/{activeRun.max_attempts}
                </span>
                <span className="text-slate-400">
                  Strategy: <span className="font-mono text-slate-200">{activeRun.active_strategy || 'auto'}</span>
                </span>
                <span className="text-slate-400">
                  Evals: <span className="font-mono text-slate-200">{activeRun.evals_used}/{activeRun.eval_budget_total}</span>
                </span>
              </div>
              {activeRun.best_feasible_fitness !== null && (
                <span className="font-mono text-emerald-300">
                  Best Feasible: {activeRun.best_feasible_fitness.toFixed(4)}
                </span>
              )}
            </div>
            <div className="mt-2.5 h-2 w-full overflow-hidden rounded-full bg-navy-950">
              <div
                className="h-full bg-gradient-to-r from-cyan-500 to-blue-500 transition-all"
                style={{ width: `${Math.round(Math.max(0, Math.min(1, activeRun.progress)) * 100)}%` }}
              />
            </div>
            {activeRun.termination_reason && (
              <p className="mt-2 text-slate-300">{activeRun.termination_reason}</p>
            )}
          </div>

          {activeRun.plan?.history && (
            <HistoryEvidence history={activeRun.plan.history} allocations={activeRun.plan.attempt_allocations} />
          )}

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {/* Diagnosis */}
            <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-4 text-xs">
              <h3 className="mb-2 font-semibold text-slate-200">
                Network Diagnosis ({activeRun.diagnosis.length})
              </h3>
              <div className="max-h-56 space-y-2 overflow-y-auto pr-1">
                {activeRun.diagnosis.map((d) => (
                  <div key={d.finding_id} className="rounded border border-navy-700 bg-navy-900/70 p-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[11px] font-semibold text-cyan-300">
                        {d.finding_id} · {d.category}
                      </span>
                      <span className="rounded bg-navy-800 px-1.5 py-0.5 text-[10px] uppercase text-slate-300">
                        {d.severity}
                      </span>
                    </div>
                    <p className="mt-1 text-slate-300">{d.explanation}</p>
                  </div>
                ))}
              </div>
            </div>

            {/* Live Decision Events */}
            <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-4 text-xs">
              <h3 className="mb-2 font-semibold text-slate-200">
                Auditable Decision Trace ({steps.length})
              </h3>
              <div className="max-h-56 space-y-2 overflow-y-auto pr-1">
                {steps.map((s) => (
                  <div key={s.sequence} className="rounded border border-navy-700 bg-navy-900/70 p-2">
                    <div className="flex items-center justify-between text-[10px] text-slate-400">
                      <span className="font-mono text-cyan-300">#{s.sequence} {s.stage}</span>
                      <span>{s.outcome}</span>
                    </div>
                    <p className="mt-1 text-slate-200">{s.decision}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Attempts Table */}
          {attempts.length > 0 && (
            <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-4 text-xs">
              <h3 className="mb-2 font-semibold text-slate-200">Optimization Attempts</h3>
              <div className="overflow-x-auto">
                <table className="w-full text-left font-mono text-xs">
                  <thead className="border-b border-navy-700 text-slate-400 font-sans">
                    <tr>
                      <th className="py-2 pr-3">#</th>
                      <th className="py-2 pr-3">Method</th>
                      <th className="py-2 pr-3">Seed</th>
                      <th className="py-2 pr-3">Evals</th>
                      <th className="py-2 pr-3">Initial</th>
                      <th className="py-2 pr-3">Final</th>
                      <th className="py-2 pr-3">Feasible</th>
                      <th className="py-2">Decision</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-navy-800">
                    {attempts.map((a) => (
                      <tr key={a.attempt_number}>
                        <td className="py-1.5 pr-3">{a.attempt_number}</td>
                        <td className="py-1.5 pr-3 text-cyan-300">{a.method}</td>
                        <td className="py-1.5 pr-3">{a.seed}</td>
                        <td className="py-1.5 pr-3">{a.evals_used}/{a.evals_allocated}</td>
                        <td className="py-1.5 pr-3">{a.initial_fitness.toFixed(4)}</td>
                        <td className="py-1.5 pr-3">{a.final_fitness.toFixed(4)}</td>
                        <td className="py-1.5 pr-3">{a.feasible ? 'Yes' : 'No'}</td>
                        <td className="py-1.5 font-sans text-slate-300">{a.adaptive_decision}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Final Result Dashboard */}
          {result && (
            <div className="space-y-4 rounded-xl border border-cyan-500/30 bg-navy-850 p-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                  {result.recommended_feasible ? (
                    <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                  ) : (
                    <AlertTriangle className="h-4 w-4 text-amber-400" />
                  )}
                  {result.recommended_feasible
                    ? 'Validated Feasible Recommendation'
                    : 'No Feasible Solution Found Within Hard Constraints'}
                </h3>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={handleDownloadJson}
                    className="inline-flex items-center gap-1 rounded border border-navy-600 bg-navy-900 px-2.5 py-1 text-slate-200 hover:border-cyan-500"
                  >
                    <Download className="h-3.5 w-3.5" /> JSON Report
                  </button>
                  <a
                    href={api.getAgentReportMarkdownUrl(activeRun.id)}
                    download={`nee_agent_report_${activeRun.id.slice(0, 8)}.md`}
                    className="inline-flex items-center gap-1 rounded border border-navy-600 bg-navy-900 px-2.5 py-1 text-slate-200 hover:border-cyan-500"
                  >
                    <Download className="h-3.5 w-3.5" /> Markdown Report
                  </a>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-3 rounded border border-navy-700 bg-navy-900/70 px-3 py-2 text-[11px] text-slate-300">
                <ShieldCheck className={`h-4 w-4 ${result.validation.passed ? 'text-emerald-400' : 'text-amber-400'}`} />
                <span>Structure Valid: {String(result.validation.structure_valid)}</span>
                <span>Cost OK: {String(result.validation.cost_within_budget)}</span>
                <span>Delivery OK: {String(result.validation.delivery_meets_minimum)}</span>
                <span>Connectivity OK: {String(result.validation.connectivity_satisfied)}</span>
                <span>Snapshot Unchanged: {String(result.validation.original_snapshot_unchanged)}</span>
              </div>

              {result.optimized_topology && !original && <p>Original snapshot unavailable.</p>}
              {result.optimized_topology && original && (
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <div>
                    <p className="mb-1 font-semibold text-slate-400">
                      Original network {original.name} ({result.initial_score.toFixed(4)})
                    </p>
                    <TopologyGraph
                      nodes={original.nodes}
                      links={original.links}
                      isDirected={original.is_directed}
                      heightClass="h-[280px]"
                    />
                  </div>
                  <div>
                    <p className="mb-1 font-semibold text-cyan-300">
                      Recommended ({result.final_score.toFixed(4)})
                    </p>
                    <TopologyGraph
                      nodes={result.optimized_topology.nodes}
                      links={result.optimized_topology.links}
                      isDirected={result.optimized_topology.is_directed}
                      recommendedLinkIds={addedLinkIds}
                      upgradedLinkIds={upgradedLinkIds}
                      heightClass="h-[280px]"
                    />
                  </div>
                </div>
              )}

              {result.best_infeasible && (
                <div className="rounded border border-amber-500/40 bg-amber-500/10 p-3 text-amber-200">
                  Best observed candidate was <strong>INFEASIBLE</strong> (fitness {result.best_infeasible.fitness.toFixed(4)}) and is NOT recommended. Violations: {result.best_infeasible.violations.join('; ')}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Agent Run History */}
      <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-4 text-xs">
        <h3 className="mb-2 flex items-center gap-2 font-semibold text-slate-200">
          <History className="h-4 w-4 text-cyan-400" /> Agent Run History ({runs.length})
        </h3>
        {runs.length === 0 ? (
          <p className="text-slate-400">No agent runs recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-navy-700 text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Topology</th>
                  <th className="py-2 pr-3">Goal</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Evals</th>
                  <th className="py-2 pr-3">Best Feasible</th>
                  <th className="py-2">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-navy-800">
                {runs.map((r) => (
                  <tr key={r.id}>
                    <td className="py-1.5 pr-3 text-slate-200">{r.topology_name}</td>
                    <td className="py-1.5 pr-3 text-slate-400">{r.goal_preset}</td>
                    <td className="py-1.5 pr-3 font-mono text-cyan-300">{r.status}</td>
                    <td className="py-1.5 pr-3 font-mono">{r.evals_used}/{r.eval_budget_total}</td>
                    <td className="py-1.5 pr-3 font-mono">
                      {r.best_feasible_fitness !== null ? r.best_feasible_fitness.toFixed(4) : '—'}
                    </td>
                    <td className="py-1.5">
                      <button
                        type="button"
                        disabled={submitting}
                        onClick={() => {
                          setActiveRun(null);
                          setResult(null);
                          void loadRunDetails(r.id);
                        }}
                        className="rounded border border-navy-600 px-2 py-0.5 text-cyan-300 hover:border-cyan-500"
                      >
                        Open
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
