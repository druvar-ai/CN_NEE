"""Pydantic schemas for network topologies, nodes, links, and traffic demands."""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator


class DeviceType(str, Enum):
    ROUTER = "Router"
    SWITCH = "Switch"
    SERVER = "Server"
    GATEWAY = "Gateway"
    HOST = "Host"


class OperationalStatus(str, Enum):
    ACTIVE = "active"
    FAILED = "failed"
    MAINTENANCE = "maintenance"


class TrafficPriority(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class NodeBase(BaseModel):
    node_id: str = Field(..., min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_\-]+$")
    name: str = Field(..., min_length=1, max_length=120)
    device_type: DeviceType
    processing_capacity_mbps: float = Field(default=10000.0, gt=0, le=10_000_000)
    status: OperationalStatus = OperationalStatus.ACTIVE
    location: str = Field(default="", max_length=120)
    cost: float = Field(default=1000.0, ge=0, le=10_000_000)
    x: float = Field(default=0.0)
    y: float = Field(default=0.0)
    metadata_json: Dict[str, Any] = Field(default_factory=dict)


class NodeCreate(NodeBase):
    pass


class NodeUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    device_type: Optional[DeviceType] = None
    processing_capacity_mbps: Optional[float] = Field(default=None, gt=0, le=10_000_000)
    status: Optional[OperationalStatus] = None
    location: Optional[str] = Field(default=None, max_length=120)
    cost: Optional[float] = Field(default=None, ge=0, le=10_000_000)
    x: Optional[float] = None
    y: Optional[float] = None
    metadata_json: Optional[Dict[str, Any]] = None


class NodeRead(NodeBase):
    model_config = ConfigDict(from_attributes=True)


class LinkBase(BaseModel):
    link_id: str = Field(..., min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_\-]+$")
    source: str = Field(..., min_length=1, max_length=64)
    target: str = Field(..., min_length=1, max_length=64)
    bandwidth_mbps: float = Field(..., gt=0, le=10_000_000)
    latency_ms: float = Field(..., ge=0.01, le=100_000)
    cost: float = Field(..., ge=0, le=10_000_000)
    reliability: float = Field(default=0.999, gt=0.0, le=1.0)
    status: OperationalStatus = OperationalStatus.ACTIVE

    @model_validator(mode="after")
    def _no_self_loop(self):
        if self.source == self.target:
            raise ValueError(f"Self-loop detected on node '{self.source}'.")
        return self


class LinkCreate(LinkBase):
    pass


class LinkUpdate(BaseModel):
    bandwidth_mbps: Optional[float] = Field(default=None, gt=0, le=10_000_000)
    latency_ms: Optional[float] = Field(default=None, ge=0.01, le=100_000)
    cost: Optional[float] = Field(default=None, ge=0, le=10_000_000)
    reliability: Optional[float] = Field(default=None, gt=0.0, le=1.0)
    status: Optional[OperationalStatus] = None


class LinkRead(LinkBase):
    model_config = ConfigDict(from_attributes=True)


class TrafficDemandBase(BaseModel):
    demand_id: str = Field(..., min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_\-]+$")
    source: str = Field(..., min_length=1, max_length=64)
    destination: str = Field(..., min_length=1, max_length=64)
    bandwidth_mbps: float = Field(..., gt=0, le=10_000_000)
    priority: TrafficPriority = TrafficPriority.MEDIUM
    packet_size_bytes: int = Field(default=1500, ge=64, le=65535)
    volume_gb: float = Field(default=10.0, ge=0, le=1_000_000)

    @model_validator(mode="after")
    def _distinct_endpoints(self):
        if self.source == self.destination:
            raise ValueError(f"Traffic demand source and destination cannot be identical ('{self.source}').")
        return self


class TrafficDemandCreate(TrafficDemandBase):
    pass


class TrafficDemandRead(TrafficDemandBase):
    model_config = ConfigDict(from_attributes=True)


class FailureScenarioSaved(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    scenario_id: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=160)
    scenario_type: str = Field(..., min_length=1, max_length=48)
    config_json: Dict[str, Any] = Field(default_factory=dict)


class TopologyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    description: str = Field(default="", max_length=2000)
    is_directed: bool = False
    is_synthetic: bool = True
    metadata_json: Dict[str, Any] = Field(default_factory=dict)
    nodes: List[NodeCreate] = Field(default_factory=list)
    links: List[LinkCreate] = Field(default_factory=list)
    demands: List[TrafficDemandCreate] = Field(default_factory=list)
    failure_scenarios: List[FailureScenarioSaved] = Field(default_factory=list)


class TopologyUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=2000)
    is_directed: Optional[bool] = None
    metadata_json: Optional[Dict[str, Any]] = None
    nodes: Optional[List[NodeCreate]] = None
    links: Optional[List[LinkCreate]] = None
    demands: Optional[List[TrafficDemandCreate]] = None


class TopologyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str
    is_directed: bool
    is_synthetic: bool
    metadata_json: Dict[str, Any]
    created_at: datetime
    updated_at: datetime
    nodes: List[NodeRead]
    links: List[LinkRead]
    demands: List[TrafficDemandRead]
    failure_scenarios: List[FailureScenarioSaved] = Field(default_factory=list)


class TopologySummary(BaseModel):
    id: str
    name: str
    description: str
    is_directed: bool
    is_synthetic: bool
    node_count: int
    link_count: int
    demand_count: int
    total_cost: float
    created_at: datetime
    updated_at: datetime


class TopologyValidationResult(BaseModel):
    valid: bool
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    node_count: int
    link_count: int
    connected_components: int
