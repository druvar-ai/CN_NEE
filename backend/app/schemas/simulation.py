"""Pydantic schemas for traffic simulation and failure injection."""

from enum import Enum
from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class RoutingStrategy(str, Enum):
    SHORTEST_LATENCY = "shortest_latency"
    ECMP = "ecmp"
    CAPACITY_AWARE = "capacity_aware"


class SimulationRequest(BaseModel):
    routing_strategy: RoutingStrategy = RoutingStrategy.CAPACITY_AWARE
    random_seed: int = Field(default=42, ge=0, le=2_147_483_647)
    traffic_scale: float = Field(default=1.0, gt=0.0, le=20.0)
    queue_factor_ms: float = Field(default=2.5, ge=0.0, le=100.0)
    allow_path_splitting: bool = True


class LinkUtilizationResult(BaseModel):
    link_id: str
    source: str
    target: str
    bandwidth_mbps: float
    allocated_mbps: float
    utilization: float
    base_latency_ms: float
    estimated_congestion_delay_ms: float
    effective_latency_ms: float
    status: str
    congestion_level: str  # healthy, elevated, overloaded, failed


class FlowSimulationResult(BaseModel):
    demand_id: str
    source: str
    destination: str
    requested_mbps: float
    delivered_mbps: float
    unmet_mbps: float
    delivery_ratio: float
    priority: str
    paths_used: List[List[str]]
    base_latency_ms: Optional[float]
    estimated_congestion_delay_ms: Optional[float]
    estimated_end_to_end_latency_ms: Optional[float]
    status: str  # served, partial, unserved


class SimulationResult(BaseModel):
    topology_id: str
    routing_strategy: RoutingStrategy
    random_seed: int
    simulation_mode: str = "deterministic_flow_model"
    model_disclaimer: str = (
        "Deterministic graph flow-allocation model with M/M/1-inspired congestion delay estimates; "
        "not packet-level discrete-event or Mininet emulation."
    )
    total_demands: int
    served_demands: int
    partial_demands: int
    unserved_demands: int
    total_requested_mbps: float
    total_delivered_mbps: float
    total_unmet_mbps: float
    delivery_ratio: float
    # Keep the existing rounded API value for charts and historical soft scoring.
    unrounded_delivery_ratio: Optional[float] = None

    @property
    def constraint_delivery_ratio(self) -> float:
        return self.delivery_ratio if self.unrounded_delivery_ratio is None else self.unrounded_delivery_ratio

    average_base_latency_ms: Optional[float]
    average_congestion_delay_ms: Optional[float]
    average_end_to_end_latency_ms: Optional[float]
    max_link_utilization: float
    average_link_utilization: float
    overloaded_links: List[str]
    elevated_links: List[str]
    node_loads_mbps: Dict[str, float]
    link_results: List[LinkUtilizationResult]
    flow_results: List[FlowSimulationResult]


class FailureScenarioType(str, Enum):
    SINGLE_NODE = "single_node"
    SINGLE_LINK = "single_link"
    MULTI_NODE = "multi_node"
    MULTI_LINK = "multi_link"
    BANDWIDTH_REDUCTION = "bandwidth_reduction"
    TRAFFIC_SURGE = "traffic_surge"
    LATENCY_INCREASE = "latency_increase"
    COMBINED = "combined"


class FailureScenarioSpec(BaseModel):
    scenario_id: Optional[str] = None
    name: str = Field(..., min_length=1, max_length=160)
    scenario_type: FailureScenarioType
    failed_nodes: List[str] = Field(default_factory=list)
    failed_links: List[str] = Field(default_factory=list)
    affected_links: List[str] = Field(default_factory=list)  # empty means all active links for bw/latency mods
    bandwidth_factor: float = Field(default=1.0, gt=0.0, le=1.0)
    traffic_multiplier: float = Field(default=1.0, ge=0.1, le=10.0)
    latency_multiplier: float = Field(default=1.0, ge=1.0, le=20.0)
    added_latency_ms: float = Field(default=0.0, ge=0.0, le=5000.0)


class FailureTestRequest(BaseModel):
    routing_strategy: RoutingStrategy = RoutingStrategy.CAPACITY_AWARE
    random_seed: int = Field(default=42, ge=0, le=2_147_483_647)
    include_systematic_single_link: bool = True
    max_systematic_scenarios: int = Field(default=30, ge=1, le=100)
    custom_scenarios: List[FailureScenarioSpec] = Field(default_factory=list)


class FailureScenarioResult(BaseModel):
    scenario_id: str
    name: str
    scenario_type: str
    failed_nodes: List[str]
    failed_links: List[str]
    is_connected: bool
    reachable_endpoint_pairs: int
    unreachable_endpoint_pairs: int
    total_endpoint_pairs: int
    total_delivered_mbps: float
    unserved_demand_mbps: float
    delivery_ratio: float
    average_latency_ms: Optional[float]
    max_link_utilization: float
    congestion_score: float
    performance_degradation_pct: float
    simulated_failover_latency_delta_ms: Optional[float]
    recovery_note: str = (
        "Simulated post-failure steady-state rerouting estimate; physical BGP/OSPF convergence timing is not emulated."
    )
    simulation: SimulationResult


class FailureLabReport(BaseModel):
    topology_id: str
    baseline: SimulationResult
    scenarios_tested: int
    worst_case_scenario: Optional[str]
    worst_case_delivery_ratio: float
    average_delivery_ratio_under_failure: float
    results: List[FailureScenarioResult]
