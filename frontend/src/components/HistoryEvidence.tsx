import type { HistoricalDecision } from '../types/network';

const names: Record<string, string> = {
  genetic_algorithm: 'Genetic algorithm',
  greedy: 'Greedy',
  random_search: 'Random search',
};
const modes = { disabled: 'History off', fallback: 'Default plan', adapted: 'History applied', manual: 'Method locked' };

export function HistoryEvidence({ history, allocations }: {
  history: HistoricalDecision;
  allocations: number[];
}) {
  const changed = history.heuristic_method !== history.selected_method;
  return (
    <section aria-label="Local experiment evidence" className="rounded-xl border border-navy-700 bg-navy-850 p-4 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold text-slate-100">Local experiment evidence</h3>
        <span className="rounded border border-cyan-500/30 px-2 py-1 text-cyan-200">{modes[history.mode]}</span>
      </div>
      <dl className="my-3 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div>
          <dt className="text-slate-400">Opening method</dt>
          <dd className="mt-1 text-slate-100">
            {changed && <span className="text-slate-400">{names[history.heuristic_method]} → </span>}
            {names[history.selected_method]}
          </dd>
        </div>
        <div>
          <dt className="text-slate-400">Calls by attempt</dt>
          <dd className="mt-1 font-mono text-slate-100">
            {history.budget_shift !== 0 && <span className="text-slate-400">{history.default_allocations.join('/')} → </span>}
            {allocations.join('/')}
          </dd>
        </div>
        <div>
          <dt className="text-slate-400">Method evidence</dt>
          <dd className="mt-1 text-slate-100">{history.pair_count} pairs · {history.confidence}</dd>
        </div>
        <div>
          <dt className="text-slate-400">Useful retries</dt>
          <dd className="mt-1 text-slate-100">
            {history.retry_samples ? `${history.useful_retries} of ${history.retry_samples} runs` : 'No comparable retries'}
          </dd>
        </div>
      </dl>
      <p className="leading-relaxed text-slate-300">{history.explanation}</p>
      {history.cases.length > 0 && (
        <details className="mt-3 border-t border-navy-700 pt-3">
          <summary className="cursor-pointer text-cyan-300">Inspect {history.cases.length} comparable runs</summary>
          <p className="mt-2 text-slate-400">Gain compares validated final fitness with the original baseline. Automatic runs can switch methods.</p>
          <div className="overflow-x-auto">
            <table className="mt-2 w-full whitespace-nowrap text-left">
              <thead className="text-slate-400">
                <tr>{['Run ID', 'Seed', 'Opening method', 'Similarity', 'Calls', 'First allocation', 'Fitness gain'].map(h => <th key={h} className="py-2 pr-4">{h}</th>)}</tr>
              </thead>
              <tbody className="divide-y divide-navy-800 text-slate-200">
                {history.cases.map(c => (
                  <tr key={c.run_id}>
                    <td className="py-2 pr-4 font-mono" title={c.run_id}>{c.run_id.slice(0, 8)}</td>
                    <td className="pr-4">{c.seed}</td>
                    <td className="pr-4">{names[c.method]}{c.locked && ' (locked)'}</td>
                    <td className="pr-4">{(c.similarity * 100).toFixed(1)}%</td>
                    <td className="pr-4">{c.evaluations}</td>
                    <td className="pr-4">{history.default_allocations[0] + c.budget_shift}</td>
                    <td>{c.feasible && c.gain !== null ? c.gain.toFixed(4) : 'Infeasible'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-2 break-all font-mono text-slate-400">{history.policy_version} · {history.evidence_digest}</p>
        </details>
      )}
    </section>
  );
}
