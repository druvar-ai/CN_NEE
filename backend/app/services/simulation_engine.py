"""Deterministic Traffic Flow Simulation Engine."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple
import networkx as nx

from app.schemas.simulation import (
    FlowSimulationResult,
    LinkUtilizationResult,
    RoutingStrategy,
    SimulationRequest,
    SimulationResult,
)
from app.services.topology_manager import InMemoryLink, InMemoryTopology
from app.services.traffic_engine import estimate_congestion_delay_ms, sort_demands_deterministically


class SimulationEngine:
    """Runs reproducible deterministic flow-allocation simulations on a topology."""

    @classmethod
    def run(
        cls,
        topo: InMemoryTopology,
        request: Optional[SimulationRequest] = None,
    ) -> SimulationResult:
        req = request or SimulationRequest()
        g = topo.to_networkx(active_only=True)

        # Residual bandwidth per link_id and remaining processing capacity per node_id
        link_residual: Dict[str, float] = {}
        link_used: Dict[str, float] = {}
        link_lookup: Dict[Tuple[str, str], InMemoryLink] = {}

        for link in topo.links.values():
            link_used[link.link_id] = 0.0
            if link.status == "active" and link.source in g and link.target in g:
                link_residual[link.link_id] = float(link.bandwidth_mbps)
                link_lookup[(link.source, link.target)] = link
                if not topo.is_directed:
                    link_lookup[(link.target, link.source)] = link
            else:
                link_residual[link.link_id] = 0.0

        node_residual: Dict[str, float] = {
            nid: float(n.processing_capacity_mbps)
            for nid, n in topo.nodes.items()
            if n.status == "active"
        }
        node_used: Dict[str, float] = {nid: 0.0 for nid in topo.nodes}

        ordered_demands = sort_demands_deterministically(topo.demands)
        flow_results: List[FlowSimulationResult] = []

        requested_total = delivered_total = 0.0
        for demand in ordered_demands:
            requested = float(demand.bandwidth_mbps) * float(req.traffic_scale)
            requested_total += requested
            src, dst = demand.source, demand.destination

            if src not in g or dst not in g or requested <= 0:
                flow_results.append(
                    FlowSimulationResult(
                        demand_id=demand.demand_id,
                        source=src,
                        destination=dst,
                        requested_mbps=round(requested, 3),
                        delivered_mbps=0.0,
                        unmet_mbps=round(requested, 3),
                        delivery_ratio=0.0,
                        priority=demand.priority,
                        paths_used=[],
                        base_latency_ms=None,
                        estimated_congestion_delay_ms=None,
                        estimated_end_to_end_latency_ms=None,
                        status="unserved",
                    )
                )
                continue

            delivered, paths_used = cls._allocate_demand(
                g=g,
                topo=topo,
                src=src,
                dst=dst,
                amount_mbps=requested,
                strategy=req.routing_strategy,
                allow_splitting=req.allow_path_splitting,
                link_residual=link_residual,
                link_used=link_used,
                link_lookup=link_lookup,
                node_residual=node_residual,
                node_used=node_used,
            )

            delivered_total += min(delivered, requested)
            unmet = max(0.0, requested - delivered)
            ratio = delivered / requested if requested > 0 else 1.0
            if delivered <= 1e-6:
                status = "unserved"
            elif unmet > 1e-3:
                status = "partial"
            else:
                status = "served"

            flow_results.append(
                FlowSimulationResult(
                    demand_id=demand.demand_id,
                    source=src,
                    destination=dst,
                    requested_mbps=round(requested, 3),
                    delivered_mbps=round(delivered, 3),
                    unmet_mbps=round(unmet, 3),
                    delivery_ratio=round(ratio, 4),
                    priority=demand.priority,
                    paths_used=paths_used,
                    base_latency_ms=None,  # populated after final link utilizations are known
                    estimated_congestion_delay_ms=None,
                    estimated_end_to_end_latency_ms=None,
                    status=status,
                )
            )

        # Compute final link utilizations and congestion delays
        link_results: List[LinkUtilizationResult] = []
        link_delay_map: Dict[str, Tuple[float, float]] = {}
        overloaded_links: List[str] = []
        elevated_links: List[str] = []

        for link in sorted(topo.links.values(), key=lambda x: x.link_id):
            used = link_used.get(link.link_id, 0.0)
            bw = max(float(link.bandwidth_mbps), 1e-6)
            is_failed = (
                link.status != "active"
                or topo.nodes.get(link.source) is None
                or topo.nodes.get(link.target) is None
                or topo.nodes[link.source].status != "active"
                or topo.nodes[link.target].status != "active"
            )
            if is_failed:
                util = 0.0
                cong_delay = 0.0
                eff_lat = float(link.latency_ms)
                cong_level = "failed"
            else:
                util = used / bw
                cong_delay = estimate_congestion_delay_ms(util, req.queue_factor_ms)
                eff_lat = float(link.latency_ms) + cong_delay
                if util >= 0.95:
                    cong_level = "overloaded"
                    overloaded_links.append(link.link_id)
                elif util >= 0.70:
                    cong_level = "elevated"
                    elevated_links.append(link.link_id)
                else:
                    cong_level = "healthy"

            link_delay_map[link.link_id] = (float(link.latency_ms), cong_delay)
            link_results.append(
                LinkUtilizationResult(
                    link_id=link.link_id,
                    source=link.source,
                    target=link.target,
                    bandwidth_mbps=round(bw, 3),
                    allocated_mbps=round(used, 3),
                    utilization=round(util, 4),
                    base_latency_ms=round(float(link.latency_ms), 3),
                    estimated_congestion_delay_ms=round(cong_delay, 3),
                    effective_latency_ms=round(eff_lat, 3),
                    status=link.status,
                    congestion_level=cong_level,
                )
            )

        # Backfill flow latency using final link utilization delays (worst/average across used paths)
        base_lats: List[float] = []
        cong_lats: List[float] = []
        e2e_lats: List[float] = []
        for fr in flow_results:
            if not fr.paths_used:
                continue
            path_bases: List[float] = []
            path_congs: List[float] = []
            for path in fr.paths_used:
                b_sum = 0.0
                c_sum = 0.0
                for u, v in zip(path[:-1], path[1:]):
                    lk = link_lookup.get((u, v))
                    if lk:
                        b, c = link_delay_map[lk.link_id]
                        b_sum += b
                        c_sum += c
                path_bases.append(b_sum)
                path_congs.append(c_sum)
            avg_b = sum(path_bases) / len(path_bases)
            avg_c = sum(path_congs) / len(path_congs)
            fr.base_latency_ms = round(avg_b, 3)
            fr.estimated_congestion_delay_ms = round(avg_c, 3)
            fr.estimated_end_to_end_latency_ms = round(avg_b + avg_c, 3)
            base_lats.append(avg_b)
            cong_lats.append(avg_c)
            e2e_lats.append(avg_b + avg_c)

        total_req = sum(f.requested_mbps for f in flow_results)
        total_del = sum(f.delivered_mbps for f in flow_results)
        total_unmet = sum(f.unmet_mbps for f in flow_results)
        active_utils = [lr.utilization for lr in link_results if lr.congestion_level != "failed"]

        return SimulationResult(
            topology_id=topo.topology_id,
            routing_strategy=req.routing_strategy,
            random_seed=req.random_seed,
            total_demands=len(flow_results),
            served_demands=sum(1 for f in flow_results if f.status == "served"),
            partial_demands=sum(1 for f in flow_results if f.status == "partial"),
            unserved_demands=sum(1 for f in flow_results if f.status == "unserved"),
            total_requested_mbps=round(total_req, 3),
            total_delivered_mbps=round(total_del, 3),
            total_unmet_mbps=round(total_unmet, 3),
            unrounded_delivery_ratio=delivered_total / requested_total if requested_total else 1.0,
            delivery_ratio=round(total_del / total_req, 4) if total_req > 0 else 1.0,
            average_base_latency_ms=round(sum(base_lats) / len(base_lats), 3) if base_lats else None,
            average_congestion_delay_ms=round(sum(cong_lats) / len(cong_lats), 3) if cong_lats else None,
            average_end_to_end_latency_ms=round(sum(e2e_lats) / len(e2e_lats), 3) if e2e_lats else None,
            max_link_utilization=round(max(active_utils), 4) if active_utils else 0.0,
            average_link_utilization=(
                round(sum(active_utils) / len(active_utils), 4) if active_utils else 0.0
            ),
            overloaded_links=overloaded_links,
            elevated_links=elevated_links,
            node_loads_mbps={k: round(v, 3) for k, v in node_used.items()},
            link_results=link_results,
            flow_results=flow_results,
        )

    @classmethod
    def _path_bottleneck(
        cls,
        path: List[str],
        link_residual: Dict[str, float],
        link_lookup: Dict[Tuple[str, str], InMemoryLink],
        node_residual: Dict[str, float],
    ) -> float:
        if len(path) < 2:
            return 0.0
        caps: List[float] = [node_residual.get(n, 0.0) for n in path]
        for u, v in zip(path[:-1], path[1:]):
            lk = link_lookup.get((u, v))
            if not lk:
                return 0.0
            caps.append(link_residual.get(lk.link_id, 0.0))
        return max(0.0, min(caps))

    @classmethod
    def _commit_flow(
        cls,
        path: List[str],
        flow_mbps: float,
        link_residual: Dict[str, float],
        link_used: Dict[str, float],
        link_lookup: Dict[Tuple[str, str], InMemoryLink],
        node_residual: Dict[str, float],
        node_used: Dict[str, float],
    ) -> None:
        for n in path:
            node_residual[n] = max(0.0, node_residual[n] - flow_mbps)
            node_used[n] += flow_mbps
        for u, v in zip(path[:-1], path[1:]):
            lk = link_lookup[(u, v)]
            link_residual[lk.link_id] = max(0.0, link_residual[lk.link_id] - flow_mbps)
            link_used[lk.link_id] += flow_mbps

    @classmethod
    def _allocate_demand(
        cls,
        g: nx.Graph,
        topo: InMemoryTopology,
        src: str,
        dst: str,
        amount_mbps: float,
        strategy: RoutingStrategy,
        allow_splitting: bool,
        link_residual: Dict[str, float],
        link_used: Dict[str, float],
        link_lookup: Dict[Tuple[str, str], InMemoryLink],
        node_residual: Dict[str, float],
        node_used: Dict[str, float],
    ) -> Tuple[float, List[List[str]]]:
        remaining = amount_mbps
        delivered = 0.0
        paths_used: List[List[str]] = []

        if strategy == RoutingStrategy.SHORTEST_LATENCY:
            try:
                path = nx.dijkstra_path(g, src, dst, weight="latency_ms")
            except nx.NetworkXNoPath:
                return 0.0, []
            cap = cls._path_bottleneck(path, link_residual, link_lookup, node_residual)
            alloc = min(remaining, cap)
            if alloc > 1e-6:
                cls._commit_flow(path, alloc, link_residual, link_used, link_lookup, node_residual, node_used)
                delivered += alloc
                paths_used.append(path)
            return delivered, paths_used

        if strategy == RoutingStrategy.ECMP:
            try:
                base_path = nx.dijkstra_path(g, src, dst, weight="latency_ms")
            except nx.NetworkXNoPath:
                return 0.0, []
            base_lat = float(nx.path_weight(g, base_path, weight="latency_ms"))
            candidates: List[List[str]] = []
            for p in nx.shortest_simple_paths(g, src, dst, weight="latency_ms"):
                p_lat = float(nx.path_weight(g, p, weight="latency_ms"))
                if p_lat <= base_lat * 1.15 + 0.5:
                    candidates.append(p)
                else:
                    break
                if len(candidates) >= 4:
                    break

            if not allow_splitting and candidates:
                candidates = [candidates[0]]

            # Allocate fairly across equal/near-equal latency paths up to residual capacity
            share = remaining / len(candidates) if candidates else 0.0
            for p in candidates:
                if remaining <= 1e-6:
                    break
                cap = cls._path_bottleneck(p, link_residual, link_lookup, node_residual)
                alloc = min(share, remaining, cap)
                if alloc > 1e-6:
                    cls._commit_flow(p, alloc, link_residual, link_used, link_lookup, node_residual, node_used)
                    delivered += alloc
                    remaining -= alloc
                    paths_used.append(p)

            # Second pass if some ECMP paths still have headroom and demand remains
            if remaining > 1e-6 and allow_splitting:
                for p in candidates:
                    if remaining <= 1e-6:
                        break
                    cap = cls._path_bottleneck(p, link_residual, link_lookup, node_residual)
                    alloc = min(remaining, cap)
                    if alloc > 1e-6:
                        cls._commit_flow(p, alloc, link_residual, link_used, link_lookup, node_residual, node_used)
                        delivered += alloc
                        remaining -= alloc
                        if p not in paths_used:
                            paths_used.append(p)
            return delivered, paths_used

        # RoutingStrategy.CAPACITY_AWARE: residual-graph iterative routing
        max_rounds = 4 if allow_splitting else 1
        for _ in range(max_rounds):
            if remaining <= 1e-6:
                break
            rg = nx.DiGraph() if topo.is_directed else nx.Graph()
            for n_id, res in node_residual.items():
                if res > 1e-6:
                    rg.add_node(n_id)
            for lid, lk in topo.links.items():
                if lk.source not in rg or lk.target not in rg:
                    continue
                res = link_residual.get(lid, 0.0)
                if res <= 1e-6:
                    continue
                util = link_used.get(lid, 0.0) / max(lk.bandwidth_mbps, 1e-6)
                eff_weight = lk.latency_ms * (1.0 + 3.0 * (util ** 2))
                rg.add_edge(lk.source, lk.target, weight=eff_weight)

            if src not in rg or dst not in rg:
                break
            try:
                path = nx.dijkstra_path(rg, src, dst, weight="weight")
            except nx.NetworkXNoPath:
                break

            cap = cls._path_bottleneck(path, link_residual, link_lookup, node_residual)
            alloc = min(remaining, cap)
            if alloc <= 1e-6:
                break
            cls._commit_flow(path, alloc, link_residual, link_used, link_lookup, node_residual, node_used)
            delivered += alloc
            remaining -= alloc
            paths_used.append(path)

        return delivered, paths_used
