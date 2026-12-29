"""Failure Injection & Resilience Laboratory Engine."""

from __future__ import annotations

from typing import Callable, List, Optional
import networkx as nx

from app.schemas.simulation import (
    FailureLabReport,
    FailureScenarioResult,
    FailureScenarioSpec,
    FailureScenarioType,
    FailureTestRequest,
    RoutingStrategy,
    SimulationRequest,
    SimulationResult,
)
from app.services.simulation_engine import SimulationEngine
from app.services.topology_manager import InMemoryTopology


class FailureEngine:
    """Applies failure, degradation, and surge scenarios and quantifies resilience impact."""

    @staticmethod
    def apply_scenario(topo: InMemoryTopology, spec: FailureScenarioSpec) -> InMemoryTopology:
        """Return a mutated clone of the topology reflecting the failure scenario."""
        cloned = topo.clone()

        for nid in spec.failed_nodes:
            if nid in cloned.nodes:
                cloned.nodes[nid].status = "failed"

        for lid in spec.failed_links:
            if lid in cloned.links:
                cloned.links[lid].status = "failed"

        target_links = set(spec.affected_links) if spec.affected_links else set(cloned.links.keys())
        for lid in target_links:
            if lid not in cloned.links:
                continue
            lk = cloned.links[lid]
            if spec.bandwidth_factor < 1.0:
                lk.bandwidth_mbps = max(1.0, lk.bandwidth_mbps * spec.bandwidth_factor)
            if spec.latency_multiplier > 1.0:
                lk.latency_ms = lk.latency_ms * spec.latency_multiplier
            if spec.added_latency_ms > 0.0:
                lk.latency_ms = lk.latency_ms + spec.added_latency_ms

        if abs(spec.traffic_multiplier - 1.0) > 1e-6:
            for d in cloned.demands:
                d.bandwidth_mbps = d.bandwidth_mbps * spec.traffic_multiplier

        return cloned

    @classmethod
    def evaluate_scenario(
        cls,
        topo: InMemoryTopology,
        spec: FailureScenarioSpec,
        baseline_sim: SimulationResult,
        routing_strategy: RoutingStrategy = RoutingStrategy.CAPACITY_AWARE,
        random_seed: int = 42,
    ) -> FailureScenarioResult:
        damaged = cls.apply_scenario(topo, spec)
        sim = SimulationEngine.run(
            damaged,
            SimulationRequest(
                routing_strategy=routing_strategy,
                random_seed=random_seed,
            ),
        )

        g = damaged.to_networkx(active_only=True)
        ug = g.to_undirected() if damaged.is_directed else g

        # Check endpoint pair reachability across traffic demands (or all active nodes if no demands)
        if damaged.demands:
            pairs = [(d.source, d.destination) for d in damaged.demands]
        else:
            node_ids = sorted(list(damaged.nodes.keys()))
            pairs = [
                (node_ids[i], node_ids[j])
                for i in range(len(node_ids))
                for j in range(i + 1, len(node_ids))
            ]

        reachable = 0
        unreachable = 0
        for u, v in pairs:
            if u in g and v in g and nx.has_path(g, u, v):
                reachable += 1
            else:
                unreachable += 1

        is_connected = (
            len(damaged.nodes) > 0
            and g.number_of_nodes() == len(damaged.nodes)
            and nx.is_connected(ug)
        )

        # Performance degradation % combines delivery drop and latency inflation
        base_del = baseline_sim.delivery_ratio if baseline_sim.delivery_ratio > 0 else 1.0
        delivery_drop = max(0.0, (base_del - sim.delivery_ratio) / base_del)
        lat_inflation = 0.0
        failover_delta: Optional[float] = None
        if (
            baseline_sim.average_end_to_end_latency_ms is not None
            and sim.average_end_to_end_latency_ms is not None
            and baseline_sim.average_end_to_end_latency_ms > 0
        ):
            failover_delta = round(
                sim.average_end_to_end_latency_ms - baseline_sim.average_end_to_end_latency_ms, 3
            )
            lat_inflation = max(
                0.0,
                failover_delta / baseline_sim.average_end_to_end_latency_ms,
            )

        degradation_pct = min(100.0, (0.7 * delivery_drop + 0.3 * min(lat_inflation, 1.0)) * 100.0)
        congestion_score = min(
            1.0,
            (sim.max_link_utilization * 0.6 + sim.average_link_utilization * 0.4),
        )

        return FailureScenarioResult(
            scenario_id=spec.scenario_id or spec.name.lower().replace(" ", "_"),
            name=spec.name,
            scenario_type=spec.scenario_type.value,
            failed_nodes=list(spec.failed_nodes),
            failed_links=list(spec.failed_links),
            is_connected=is_connected,
            reachable_endpoint_pairs=reachable,
            unreachable_endpoint_pairs=unreachable,
            total_endpoint_pairs=len(pairs),
            total_delivered_mbps=sim.total_delivered_mbps,
            unserved_demand_mbps=sim.total_unmet_mbps,
            delivery_ratio=sim.delivery_ratio,
            average_latency_ms=sim.average_end_to_end_latency_ms,
            max_link_utilization=sim.max_link_utilization,
            congestion_score=round(congestion_score, 4),
            performance_degradation_pct=round(degradation_pct, 2),
            simulated_failover_latency_delta_ms=failover_delta,
            simulation=sim,
        )

    @classmethod
    def build_systematic_single_link_scenarios(
        cls, topo: InMemoryTopology, max_scenarios: int = 30
    ) -> List[FailureScenarioSpec]:
        active_links = sorted(
            [lk for lk in topo.links.values() if lk.status == "active"],
            key=lambda l: l.link_id,
        )
        # Prioritize higher-capacity links if exceeding cap so we stay bounded
        if len(active_links) > max_scenarios:
            active_links = sorted(active_links, key=lambda l: (-l.bandwidth_mbps, l.link_id))[:max_scenarios]
        return [
            FailureScenarioSpec(
                scenario_id=f"fail_link_{lk.link_id}",
                name=f"Single Link Failure: {lk.link_id} ({lk.source}–{lk.target})",
                scenario_type=FailureScenarioType.SINGLE_LINK,
                failed_links=[lk.link_id],
            )
            for lk in active_links
        ]

    @classmethod
    def run_failure_suite(
        cls,
        topo: InMemoryTopology,
        request: Optional[FailureTestRequest] = None,
        check_deadline: Optional[Callable[[], None]] = None,
    ) -> FailureLabReport:
        req = request or FailureTestRequest()
        baseline_sim = SimulationEngine.run(
            topo,
            SimulationRequest(
                routing_strategy=req.routing_strategy,
                random_seed=req.random_seed,
            ),
        )

        scenarios: List[FailureScenarioSpec] = list(req.custom_scenarios)
        if req.include_systematic_single_link:
            remaining_budget = max(0, req.max_systematic_scenarios)
            scenarios.extend(cls.build_systematic_single_link_scenarios(topo, remaining_budget))

        results: List[FailureScenarioResult] = []
        for idx, spec in enumerate(scenarios):
            if check_deadline:
                check_deadline()
            if not spec.scenario_id:
                spec.scenario_id = f"scenario_{idx + 1}"
            res = cls.evaluate_scenario(
                topo=topo,
                spec=spec,
                baseline_sim=baseline_sim,
                routing_strategy=req.routing_strategy,
                random_seed=req.random_seed,
            )
            results.append(res)

        if results:
            worst = min(results, key=lambda r: (r.delivery_ratio, -r.performance_degradation_pct))
            worst_name = worst.name
            worst_ratio = worst.delivery_ratio
            avg_ratio = sum(r.delivery_ratio for r in results) / len(results)
        else:
            worst_name = None
            worst_ratio = baseline_sim.delivery_ratio
            avg_ratio = baseline_sim.delivery_ratio

        return FailureLabReport(
            topology_id=topo.topology_id,
            baseline=baseline_sim,
            scenarios_tested=len(results),
            worst_case_scenario=worst_name,
            worst_case_delivery_ratio=round(worst_ratio, 4),
            average_delivery_ratio_under_failure=round(avg_ratio, 4),
            results=results,
        )
