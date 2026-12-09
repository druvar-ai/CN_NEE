import { useState } from 'react';
import { Database, RefreshCw, Terminal } from 'lucide-react';
import { api } from '../services/api';
import type { HealthStatus } from '../types/network';

interface SettingsPageProps {
  health: HealthStatus | null;
  onRefreshAll: () => Promise<void>;
}

export function SettingsPage({ health, onRefreshAll }: SettingsPageProps) {
  const [seeding, setSeeding] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const handleSeedSamples = async () => {
    setSeeding(true);
    setMsg(null);
    try {
      await api.seedSamples();
      await onRefreshAll();
      setMsg('Synthetic sample topologies verified and seeded.');
    } finally {
      setSeeding(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-slate-100">System & Simulation Settings</h2>
        <p className="text-xs text-slate-400">
          Runtime environment diagnostics, database sample controls, and optional Mininet WSL2 notes.
        </p>
      </div>

      {msg && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2 text-xs text-emerald-300">
          {msg}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-5 text-xs">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-200">
            <Terminal className="h-4 w-4 text-cyan-400" /> Backend Environment
          </h3>
          <dl className="mt-3 space-y-2 font-mono">
            <div className="flex justify-between">
              <dt className="text-slate-400">Status</dt>
              <dd className="text-emerald-300">{health?.status || 'Unknown'}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-400">Platform</dt>
              <dd className="text-slate-200">{health?.platform || '—'}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-400">Python Runtime</dt>
              <dd className="text-slate-200">{health?.python_version || '—'}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-400">Simulation Mode</dt>
              <dd className="text-cyan-300">{health?.simulation_mode || '—'}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-400">Mininet Integration</dt>
              <dd className="text-amber-300">{health?.mininet_mode || 'optional_wsl2_only'}</dd>
            </div>
          </dl>
        </div>

        <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-5 text-xs">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-200">
            <Database className="h-4 w-4 text-cyan-400" /> Sample Datasets & Emulation Boundary
          </h3>
          <p className="mt-2 leading-relaxed text-slate-300">
            NEE runs natively on Windows 11 using deterministic graph-based flow simulation and M/M/1-inspired congestion delay estimation. Packet-level emulation via Mininet is optional and documented in{' '}
            <code className="text-cyan-300">docs/WINDOWS_SETUP.md</code> for WSL2/Ubuntu.
          </p>
          <button
            type="button"
            onClick={handleSeedSamples}
            disabled={seeding}
            className="mt-4 inline-flex items-center gap-1.5 rounded-lg bg-cyan-600 px-3.5 py-1.5 font-semibold text-white hover:bg-cyan-500 disabled:opacity-60"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${seeding ? 'animate-spin' : ''}`} />
            Seed / Restore Synthetic Samples
          </button>
        </div>
      </div>
    </div>
  );
}
