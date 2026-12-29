import {
  Activity,
  Bot,
  Cpu,
  Dna,
  GitCompare,
  History,
  LayoutDashboard,
  Network,
  Settings,
  ShieldAlert,
  Share2,
} from 'lucide-react';
import type { NavPage, TopologySummary } from '../types/network';

interface SidebarProps {
  activePage: NavPage;
  onNavigate: (page: NavPage) => void;
  topologies: TopologySummary[];
  selectedTopologyId: string | null;
  onSelectTopology: (id: string) => void;
  backendHealthy: boolean | null;
}

const NAV_ITEMS: { id: NavPage; label: string; icon: typeof LayoutDashboard }[] = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'copilot', label: 'AI Optimization Copilot', icon: Bot },
  { id: 'designer', label: 'Topology Designer', icon: Share2 },
  { id: 'analysis', label: 'Network Analysis', icon: Network },
  { id: 'simulation', label: 'Traffic Simulation', icon: Activity },
  { id: 'failures', label: 'Failure Laboratory', icon: ShieldAlert },
  { id: 'evolution', label: 'Evolution Engine', icon: Dna },
  { id: 'comparison', label: 'Optimization Comparison', icon: GitCompare },
  { id: 'history', label: 'Experiment History', icon: History },
  { id: 'settings', label: 'Settings', icon: Settings },
];

export function Sidebar({
  activePage,
  onNavigate,
  topologies,
  selectedTopologyId,
  onSelectTopology,
  backendHealthy,
}: SidebarProps) {
  return (
    <aside className="flex w-64 shrink-0 flex-col border-r border-navy-700/80 bg-navy-900/95">
      <div className="border-b border-navy-700/80 px-4 py-4">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-cyan-500/30 bg-gradient-to-br from-cyan-500/20 to-blue-600/20 text-cyan-400">
            <Cpu className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-sm font-bold tracking-wide text-slate-100">NETWORK EVOLUTION</h1>
            <p className="text-[11px] font-medium text-cyan-400/90">ENGINE · v1.0</p>
          </div>
        </div>

        <div className="mt-4">
          <label
            htmlFor="active-topology-select"
            className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400"
          >
            Active Topology
          </label>
          <select
            id="active-topology-select"
            value={selectedTopologyId || ''}
            onChange={(e) => onSelectTopology(e.target.value)}
            className="mt-1.5 w-full rounded-lg border border-navy-700 bg-navy-850 px-2.5 py-2 text-xs text-slate-100 focus:border-cyan-500 focus:outline-none"
          >
            {topologies.length === 0 && <option value="">No topologies loaded</option>}
            {topologies.map((t) => (
              <option key={t.id} value={t.id}>
                {t.name} ({t.node_count}N/{t.link_count}L)
              </option>
            ))}
          </select>
        </div>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-3" aria-label="Main Navigation">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activePage === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onNavigate(item.id)}
              className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-xs font-medium transition-colors ${
                active
                  ? 'border border-cyan-500/30 bg-gradient-to-r from-cyan-500/15 to-blue-500/10 text-cyan-300'
                  : 'border border-transparent text-slate-300 hover:bg-navy-800/80 hover:text-slate-100'
              }`}
            >
              <Icon className={`h-4 w-4 shrink-0 ${active ? 'text-cyan-400' : 'text-slate-400'}`} />
              <span className="truncate">{item.label}</span>
            </button>
          );
        })}
      </nav>

      <div className="border-t border-navy-700/80 px-4 py-3 text-xs">
        <div className="flex items-center justify-between">
          <span className="text-slate-400">Backend API</span>
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-medium ${
              backendHealthy === true
                ? 'bg-emerald-500/15 text-emerald-300'
                : backendHealthy === false
                  ? 'bg-rose-500/15 text-rose-300'
                  : 'bg-slate-700/50 text-slate-300'
            }`}
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                backendHealthy === true
                  ? 'bg-emerald-400'
                  : backendHealthy === false
                    ? 'bg-rose-400'
                    : 'bg-slate-400'
              }`}
            />
            {backendHealthy === true ? 'Connected' : backendHealthy === false ? 'Offline' : 'Checking'}
          </span>
        </div>
      </div>
    </aside>
  );
}
