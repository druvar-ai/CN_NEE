import { useState } from 'react';
import { History, Trash2 } from 'lucide-react';
import { api } from '../services/api';
import type { Experiment } from '../types/network';

interface HistoryPageProps {
  experiments: Experiment[];
  onRefreshExperiments: () => Promise<void>;
}

export function HistoryPage({ experiments, onRefreshExperiments }: HistoryPageProps) {
  const [selectedA, setSelectedA] = useState<string>('');
  const [selectedB, setSelectedB] = useState<string>('');

  const expA = experiments.find((e) => e.id === selectedA) || experiments[0] || null;
  const expB = experiments.find((e) => e.id === selectedB) || experiments[1] || null;

  const handleDelete = async (id: string) => {
    await api.deleteExperiment(id);
    await onRefreshExperiments();
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-slate-100">Experiment History</h2>
        <p className="text-xs text-slate-400">
          Persisted SQLite experiment snapshots survive backend restarts and allow cross-run comparison.
        </p>
      </div>

      {experiments.length === 0 ? (
        <div className="rounded-xl border border-navy-700 bg-navy-850 p-8 text-center text-xs text-slate-400">
          <History className="mx-auto mb-2 h-8 w-8 text-slate-500" />
          No experiments saved yet. Complete an optimization run and click &quot;Persist Experiment&quot;.
        </div>
      ) : (
        <>
          <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-4">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-navy-700 text-slate-400">
                  <tr>
                    <th className="py-2 pr-3">Experiment</th>
                    <th className="py-2 pr-3">Topology</th>
                    <th className="py-2 pr-3">Method</th>
                    <th className="py-2 pr-3">Initial → Final Score</th>
                    <th className="py-2 pr-3">Created</th>
                    <th className="py-2">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-navy-800">
                  {experiments.map((exp) => {
                    const s = exp.summary_json as Record<string, number | undefined>;
                    return (
                      <tr key={exp.id}>
                        <td className="py-2.5 pr-3 font-medium text-slate-100">{exp.name}</td>
                        <td className="py-2.5 pr-3 text-slate-300">{exp.topology_name}</td>
                        <td className="py-2.5 pr-3 font-mono text-cyan-300">{exp.method}</td>
                        <td className="py-2.5 pr-3 font-mono">
                          {Number(s.initial_score || 0).toFixed(4)} →{' '}
                          <span className="text-emerald-300">
                            {Number(s.final_score || 0).toFixed(4)}
                          </span>
                        </td>
                        <td className="py-2.5 pr-3 text-slate-400">
                          {new Date(exp.created_at).toLocaleString()}
                        </td>
                        <td className="py-2.5">
                          <button
                            type="button"
                            onClick={() => handleDelete(exp.id)}
                            className="text-slate-400 hover:text-rose-400"
                            title="Delete experiment"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-4">
            <h3 className="mb-3 text-sm font-semibold text-slate-200">
              Compare Saved Experiments
            </h3>
            <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
              <select
                value={expA?.id || ''}
                onChange={(e) => setSelectedA(e.target.value)}
                className="rounded-lg border border-navy-700 bg-navy-900 px-3 py-1.5 text-xs text-slate-100"
              >
                {experiments.map((e) => (
                  <option key={e.id} value={e.id}>
                    Run A: {e.name}
                  </option>
                ))}
              </select>
              <select
                value={expB?.id || ''}
                onChange={(e) => setSelectedB(e.target.value)}
                className="rounded-lg border border-navy-700 bg-navy-900 px-3 py-1.5 text-xs text-slate-100"
              >
                {experiments.map((e) => (
                  <option key={e.id} value={e.id}>
                    Run B: {e.name}
                  </option>
                ))}
              </select>
            </div>

            {expA && (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-navy-700 text-slate-400">
                    <tr>
                      <th className="py-2 pr-3">Metric</th>
                      <th className="py-2 pr-3">Run A ({expA.name})</th>
                      {expB && <th className="py-2">Run B ({expB.name})</th>}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-navy-800 font-mono">
                    {expA.metrics.map((m) => {
                      const mb = expB?.metrics.find((x) => x.metric_name === m.metric_name);
                      return (
                        <tr key={m.metric_name}>
                          <td className="py-2 pr-3 font-sans text-slate-200">{m.metric_name}</td>
                          <td className="py-2 pr-3 text-cyan-300">
                            {m.optimized_value.toFixed(2)} {m.unit} (Δ {m.delta >= 0 ? '+' : ''}
                            {m.delta.toFixed(2)})
                          </td>
                          {expB && (
                            <td className="py-2 text-blue-300">
                              {mb
                                ? `${mb.optimized_value.toFixed(2)} ${mb.unit} (Δ ${mb.delta >= 0 ? '+' : ''}${mb.delta.toFixed(2)})`
                                : '—'}
                            </td>
                          )}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
