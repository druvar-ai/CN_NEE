"""Pydantic schemas for fitness, evolutionary optimization, comparison, and experiments."""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, model_validator

from app.schemas.simulation import FailureScenarioSpec, RoutingStrategy
from app.schemas.topology import LinkRead, NodeRead, TrafficDemandRead


class OptimizationMethod(str, Enum):
    GENETIC_ALGORITHM = "genetic_algorithm"
    RANDOM_SEARCH = "random_search"
    GREEDY = "greedy"


class ObjectiveWeights(BaseModel):
    performance: float = Field(default=0.25, ge=0.0, le=1.0)
    resilience: float = Field(default=0.25, ge=0.0, le=1.0)
    reliability: float = Field(default=0.20, ge=0.0, le=1.0)
    bandwidth_efficiency: float = Field(default=0.15, ge=0.0, le=1.0)
    cost_efficiency: float = Field(default=0.15, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _ensure_positive_sum(self):
        total = (
            self.performance
            + self.resilience
            + self.reliability
            + self.bandwidth_efficiency
            + self.cost_efficiency
        )
        if total <= 0:
            raise ValueError("At least one objective weight must be positive.")
        return self

    def normalized(self) -> "ObjectiveWeights":
        total = (
            self.performance
            + self.resilience
            + self.reliability
            + self.bandwidth_efficiency
            + self.cost_efficiency
        )
        return ObjectiveWeights(
            performance=self.performance / total,
            resilience=self.resilience / total,
            reliability=self.reliability / total,
            bandwidth_efficiency=self.bandwidth_efficiency / total,
            cost_efficiency=self.cost_efficiency / total,
        )


class OptimizationConstraints(BaseModel):
    max_budget: Optional[float] = Field(default=None, ge=0.0, allow_inf_nan=False)
    budget_multiplier: float = Field(default=1.6, ge=1.0, le=10.0)
    min_link_bandwidth_mbps: float = Field(default=100.0, gt=0.0)
    min_delivery_ratio: float = Field(default=0.95, ge=0.0, le=1.0)
    require_full_connectivity: bool = True
    max_articulation_points: Optional[int] = Field(default=None, ge=0)
    require_two_edge_connected: bool = False

    def ceiling(self, original_cost: float) -> float:
        if self.max_budget is not None:
            return self.max_budget
        return float(Decimal(str(original_cost)) * Decimal(str(self.budget_multiplier)))


class FailureSuiteOptions(BaseModel):
    failure_scenarios: List[FailureScenarioSpec] = Field(default_factory=list)
    max_failure_scenarios: int = Field(default=12, ge=1, le=50)

    @model_validator(mode="after")
    def check_suite_size(self):
        if len(self.failure_scenarios) > self.max_failure_scenarios:
            raise ValueError("Explicit failure suite exceeds max_failure_scenarios")
        return self


class OptimizationRequest(FailureSuiteOptions):
    topology_id: str
    method: OptimizationMethod = OptimizationMethod.GENETIC_ALGORITHM
    population_size: int = Field(default=24, ge=6, le=200)
    generations: int = Field(default=20, ge=2, le=200)
    mutation_rate: float = Field(default=0.65, ge=0.0, le=1.0)
    crossover_rate: float = Field(default=0.25, ge=0.0, le=1.0)
    elite_count: int = Field(default=2, ge=1, le=20)
    tournament_size: int = Field(default=3, ge=2, le=10)
    stagnation_limit: int = Field(default=8, ge=2, le=100)
    target_fitness: Optional[float] = Field(default=None, gt=0.0, le=1.0)
    random_seed: int = Field(default=42, ge=0, le=2_147_483_647)
    routing_strategy: RoutingStrategy = RoutingStrategy.CAPACITY_AWARE
    weights: ObjectiveWeights = Field(default_factory=ObjectiveWeights)
    constraints: OptimizationConstraints = Field(default_factory=OptimizationConstraints)
    apply_to_new_topology: bool = False


class ObjectiveScores(BaseModel):
    performance_score: float
    resilience_score: float
    reliability_score: float
    bandwidth_efficiency_score: float
    cost_efficiency_score: float
    weighted_fitness: float
    feasible: bool
    constraint_violations: List[str] = Field(default_factory=list)


class GenerationHistoryPoint(BaseModel):
    generation: int
    best_fitness: float
    average_fitness: float
    feasible_ratio: float
    best_cost: float
    best_latency_ms: Optional[float]
    best_resilience_score: float
    evaluated_candidates: int


class RecommendationItem(BaseModel):
    action: str  # ADD_LINK, REMOVE_LINK, UPGRADE_LINK, DOWNGRADE_LINK
    title: str
    target_id: str
    reasons: List[str]
    original_metric: Dict[str, Any]
    predicted_metric: Dict[str, Any]
    absolute_improvement: Dict[str, float]
    relative_improvement_pct: Dict[str, float]
    cost_delta: float
    trade_offs: List[str]
    relevant_failure_scenario: Optional[str] = None


class OptimizedTopologySnapshot(BaseModel):
    name: str
    is_directed: bool
    nodes: List[NodeRead]
    links: List[LinkRead]
    demands: List[TrafficDemandRead]


class OptimizationResultRead(BaseModel):
    job_id: str
    initial_score: float
    final_score: float
    feasible: bool
    evaluated_candidates: int
    runtime_seconds: float
    initial_objective_scores: ObjectiveScores
    objective_scores: ObjectiveScores
    initial_metrics: Dict[str, Any]
    final_metrics: Dict[str, Any]
    generation_history: List[GenerationHistoryPoint]
    optimized_topology: OptimizedTopologySnapshot
    recommendations: List[RecommendationItem]
    constraint_violations: List[str]


class OptimizationJobRead(BaseModel):
    id: str
    topology_id: str
    method: str
    status: str  # pending, running, completed, cancelled, failed
    progress: float
    current_generation: int
    total_generations: int
    config: Dict[str, Any]
    live_history: List[GenerationHistoryPoint] = Field(default_factory=list)
    error_message: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    result: Optional[OptimizationResultRead] = None


class BenchmarkComparisonRequest(FailureSuiteOptions):
    topology_id: str
    evaluation_budget: int = Field(default=160, ge=24, le=1500)
    repeats: int = Field(default=3, ge=1, le=10)
    base_seed: int = Field(default=42, ge=0, le=2_147_483_647)
    routing_strategy: RoutingStrategy = RoutingStrategy.CAPACITY_AWARE
    weights: ObjectiveWeights = Field(default_factory=ObjectiveWeights)
    constraints: OptimizationConstraints = Field(default_factory=OptimizationConstraints)


class MethodBenchmarkSummary(BaseModel):
    method: str
    runs: int
    best_score: float
    median_score: float
    mean_score: float
    runtime_seconds: float
    evaluations_per_run: int
    feasible_runs: int
    constraint_violations: List[str]
    normal_delivery_ratio: float
    normal_avg_latency_ms: Optional[float]
    worst_case_delivery_ratio: float
    final_cost: float
    trial_scores: List[float]
    trial_evaluations: List[int] = Field(default_factory=list)


class BenchmarkComparisonReport(BaseModel):
    topology_id: str
    topology_name: str
    evaluation_budget: int
    repeats: int
    initial_score: float
    winner_method: str
    methods: List[MethodBenchmarkSummary]
    notes: str


class ComparisonJobRead(BaseModel):
    id: str
    topology_id: str
    status: str  # pending, running, completed, cancelled, failed
    progress: float
    completed_steps: int
    total_steps: int
    status_message: str = ""
    config: Dict[str, Any] = Field(default_factory=dict)
    error_message: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    result: Optional[BenchmarkComparisonReport] = None


class ExperimentCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    description: str = Field(default="", max_length=2000)
    job_id: str


class ExperimentMetricRead(BaseModel):
    metric_name: str
    initial_value: float
    optimized_value: float
    unit: str
    delta: float


class ExperimentRead(BaseModel):
    id: str
    name: str
    description: str
    topology_id: Optional[str]
    topology_name: str
    job_id: Optional[str]
    method: str
    config_json: Dict[str, Any]
    summary_json: Dict[str, Any]
    created_at: datetime
    metrics: List[ExperimentMetricRead] = Field(default_factory=list)
