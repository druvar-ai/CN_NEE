"""Graph-theoretic Network Analysis Engine using NetworkX."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple
import networkx as nx
import numpy as np

from app.schemas.analysis import (
    AlternativePathSummary,
    LinkMetricItem,
    NetworkAnalysisReport,
    NodeMetricItem,
)
from app.services.topology_manager import InMemoryTopology


class NetworkAnalyzer:
    """Computes structural, centrality, bottleneck, and redundancy metrics on a topology."""

    @staticmethod
    def analyze(topo: InMemoryTopology, include_heavy_metrics: bool = True) -> NetworkAnalysisReport:
        g = topo.to_networkx(active_only=True)
        ug = g.to_undirected() if topo.is_directed else g

        active_nodes = g.number_of_nodes()
        active_links = g.number_of_edges()

        if active_nodes == 0:
            return NetworkAnalysisReport(
                topology_id=topo.topology_id,
                topology_name=topo.name,
                is_directed=topo.is_directed,
                total_nodes=len(topo.nodes),
                active_nodes=0,
                total_links=len(topo.links),
                active_links=0,
                is_connected=False,
                connected_components=0,
                component_groups=[],
                articulation_points=[],
                bridge_links=[],
                critical_nodes=[],
                critical_links=[],
                high_centrality_nodes=[],
                bottleneck_links=[],
                poorly_connected_nodes=[],
                low_redundancy_pairs=[],
                network_diameter_hops=None,
                weighted_diameter_ms=None,
                average_shortest_path_latency_ms=None,
                algebraic_connectivity=0.0,
                min_edge_cut=0,
                node_metrics=[],
                link_metrics=[],
                alternative_paths=[],
                findings=["No active nodes found in the topology."],
            )

        components = [sorted(list(c)) for c in nx.connected_components(ug)]
        components.sort(key=len, reverse=True)
        is_connected = len(components) == 1 and active_nodes == len(topo.nodes)

        # Centralities weighted by latency_ms (not hop count)
        if include_heavy_metrics:
            deg_cent = nx.degree_centrality(g) if active_nodes > 1 else {n: 0.0 for n in g.nodes()}
            bet_cent = (
                nx.betweenness_centrality(g, weight="latency_ms", normalized=True)
                if active_nodes > 2
                else {n: 0.0 for n in g.nodes()}
            )
            close_cent = (
                nx.closeness_centrality(g, distance="latency_ms")
                if active_nodes > 1
                else {n: 0.0 for n in g.nodes()}
            )
            edge_bet = (
                nx.edge_betweenness_centrality(g, weight="latency_ms", normalized=True)
                if active_links > 0
                else {}
            )
        else:
            deg_cent = {n: 0.0 for n in g.nodes()}
            bet_cent = {n: 0.0 for n in g.nodes()}
            close_cent = {n: 0.0 for n in g.nodes()}
            edge_bet = {}

        articulation_pts = sorted(list(nx.articulation_points(ug))) if active_nodes > 2 else []
        art_set = set(articulation_pts)

        bridge_edges = list(nx.bridges(ug)) if active_links > 0 else []
        bridge_pair_set = {tuple(sorted((u, v))) for u, v in bridge_edges}

        # Map edges to link_id
        bridge_link_ids: List[str] = []
        edge_bet_by_link_id: Dict[str, float] = {}
        for link in topo.links.values():
            if link.status != "active" or link.source not in g or link.target not in g:
                edge_bet_by_link_id[link.link_id] = 0.0
                continue
            pair = tuple(sorted((link.source, link.target)))
            if pair in bridge_pair_set:
                bridge_link_ids.append(link.link_id)
            if topo.is_directed:
                eb = edge_bet.get((link.source, link.target), 0.0)
            else:
                eb = edge_bet.get((link.source, link.target), edge_bet.get((link.target, link.source), 0.0))
            edge_bet_by_link_id[link.link_id] = float(eb)

        bridge_id_set = set(bridge_link_ids)

        # High-centrality & critical nodes
        max_bet = max(bet_cent.values(), default=0.0)
        high_cent_threshold = max(0.20, max_bet * 0.65) if max_bet > 0 else 1.0
        high_centrality_nodes = sorted(
            [nid for nid, val in bet_cent.items() if val >= high_cent_threshold and val > 0]
        )
        critical_nodes = sorted(list(art_set | set(high_centrality_nodes)))

        # Bottleneck & critical links
        active_eb_values = [edge_bet_by_link_id[lid] for lid in edge_bet_by_link_id if edge_bet_by_link_id[lid] > 0]
        max_eb = max(active_eb_values, default=0.0)
        eb_threshold = max(0.20, max_eb * 0.65) if max_eb > 0 else 1.0
        bottleneck_links = sorted(
            [
                lid
                for lid, eb in edge_bet_by_link_id.items()
                if (eb >= eb_threshold and eb > 0) or lid in bridge_id_set
            ]
        )
        critical_links = sorted(list(bridge_id_set | set(bottleneck_links)))

        poorly_connected_nodes = sorted(
            [n for n in g.nodes() if ug.degree(n) <= 1]
        )

        # Path latency & diameter on largest connected component (or full graph if connected)
        diameter_hops: Optional[int] = None
        weighted_diameter_ms: Optional[float] = None
        avg_shortest_latency_ms: Optional[float] = None

        all_pair_latencies: List[float] = []
        if include_heavy_metrics:
            for src in g.nodes():
                lengths = nx.single_source_dijkstra_path_length(g, src, weight="latency_ms")
                for dst, lat in lengths.items():
                    if src == dst:
                        continue
                    if not topo.is_directed and src > dst:
                        continue
                    all_pair_latencies.append(float(lat))

            if all_pair_latencies:
                avg_shortest_latency_ms = float(sum(all_pair_latencies) / len(all_pair_latencies))

            if len(components) == 1 and active_nodes > 1:
                if nx.is_connected(ug):
                    diameter_hops = int(nx.diameter(ug))
                    if topo.is_directed:
                        if nx.is_strongly_connected(g):
                            weighted_diameter_ms = float(max(all_pair_latencies)) if all_pair_latencies else 0.0
                    else:
                        weighted_diameter_ms = float(max(all_pair_latencies)) if all_pair_latencies else 0.0

        # Structural connectivity metrics (NumPy Laplacian avoids SciPy dependency)
        if len(components) == 1 and active_nodes >= 2:
            if include_heavy_metrics and active_nodes <= 500:
                adj = nx.to_numpy_array(ug, weight=None, dtype=float)
                deg_vec = np.sum(adj, axis=1)
                laplacian = np.diag(deg_vec) - adj
                eigs = np.linalg.eigvalsh(laplacian)
                alg_conn = float(max(0.0, eigs[1])) if len(eigs) > 1 else 0.0
                min_edge_cut = int(nx.edge_connectivity(ug))
            else:
                alg_conn = 0.0
                min_edge_cut = 1 if bridge_link_ids else 2
        else:
            alg_conn = 0.0
            min_edge_cut = 0

        # Alternative paths for traffic demand pairs (or sample core pairs if no demands)
        pairs_to_check: List[Tuple[str, str]] = []
        if include_heavy_metrics:
            if topo.demands:
                seen_pairs = set()
                for d in topo.demands:
                    p = (d.source, d.destination) if topo.is_directed else tuple(sorted((d.source, d.destination)))
                    if p not in seen_pairs:
                        seen_pairs.add(p)
                        pairs_to_check.append((d.source, d.destination))
            else:
                node_list = sorted(list(g.nodes()))
                for i in range(min(len(node_list), 6)):
                    for j in range(i + 1, min(len(node_list), 6)):
                        pairs_to_check.append((node_list[i], node_list[j]))

        alternative_paths: List[AlternativePathSummary] = []
        low_redundancy_pairs: List[str] = []
        for u, v in pairs_to_check[:30]:
            if u not in g or v not in g:
                alternative_paths.append(
                    AlternativePathSummary(
                        source=u,
                        destination=v,
                        shortest_latency_ms=None,
                        hop_count_on_lowest_latency=None,
                        edge_disjoint_paths=0,
                        node_disjoint_paths=0,
                        has_redundancy=False,
                    )
                )
                low_redundancy_pairs.append(f"{u}-{v}")
                continue
            try:
                path = nx.dijkstra_path(g, u, v, weight="latency_ms")
                lat = float(nx.path_weight(g, path, weight="latency_ms"))
                hops = len(path) - 1
                edp = int(nx.edge_connectivity(ug, u, v))
                ndp = int(nx.node_connectivity(ug, u, v))
            except nx.NetworkXNoPath:
                lat = None
                hops = None
                edp = 0
                ndp = 0

            has_red = edp >= 2
            if not has_red:
                low_redundancy_pairs.append(f"{u}-{v}")
            alternative_paths.append(
                AlternativePathSummary(
                    source=u,
                    destination=v,
                    shortest_latency_ms=lat,
                    hop_count_on_lowest_latency=hops,
                    edge_disjoint_paths=edp,
                    node_disjoint_paths=ndp,
                    has_redundancy=has_red,
                )
            )

        node_metrics: List[NodeMetricItem] = []
        for node in sorted(topo.nodes.values(), key=lambda x: x.node_id):
            nid = node.node_id
            deg = int(ug.degree(nid)) if nid in ug else 0
            node_metrics.append(
                NodeMetricItem(
                    node_id=nid,
                    name=node.name,
                    device_type=node.device_type,
                    status=node.status,
                    degree=deg,
                    degree_centrality=round(float(deg_cent.get(nid, 0.0)), 4),
                    betweenness_centrality=round(float(bet_cent.get(nid, 0.0)), 4),
                    closeness_centrality=round(float(close_cent.get(nid, 0.0)), 4),
                    is_articulation_point=nid in art_set,
                    is_critical=nid in critical_nodes,
                )
            )

        link_metrics: List[LinkMetricItem] = []
        for link in sorted(topo.links.values(), key=lambda x: x.link_id):
            lid = link.link_id
            link_metrics.append(
                LinkMetricItem(
                    link_id=lid,
                    source=link.source,
                    target=link.target,
                    bandwidth_mbps=link.bandwidth_mbps,
                    latency_ms=link.latency_ms,
                    cost=link.cost,
                    reliability=link.reliability,
                    status=link.status,
                    edge_betweenness=round(float(edge_bet_by_link_id.get(lid, 0.0)), 4),
                    is_bridge=lid in bridge_id_set,
                    is_critical=lid in critical_links,
                )
            )

        # Build factual findings from actual metrics
        findings: List[str] = []
        if not is_connected:
            findings.append(
                f"Graph has {len(components)} connected components or inactive nodes; full end-to-end reachability is broken."
            )
        if articulation_pts:
            findings.append(
                f"Detected {len(articulation_pts)} articulation point(s) (single points of failure): {', '.join(articulation_pts)}."
            )
        else:
            findings.append("No single-node articulation points detected in the active graph.")
        if bridge_link_ids:
            findings.append(
                f"Detected {len(bridge_link_ids)} bridge link(s) whose removal partitions the network: {', '.join(bridge_link_ids)}."
            )
        if high_centrality_nodes:
            findings.append(
                f"High latency-weighted betweenness centrality nodes: {', '.join(high_centrality_nodes)}."
            )
        if poorly_connected_nodes:
            findings.append(
                f"Low-degree leaf/stub nodes (degree <= 1): {', '.join(poorly_connected_nodes)}."
            )
        if low_redundancy_pairs:
            findings.append(
                f"{len(low_redundancy_pairs)} checked endpoint pair(s) lack 2-edge-disjoint redundant paths."
            )

        return NetworkAnalysisReport(
            topology_id=topo.topology_id,
            topology_name=topo.name,
            is_directed=topo.is_directed,
            total_nodes=len(topo.nodes),
            active_nodes=active_nodes,
            total_links=len(topo.links),
            active_links=active_links,
            is_connected=is_connected,
            connected_components=len(components),
            component_groups=components,
            articulation_points=articulation_pts,
            bridge_links=sorted(bridge_link_ids),
            critical_nodes=critical_nodes,
            critical_links=critical_links,
            high_centrality_nodes=high_centrality_nodes,
            bottleneck_links=bottleneck_links,
            poorly_connected_nodes=poorly_connected_nodes,
            low_redundancy_pairs=low_redundancy_pairs,
            network_diameter_hops=diameter_hops,
            weighted_diameter_ms=round(weighted_diameter_ms, 3) if weighted_diameter_ms is not None else None,
            average_shortest_path_latency_ms=(
                round(avg_shortest_latency_ms, 3) if avg_shortest_latency_ms is not None else None
            ),
            algebraic_connectivity=round(alg_conn, 5),
            min_edge_cut=min_edge_cut,
            node_metrics=node_metrics,
            link_metrics=link_metrics,
            alternative_paths=alternative_paths,
            findings=findings,
        )
