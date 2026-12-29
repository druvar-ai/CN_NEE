"""Pydantic v2 schemas for the Autonomous Network Optimization Agent."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Annotated, Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.schemas.optimization import (
    FailureSuiteOptions,
    ObjectiveScores,
    ObjectiveWeights,
    OptimizationConstraints,
    OptimizationMethod,
    RecommendationItem,
)
from app.schemas.simulation import RoutingStrategy


class AgentState(str, Enum):
    PENDING = "PENDING"
    VALIDATING_INPUT = "VALIDATING_INPUT"
    ANALYZING = "ANALYZING"
    DIAGNOSING = "DIAGNOSING"
    PLANNING = "PLANNING"
    SELECTING_STRATEGY = "SELECTING_STRATEGY"
    CONFIGURING = "CONFIGURING"
    OPTIMIZING = "OPTIMIZING"
    EVALUATING = "EVALUATING"
    ADAPTING = "ADAPTING"
    VALIDATING_RESULT = "VALIDATING_RESULT"
    EXPLAINING = "EXPLAINING"
    GENERATING_REPORT = "GENERATING_REPORT"
    COMPLETED = "COMPLETED"
    NO_FEASIBLE_SOLUTION_FOUND = "NO_FEASIBLE_SOLUTION_FOUND"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"


class AgentGoalPreset(str, Enum):
    BALANCED = "balanced"
    PERFORMANCE = "performance"
    RESILIENCE = "resilience"
    RELIABILITY = "reliability"
    COST_EFFICIENT = "cost_efficient"
    CONGESTION_REDUCTION = "congestion_reduction"
    CUSTOM = "custom"


GOAL_PRESETS: Dict[AgentGoalPreset, Dict[str, Any]] = {
    AgentGoalPreset.BALANCED: {
        "label": "Balanced Optimization",
        "description": "Equal priority on performance and resilience with balanced reliability, bandwidth, and cost.",
        "weights": ObjectiveWeights(
            performance=0.25, resilience=0.25, reliability=0.20, bandwidth_efficiency=0.15, cost_efficiency=0.15
        ),
        "default_budget_multiplier": 1.6,
        "default_min_delivery_ratio": 0.95,
    },
    AgentGoalPreset.PERFORMANCE: {
        "label": "Performance Optimization",
        "description": "Prioritizes traffic delivery ratio and lowest end-to-end latency.",
        "weights": ObjectiveWeights(
            performance=0.45, resilience=0.15, reliability=0.10, bandwidth_efficiency=0.20, cost_efficiency=0.10
        ),
        "default_budget_multiplier": 1.7,
        "default_min_delivery_ratio": 0.98,
    },
    AgentGoalPreset.RESILIENCE: {
        "label": "Maximum Resilience",
        "description": "Prioritizes survival under link/node outages and eliminates single points of failure.",
        "weights": ObjectiveWeights(
            performance=0.15, resilience=0.45, reliability=0.20, bandwidth_efficiency=0.10, cost_efficiency=0.10
        ),
        "default_budget_multiplier": 1.8,
        "default_min_delivery_ratio": 0.95,
    },
    AgentGoalPreset.RELIABILITY: {
        "label": "Reliability Improvement",
        "description": "Prioritizes structural redundancy (zero bridges/APs) and high-reliability links.",
        "weights": ObjectiveWeights(
            performance=0.15, resilience=0.25, reliability=0.40, bandwidth_efficiency=0.10, cost_efficiency=0.10
        ),
        "default_budget_multiplier": 1.7,
        "default_min_delivery_ratio": 0.95,
    },
    AgentGoalPreset.COST_EFFICIENT: {
        "label": "Cost-Efficient Optimization",
        "description": "Maximizes infrastructure savings while preserving hard connectivity and delivery constraints.",
        "weights": ObjectiveWeights(
            performance=0.15, resilience=0.15, reliability=0.15, bandwidth_efficiency=0.15, cost_efficiency=0.40
        ),
        "default_budget_multiplier": 1.25,
        "default_min_delivery_ratio": 0.90,
    },
    AgentGoalPreset.CONGESTION_REDUCTION: {
        "label": "Congestion Reduction",
        "description": "Prioritizes bottleneck headroom, low utilization, and smooth queuing delay.",
        "weights": ObjectiveWeights(
            performance=0.25, resilience=0.15, reliability=0.10, bandwidth_efficiency=0.40, cost_efficiency=0.10
        ),
        "default_budget_multiplier": 1.7,
        "default_min_delivery_ratio": 0.95,
    },
    AgentGoalPreset.CUSTOM: {
        "label": "Custom Objectives",
        "description": "Uses explicitly provided objective weights and constraints.",
        "weights": ObjectiveWeights(
            performance=0.25, resilience=0.25, reliability=0.20, bandwidth_efficiency=0.15, cost_efficiency=0.15
        ),
        "default_budget_multiplier": 1.6,
        "default_min_delivery_ratio": 0.95,
    },
}


class AgentRunRequest(FailureSuiteOptions):
    topology_id: str = Field(..., min_length=1, max_length=64)
    goal_preset: AgentGoalPreset = AgentGoalPreset.BALANCED
    weights: Optional[ObjectiveWeights] = None
    constraints: Optional[OptimizationConstraints] = None
    routing_strategy: RoutingStrategy = RoutingStrategy.CAPACITY_AWARE
    evaluation_budget: int = Field(default=120, ge=30, le=2000)
    max_attempts: int = Field(default=3, ge=1, le=5)
    random_seed: int = Field(default=42, ge=0, le=2_147_483_647)
    time_limit_seconds: Optional[float] = Field(default=60.0, gt=1.0, le=600.0)
    target_fitness: Optional[float] = Field(default=None, gt=0.0, le=1.0)
    auto_select_strategy: bool = True
    use_history: bool = True
    history_run_ids: Optional[List[Annotated[str, Field(min_length=1, max_length=64)]]] = Field(default=None, max_length=24)
    preferred_method: Optional[OptimizationMethod] = None
    allow_synthetic_demands: bool = False


class AgentDiagnosisItem(BaseModel):
    finding_id: str
    category: str
    severity: str  # critical, high, medium, low, info
    affected_elements: List[str] = Field(default_factory=list)
    metrics: Dict[str, Any] = Field(default_factory=dict)
    threshold_used: str = ""
    explanation: str
    priority: int = 3  # 1 highest .. 5 lowest


class AgentStrategyDecision(BaseModel):
    selected_method: str
    alternative_methods: List[str] = Field(default_factory=list)
    scores: Dict[str, float] = Field(default_factory=dict)
    network_features: Dict[str, Any] = Field(default_factory=dict)
    rationale: str
    policy_name: str
    params: Dict[str, Any] = Field(default_factory=dict)
    eval_allocation: int = 0


class HistoricalCase(BaseModel):
    run_id: str
    topology_fingerprint: str
    similarity: float
    seed: int
    method: str
    locked: bool
    budget_shift: int = 0
    feasible: bool
    gain: Optional[float]
    first_feasible: bool
    first_gain: Optional[float]
    evaluations: int
    attempts: int


class HistoricalDecision(BaseModel):
    policy_version: str
    feature_version: str = ""
    engine_version: str = ""
    context_key: str
    features: Dict[str, float]
    mode: str
    heuristic_method: str
    selected_method: str
    heuristic_scores: Dict[str, float]
    adjusted_scores: Dict[str, float]
    default_allocations: List[int]
    cases: List[HistoricalCase] = Field(default_factory=list)
    evidence_digest: str = ""
    method_stats: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    paired_wins: Dict[str, int] = Field(default_factory=dict)
    pair_count: int = 0
    confidence: str = "insufficient"
    budget_shift: int = 0
    retry_samples: int = 0
    useful_retries: int = 0
    split_pairs: int = 0
    split_wins: int = 0
    explanation: str = ""


class AgentPlan(BaseModel):
    history: Optional[HistoricalDecision] = None
    plan_id: str
    goal_preset: str
    analysis_tools: List[str]
    simulation_strategy: str
    failure_suite_size: int
    initial_strategy: str
    initial_params: Dict[str, Any]
    total_eval_budget: int
    attempt_allocations: List[int]
    validation_checks: List[str]
    adaptation_rules: List[str]
    termination_conditions: List[str]
    rationale: str


class AgentBudgetSummary(BaseModel):
    total_authorized: int
    reserved_validation: int
    validation_evals: int = 0
    baseline_evals: int
    attempt_evals_used: int
    total_used: int
    remaining: int
    cache_hits: int
    attempts_used: int
    max_attempts: int
    elapsed_seconds: float
    time_limit_seconds: Optional[float] = None


class AgentStepRead(BaseModel):
    sequence: int
    stage: str
    event_type: str
    decision: str
    supporting_metrics: Dict[str, Any] = Field(default_factory=dict)
    policy_name: str = ""
    alternative_action: Optional[str] = None
    tool_invoked: Optional[str] = None
    duration_ms: float = 0.0
    outcome: str = "ok"
    created_at: datetime


class AgentAttemptRead(BaseModel):
    attempt_number: int
    method: str
    seed: int
    params: Dict[str, Any] = Field(default_factory=dict)
    evals_allocated: int
    evals_used: int
    cache_hits: int
    initial_fitness: float
    final_fitness: float
    feasible: bool
    violations: List[str] = Field(default_factory=list)
    stagnated: bool = False
    duration_ms: float = 0.0
    adaptive_decision: str = ""
    rationale: str = ""
    created_at: datetime


class AgentValidationEvidence(BaseModel):
    passed: bool
    structure_valid: bool
    constraints_satisfied: bool
    cost_within_budget: bool
    delivery_meets_minimum: bool
    connectivity_satisfied: bool
    metrics_consistent: bool
    original_snapshot_unchanged: bool
    violations: List[str] = Field(default_factory=list)
    recomputed_fitness: float
    reported_fitness: float
    checks: Dict[str, Any] = Field(default_factory=dict)


class AgentResultRead(BaseModel):
    run_id: str
    recommended_feasible: bool
    initial_score: float
    final_score: float
    initial_metrics: Dict[str, Any]
    final_metrics: Dict[str, Any]
    initial_objective_scores: ObjectiveScores
    final_objective_scores: ObjectiveScores
    original_topology: Optional[Dict[str, Any]] = None
    optimized_topology: Optional[Dict[str, Any]] = None
    best_infeasible: Optional[Dict[str, Any]] = None
    recommendations: List[RecommendationItem] = Field(default_factory=list)
    validation: AgentValidationEvidence
    termination_reason: str


class AgentRunSummary(BaseModel):
    id: str
    topology_id: Optional[str]
    topology_name: str
    goal_preset: str
    status: str
    outcome: str
    current_stage: str
    progress: float
    current_attempt: int
    max_attempts: int
    active_strategy: Optional[str]
    best_feasible_fitness: Optional[float]
    eval_budget_total: int
    evals_used: int
    created_at: datetime
    started_at: Optional[datetime]
    completed_at: Optional[datetime]


class AgentRunRead(AgentRunSummary):
    cache_hits: int = 0
    input_fingerprint: str = ""
    effective_config: Dict[str, Any] = Field(default_factory=dict)
    diagnosis: List[AgentDiagnosisItem] = Field(default_factory=list)
    plan: Optional[AgentPlan] = None
    budget_summary: Optional[AgentBudgetSummary] = None
    termination_reason: Optional[str] = None
    error_message: Optional[str] = None
