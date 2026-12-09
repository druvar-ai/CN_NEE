import { useState } from 'react';
import { CheckCircle2, Download, Plus, Trash2, Upload } from 'lucide-react';
import { TopologyGraph } from '../components/TopologyGraph';
import { api } from '../services/api';
import type {
  DeviceType,
  NetworkLink,
  NetworkNode,
  OperationalStatus,
  Topology,
  TopologyValidationResult,
} from '../types/network';

interface DesignerPageProps {
  topology: Topology | null;
  onRefreshTopology: (selectId?: string) => Promise<void>;
}

export function DesignerPage({ topology, onRefreshTopology }: DesignerPageProps) {
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [selectedLinkId, setSelectedLinkId] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [validation, setValidation] = useState<TopologyValidationResult | null>(null);

  // New topology modal/inline state
  const [newTopoName, setNewTopoName] = useState('');
  const [showCreateTopo, setShowCreateTopo] = useState(false);

  // Add node form
  const [nodeId, setNodeId] = useState('');
  const [nodeName, setNodeName] = useState('');
  const [deviceType, setDeviceType] = useState<DeviceType>('Router');
  const [nodeCap, setNodeCap] = useState(10000);
  const [nodeCost, setNodeCost] = useState(1500);

  // Add link form
  const [linkId, setLinkId] = useState('');
  const [linkSource, setLinkSource] = useState('');
  const [linkTarget, setLinkTarget] = useState('');
  const [linkBw, setLinkBw] = useState(1000);
  const [linkLat, setLinkLat] = useState(3.0);
  const [linkCost, setLinkCost] = useState(700);
  const [linkRel, setLinkRel] = useState(0.999);

  // Import JSON
  const [importJson, setImportJson] = useState('');
  const [showImport, setShowImport] = useState(false);

  const selectedNode: NetworkNode | undefined = topology?.nodes.find(
    (n) => n.node_id === selectedNodeId
  );
  const selectedLink: NetworkLink | undefined = topology?.links.find(
    (l) => l.link_id === selectedLinkId
  );

  // Editable selected node properties
  const [editNodeName, setEditNodeName] = useState('');
  const [editNodeType, setEditNodeType] = useState<DeviceType>('Router');
  const [editNodeCap, setEditNodeCap] = useState(10000);
  const [editNodeCost, setEditNodeCost] = useState(1500);
  const [editNodeStatus, setEditNodeStatus] = useState<OperationalStatus>('active');

  // Editable selected link properties
  const [editBw, setEditBw] = useState<number>(1000);
  const [editLat, setEditLat] = useState<number>(3);
  const [editCost, setEditCost] = useState<number>(500);
  const [editStatus, setEditStatus] = useState<OperationalStatus>('active');

  const selectNode = (nid: string) => {
    setSelectedNodeId(nid);
    setSelectedLinkId(null);
    const nd = topology?.nodes.find((n) => n.node_id === nid);
    if (nd) {
      setEditNodeName(nd.name);
      setEditNodeType(nd.device_type);
      setEditNodeCap(nd.processing_capacity_mbps);
      setEditNodeCost(nd.cost);
      setEditNodeStatus(nd.status);
    }
  };

  const selectLink = (lid: string) => {
    setSelectedLinkId(lid);
    setSelectedNodeId(null);
    const lk = topology?.links.find((l) => l.link_id === lid);
    if (lk) {
      setEditBw(lk.bandwidth_mbps);
      setEditLat(lk.latency_ms);
      setEditCost(lk.cost);
      setEditStatus(lk.status);
    }
  };

  const clearAlerts = () => {
    setErrorMsg(null);
    setStatusMsg(null);
  };

  const handleAddNode = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!topology) return;
    clearAlerts();
    try {
      const id = nodeId.trim() || `N${topology.nodes.length + 1}`;
      await api.addNode(topology.id, {
        node_id: id,
        name: nodeName.trim() || `Device ${id}`,
        device_type: deviceType,
        processing_capacity_mbps: Number(nodeCap),
        status: 'active',
        location: 'Designer',
        cost: Number(nodeCost),
        x: 120 + (topology.nodes.length % 5) * 140,
        y: 100 + Math.floor(topology.nodes.length / 5) * 120,
        metadata_json: {},
      });
      setNodeId('');
      setNodeName('');
      setStatusMsg(`Added node ${id}.`);
      await onRefreshTopology();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to add node');
    }
  };

  const handleAddLink = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!topology) return;
    clearAlerts();
    try {
      const id = linkId.trim() || `L${topology.links.length + 1}`;
      await api.addLink(topology.id, {
        link_id: id,
        source: linkSource,
        target: linkTarget,
        bandwidth_mbps: Number(linkBw),
        latency_ms: Number(linkLat),
        cost: Number(linkCost),
        reliability: Number(linkRel),
        status: 'active',
      });
      setLinkId('');
      setStatusMsg(`Added link ${id} (${linkSource}–${linkTarget}).`);
      await onRefreshTopology();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to add link');
    }
  };

  const handleConnectOnCanvas = async (src: string, dst: string) => {
    if (!topology || src === dst) return;
    clearAlerts();
    const nextId = `L_${src}_${dst}_${topology.links.length + 1}`;
    try {
      await api.addLink(topology.id, {
        link_id: nextId,
        source: src,
        target: dst,
        bandwidth_mbps: 1000,
        latency_ms: 3.0,
        cost: 700,
        reliability: 0.999,
        status: 'active',
      });
      setStatusMsg(`Connected ${src} and ${dst} via ${nextId}.`);
      await onRefreshTopology();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to connect nodes');
    }
  };

  const handleMoveNode = async (nid: string, x: number, y: number) => {
    if (!topology) return;
    try {
      await api.updateNode(topology.id, nid, { x, y });
      await onRefreshTopology();
    } catch {
      // ignore transient drag updates
    }
  };

  const handleUpdateNode = async () => {
    if (!topology || !selectedNode) return;
    clearAlerts();
    try {
      await api.updateNode(topology.id, selectedNode.node_id, {
        name: editNodeName.trim() || selectedNode.name,
        device_type: editNodeType,
        processing_capacity_mbps: Number(editNodeCap),
        cost: Number(editNodeCost),
        status: editNodeStatus,
      });
      setStatusMsg(`Updated node ${selectedNode.node_id}.`);
      await onRefreshTopology();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to update node');
    }
  };

  const handleUpdateLink = async () => {
    if (!topology || !selectedLink) return;
    clearAlerts();
    try {
      await api.updateLink(topology.id, selectedLink.link_id, {
        bandwidth_mbps: Number(editBw),
        latency_ms: Number(editLat),
        cost: Number(editCost),
        status: editStatus,
      });
      setStatusMsg(`Updated link ${selectedLink.link_id}.`);
      await onRefreshTopology();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to update link');
    }
  };

  const handleDeleteNode = async (nid: string) => {
    if (!topology) return;
    clearAlerts();
    try {
      await api.deleteNode(topology.id, nid);
      setSelectedNodeId(null);
      setStatusMsg(`Deleted node ${nid}.`);
      await onRefreshTopology();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to delete node');
    }
  };

  const handleDeleteLink = async (lid: string) => {
    if (!topology) return;
    clearAlerts();
    try {
      await api.deleteLink(topology.id, lid);
      setSelectedLinkId(null);
      setStatusMsg(`Deleted link ${lid}.`);
      await onRefreshTopology();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to delete link');
    }
  };

  const handleExport = async () => {
    if (!topology) return;
    const data = await api.exportTopology(topology.id);
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${topology.name.toLowerCase().replace(/\s+/g, '_')}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleImport = async () => {
    clearAlerts();
    try {
      const parsed = JSON.parse(importJson);
      const created = await api.importTopology(parsed);
      setShowImport(false);
      setImportJson('');
      setStatusMsg(`Imported topology "${created.name}".`);
      await onRefreshTopology(created.id);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Invalid JSON topology payload');
    }
  };

  const handleCreateBlankTopology = async (e: React.FormEvent) => {
    e.preventDefault();
    clearAlerts();
    try {
      const created = await api.createTopology({
        name: newTopoName.trim() || 'Custom Network Topology',
        description: 'User-created topology via Topology Designer',
        is_directed: false,
        is_synthetic: false,
        nodes: [
          {
            node_id: 'R1',
            name: 'Core Router 1',
            device_type: 'Router',
            processing_capacity_mbps: 10000,
            status: 'active',
            location: 'Core',
            cost: 2000,
            x: 180,
            y: 180,
          },
          {
            node_id: 'SW1',
            name: 'Access Switch 1',
            device_type: 'Switch',
            processing_capacity_mbps: 5000,
            status: 'active',
            location: 'Edge',
            cost: 1000,
            x: 420,
            y: 180,
          },
        ],
        links: [
          {
            link_id: 'L1',
            source: 'R1',
            target: 'SW1',
            bandwidth_mbps: 1000,
            latency_ms: 2.5,
            cost: 700,
            reliability: 0.999,
            status: 'active',
          },
        ],
        demands: [
          {
            demand_id: 'D1',
            source: 'R1',
            destination: 'SW1',
            bandwidth_mbps: 250,
            priority: 'medium',
            packet_size_bytes: 1500,
            volume_gb: 10,
          },
        ],
      });
      setNewTopoName('');
      setShowCreateTopo(false);
      setStatusMsg(`Created topology "${created.name}".`);
      await onRefreshTopology(created.id);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to create topology');
    }
  };

  const handleValidate = async () => {
    if (!topology) return;
    clearAlerts();
    const res = await api.validateTopology(topology.id);
    setValidation(res);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-100">Interactive Topology Designer</h2>
          <p className="text-xs text-slate-400">
            Drag devices, draw links between node handles, edit link attributes, or import/export JSON.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setShowCreateTopo((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-navy-700 bg-navy-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-cyan-500/50"
          >
            <Plus className="h-3.5 w-3.5" /> New Topology
          </button>
          <button
            type="button"
            onClick={() => setShowImport((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-navy-700 bg-navy-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-cyan-500/50"
          >
            <Upload className="h-3.5 w-3.5" /> Import JSON
          </button>
          {topology && (
            <>
              <button
                type="button"
                onClick={handleExport}
                className="inline-flex items-center gap-1.5 rounded-lg border border-navy-700 bg-navy-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-cyan-500/50"
              >
                <Download className="h-3.5 w-3.5" /> Export JSON
              </button>
              <button
                type="button"
                onClick={handleValidate}
                className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-cyan-500"
              >
                <CheckCircle2 className="h-3.5 w-3.5" /> Validate Graph
              </button>
            </>
          )}
        </div>
      </div>

      {statusMsg && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2 text-xs text-emerald-300">
          {statusMsg}
        </div>
      )}
      {errorMsg && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2 text-xs text-rose-300">
          {errorMsg}
        </div>
      )}
      {validation && (
        <div className="rounded-lg border border-cyan-500/30 bg-navy-850 px-4 py-3 text-xs text-slate-200">
          <span className="font-semibold">
            Validation: {validation.valid ? 'VALID GRAPH' : 'INVALID GRAPH'}
          </span>{' '}
          — {validation.node_count} nodes, {validation.link_count} links,{' '}
          {validation.connected_components} connected component(s).
          {validation.warnings.length > 0 && (
            <p className="mt-1 text-amber-300">Warnings: {validation.warnings.join('; ')}</p>
          )}
        </div>
      )}

      {showCreateTopo && (
        <form
          onSubmit={handleCreateBlankTopology}
          className="flex flex-wrap items-end gap-3 rounded-xl border border-navy-700 bg-navy-850 p-4"
        >
          <div className="min-w-[240px] flex-1">
            <label className="block text-xs text-slate-400">New Topology Name</label>
            <input
              type="text"
              required
              value={newTopoName}
              onChange={(e) => setNewTopoName(e.target.value)}
              placeholder="e.g., Regional Backbone v1"
              className="mt-1 w-full rounded-lg border border-navy-700 bg-navy-900 px-3 py-1.5 text-xs text-slate-100"
            />
          </div>
          <button
            type="submit"
            className="rounded-lg bg-blue-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-blue-500"
          >
            Create Topology
          </button>
        </form>
      )}

      {showImport && (
        <div className="space-y-2 rounded-xl border border-navy-700 bg-navy-850 p-4">
          <label className="block text-xs font-medium text-slate-300">
            Paste Topology JSON Payload
          </label>
          <textarea
            rows={5}
            value={importJson}
            onChange={(e) => setImportJson(e.target.value)}
            placeholder='{"name":"Imported Net","nodes":[...],"links":[...]}'
            className="w-full rounded-lg border border-navy-700 bg-navy-900 p-2.5 font-mono text-xs text-slate-100"
          />
          <button
            type="button"
            onClick={handleImport}
            className="rounded-lg bg-cyan-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-cyan-500"
          >
            Import Topology
          </button>
        </div>
      )}

      {topology && (
        <div className="grid grid-cols-1 gap-5 xl:grid-cols-3">
          <div className="xl:col-span-2">
            <TopologyGraph
              nodes={topology.nodes}
              links={topology.links}
              isDirected={topology.is_directed}
              interactive
              selectedNodeId={selectedNodeId}
              selectedLinkId={selectedLinkId}
              heightClass="h-[520px]"
              onSelectNode={selectNode}
              onSelectLink={selectLink}
              onConnectNodes={handleConnectOnCanvas}
              onNodePositionCommit={handleMoveNode}
            />
          </div>

          <div className="space-y-4">
            {/* Inspector for selected node or link */}
            {selectedNode && (
              <div className="rounded-xl border border-cyan-500/30 bg-navy-850 p-4 text-xs">
                <div className="flex items-center justify-between">
                  <h3 className="font-semibold text-cyan-300">Node: {selectedNode.node_id}</h3>
                  <button
                    type="button"
                    onClick={() => handleDeleteNode(selectedNode.node_id)}
                    className="inline-flex items-center gap-1 rounded bg-rose-500/20 px-2 py-1 text-rose-300 hover:bg-rose-500/30"
                  >
                    <Trash2 className="h-3 w-3" /> Delete
                  </button>
                </div>
                <div className="mt-3 grid grid-cols-2 gap-2">
                  <label className="col-span-2 text-slate-400">
                    Device Name
                    <input
                      type="text"
                      value={editNodeName}
                      onChange={(e) => setEditNodeName(e.target.value)}
                      className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
                    />
                  </label>
                  <label className="text-slate-400">
                    Device Type
                    <select
                      value={editNodeType}
                      onChange={(e) => setEditNodeType(e.target.value as DeviceType)}
                      className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
                    >
                      <option value="Router">Router</option>
                      <option value="Switch">Switch</option>
                      <option value="Server">Server</option>
                      <option value="Gateway">Gateway</option>
                      <option value="Host">Host</option>
                    </select>
                  </label>
                  <label className="text-slate-400">
                    Status
                    <select
                      value={editNodeStatus}
                      onChange={(e) => setEditNodeStatus(e.target.value as OperationalStatus)}
                      className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
                    >
                      <option value="active">active</option>
                      <option value="failed">failed</option>
                      <option value="maintenance">maintenance</option>
                    </select>
                  </label>
                  <label className="text-slate-400">
                    Capacity (Mbps)
                    <input
                      type="number"
                      value={editNodeCap}
                      onChange={(e) => setEditNodeCap(Number(e.target.value))}
                      className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
                    />
                  </label>
                  <label className="text-slate-400">
                    Cost
                    <input
                      type="number"
                      value={editNodeCost}
                      onChange={(e) => setEditNodeCost(Number(e.target.value))}
                      className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
                    />
                  </label>
                </div>
                <button
                  type="button"
                  onClick={handleUpdateNode}
                  className="mt-3 w-full rounded-lg bg-cyan-600 py-1.5 font-semibold text-white hover:bg-cyan-500"
                >
                  Save Node Changes
                </button>
              </div>
            )}

            {selectedLink && (
              <div className="rounded-xl border border-cyan-500/30 bg-navy-850 p-4 text-xs">
                <div className="flex items-center justify-between">
                  <h3 className="font-semibold text-cyan-300">
                    Link: {selectedLink.link_id} ({selectedLink.source}–{selectedLink.target})
                  </h3>
                  <button
                    type="button"
                    onClick={() => handleDeleteLink(selectedLink.link_id)}
                    className="inline-flex items-center gap-1 rounded bg-rose-500/20 px-2 py-1 text-rose-300 hover:bg-rose-500/30"
                  >
                    <Trash2 className="h-3 w-3" /> Delete
                  </button>
                </div>
                <div className="mt-3 grid grid-cols-2 gap-2">
                  <label className="text-slate-400">
                    Bandwidth (Mbps)
                    <input
                      type="number"
                      value={editBw}
                      onChange={(e) => setEditBw(Number(e.target.value))}
                      className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
                    />
                  </label>
                  <label className="text-slate-400">
                    Latency (ms)
                    <input
                      type="number"
                      step="0.1"
                      value={editLat}
                      onChange={(e) => setEditLat(Number(e.target.value))}
                      className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
                    />
                  </label>
                  <label className="text-slate-400">
                    Cost
                    <input
                      type="number"
                      value={editCost}
                      onChange={(e) => setEditCost(Number(e.target.value))}
                      className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
                    />
                  </label>
                  <label className="text-slate-400">
                    Status
                    <select
                      value={editStatus}
                      onChange={(e) => setEditStatus(e.target.value as OperationalStatus)}
                      className="mt-1 w-full rounded border border-navy-700 bg-navy-900 px-2 py-1 text-slate-100"
                    >
                      <option value="active">active</option>
                      <option value="failed">failed</option>
                      <option value="maintenance">maintenance</option>
                    </select>
                  </label>
                </div>
                <button
                  type="button"
                  onClick={handleUpdateLink}
                  className="mt-3 w-full rounded-lg bg-cyan-600 py-1.5 font-semibold text-white hover:bg-cyan-500"
                >
                  Save Link Changes
                </button>
              </div>
            )}

            {/* Add Node */}
            <form
              onSubmit={handleAddNode}
              className="space-y-2.5 rounded-xl border border-navy-700/80 bg-navy-850 p-4 text-xs"
            >
              <h3 className="font-semibold text-slate-200">Add Device Node</h3>
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="text"
                  placeholder="ID (e.g. R3)"
                  value={nodeId}
                  onChange={(e) => setNodeId(e.target.value)}
                  className="rounded border border-navy-700 bg-navy-900 px-2.5 py-1.5 text-slate-100"
                />
                <input
                  type="text"
                  placeholder="Device Name"
                  value={nodeName}
                  onChange={(e) => setNodeName(e.target.value)}
                  className="rounded border border-navy-700 bg-navy-900 px-2.5 py-1.5 text-slate-100"
                />
                <select
                  value={deviceType}
                  onChange={(e) => setDeviceType(e.target.value as DeviceType)}
                  className="rounded border border-navy-700 bg-navy-900 px-2.5 py-1.5 text-slate-100"
                >
                  <option value="Router">Router</option>
                  <option value="Switch">Switch</option>
                  <option value="Server">Server</option>
                  <option value="Gateway">Gateway</option>
                  <option value="Host">Host</option>
                </select>
                <input
                  type="number"
                  placeholder="Cost"
                  value={nodeCost}
                  onChange={(e) => setNodeCost(Number(e.target.value))}
                  className="rounded border border-navy-700 bg-navy-900 px-2.5 py-1.5 text-slate-100"
                />
                <input
                  type="number"
                  placeholder="Capacity Mbps"
                  value={nodeCap}
                  onChange={(e) => setNodeCap(Number(e.target.value))}
                  className="col-span-2 rounded border border-navy-700 bg-navy-900 px-2.5 py-1.5 text-slate-100"
                />
              </div>
              <button
                type="submit"
                className="w-full rounded-lg bg-blue-600 py-1.5 font-semibold text-white hover:bg-blue-500"
              >
                Add Node
              </button>
            </form>

            {/* Add Link */}
            <form
              onSubmit={handleAddLink}
              className="space-y-2.5 rounded-xl border border-navy-700/80 bg-navy-850 p-4 text-xs"
            >
              <h3 className="font-semibold text-slate-200">Add Network Link</h3>
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="text"
                  placeholder="Link ID (auto)"
                  value={linkId}
                  onChange={(e) => setLinkId(e.target.value)}
                  className="col-span-2 rounded border border-navy-700 bg-navy-900 px-2.5 py-1.5 text-slate-100"
                />
                <select
                  required
                  value={linkSource}
                  onChange={(e) => setLinkSource(e.target.value)}
                  className="rounded border border-navy-700 bg-navy-900 px-2 py-1.5 text-slate-100"
                >
                  <option value="">Source Node</option>
                  {topology.nodes.map((n) => (
                    <option key={n.node_id} value={n.node_id}>
                      {n.node_id}
                    </option>
                  ))}
                </select>
                <select
                  required
                  value={linkTarget}
                  onChange={(e) => setLinkTarget(e.target.value)}
                  className="rounded border border-navy-700 bg-navy-900 px-2 py-1.5 text-slate-100"
                >
                  <option value="">Target Node</option>
                  {topology.nodes.map((n) => (
                    <option key={n.node_id} value={n.node_id}>
                      {n.node_id}
                    </option>
                  ))}
                </select>
                <input
                  type="number"
                  placeholder="BW (Mbps)"
                  value={linkBw}
                  onChange={(e) => setLinkBw(Number(e.target.value))}
                  className="rounded border border-navy-700 bg-navy-900 px-2.5 py-1.5 text-slate-100"
                />
                <input
                  type="number"
                  step="0.1"
                  placeholder="Latency (ms)"
                  value={linkLat}
                  onChange={(e) => setLinkLat(Number(e.target.value))}
                  className="rounded border border-navy-700 bg-navy-900 px-2.5 py-1.5 text-slate-100"
                />
                <input
                  type="number"
                  placeholder="Cost"
                  value={linkCost}
                  onChange={(e) => setLinkCost(Number(e.target.value))}
                  className="rounded border border-navy-700 bg-navy-900 px-2.5 py-1.5 text-slate-100"
                />
                <input
                  type="number"
                  step="0.001"
                  max="1"
                  min="0.1"
                  placeholder="Reliability"
                  value={linkRel}
                  onChange={(e) => setLinkRel(Number(e.target.value))}
                  className="rounded border border-navy-700 bg-navy-900 px-2.5 py-1.5 text-slate-100"
                />
              </div>
              <button
                type="submit"
                className="w-full rounded-lg bg-cyan-600 py-1.5 font-semibold text-white hover:bg-cyan-500"
              >
                Add Link
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
