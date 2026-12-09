import { useMemo } from 'react';
import {
  Background,
  Controls,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  type Connection,
  type Edge,
  type Node,
  type NodeChange,
  type NodeProps,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { Globe, HardDrive, Laptop, Network, Server } from 'lucide-react';
import type { LinkUtilizationResult, NetworkLink, NetworkNode } from '../types/network';

interface DeviceNodeData {
  node: NetworkNode;
  isArticulationPoint?: boolean;
  isCritical?: boolean;
  isSelected?: boolean;
  isFailedOverride?: boolean;
  [key: string]: unknown;
}

const DEVICE_STYLES: Record<
  string,
  { border: string; bg: string; iconColor: string; Icon: typeof Network }
> = {
  Gateway: {
    border: 'border-cyan-400/70',
    bg: 'bg-cyan-950/60',
    iconColor: 'text-cyan-300',
    Icon: Globe,
  },
  Router: {
    border: 'border-blue-400/70',
    bg: 'bg-blue-950/60',
    iconColor: 'text-blue-300',
    Icon: Network,
  },
  Switch: {
    border: 'border-emerald-400/70',
    bg: 'bg-emerald-950/60',
    iconColor: 'text-emerald-300',
    Icon: HardDrive,
  },
  Server: {
    border: 'border-indigo-400/70',
    bg: 'bg-indigo-950/60',
    iconColor: 'text-indigo-300',
    Icon: Server,
  },
  Host: {
    border: 'border-slate-400/70',
    bg: 'bg-slate-900/80',
    iconColor: 'text-slate-300',
    Icon: Laptop,
  },
};

function DeviceNode({ data }: NodeProps<Node<DeviceNodeData>>) {
  const { node, isArticulationPoint, isCritical, isSelected, isFailedOverride } = data;
  const failed = isFailedOverride || node.status !== 'active';
  const style = DEVICE_STYLES[node.device_type] || DEVICE_STYLES.Router;
  const Icon = style.Icon;

  return (
    <div
      className={`min-w-[122px] rounded-xl border-2 px-3 py-2 shadow-lg transition-all ${
        failed
          ? 'border-rose-500 bg-rose-950/80 opacity-85'
          : isArticulationPoint
            ? 'border-amber-400 bg-navy-850 ring-2 ring-amber-400/30'
            : `${style.border} ${style.bg}`
      } ${isSelected ? 'ring-2 ring-cyan-300 ring-offset-2 ring-offset-navy-950' : ''}`}
    >
      <Handle type="target" position={Position.Left} className="!h-2.5 !w-2.5 !bg-cyan-400" />
      <div className="flex items-center gap-2">
        <Icon className={`h-4 w-4 shrink-0 ${failed ? 'text-rose-400' : style.iconColor}`} />
        <div className="min-w-0">
          <div className="flex items-center gap-1.5">
            <span className="font-mono text-xs font-bold text-slate-100">{node.node_id}</span>
            {isArticulationPoint && (
              <span className="rounded bg-amber-500/20 px-1 text-[9px] font-semibold text-amber-300">
                SPOF
              </span>
            )}
            {!isArticulationPoint && isCritical && (
              <span className="rounded bg-blue-500/20 px-1 text-[9px] font-semibold text-blue-300">
                CRIT
              </span>
            )}
            {failed && (
              <span className="rounded bg-rose-500/25 px-1 text-[9px] font-semibold text-rose-300">
                DOWN
              </span>
            )}
          </div>
          <p className="max-w-[115px] truncate text-[10px] text-slate-300">{node.name}</p>
        </div>
      </div>
      <Handle type="source" position={Position.Right} className="!h-2.5 !w-2.5 !bg-cyan-400" />
    </div>
  );
}

const nodeTypes = { deviceNode: DeviceNode };

interface TopologyGraphProps {
  nodes: NetworkNode[];
  links: NetworkLink[];
  isDirected?: boolean;
  interactive?: boolean;
  selectedNodeId?: string | null;
  selectedLinkId?: string | null;
  articulationPoints?: string[];
  criticalNodes?: string[];
  bridgeLinks?: string[];
  failedNodes?: string[];
  failedLinks?: string[];
  recommendedLinkIds?: string[];
  upgradedLinkIds?: string[];
  linkUtilizations?: LinkUtilizationResult[];
  heightClass?: string;
  onSelectNode?: (nodeId: string) => void;
  onSelectLink?: (linkId: string) => void;
  onConnectNodes?: (source: string, target: string) => void;
  onNodePositionCommit?: (nodeId: string, x: number, y: number) => void;
}

export function TopologyGraph({
  nodes,
  links,
  isDirected = false,
  interactive = false,
  selectedNodeId,
  selectedLinkId,
  articulationPoints = [],
  criticalNodes = [],
  bridgeLinks = [],
  failedNodes = [],
  failedLinks = [],
  recommendedLinkIds = [],
  upgradedLinkIds = [],
  linkUtilizations = [],
  heightClass = 'h-[460px]',
  onSelectNode,
  onSelectLink,
  onConnectNodes,
  onNodePositionCommit,
}: TopologyGraphProps) {
  const apSet = useMemo(() => new Set(articulationPoints), [articulationPoints]);
  const critSet = useMemo(() => new Set(criticalNodes), [criticalNodes]);
  const bridgeSet = useMemo(() => new Set(bridgeLinks), [bridgeLinks]);
  const failNodeSet = useMemo(() => new Set(failedNodes), [failedNodes]);
  const failLinkSet = useMemo(() => new Set(failedLinks), [failedLinks]);
  const recSet = useMemo(() => new Set(recommendedLinkIds), [recommendedLinkIds]);
  const upgSet = useMemo(() => new Set(upgradedLinkIds), [upgradedLinkIds]);
  const utilMap = useMemo(
    () => new Map(linkUtilizations.map((u) => [u.link_id, u])),
    [linkUtilizations]
  );

  const rfNodes: Node<DeviceNodeData>[] = useMemo(
    () =>
      nodes.map((n, idx) => ({
        id: n.node_id,
        type: 'deviceNode',
        position: {
          x: Number.isFinite(n.x) && (n.x !== 0 || n.y !== 0) ? n.x : (idx % 4) * 200 + 60,
          y: Number.isFinite(n.y) && (n.x !== 0 || n.y !== 0) ? n.y : Math.floor(idx / 4) * 140 + 60,
        },
        draggable: interactive,
        data: {
          node: n,
          isArticulationPoint: apSet.has(n.node_id),
          isCritical: critSet.has(n.node_id),
          isSelected: selectedNodeId === n.node_id,
          isFailedOverride: failNodeSet.has(n.node_id),
        },
      })),
    [nodes, interactive, apSet, critSet, selectedNodeId, failNodeSet]
  );

  const rfEdges: Edge[] = useMemo(
    () =>
      links.map((lk) => {
        const util = utilMap.get(lk.link_id);
        const isFailed =
          failLinkSet.has(lk.link_id) ||
          lk.status !== 'active' ||
          failNodeSet.has(lk.source) ||
          failNodeSet.has(lk.target);
        const isRec = recSet.has(lk.link_id);
        const isUpg = upgSet.has(lk.link_id);
        const isBridge = bridgeSet.has(lk.link_id);

        let stroke = '#10b981'; // green: healthy
        let strokeDasharray: string | undefined;
        let strokeWidth = selectedLinkId === lk.link_id ? 3.5 : 2.2;

        if (isFailed) {
          stroke = '#ef4444';
          strokeDasharray = '6 4';
        } else if (isRec) {
          stroke = '#38bdf8'; // blue: newly recommended link
          strokeWidth = 3.2;
        } else if (isUpg) {
          stroke = '#3b82f6';
          strokeWidth = 3.0;
        } else if (util) {
          if (util.congestion_level === 'overloaded') stroke = '#ef4444';
          else if (util.congestion_level === 'elevated') stroke = '#f59e0b';
          else stroke = '#10b981';
        } else if (isBridge) {
          stroke = '#ef4444';
          strokeDasharray = '4 3';
        }

        const label = util
          ? `${lk.link_id} · ${(util.utilization * 100).toFixed(0)}%`
          : `${lk.link_id} · ${lk.bandwidth_mbps}M / ${lk.latency_ms}ms`;

        return {
          id: lk.link_id,
          source: lk.source,
          target: lk.target,
          label,
          animated: Boolean(util && util.utilization >= 0.7 && !isFailed) || isRec,
          markerEnd: isDirected
            ? { type: MarkerType.ArrowClosed, color: stroke }
            : undefined,
          style: {
            stroke,
            strokeWidth,
            strokeDasharray,
          },
          labelStyle: {
            fill: '#cbd5e1',
            fontSize: 10,
            fontFamily: 'JetBrains Mono, monospace',
          },
          labelBgStyle: {
            fill: '#0b1120',
            fillOpacity: 0.85,
          },
          labelBgPadding: [4, 2],
          labelBgBorderRadius: 4,
        };
      }),
    [links, utilMap, failLinkSet, failNodeSet, recSet, upgSet, bridgeSet, selectedLinkId, isDirected]
  );

  const handleNodesChange = (changes: NodeChange<Node<DeviceNodeData>>[]) => {
    if (!interactive || !onNodePositionCommit) return;
    for (const ch of changes) {
      if (ch.type === 'position' && ch.dragging === false && ch.position) {
        onNodePositionCommit(ch.id, Math.round(ch.position.x), Math.round(ch.position.y));
      }
    }
  };

  const handleConnect = (connection: Connection) => {
    if (interactive && onConnectNodes && connection.source && connection.target) {
      onConnectNodes(connection.source, connection.target);
    }
  };

  return (
    <div className={`relative w-full overflow-hidden rounded-xl border border-navy-700/80 bg-navy-950 ${heightClass}`}>
      <ReactFlow
        nodes={rfNodes}
        edges={rfEdges}
        nodeTypes={nodeTypes}
        onNodesChange={handleNodesChange}
        onConnect={handleConnect}
        onNodeClick={(_e, n) => onSelectNode?.(n.id)}
        onEdgeClick={(_e, edge) => onSelectLink?.(edge.id)}
        nodesConnectable={interactive}
        fitView
        fitViewOptions={{ padding: 0.22 }}
        proOptions={{ hideAttribution: true }}
      >
        <Background color="#1e2c4a" gap={20} size={1} />
        <Controls />
      </ReactFlow>

      <div className="pointer-events-none absolute bottom-3 right-3 flex flex-wrap gap-2 rounded-lg border border-navy-700/80 bg-navy-900/90 px-2.5 py-1.5 text-[10px] text-slate-300 backdrop-blur">
        <span className="flex items-center gap-1">
          <span className="h-2 w-2 rounded-full bg-emerald-500" /> Healthy
        </span>
        <span className="flex items-center gap-1">
          <span className="h-2 w-2 rounded-full bg-amber-500" /> Elevated / SPOF
        </span>
        <span className="flex items-center gap-1">
          <span className="h-2 w-2 rounded-full bg-rose-500" /> Overloaded / Failed / Bridge
        </span>
        <span className="flex items-center gap-1">
          <span className="h-2 w-2 rounded-full bg-cyan-400" /> Recommended
        </span>
      </div>
    </div>
  );
}
