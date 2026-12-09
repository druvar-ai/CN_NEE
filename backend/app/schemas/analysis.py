"""Pydantic schemas for graph-theoretic network analysis."""

from typing import List, Optional
from pydantic import BaseModel


class NodeMetricItem(BaseModel):
    node_id: str
    name: str
    device_type: str
    status: str
    degree: int
    degree_centrality: float
    betweenness_centrality: float
    closeness_centrality: float
    is_articulation_point: bool
    is_critical: bool


class LinkMetricItem(BaseModel):
    link_id: str
    source: str
    target: str
    bandwidth_mbps: float
    latency_ms: float
    cost: float
    reliability: float
    status: str
    edge_betweenness: float
    is_bridge: bool
    is_critical: bool


class AlternativePathSummary(BaseModel):
    source: str
    destination: str
    shortest_latency_ms: Optional[float]
    hop_count_on_lowest_latency: Optional[int]
    edge_disjoint_paths: int
    node_disjoint_paths: int
    has_redundancy: bool


class NetworkAnalysisReport(BaseModel):
    topology_id: str
    topology_name: str
    is_directed: bool
    total_nodes: int
    active_nodes: int
    total_links: int
    active_links: int
    is_connected: bool
    connected_components: int
    component_groups: List[List[str]]
    articulation_points: List[str]
    bridge_links: List[str]
    critical_nodes: List[str]
    critical_links: List[str]
    high_centrality_nodes: List[str]
    bottleneck_links: List[str]
    poorly_connected_nodes: List[str]
    low_redundancy_pairs: List[str]
    network_diameter_hops: Optional[int]
    weighted_diameter_ms: Optional[float]
    average_shortest_path_latency_ms: Optional[float]
    algebraic_connectivity: float
    min_edge_cut: int
    node_metrics: List[NodeMetricItem]
    link_metrics: List[LinkMetricItem]
    alternative_paths: List[AlternativePathSummary]
    findings: List[str]
