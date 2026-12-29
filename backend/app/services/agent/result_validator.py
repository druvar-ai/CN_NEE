"""Independent final validation of the agent's winning candidate topology."""

from __future__ import annotations

import hashlib
import json
from typing import Callable, Dict, List, Optional

from app.schemas.agent import AgentValidationEvidence
from app.schemas.optimization import ObjectiveWeights, OptimizationConstraints
from app.schemas.simulation import FailureScenarioSpec, RoutingStrategy
from app.schemas.topology import LinkCreate, NodeCreate, TrafficDemandCreate
from app.services.fitness_engine import EvaluationOutcome, FitnessEngine
from app.services.topology_manager import InMemoryTopology, TopologyManager


def snapshot_fingerprint(snapshot: Dict) -> str:
    """Compute stable SHA-256 fingerprint of an immutable topology/config snapshot."""
    canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class ResultValidator:
    """Independently re-verifies structure, constraints, and metric consistency."""

    def validate(
        self,
        candidate: InMemoryTopology,
        reported_eval: EvaluationOutcome,
        original_snapshot_fingerprint: str,
        current_snapshot_copy: Dict,
        baseline_cost: float,
        baseline_latency_ms: float,
        weights: ObjectiveWeights,
        constraints: OptimizationConstraints,
        failure_scenarios: List[FailureScenarioSpec],
        routing_strategy: RoutingStrategy,
        random_seed: int,
        check_deadline: Optional[Callable[[], None]] = None,
        on_validation: Optional[Callable[[], None]] = None,
    ) -> tuple[AgentValidationEvidence, EvaluationOutcome]:
        # 1. Structure validation
        struct_res = TopologyManager.validate_components(
            nodes=[
                NodeCreate(
                    node_id=n.node_id,
                    name=n.name,
                    device_type=n.device_type,
                    processing_capacity_mbps=n.processing_capacity_mbps,
                    status=n.status,
                    location=n.location,
                    cost=n.cost,
                    x=n.x,
                    y=n.y,
                    metadata_json=n.metadata_json,
                )
                for n in candidate.nodes.values()
            ],
            links=[
                LinkCreate(
                    link_id=l.link_id,
                    source=l.source,
                    target=l.target,
                    bandwidth_mbps=l.bandwidth_mbps,
                    latency_ms=l.latency_ms,
                    cost=l.cost,
                    reliability=l.reliability,
                    status=l.status,
                )
                for l in candidate.links.values()
            ],
            demands=[
                TrafficDemandCreate(
                    demand_id=d.demand_id,
                    source=d.source,
                    destination=d.destination,
                    bandwidth_mbps=d.bandwidth_mbps,
                    priority=d.priority,
                    packet_size_bytes=d.packet_size_bytes,
                    volume_gb=d.volume_gb,
                )
                for d in candidate.demands
            ],
            is_directed=candidate.is_directed,
        )

        # 2. Independent fitness + simulation + failure recomputation
        if check_deadline:
            check_deadline()
        if on_validation:
            on_validation()
        recomputed = FitnessEngine.evaluate(
            topo=candidate.clone(),
            baseline_cost=baseline_cost,
            baseline_latency_ms=baseline_latency_ms,
            weights=weights,
            constraints=constraints,
            failure_scenarios=failure_scenarios,
            routing_strategy=routing_strategy,
            random_seed=random_seed,
            check_deadline=check_deadline,
        )

        max_budget = constraints.ceiling(baseline_cost)
        cost_ok = recomputed.total_cost <= max_budget
        delivery_ok = recomputed.simulation.constraint_delivery_ratio >= constraints.min_delivery_ratio
        connectivity_ok = (not constraints.require_full_connectivity) or recomputed.analysis.is_connected
        metrics_consistent = abs(recomputed.scores.weighted_fitness - reported_eval.scores.weighted_fitness) <= 1e-4
        snapshot_unchanged = snapshot_fingerprint(current_snapshot_copy) == original_snapshot_fingerprint

        violations = list(struct_res.errors) + list(recomputed.scores.constraint_violations)
        constraints_ok = recomputed.scores.feasible and cost_ok and delivery_ok and connectivity_ok
        passed = (
            struct_res.valid
            and constraints_ok
            and metrics_consistent
            and snapshot_unchanged
        )

        evidence = AgentValidationEvidence(
            passed=passed,
            structure_valid=struct_res.valid,
            constraints_satisfied=constraints_ok,
            cost_within_budget=cost_ok,
            delivery_meets_minimum=delivery_ok,
            connectivity_satisfied=connectivity_ok,
            metrics_consistent=metrics_consistent,
            original_snapshot_unchanged=snapshot_unchanged,
            violations=violations,
            recomputed_fitness=recomputed.scores.weighted_fitness,
            reported_fitness=reported_eval.scores.weighted_fitness,
            checks={
                "total_cost": recomputed.total_cost,
                "max_budget": max_budget,
                "delivery_ratio": recomputed.simulation.constraint_delivery_ratio,
                "min_delivery_ratio": constraints.min_delivery_ratio,
                "is_connected": recomputed.analysis.is_connected,
                "articulation_points": len(recomputed.analysis.articulation_points),
                "bridge_links": len(recomputed.analysis.bridge_links),
                "worst_case_failure_delivery": recomputed.worst_case_delivery_ratio,
            },
        )
        return evidence, recomputed
