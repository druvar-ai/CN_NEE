import { useEffect, useState } from 'react';
import { MessageSquareText, Play, ShieldAlert, WifiOff } from 'lucide-react';
import { api } from '../services/api';
import type { AgentRun, NLParseResponse, NLProviderStatus } from '../types/network';

interface NaturalLanguagePanelProps {
  topologyId: string;
  activeRunId: string | null;
  onAgentRunStarted: (run: AgentRun) => void;
}

const EXAMPLES = [
  'Optimize this network for reliability',
  'Reduce congestion while keeping cost below 120% and at least 95% delivery',
  'Improve resilience against single-link failures with 80 evaluations',
  'Explain the historical evidence used by this run',
];

export function NaturalLanguagePanel({
  topologyId,
  activeRunId,
  onAgentRunStarted,
}: NaturalLanguagePanelProps) {
  const [status, setStatus] = useState<NLProviderStatus | null>(null);
  const [text, setText] = useState('');
  const [preview, setPreview] = useState<NLParseResponse | null>(null);
  const [execMessage, setExecMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getNLStatus().then(setStatus).catch(() => {});
  }, []);

  const handleParse = async (inputText?: string) => {
    const q = (inputText ?? text).trim();
    if (!q) return;
    setLoading(true);
    setError(null);
    setExecMessage(null);
    try {
      const res = await api.parseNLCommand({
        text: q,
        topology_id: topologyId,
        run_id: activeRunId,
        use_llm: false,
      });
      setPreview(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to parse command');
    } finally {
      setLoading(false);
    }
  };

  const handleConfirmExecute = async () => {
    if (!preview) return;
    setLoading(true);
    setError(null);
    setExecMessage(null);
    try {
      const res = await api.executeNLCommand({
        intent: preview.intent,
        confirmed: true,
        topology_id: topologyId,
        run_id: activeRunId,
        agent_request: preview.proposed_agent_request,
        operation_params: preview.proposed_operation || {},
      });
      if (preview.intent === 'optimize' && typeof res === 'object' && res !== null && 'id' in res && 'status' in res) {
        onAgentRunStarted(res as AgentRun);
        setExecMessage(`Launched agent run ${(res as AgentRun).id.slice(0, 8)} from natural-language request.`);
      } else {
        setExecMessage(`Executed '${preview.intent}' command successfully.`);
      }
      setPreview(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Execution failed');
    } finally {
      setLoading(false);
    }
  };

  const canConfirm =
    preview !== null &&
    !preview.security_blocked &&
    preview.intent !== 'unsupported' &&
    preview.validation_errors.length === 0 &&
    preview.missing_fields.length === 0;

  return (
    <section
      aria-label="Natural Language Command Interface"
      className="rounded-xl border border-navy-700/80 bg-navy-850 p-4 text-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 font-semibold text-slate-200">
          <MessageSquareText className="h-4 w-4 text-cyan-400" />
          Natural-Language Goal Interface
        </h3>
        <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[10px] font-medium text-emerald-300">
          <WifiOff className="h-3 w-3" />
          {status?.offline_mode === false ? `LLM: ${status.configured_provider}` : 'Offline deterministic parser'}
        </span>
      </div>

      <div className="mt-2.5 flex flex-wrap gap-2">
        <input
          type="text"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') handleParse();
          }}
          placeholder="Describe your optimization goal in plain English..."
          className="min-w-[260px] flex-1 rounded-lg border border-navy-700 bg-navy-900 px-3 py-1.5 text-slate-100 focus:border-cyan-500 focus:outline-none"
        />
        <button
          type="button"
          disabled={loading || !text.trim()}
          onClick={() => handleParse()}
          className="rounded-lg bg-navy-700 px-3.5 py-1.5 font-semibold text-cyan-200 hover:bg-navy-600 disabled:opacity-50"
        >
          Preview Command
        </button>
      </div>

      <div className="mt-2 flex flex-wrap gap-1.5">
        {EXAMPLES.map((ex) => (
          <button
            key={ex}
            type="button"
            onClick={() => {
              setText(ex);
              handleParse(ex);
            }}
            className="rounded border border-navy-700 bg-navy-900/70 px-2 py-0.5 text-[10px] text-slate-300 hover:border-cyan-500/50 hover:text-cyan-200"
          >
            {ex}
          </button>
        ))}
      </div>

      {error && (
        <div className="mt-2.5 rounded border border-rose-500/40 bg-rose-500/10 px-3 py-1.5 text-rose-300">
          {error}
        </div>
      )}
      {execMessage && (
        <div className="mt-2.5 rounded border border-emerald-500/40 bg-emerald-500/10 px-3 py-1.5 text-emerald-300">
          {execMessage}
        </div>
      )}

      {preview && (
        <div className="mt-3 space-y-2 rounded-lg border border-cyan-500/30 bg-navy-900/80 p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-mono font-semibold text-cyan-300">
              INTENT: {preview.intent.toUpperCase()} ({preview.interpretation_source})
            </span>
            {preview.security_blocked && (
              <span className="inline-flex items-center gap-1 rounded bg-rose-500/20 px-2 py-0.5 text-[10px] font-semibold text-rose-300">
                <ShieldAlert className="h-3 w-3" /> Blocked
              </span>
            )}
          </div>
          <p className="text-slate-200">{preview.summary}</p>
          {preview.validation_errors.length > 0 && (
            <p className="text-rose-300">Errors: {preview.validation_errors.join(' ')}</p>
          )}
          {preview.ambiguities.length > 0 && (
            <p className="text-amber-300">Ambiguities: {preview.ambiguities.join(' ')}</p>
          )}
          {preview.unsupported_requirements.length > 0 && (
            <p className="text-amber-300">Unsupported: {preview.unsupported_requirements.join(' ')}</p>
          )}
          {preview.warnings.length > 0 && (
            <p className="text-slate-400">Notes: {preview.warnings.join(' ')}</p>
          )}
          {Object.keys(preview.extracted_parameters).length > 0 && (
            <pre className="overflow-x-auto rounded bg-navy-950 p-2 font-mono text-[10px] text-slate-300">
              {JSON.stringify(preview.extracted_parameters, null, 2)}
            </pre>
          )}
          <div className="flex items-center gap-2 pt-1">
            {canConfirm && (
              <button
                type="button"
                disabled={loading}
                onClick={handleConfirmExecute}
                className="inline-flex items-center gap-1 rounded bg-cyan-600 px-3 py-1 font-semibold text-white hover:bg-cyan-500 disabled:opacity-50"
              >
                <Play className="h-3 w-3" /> Confirm &amp; Execute
              </button>
            )}
            <button
              type="button"
              onClick={() => setPreview(null)}
              className="rounded border border-navy-600 px-2.5 py-1 text-slate-300 hover:bg-navy-800"
            >
              Dismiss
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
