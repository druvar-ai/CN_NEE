"""Multi-objective Fitness Engine with separate hard constraints and Pareto extension."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple
import math
import networkx as nx

from app.schemas.analysis import NetworkAnalysisReport
from app.schemas.optimization import ObjectiveScores, ObjectiveWeights, OptimizationConstraints
from app.schemas.simulation import (
    FailureScenarioResult,
    FailureScenarioSpec,
    RoutingStrategy,
    SimulationRequest,
    SimulationResult,
)
from app.services.failure_engine import FailureEngine
from app.services.network_analyzer import NetworkAnalyzer
from app.services.simulation_engine import SimulationEngine
from app.services.topology_manager import InMemoryTopology


@dataclass
class EvaluationOutcome:
    """Complete evaluation of a candidate topology across analysis, simulation, and failures."""

    topology: InMemoryTopology
    analysis: NetworkAnalysisReport
    simulation: SimulationResult
    failure_results: List[FailureScenarioResult]
    scores: ObjectiveScores
    total_cost: float
    worst_case_delivery_ratio: float
    mean_failure_delivery_ratio: float


class FitnessEngine:
    """Evaluates hard constraints separately from normalized weighted objectives."""

    @classmethod
    def evaluate(
        cls,
        topo: InMemoryTopology,
        baseline_cost: float,
        baseline_latency_ms: Optional[float],
        weights: ObjectiveWeights,
        constraints: OptimizationConstraints,
        failure_scenarios: List[FailureScenarioSpec],
        routing_strategy: RoutingStrategy = RoutingStrategy.CAPACITY_AWARE,
        random_seed: int = 42,
        check_deadline: Optional[Callable[[], None]] = None,
    ) -> EvaluationOutcome:
        w = weights.normalized()
        total_cost = topo.total_cost()
        max_budget = constraints.ceiling(baseline_cost)

        # 1. Structural & graph analysis (fast structural pass; heavy centralities skipped inside fitness loop)
        analysis = NetworkAnalyzer.analyze(topo, include_heavy_metrics=False)

        # 2. Baseline traffic flow simulation
        sim = SimulationEngine.run(
            topo,
            SimulationRequest(
                routing_strategy=routing_strategy,
                random_seed=random_seed,
            ),
        )

        # 3. Failure resilience evaluation across failure scenarios
        failure_results: List[FailureScenarioResult] = []
        for spec in failure_scenarios:
            if check_deadline:
                check_deadline()
            f_res = FailureEngine.evaluate_scenario(
                topo=topo,
                spec=spec,
                baseline_sim=sim,
                routing_strategy=routing_strategy,
                random_seed=random_seed,
            )
            failure_results.append(f_res)

        # --- HARD CONSTRAINTS (never bypassed by weighted fitness) ---
        violations: List[str] = []

        # Valid topology structure
        seen_pairs = set()
        for lk in topo.links.values():
            if lk.source == lk.target:
                violations.append(f"Self-loop on {lk.source}")
            if lk.source not in topo.nodes or lk.target not in topo.nodes:
                violations.append(f"Link {lk.link_id} references missing endpoint")
            pair = (lk.source, lk.target) if topo.is_directed else tuple(sorted((lk.source, lk.target)))
            if pair in seen_pairs:
                violations.append(f"Duplicate link between {lk.source} and {lk.target}")
            seen_pairs.add(pair)
            if lk.bandwidth_mbps < constraints.min_link_bandwidth_mbps:
                violations.append(
                    f"Link {lk.link_id} bandwidth {lk.bandwidth_mbps:.0f} Mbps < minimum {constraints.min_link_bandwidth_mbps:.0f} Mbps"
                )

        # Endpoint connectivity
        g = topo.to_networkx(active_only=True)
        for d in topo.demands:
            if d.source not in g or d.destination not in g or not nx.has_path(g, d.source, d.destination):
                violations.append(f"Demand {d.demand_id} ({d.source}->{d.destination}) disconnected")

        if constraints.require_full_connectivity and not analysis.is_connected:
            violations.append(
                f"Topology is not fully connected ({analysis.connected_components} component(s))"
            )

        if total_cost > max_budget:
            violations.append(f"Total cost {total_cost} exceeds budget {max_budget}")

        if sim.constraint_delivery_ratio < constraints.min_delivery_ratio:
            violations.append(
                f"Traffic delivery ratio {sim.constraint_delivery_ratio} < required {constraints.min_delivery_ratio}"
            )

        if (
            constraints.max_articulation_points is not None
            and len(analysis.articulation_points) > constraints.max_articulation_points
        ):
            violations.append(
                f"Articulation points ({len(analysis.articulation_points)}) > max allowed ({constraints.max_articulation_points})"
            )

        if constraints.require_two_edge_connected and analysis.min_edge_cut < 2:
            violations.append(f"Minimum edge cut is {analysis.min_edge_cut} (< 2 required)")

        feasible = len(violations) == 0

        # --- NORMALIZED SOFT OBJECTIVES in [0.0, 1.0] (higher = better) ---
        # A. Performance Score: traffic delivery + latency efficiency
        e2e_lat = sim.average_end_to_end_latency_ms
        if e2e_lat is None or e2e_lat <= 0:
            latency_score = 0.0 if topo.demands else 0.5
        else:
            ref_lat = max(e2e_lat if baseline_latency_ms is None else baseline_latency_ms, 1.0)
            latency_score = ref_lat / (ref_lat + e2e_lat)
        performance_score = _clamp01(0.55 * sim.delivery_ratio + 0.45 * latency_score)

        # B. Resilience Score: performance & connectivity across failure scenarios
        if failure_results:
            mean_fail_del = sum(r.delivery_ratio for r in failure_results) / len(failure_results)
            worst_fail_del = min(r.delivery_ratio for r in failure_results)
            conn_frac = sum(1.0 for r in failure_results if r.is_connected) / len(failure_results)
            resilience_score = _clamp01(
                0.50 * mean_fail_del + 0.30 * worst_fail_del + 0.20 * conn_frac
            )
        else:
            mean_fail_del = sim.delivery_ratio
            worst_fail_del = sim.delivery_ratio
            spof_ratio = 1.0 - (len(analysis.articulation_points) / max(len(topo.nodes), 1))
            resilience_score = _clamp01(spof_ratio)

        # C. Reliability Score: structural redundancy + link reliability, scaled by connectivity
        n_nodes = max(len(topo.nodes), 1)
        spanning_edges = max(n_nodes - 1, 1)
        no_ap_ratio = _clamp01(1.0 - (len(analysis.articulation_points) / n_nodes))
        no_bridge_ratio = _clamp01(1.0 - (len(analysis.bridge_links) / spanning_edges))
        active_rels = [lk.reliability for lk in topo.links.values() if lk.status == "active"]
        avg_rel = sum(active_rels) / len(active_rels) if active_rels else 0.0
        # Scale link reliability from [0.95, 1.0] to [0, 1] while preserving boundedness
        scaled_rel = _clamp01((avg_rel - 0.95) / 0.05) if avg_rel >= 0.95 else _clamp01(avg_rel * 0.5)
        conn_penalty = 1.0 if analysis.is_connected else (0.5 / max(analysis.connected_components, 2))
        reliability_score = _clamp01(
            (0.40 * no_ap_ratio + 0.40 * no_bridge_ratio + 0.20 * scaled_rel) * conn_penalty
        )

        # D. Bandwidth Efficiency Score: bottleneck headroom + top-loaded link balance, scaled by delivery
        active_utils = sorted(
            [lr.utilization for lr in sim.link_results if lr.congestion_level != "failed"],
            reverse=True,
        )
        top_utils = active_utils[:3]
        top_avg_util = sum(top_utils) / len(top_utils) if top_utils else 0.0
        headroom = _clamp01(1.0 - sim.max_link_utilization)
        top_headroom = _clamp01(1.0 - top_avg_util)
        overload_penalty = min(0.5, 0.15 * len(sim.overloaded_links))
        raw_bw_eff = _clamp01(0.65 * headroom + 0.35 * top_headroom - overload_penalty)
        bw_eff_score = _clamp01(raw_bw_eff * sim.delivery_ratio)

        # E. Cost Efficiency Score: normalized against budget ceiling
        cost_ratio = total_cost / max(max_budget, 1.0)
        cost_eff_score = _clamp01(1.0 - 0.65 * min(cost_ratio, 1.5))

        weighted_fitness = _clamp01(
            w.performance * performance_score
            + w.resilience * resilience_score
            + w.reliability * reliability_score
            + w.bandwidth_efficiency * bw_eff_score
            + w.cost_efficiency * cost_eff_score
        )

        # Strictly penalize infeasible candidates so feasible designs always rank higher
        if not feasible:
            weighted_fitness = round(max(0.0, weighted_fitness * 0.35 - 0.05 * len(violations)), 4)

        scores = ObjectiveScores(
            performance_score=round(performance_score, 4),
            resilience_score=round(resilience_score, 4),
            reliability_score=round(reliability_score, 4),
            bandwidth_efficiency_score=round(bw_eff_score, 4),
            cost_efficiency_score=round(cost_eff_score, 4),
            weighted_fitness=round(weighted_fitness, 4),
            feasible=feasible,
            constraint_violations=violations,
        )

        return EvaluationOutcome(
            topology=topo,
            analysis=analysis,
            simulation=sim,
            failure_results=failure_results,
            scores=scores,
            total_cost=total_cost,
            worst_case_delivery_ratio=round(worst_fail_del, 4),
            mean_failure_delivery_ratio=round(mean_fail_del, 4),
        )


def nsga2_pareto_ranks(outcomes: List[EvaluationOutcome]) -> List[List[int]]:
    """Extension point for NSGA-II multi-objective Pareto optimization.

    Ranks feasible candidates using fast non-dominated sorting across the 5 normalized
    objectives: (performance, resilience, reliability, bandwidth_efficiency, cost_efficiency).
    Returns a list of Pareto fronts (each front is a list of indices into `outcomes`).
    """
    n = len(outcomes)
    if n == 0:
        return []

    def obj_vec(o: EvaluationOutcome) -> Tuple[float, float, float, float, float]:
        s = o.scores
        if not s.feasible:
            return (-1.0, -1.0, -1.0, -1.0, -1.0)
        return (
            s.performance_score,
            s.resilience_score,
            s.reliability_score,
            s.bandwidth_efficiency_score,
            s.cost_efficiency_score,
        )

    vectors = [obj_vec(o) for o in outcomes]
    domination_count = [0] * n
    dominates: List[List[int]] = [[] for _ in range(n)]
    fronts: List[List[int]] = [[]]

    for p in range(n):
        vp = vectors[p]
        for q in range(n):
            if p == q:
                continue
            vq = vectors[q]
            if all(vp[k] >= vq[k] for k in range(5)) and any(vp[k] > vq[k] for k in range(5)):
                dominates[p].append(q)
            elif all(vq[k] >= vp[k] for k in range(5)) and any(vq[k] > vp[k] for k in range(5)):
                domination_count[p] += 1
        if domination_count[p] == 0:
            fronts[0].append(p)

    i = 0
    while i < len(fronts) and fronts[i]:
        next_front: List[int] = []
        for p in fronts[i]:
            for q in dominates[p]:
                domination_count[q] -= 1
                if domination_count[q] == 0:
                    next_front.append(q)
        i += 1
        if next_front:
            fronts.append(next_front)

    return fronts


def _clamp01(value: float) -> float:
    if math.isnan(value) or math.isinf(value):
        return 0.0
    return max(0.0, min(1.0, float(value)))
