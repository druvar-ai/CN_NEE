import { useState } from 'react';
import { Activity, Play, Plus, Trash2 } from 'lucide-react';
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
  RoutingStrategy,
  SimulationResult,
  Topology,
  TrafficPriority,
} from '../types/network';

interface SimulationPageProps {
  topology: Topology | null;
  simulation: SimulationResult | null;
  onSimulationComplete: (res: SimulationResult) => void;
  onRefreshTopology: () => Promise<void>;
}

export function SimulationPage({
  topology,
  simulation,
  onSimulationComplete,
  onRefreshTopology,
}: SimulationPageProps) {
  const [strategy, setStrategy] = useState<RoutingStrategy>('capacity_aware');
  const [trafficScale, setTrafficScale] = useState(1.0);
  const [seed, setSeed] = useState(42);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // New demand form
  const [src, setSrc] = useState('');
  const [dst, setDst] = useState('');
  const [bw, setBw] = useState(250);
  const [priority, setPriority] = useState<TrafficPriority>('medium');

  if (!topology) return null;

  const handleRun = async () => {
    setRunning(true);
    setError(null);
    try {
      const res = await api.runSimulation(topology.id, {
        routing_strategy: strategy,
        random_seed: Number(seed),
        traffic_scale: Number(trafficScale),
      });
      onSimulationComplete(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Simulation failed');
    } finally {
      setRunning(false);
    }
  };

  const handleAddDemand = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const did = `D_${Date.now().toString().slice(-4)}`;
      await api.addDemand(topology.id, {
        demand_id: did,
        source: src,
        destination: dst,
        bandwidth_mbps: Number(bw),
        priority,
        packet_size_bytes: 1500,
        volume_gb: 20,
      });
      await onRefreshTopology();
      await handleRun();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add traffic demand');
    }
  };

  const handleDeleteDemand = async (did: string) => {
    setError(null);
    try {
      await api.deleteDemand(topology.id, did);
      await onRefreshTopology();
      await handleRun();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to remove demand');
    }
  };

  const chartData =
    simulation?.link_results.map((l) => ({
      link: l.link_id,
      utilizationPct: Number((l.utilization * 100).toFixed(1)),
      baseLatency: l.base_latency_ms,
      congestionDelay: l.estimated_congestion_delay_ms,
    })) || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-100">Traffic Flow Simulation</h2>
          <p className="text-xs text-slate-400">
            Deterministic capacity-enforced routing with separated base latency and estimated queuing delay.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Routing Strategy"
            value={strategy}
            onChange={(e) => setStrategy(e.target.value as RoutingStrategy)}
            className="rounded-lg border border-navy-700 bg-navy-850 px-3 py-1.5 text-xs text-slate-100"
          >
            <option value="capacity_aware">Capacity-Aware Routing</option>
            <option value="ecmp">ECMP Multi-Path</option>
            <option value="shortest_latency">Shortest Latency</option>
          </select>
          <label className="flex items-center gap-1.5 rounded-lg border border-navy-700 bg-navy-850 px-2.5 py-1 text-xs text-slate-300">
            Scale
            <input
              type="number"
              step="0.1"
              min="0.1"
              max="10"
              value={trafficScale}
              onChange={(e) => setTrafficScale(Number(e.target.value))}
              className="w-14 bg-transparent font-mono text-slate-100 focus:outline-none"
            />
          </label>
          <label className="flex items-center gap-1.5 rounded-lg border border-navy-700 bg-navy-850 px-2.5 py-1 text-xs text-slate-300">
            Seed
            <input
              type="number"
              value={seed}
              onChange={(e) => setSeed(Number(e.target.value))}
              className="w-14 bg-transparent font-mono text-slate-100 focus:outline-none"
            />
          </label>
          <button
            type="button"
            onClick={handleRun}
            disabled={running}
            className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-cyan-500 disabled:opacity-60"
          >
            <Play className="h-3.5 w-3.5" /> {running ? 'Simulating...' : 'Run Simulation'}
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2 text-xs text-rose-300">
          {error}
        </div>
      )}

      {simulation && (
        <div className="rounded-lg border border-navy-700/80 bg-navy-900/70 px-4 py-2 text-[11px] text-slate-400">
          <span className="font-semibold text-cyan-300">Simulation Assumption:</span>{' '}
          {simulation.model_disclaimer}
        </div>
      )}

      {simulation && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <div className="rounded-xl border border-navy-700 bg-navy-850 p-3">
            <p className="text-[11px] text-slate-400">Delivered Traffic</p>
            <p className="mt-1 font-mono text-lg font-bold text-emerald-300">
              {(simulation.delivery_ratio * 100).toFixed(1)}%
            </p>
            <p className="text-[11px] text-slate-400">
              {simulation.total_delivered_mbps.toFixed(0)} / {simulation.total_requested_mbps.toFixed(0)} Mbps
            </p>
          </div>
          <div className="rounded-xl border border-navy-700 bg-navy-850 p-3">
            <p className="text-[11px] text-slate-400">Unmet Demand</p>
            <p className="mt-1 font-mono text-lg font-bold text-rose-300">
              {simulation.total_unmet_mbps.toFixed(1)} Mbps
            </p>
          </div>
          <div className="rounded-xl border border-navy-700 bg-navy-850 p-3">
            <p className="text-[11px] text-slate-400">Base Latency</p>
            <p className="mt-1 font-mono text-lg font-bold text-slate-100">
              {simulation.average_base_latency_ms != null
                ? `${simulation.average_base_latency_ms.toFixed(2)} ms`
                : '—'}
            </p>
          </div>
          <div className="rounded-xl border border-navy-700 bg-navy-850 p-3">
            <p className="text-[11px] text-slate-400">Est. Congestion Delay</p>
            <p className="mt-1 font-mono text-lg font-bold text-amber-300">
              {simulation.average_congestion_delay_ms != null
                ? `${simulation.average_congestion_delay_ms.toFixed(2)} ms`
                : '—'}
            </p>
          </div>
          <div className="rounded-xl border border-navy-700 bg-navy-850 p-3">
            <p className="text-[11px] text-slate-400">Max Link Util</p>
            <p className="mt-1 font-mono text-lg font-bold text-cyan-300">
              {(simulation.max_link_utilization * 100).toFixed(1)}%
            </p>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <TopologyGraph
            nodes={topology.nodes}
            links={topology.links}
            isDirected={topology.is_directed}
            linkUtilizations={simulation?.link_results || []}
            heightClass="h-[390px]"
          />
        </div>

        <div className="space-y-4">
          <form
            onSubmit={handleAddDemand}
            className="space-y-2.5 rounded-xl border border-navy-700/80 bg-navy-850 p-4 text-xs"
          >
            <h3 className="flex items-center gap-1.5 font-semibold text-slate-200">
              <Plus className="h-3.5 w-3.5 text-cyan-400" /> Add Traffic Demand
            </h3>
            <div className="grid grid-cols-2 gap-2">
              <select
                required
                value={src}
                onChange={(e) => setSrc(e.target.value)}
                className="rounded border border-navy-700 bg-navy-900 px-2 py-1.5 text-slate-100"
              >
                <option value="">Source</option>
                {topology.nodes.map((n) => (
                  <option key={n.node_id} value={n.node_id}>
                    {n.node_id}
                  </option>
                ))}
              </select>
              <select
                required
                value={dst}
                onChange={(e) => setDst(e.target.value)}
                className="rounded border border-navy-700 bg-navy-900 px-2 py-1.5 text-slate-100"
              >
                <option value="">Destination</option>
                {topology.nodes.map((n) => (
                  <option key={n.node_id} value={n.node_id}>
                    {n.node_id}
                  </option>
                ))}
              </select>
              <input
                type="number"
                min="1"
                value={bw}
                onChange={(e) => setBw(Number(e.target.value))}
                placeholder="Mbps"
                className="rounded border border-navy-700 bg-navy-900 px-2.5 py-1.5 text-slate-100"
              />
              <select
                value={priority}
                onChange={(e) => setPriority(e.target.value as TrafficPriority)}
                className="rounded border border-navy-700 bg-navy-900 px-2 py-1.5 text-slate-100"
              >
                <option value="high">high</option>
                <option value="medium">medium</option>
                <option value="low">low</option>
              </select>
            </div>
            <button
              type="submit"
              className="w-full rounded-lg bg-blue-600 py-1.5 font-semibold text-white hover:bg-blue-500"
            >
              Add Demand & Simulate
            </button>
          </form>

          <div className="max-h-[225px] overflow-y-auto rounded-xl border border-navy-700/80 bg-navy-850 p-4 text-xs">
            <h3 className="mb-2 font-semibold text-slate-200">Configured Demands</h3>
            <div className="space-y-1.5">
              {topology.demands.map((d) => (
                <div
                  key={d.demand_id}
                  className="flex items-center justify-between rounded bg-navy-900/80 px-2.5 py-1.5"
                >
                  <span className="font-mono text-slate-200">
                    {d.source} → {d.destination} ({d.bandwidth_mbps}M · {d.priority})
                  </span>
                  <button
                    type="button"
                    onClick={() => handleDeleteDemand(d.demand_id)}
                    className="text-slate-400 hover:text-rose-400"
                    title="Delete demand"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {simulation && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-4">
            <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-200">
              <Activity className="h-4 w-4 text-cyan-400" />
              Link Utilization (%) & Congestion Breakdown
            </h3>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e2c4a" />
                  <XAxis dataKey="link" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0b1120',
                      borderColor: '#1e2c4a',
                      fontSize: '12px',
                    }}
                  />
                  <Legend />
                  <Bar dataKey="utilizationPct" name="Utilization %" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-4">
            <h3 className="mb-3 text-sm font-semibold text-slate-200">Flow Delivery Results</h3>
            <div className="max-h-64 overflow-y-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-navy-700 text-slate-400">
                  <tr>
                    <th className="py-2 pr-2">Flow</th>
                    <th className="py-2 pr-2">Req/Del (Mbps)</th>
                    <th className="py-2 pr-2">Est. Latency</th>
                    <th className="py-2">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-navy-800 font-mono">
                  {simulation.flow_results.map((fr) => (
                    <tr key={fr.demand_id}>
                      <td className="py-2 pr-2 text-slate-200">
                        {fr.source}→{fr.destination}
                      </td>
                      <td className="py-2 pr-2">
                        {fr.delivered_mbps.toFixed(0)}/{fr.requested_mbps.toFixed(0)}
                      </td>
                      <td className="py-2 pr-2 text-cyan-300">
                        {fr.estimated_end_to_end_latency_ms != null
                          ? `${fr.estimated_end_to_end_latency_ms.toFixed(2)} ms`
                          : '—'}
                      </td>
                      <td className="py-2 font-sans">
                        <span
                          className={`rounded px-1.5 py-0.5 text-[10px] ${
                            fr.status === 'served'
                              ? 'bg-emerald-500/20 text-emerald-300'
                              : fr.status === 'partial'
                                ? 'bg-amber-500/20 text-amber-300'
                                : 'bg-rose-500/20 text-rose-300'
                          }`}
                        >
                          {fr.status}
                        </span>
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
