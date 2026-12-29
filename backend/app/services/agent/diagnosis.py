"""Automated network diagnosis using real NEE analysis, simulation, and failure metrics."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from app.schemas.agent import AgentDiagnosisItem
from app.schemas.analysis import NetworkAnalysisReport
from app.schemas.optimization import OptimizationConstraints
from app.schemas.simulation import FailureLabReport, SimulationResult
from app.services.fitness_engine import EvaluationOutcome
from app.services.topology_manager import InMemoryTopology


@dataclass(frozen=True)
class DiagnosisThresholds:
    high_utilization: float = 0.85
    critical_utilization: float = 0.95
    low_density: float = 0.25
    high_latency_ms: float = 25.0
    weak_failure_delivery: float = 0.80
    critical_failure_delivery: float = 0.50
    budget_tight_ratio: float = 0.85


class NetworkDiagnoser:
    """Produces structured, threshold-documented diagnosis findings from real tool outputs."""

    def __init__(self, thresholds: DiagnosisThresholds | None = None) -> None:
        self.thresholds = thresholds or DiagnosisThresholds()

    def diagnose(
        self,
        topo: InMemoryTopology,
        analysis: NetworkAnalysisReport,
        simulation: SimulationResult,
        failures: FailureLabReport,
        initial_eval: EvaluationOutcome,
        constraints: OptimizationConstraints,
    ) -> tuple[List[AgentDiagnosisItem], Dict[str, object]]:
        t = self.thresholds
        items: List[AgentDiagnosisItem] = []
        seq = 0

        def add(
            category: str,
            severity: str,
            affected: List[str],
            metrics: Dict[str, object],
            threshold: str,
            explanation: str,
            priority: int,
        ) -> None:
            nonlocal seq
            seq += 1
            items.append(
                AgentDiagnosisItem(
                    finding_id=f"DIAG-{seq:02d}",
                    category=category,
                    severity=severity,
                    affected_elements=affected,
                    metrics=metrics,
                    threshold_used=threshold,
                    explanation=explanation,
                    priority=priority,
                )
            )

        n = len(topo.nodes)
        m = len(topo.links)
        max_possible_edges = max(1, n * (n - 1) if topo.is_directed else (n * (n - 1)) // 2)
        density = round(m / max_possible_edges, 4)

        if not analysis.is_connected:
            add(
                category="connectivity",
                severity="critical",
                affected=[",".join(c) for c in analysis.component_groups],
                metrics={"connected_components": analysis.connected_components, "active_nodes": analysis.active_nodes},
                threshold="connected_components == 1",
                explanation=f"Graph is partitioned into {analysis.connected_components} connected components.",
                priority=1,
            )

        if analysis.articulation_points:
            add(
                category="single_point_of_failure",
                severity="high" if len(analysis.articulation_points) >= 2 else "medium",
                affected=list(analysis.articulation_points),
                metrics={"articulation_point_count": len(analysis.articulation_points), "node_count": n},
                threshold="articulation_points > 0 (heuristic structural rule)",
                explanation=(
                    f"Detected {len(analysis.articulation_points)} articulation point(s) whose failure partitions the graph."
                ),
                priority=1,
            )

        if analysis.bridge_links:
            add(
                category="bridge_links",
                severity="high" if len(analysis.bridge_links) >= 2 else "medium",
                affected=list(analysis.bridge_links),
                metrics={"bridge_count": len(analysis.bridge_links), "link_count": m},
                threshold="bridge_links > 0",
                explanation=f"Detected {len(analysis.bridge_links)} bridge link(s) lacking alternate parallel paths.",
                priority=1,
            )

        if simulation.overloaded_links:
            add(
                category="congestion_bottleneck",
                severity="high",
                affected=list(simulation.overloaded_links),
                metrics={"max_link_utilization": simulation.max_link_utilization, "overloaded_count": len(simulation.overloaded_links)},
                threshold=f"utilization >= {t.critical_utilization:.2f}",
                explanation=f"{len(simulation.overloaded_links)} link(s) are overloaded (>= {t.critical_utilization*100:.0f}% utilization).",
                priority=2,
            )
        elif simulation.max_link_utilization >= t.high_utilization:
            add(
                category="elevated_utilization",
                severity="medium",
                affected=list(simulation.elevated_links),
                metrics={"max_link_utilization": simulation.max_link_utilization},
                threshold=f"utilization >= {t.high_utilization:.2f}",
                explanation=f"Peak link utilization reached {simulation.max_link_utilization*100:.1f}%.",
                priority=3,
            )

        if simulation.constraint_delivery_ratio < constraints.min_delivery_ratio:
            add(
                category="delivery_deficit",
                severity="critical",
                affected=[f.demand_id for f in simulation.flow_results if f.status != "served"],
                metrics={
                    "delivery_ratio": simulation.constraint_delivery_ratio,
                    "required_min_delivery_ratio": constraints.min_delivery_ratio,
                    "unmet_mbps": simulation.total_unmet_mbps,
                },
                threshold=f"delivery_ratio >= {constraints.min_delivery_ratio:.2f}",
                explanation=(
                    f"Baseline delivery ratio ({simulation.constraint_delivery_ratio*100:.6f}%) is below required "
                    f"({constraints.min_delivery_ratio*100:.6f}%); {simulation.total_unmet_mbps:.1f} Mbps unmet."
                ),
                priority=1,
            )

        if (
            simulation.average_end_to_end_latency_ms is not None
            and simulation.average_end_to_end_latency_ms >= t.high_latency_ms
        ):
            add(
                category="high_latency",
                severity="medium",
                affected=[],
                metrics={
                    "average_end_to_end_latency_ms": simulation.average_end_to_end_latency_ms,
                    "average_congestion_delay_ms": simulation.average_congestion_delay_ms,
                },
                threshold=f"avg_e2e_latency_ms >= {t.high_latency_ms:.1f}",
                explanation=f"Average end-to-end latency is {simulation.average_end_to_end_latency_ms:.2f} ms.",
                priority=3,
            )

        if failures.worst_case_delivery_ratio < t.critical_failure_delivery:
            add(
                category="failure_resilience",
                severity="critical",
                affected=[failures.worst_case_scenario] if failures.worst_case_scenario else [],
                metrics={
                    "worst_case_delivery_ratio": failures.worst_case_delivery_ratio,
                    "avg_failure_delivery_ratio": failures.average_delivery_ratio_under_failure,
                    "scenarios_tested": failures.scenarios_tested,
                },
                threshold=f"worst_case_delivery_ratio < {t.critical_failure_delivery:.2f}",
                explanation=(
                    f"Under single-failure stress ({failures.worst_case_scenario}), delivery collapses to "
                    f"{failures.worst_case_delivery_ratio*100:.1f}%."
                ),
                priority=1,
            )
        elif failures.worst_case_delivery_ratio < t.weak_failure_delivery:
            add(
                category="failure_resilience",
                severity="high",
                affected=[failures.worst_case_scenario] if failures.worst_case_scenario else [],
                metrics={
                    "worst_case_delivery_ratio": failures.worst_case_delivery_ratio,
                    "avg_failure_delivery_ratio": failures.average_delivery_ratio_under_failure,
                },
                threshold=f"worst_case_delivery_ratio < {t.weak_failure_delivery:.2f}",
                explanation=(
                    f"Worst-case failure delivery ratio is {failures.worst_case_delivery_ratio*100:.1f}%."
                ),
                priority=2,
            )

        if analysis.low_redundancy_pairs:
            add(
                category="weak_alternative_paths",
                severity="medium",
                affected=list(analysis.low_redundancy_pairs[:10]),
                metrics={"low_redundancy_pair_count": len(analysis.low_redundancy_pairs)},
                threshold="edge_disjoint_paths >= 2",
                explanation=(
                    f"{len(analysis.low_redundancy_pairs)} endpoint pair(s) lack 2-edge-disjoint redundant paths."
                ),
                priority=2,
            )

        original_cost = topo.total_cost()
        max_budget = constraints.ceiling(original_cost)
        cost_ratio = original_cost / max_budget if max_budget else 1.0
        if cost_ratio >= t.budget_tight_ratio:
            add(
                category="tight_budget",
                severity="high" if cost_ratio >= 1.0 else "medium",
                affected=[],
                metrics={"baseline_cost": original_cost, "max_budget": max_budget, "cost_ratio": round(cost_ratio, 3)},
                threshold=f"baseline_cost / max_budget >= {t.budget_tight_ratio:.2f}",
                explanation=(
                    f"Baseline infrastructure cost {original_cost} uses {cost_ratio*100:.1f}% of the budget ({max_budget})."
                    if max_budget else f"No expenditure is authorized. Baseline infrastructure costs {original_cost}."
                ),
                priority=2,
            )

        if not initial_eval.scores.feasible:
            add(
                category="initial_infeasible",
                severity="critical",
                affected=[],
                metrics={"violation_count": len(initial_eval.scores.constraint_violations)},
                threshold="all hard constraints satisfied",
                explanation=(
                    "Initial topology violates hard constraint(s): "
                    + "; ".join(initial_eval.scores.constraint_violations[:4])
                ),
                priority=1,
            )

        if density <= t.low_density:
            add(
                category="sparse_topology",
                severity="info",
                affected=[],
                metrics={"node_count": n, "link_count": m, "density": density},
                threshold=f"density <= {t.low_density:.2f}",
                explanation=f"Topology is sparse (density={density:.3f}); structural link additions offer high leverage.",
                priority=4,
            )

        if not items:
            add(
                category="healthy_baseline",
                severity="info",
                affected=[],
                metrics={"node_count": n, "link_count": m, "density": density},
                threshold="no heuristic findings triggered",
                explanation="No critical structural or congestion issues detected in baseline diagnosis.",
                priority=5,
            )

        items.sort(key=lambda x: (x.priority, x.finding_id))
        features: Dict[str, object] = {
            "node_count": n,
            "link_count": m,
            "density": density,
            "is_connected": analysis.is_connected,
            "articulation_points": len(analysis.articulation_points),
            "bridge_links": len(analysis.bridge_links),
            "overloaded_links": len(simulation.overloaded_links),
            "delivery_ratio": simulation.constraint_delivery_ratio,
            "max_link_utilization": simulation.max_link_utilization,
            "worst_case_failure_delivery": failures.worst_case_delivery_ratio,
            "cost_ratio": round(cost_ratio, 3),
            "initial_feasible": initial_eval.scores.feasible,
            "initial_fitness": initial_eval.scores.weighted_fitness,
        }
        return items, features
