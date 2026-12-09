import type { LucideIcon } from 'lucide-react';

interface MetricCardProps {
  label: string;
  value: string | number;
  subtitle?: string;
  icon: LucideIcon;
  accent?: 'cyan' | 'emerald' | 'amber' | 'rose' | 'blue' | 'slate';
  delta?: string;
}

const ACCENT_MAP: Record<NonNullable<MetricCardProps['accent']>, string> = {
  cyan: 'text-cyan-400 bg-cyan-500/10 border-cyan-500/20',
  emerald: 'text-emerald-400 bg-emerald-500/10 border-emerald-500/20',
  amber: 'text-amber-400 bg-amber-500/10 border-amber-500/20',
  rose: 'text-rose-400 bg-rose-500/10 border-rose-500/20',
  blue: 'text-blue-400 bg-blue-500/10 border-blue-500/20',
  slate: 'text-slate-300 bg-slate-500/10 border-slate-500/20',
};

export function MetricCard({
  label,
  value,
  subtitle,
  icon: Icon,
  accent = 'cyan',
  delta,
}: MetricCardProps) {
  return (
    <div className="rounded-xl border border-navy-700/80 bg-navy-850/90 p-4 shadow-sm transition-colors hover:border-cyan-500/40">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-medium uppercase tracking-wider text-slate-400">{label}</p>
          <p className="mt-1.5 truncate font-mono text-2xl font-semibold text-slate-100">{value}</p>
        </div>
        <div className={`rounded-lg border p-2.5 ${ACCENT_MAP[accent]}`}>
          <Icon className="h-4 w-4" />
        </div>
      </div>
      {(subtitle || delta) && (
        <div className="mt-2.5 flex items-center justify-between gap-2 text-xs">
          <span className="truncate text-slate-400">{subtitle}</span>
          {delta && (
            <span className="shrink-0 rounded bg-navy-700/80 px-1.5 py-0.5 font-mono text-[11px] text-cyan-300">
              {delta}
            </span>
          )}
        </div>
      )}
    </div>
  );
}
