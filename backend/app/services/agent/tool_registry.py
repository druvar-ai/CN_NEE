"""Typed internal tool registry wrapping validated NEE computational services.

No arbitrary code execution, no shell execution, and no direct database writes.
All tools operate on in-memory topologies and return structured service outputs.
"""

from __future__ import annotations

import time
from typing import Callable, List, Optional, Tuple

from app.schemas.analysis import NetworkAnalysisReport
from app.schemas.optimization import (
    ObjectiveWeights,
    OptimizationConstraints,
    OptimizationRequest,
    RecommendationItem,
)
from app.schemas.simulation import (
    FailureLabReport,
    FailureScenarioSpec,
    FailureTestRequest,
    RoutingStrategy,
    SimulationRequest,
    SimulationResult,
)
from app.services.evolution_engine import EvolutionEngine
from app.services.failure_engine import FailureEngine
from app.services.fitness_engine import EvaluationOutcome, FitnessEngine
from app.services.network_analyzer import NetworkAnalyzer
from app.services.recommendation_engine import RecommendationEngine
from app.services.simulation_engine import SimulationEngine
from app.services.topology_manager import InMemoryTopology


SUPPORTED_TOOLS = (
    "network_analyzer",
    "traffic_simulator",
    "failure_simulator",
    "fitness_evaluator",
    "optimization_engine",
    "recommendation_engine",
)


class AgentToolRegistry:
    """Safe, typed, timed adapter layer over existing NEE computational engines."""

    def analyze(self, topo: InMemoryTopology, include_heavy_metrics: bool = True) -> Tuple[NetworkAnalysisReport, float]:
        t0 = time.perf_counter()
        result = NetworkAnalyzer.analyze(topo, include_heavy_metrics=include_heavy_metrics)
        return result, round((time.perf_counter() - t0) * 1000.0, 2)

    def simulate_traffic(
        self, topo: InMemoryTopology, request: SimulationRequest
    ) -> Tuple[SimulationResult, float]:
        t0 = time.perf_counter()
        result = SimulationEngine.run(topo, request)
        return result, round((time.perf_counter() - t0) * 1000.0, 2)

    def simulate_failures(
        self, topo: InMemoryTopology, request: FailureTestRequest, check_deadline: Optional[Callable[[], None]] = None
    ) -> Tuple[FailureLabReport, float]:
        t0 = time.perf_counter()
        result = FailureEngine.run_failure_suite(topo, request, check_deadline)
        return result, round((time.perf_counter() - t0) * 1000.0, 2)

    def evaluate_fitness(
        self,
        topo: InMemoryTopology,
        baseline_cost: float,
        baseline_latency_ms: float,
        weights: ObjectiveWeights,
        constraints: OptimizationConstraints,
        failure_scenarios: List[FailureScenarioSpec],
        routing_strategy: RoutingStrategy,
        random_seed: int,
        check_deadline: Optional[Callable[[], None]] = None,
    ) -> Tuple[EvaluationOutcome, float]:
        t0 = time.perf_counter()
        result = FitnessEngine.evaluate(
            topo=topo,
            baseline_cost=baseline_cost,
            baseline_latency_ms=baseline_latency_ms,
            weights=weights,
            constraints=constraints,
            failure_scenarios=failure_scenarios,
            routing_strategy=routing_strategy,
            random_seed=random_seed,
            check_deadline=check_deadline,
        )
        return result, round((time.perf_counter() - t0) * 1000.0, 2)

    def optimize(
        self,
        topo: InMemoryTopology,
        req: OptimizationRequest,
        max_evaluations: int,
        reference: Optional[Tuple[float, float]] = None,
        check_deadline: Optional[Callable[[], None]] = None,
        on_evaluation: Optional[Callable[[], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
    ) -> Tuple[dict, float]:
        t0 = time.perf_counter()
        output = EvolutionEngine.run_optimization(
            initial_topo=topo,
            req=req,
            cancel_check=cancel_check,
            max_evaluations=max_evaluations,
            reference=reference,
            check_deadline=check_deadline,
            on_evaluation=on_evaluation,
        )
        return output, round((time.perf_counter() - t0) * 1000.0, 2)

    def recommend(
        self, initial: EvaluationOutcome, optimized: EvaluationOutcome
    ) -> Tuple[List[RecommendationItem], float]:
        t0 = time.perf_counter()
        recs = RecommendationEngine.generate(initial, optimized)
        return recs, round((time.perf_counter() - t0) * 1000.0, 2)
