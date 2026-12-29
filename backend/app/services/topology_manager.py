"""Graph-based Network Topology Manager using NetworkX and SQLAlchemy."""

from __future__ import annotations

from decimal import Decimal

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
import networkx as nx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.experiment import FailureScenarioModel, TrafficDemandModel
from app.models.link import LinkModel
from app.models.node import NodeModel
from app.models.topology import TopologyModel
from app.schemas.topology import (
    DeviceType,
    LinkCreate,
    LinkRead,
    LinkUpdate,
    NodeCreate,
    NodeRead,
    NodeUpdate,
    OperationalStatus,
    TopologyCreate,
    TopologyRead,
    TopologySummary,
    TopologyUpdate,
    TopologyValidationResult,
    TrafficDemandCreate,
    TrafficDemandRead,
)


class TopologyValidationError(ValueError):
    """Raised when a topology or graph modification violates structural rules."""


class TopologyNotFoundError(LookupError):
    """Raised when a requested topology, node, link, or demand does not exist."""


@dataclass
class InMemoryNode:
    node_id: str
    name: str
    device_type: str
    processing_capacity_mbps: float = 10000.0
    status: str = "active"
    location: str = ""
    cost: float = 1000.0
    x: float = 0.0
    y: float = 0.0
    metadata_json: dict = field(default_factory=dict)


@dataclass
class InMemoryLink:
    link_id: str
    source: str
    target: str
    bandwidth_mbps: float
    latency_ms: float
    cost: float
    reliability: float = 0.999
    status: str = "active"


@dataclass
class InMemoryDemand:
    demand_id: str
    source: str
    destination: str
    bandwidth_mbps: float
    priority: str = "medium"
    packet_size_bytes: int = 1500
    volume_gb: float = 10.0


@dataclass
class InMemoryTopology:
    """Lightweight in-memory topology snapshot used for fast simulation & GA evaluation."""

    topology_id: str
    name: str
    is_directed: bool
    nodes: Dict[str, InMemoryNode]
    links: Dict[str, InMemoryLink]
    demands: List[InMemoryDemand]

    def clone(self) -> "InMemoryTopology":
        return InMemoryTopology(
            topology_id=self.topology_id,
            name=self.name,
            is_directed=self.is_directed,
            nodes={
                k: InMemoryNode(
                    node_id=v.node_id,
                    name=v.name,
                    device_type=v.device_type,
                    processing_capacity_mbps=v.processing_capacity_mbps,
                    status=v.status,
                    location=v.location,
                    cost=v.cost,
                    x=v.x,
                    y=v.y,
                    metadata_json=dict(v.metadata_json),
                )
                for k, v in self.nodes.items()
            },
            links={
                k: InMemoryLink(
                    link_id=v.link_id,
                    source=v.source,
                    target=v.target,
                    bandwidth_mbps=v.bandwidth_mbps,
                    latency_ms=v.latency_ms,
                    cost=v.cost,
                    reliability=v.reliability,
                    status=v.status,
                )
                for k, v in self.links.items()
            },
            demands=[
                InMemoryDemand(
                    demand_id=d.demand_id,
                    source=d.source,
                    destination=d.destination,
                    bandwidth_mbps=d.bandwidth_mbps,
                    priority=d.priority,
                    packet_size_bytes=d.packet_size_bytes,
                    volume_gb=d.volume_gb,
                )
                for d in self.demands
            ],
        )

    def total_cost(self) -> float:
        # Sum decimal inputs before converting back to the API's numeric representation.
        return float(sum(Decimal(str(item.cost)) for items in (self.nodes, self.links) for item in items.values()))

    def edge_key(self, u: str, v: str) -> Tuple[str, str]:
        if self.is_directed:
            return (u, v)
        return (u, v) if u <= v else (v, u)

    def existing_edge_keys(self) -> Dict[Tuple[str, str], str]:
        return {self.edge_key(l.source, l.target): lid for lid, l in self.links.items()}

    def to_networkx(self, active_only: bool = True) -> nx.Graph:
        """Convert to a NetworkX Graph or DiGraph with node/link attributes."""
        g: nx.Graph = nx.DiGraph() if self.is_directed else nx.Graph()
        for node in self.nodes.values():
            if active_only and node.status != OperationalStatus.ACTIVE.value:
                continue
            g.add_node(
                node.node_id,
                name=node.name,
                device_type=node.device_type,
                processing_capacity_mbps=node.processing_capacity_mbps,
                status=node.status,
                cost=node.cost,
                x=node.x,
                y=node.y,
            )
        for link in self.links.values():
            if active_only and link.status != OperationalStatus.ACTIVE.value:
                continue
            if link.source not in g or link.target not in g:
                continue
            g.add_edge(
                link.source,
                link.target,
                link_id=link.link_id,
                bandwidth_mbps=link.bandwidth_mbps,
                latency_ms=link.latency_ms,
                cost=link.cost,
                reliability=link.reliability,
                status=link.status,
            )
        return g


class TopologyManager:
    """Validates, persists, and builds NetworkX graphs for network topologies."""

    @staticmethod
    def validate_components(
        nodes: List[NodeCreate],
        links: List[LinkCreate],
        demands: List[TrafficDemandCreate],
        is_directed: bool = False,
    ) -> TopologyValidationResult:
        settings = get_settings()
        errors: List[str] = []
        warnings: List[str] = []

        if len(nodes) > settings.max_nodes:
            errors.append(f"Node count {len(nodes)} exceeds maximum allowed ({settings.max_nodes}).")
        if len(links) > settings.max_links:
            errors.append(f"Link count {len(links)} exceeds maximum allowed ({settings.max_links}).")
        if len(demands) > settings.max_demands:
            errors.append(f"Demand count {len(demands)} exceeds maximum allowed ({settings.max_demands}).")

        node_ids: set[str] = set()
        for n in nodes:
            if n.node_id in node_ids:
                errors.append(f"Duplicate node_id '{n.node_id}'.")
            node_ids.add(n.node_id)

        link_ids: set[str] = set()
        seen_edges: set[Tuple[str, str]] = set()
        for l in links:
            if l.link_id in link_ids:
                errors.append(f"Duplicate link_id '{l.link_id}'.")
            link_ids.add(l.link_id)

            if l.source not in node_ids:
                errors.append(f"Link '{l.link_id}' references unknown source node '{l.source}'.")
            if l.target not in node_ids:
                errors.append(f"Link '{l.link_id}' references unknown target node '{l.target}'.")
            if l.source == l.target:
                errors.append(f"Link '{l.link_id}' is a self-loop on '{l.source}'.")

            edge_pair = (l.source, l.target) if is_directed else (min(l.source, l.target), max(l.source, l.target))
            if edge_pair in seen_edges:
                errors.append(
                    f"Duplicate link between '{l.source}' and '{l.target}' (link_id '{l.link_id}')."
                )
            seen_edges.add(edge_pair)

        demand_ids: set[str] = set()
        for d in demands:
            if d.demand_id in demand_ids:
                errors.append(f"Duplicate demand_id '{d.demand_id}'.")
            demand_ids.add(d.demand_id)
            if d.source not in node_ids:
                errors.append(f"Traffic demand '{d.demand_id}' references unknown source '{d.source}'.")
            if d.destination not in node_ids:
                errors.append(
                    f"Traffic demand '{d.demand_id}' references unknown destination '{d.destination}'."
                )

        g: nx.Graph = nx.DiGraph() if is_directed else nx.Graph()
        for n in nodes:
            if n.status == OperationalStatus.ACTIVE:
                g.add_node(n.node_id)
        for l in links:
            if l.status == OperationalStatus.ACTIVE and l.source in g and l.target in g:
                g.add_edge(l.source, l.target)

        if g.number_of_nodes() == 0:
            comp_count = 0
            if len(nodes) > 0:
                warnings.append("No active nodes present in topology.")
        else:
            ug = g.to_undirected() if is_directed else g
            comp_count = nx.number_connected_components(ug)
            if comp_count > 1:
                warnings.append(f"Topology has {comp_count} disconnected components.")

        return TopologyValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            node_count=len(nodes),
            link_count=len(links),
            connected_components=comp_count,
        )

    @classmethod
    def create_topology(cls, db: Session, payload: TopologyCreate) -> TopologyModel:
        validation = cls.validate_components(
            payload.nodes, payload.links, payload.demands, payload.is_directed
        )
        if not validation.valid:
            raise TopologyValidationError("; ".join(validation.errors))

        topo = TopologyModel(
            name=payload.name,
            description=payload.description,
            is_directed=payload.is_directed,
            is_synthetic=payload.is_synthetic,
            metadata_json=payload.metadata_json,
        )
        db.add(topo)
        db.flush()

        for n in payload.nodes:
            db.add(
                NodeModel(
                    topology_id=topo.id,
                    node_id=n.node_id,
                    name=n.name,
                    device_type=n.device_type.value,
                    processing_capacity_mbps=n.processing_capacity_mbps,
                    status=n.status.value,
                    location=n.location,
                    cost=n.cost,
                    x=n.x,
                    y=n.y,
                    metadata_json=n.metadata_json,
                )
            )
        for l in payload.links:
            db.add(
                LinkModel(
                    topology_id=topo.id,
                    link_id=l.link_id,
                    source=l.source,
                    target=l.target,
                    bandwidth_mbps=l.bandwidth_mbps,
                    latency_ms=l.latency_ms,
                    cost=l.cost,
                    reliability=l.reliability,
                    status=l.status.value,
                )
            )
        for d in payload.demands:
            db.add(
                TrafficDemandModel(
                    topology_id=topo.id,
                    demand_id=d.demand_id,
                    source=d.source,
                    destination=d.destination,
                    bandwidth_mbps=d.bandwidth_mbps,
                    priority=d.priority.value,
                    packet_size_bytes=d.packet_size_bytes,
                    volume_gb=d.volume_gb,
                )
            )
        for fs in payload.failure_scenarios:
            db.add(
                FailureScenarioModel(
                    topology_id=topo.id,
                    scenario_id=fs.scenario_id,
                    name=fs.name,
                    scenario_type=fs.scenario_type,
                    config_json=fs.config_json,
                )
            )

        db.commit()
        db.refresh(topo)
        return topo

    @staticmethod
    def get_topology(db: Session, topology_id: str) -> TopologyModel:
        topo = db.query(TopologyModel).filter(TopologyModel.id == topology_id).first()
        if not topo:
            raise TopologyNotFoundError(f"Topology '{topology_id}' not found.")
        return topo

    @staticmethod
    def list_topologies(db: Session) -> List[TopologySummary]:
        topos = db.query(TopologyModel).order_by(TopologyModel.updated_at.desc()).all()
        summaries: List[TopologySummary] = []
        for t in topos:
            total_cost = sum(n.cost for n in t.nodes) + sum(l.cost for l in t.links)
            summaries.append(
                TopologySummary(
                    id=t.id,
                    name=t.name,
                    description=t.description,
                    is_directed=t.is_directed,
                    is_synthetic=t.is_synthetic,
                    node_count=len(t.nodes),
                    link_count=len(t.links),
                    demand_count=len(t.demands),
                    total_cost=float(total_cost),
                    created_at=t.created_at,
                    updated_at=t.updated_at,
                )
            )
        return summaries

    @classmethod
    def update_topology(cls, db: Session, topology_id: str, payload: TopologyUpdate) -> TopologyModel:
        topo = cls.get_topology(db, topology_id)
        is_directed = payload.is_directed if payload.is_directed is not None else topo.is_directed

        nodes_to_validate = (
            payload.nodes
            if payload.nodes is not None
            else [
                NodeCreate(
                    node_id=n.node_id,
                    name=n.name,
                    device_type=DeviceType(n.device_type),
                    processing_capacity_mbps=n.processing_capacity_mbps,
                    status=OperationalStatus(n.status),
                    location=n.location,
                    cost=n.cost,
                    x=n.x,
                    y=n.y,
                    metadata_json=n.metadata_json,
                )
                for n in topo.nodes
            ]
        )
        links_to_validate = (
            payload.links
            if payload.links is not None
            else [
                LinkCreate(
                    link_id=l.link_id,
                    source=l.source,
                    target=l.target,
                    bandwidth_mbps=l.bandwidth_mbps,
                    latency_ms=l.latency_ms,
                    cost=l.cost,
                    reliability=l.reliability,
                    status=OperationalStatus(l.status),
                )
                for l in topo.links
            ]
        )
        demands_to_validate = (
            payload.demands
            if payload.demands is not None
            else [
                TrafficDemandCreate(
                    demand_id=d.demand_id,
                    source=d.source,
                    destination=d.destination,
                    bandwidth_mbps=d.bandwidth_mbps,
                    priority=d.priority,
                    packet_size_bytes=d.packet_size_bytes,
                    volume_gb=d.volume_gb,
                )
                for d in topo.demands
            ]
        )

        validation = cls.validate_components(
            nodes_to_validate, links_to_validate, demands_to_validate, is_directed
        )
        if not validation.valid:
            raise TopologyValidationError("; ".join(validation.errors))

        if payload.name is not None:
            topo.name = payload.name
        if payload.description is not None:
            topo.description = payload.description
        if payload.is_directed is not None:
            topo.is_directed = payload.is_directed
        if payload.metadata_json is not None:
            topo.metadata_json = payload.metadata_json

        if payload.nodes is not None:
            db.query(NodeModel).filter(NodeModel.topology_id == topo.id).delete()
            for n in payload.nodes:
                db.add(
                    NodeModel(
                        topology_id=topo.id,
                        node_id=n.node_id,
                        name=n.name,
                        device_type=n.device_type.value,
                        processing_capacity_mbps=n.processing_capacity_mbps,
                        status=n.status.value,
                        location=n.location,
                        cost=n.cost,
                        x=n.x,
                        y=n.y,
                        metadata_json=n.metadata_json,
                    )
                )

        if payload.links is not None:
            db.query(LinkModel).filter(LinkModel.topology_id == topo.id).delete()
            for l in payload.links:
                db.add(
                    LinkModel(
                        topology_id=topo.id,
                        link_id=l.link_id,
                        source=l.source,
                        target=l.target,
                        bandwidth_mbps=l.bandwidth_mbps,
                        latency_ms=l.latency_ms,
                        cost=l.cost,
                        reliability=l.reliability,
                        status=l.status.value,
                    )
                )

        if payload.demands is not None:
            db.query(TrafficDemandModel).filter(TrafficDemandModel.topology_id == topo.id).delete()
            for d in payload.demands:
                db.add(
                    TrafficDemandModel(
                        topology_id=topo.id,
                        demand_id=d.demand_id,
                        source=d.source,
                        destination=d.destination,
                        bandwidth_mbps=d.bandwidth_mbps,
                        priority=d.priority.value,
                        packet_size_bytes=d.packet_size_bytes,
                        volume_gb=d.volume_gb,
                    )
                )

        db.commit()
        db.refresh(topo)
        return topo

    @classmethod
    def delete_topology(cls, db: Session, topology_id: str) -> None:
        topo = cls.get_topology(db, topology_id)
        db.delete(topo)
        db.commit()

    @classmethod
    def add_node(cls, db: Session, topology_id: str, node: NodeCreate) -> NodeModel:
        topo = cls.get_topology(db, topology_id)
        settings = get_settings()
        if len(topo.nodes) >= settings.max_nodes:
            raise TopologyValidationError(f"Maximum node limit ({settings.max_nodes}) reached.")
        if any(n.node_id == node.node_id for n in topo.nodes):
            raise TopologyValidationError(f"Node '{node.node_id}' already exists in topology.")

        row = NodeModel(
            topology_id=topo.id,
            node_id=node.node_id,
            name=node.name,
            device_type=node.device_type.value,
            processing_capacity_mbps=node.processing_capacity_mbps,
            status=node.status.value,
            location=node.location,
            cost=node.cost,
            x=node.x,
            y=node.y,
            metadata_json=node.metadata_json,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row

    @classmethod
    def update_node(cls, db: Session, topology_id: str, node_id: str, payload: NodeUpdate) -> NodeModel:
        topo = cls.get_topology(db, topology_id)
        node = next((n for n in topo.nodes if n.node_id == node_id), None)
        if not node:
            raise TopologyNotFoundError(f"Node '{node_id}' not found in topology '{topology_id}'.")
        if payload.name is not None:
            node.name = payload.name
        if payload.device_type is not None:
            node.device_type = payload.device_type.value
        if payload.processing_capacity_mbps is not None:
            node.processing_capacity_mbps = payload.processing_capacity_mbps
        if payload.status is not None:
            node.status = payload.status.value
        if payload.location is not None:
            node.location = payload.location
        if payload.cost is not None:
            node.cost = payload.cost
        if payload.x is not None:
            node.x = payload.x
        if payload.y is not None:
            node.y = payload.y
        if payload.metadata_json is not None:
            node.metadata_json = payload.metadata_json
        db.commit()
        db.refresh(node)
        return node

    @classmethod
    def delete_node(cls, db: Session, topology_id: str, node_id: str) -> None:
        topo = cls.get_topology(db, topology_id)
        node = next((n for n in topo.nodes if n.node_id == node_id), None)
        if not node:
            raise TopologyNotFoundError(f"Node '{node_id}' not found in topology '{topology_id}'.")

        db.query(LinkModel).filter(
            LinkModel.topology_id == topology_id,
            (LinkModel.source == node_id) | (LinkModel.target == node_id),
        ).delete(synchronize_session=False)
        db.query(TrafficDemandModel).filter(
            TrafficDemandModel.topology_id == topology_id,
            (TrafficDemandModel.source == node_id) | (TrafficDemandModel.destination == node_id),
        ).delete(synchronize_session=False)
        db.delete(node)
        db.commit()

    @classmethod
    def add_link(cls, db: Session, topology_id: str, link: LinkCreate) -> LinkModel:
        topo = cls.get_topology(db, topology_id)
        settings = get_settings()
        if len(topo.links) >= settings.max_links:
            raise TopologyValidationError(f"Maximum link limit ({settings.max_links}) reached.")
        node_ids = {n.node_id for n in topo.nodes}
        if link.source not in node_ids or link.target not in node_ids:
            raise TopologyValidationError("Both source and target nodes must exist in the topology.")
        if any(l.link_id == link.link_id for l in topo.links):
            raise TopologyValidationError(f"Link '{link.link_id}' already exists.")

        for existing in topo.links:
            if topo.is_directed:
                if existing.source == link.source and existing.target == link.target:
                    raise TopologyValidationError(
                        f"Duplicate directed link between '{link.source}' and '{link.target}'."
                    )
            else:
                if {existing.source, existing.target} == {link.source, link.target}:
                    raise TopologyValidationError(
                        f"Duplicate undirected link between '{link.source}' and '{link.target}'."
                    )

        row = LinkModel(
            topology_id=topo.id,
            link_id=link.link_id,
            source=link.source,
            target=link.target,
            bandwidth_mbps=link.bandwidth_mbps,
            latency_ms=link.latency_ms,
            cost=link.cost,
            reliability=link.reliability,
            status=link.status.value,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row

    @classmethod
    def update_link(cls, db: Session, topology_id: str, link_id: str, payload: LinkUpdate) -> LinkModel:
        topo = cls.get_topology(db, topology_id)
        link = next((l for l in topo.links if l.link_id == link_id), None)
        if not link:
            raise TopologyNotFoundError(f"Link '{link_id}' not found in topology '{topology_id}'.")
        if payload.bandwidth_mbps is not None:
            link.bandwidth_mbps = payload.bandwidth_mbps
        if payload.latency_ms is not None:
            link.latency_ms = payload.latency_ms
        if payload.cost is not None:
            link.cost = payload.cost
        if payload.reliability is not None:
            link.reliability = payload.reliability
        if payload.status is not None:
            link.status = payload.status.value
        db.commit()
        db.refresh(link)
        return link

    @classmethod
    def delete_link(cls, db: Session, topology_id: str, link_id: str) -> None:
        topo = cls.get_topology(db, topology_id)
        link = next((l for l in topo.links if l.link_id == link_id), None)
        if not link:
            raise TopologyNotFoundError(f"Link '{link_id}' not found in topology '{topology_id}'.")
        db.delete(link)
        db.commit()

    @classmethod
    def add_demand(cls, db: Session, topology_id: str, demand: TrafficDemandCreate) -> TrafficDemandModel:
        topo = cls.get_topology(db, topology_id)
        node_ids = {n.node_id for n in topo.nodes}
        if demand.source not in node_ids or demand.destination not in node_ids:
            raise TopologyValidationError("Traffic demand endpoints must exist in the topology.")
        if any(d.demand_id == demand.demand_id for d in topo.demands):
            raise TopologyValidationError(f"Traffic demand '{demand.demand_id}' already exists.")
        row = TrafficDemandModel(
            topology_id=topo.id,
            demand_id=demand.demand_id,
            source=demand.source,
            destination=demand.destination,
            bandwidth_mbps=demand.bandwidth_mbps,
            priority=demand.priority.value,
            packet_size_bytes=demand.packet_size_bytes,
            volume_gb=demand.volume_gb,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row

    @classmethod
    def delete_demand(cls, db: Session, topology_id: str, demand_id: str) -> None:
        topo = cls.get_topology(db, topology_id)
        demand = next((d for d in topo.demands if d.demand_id == demand_id), None)
        if not demand:
            raise TopologyNotFoundError(f"Traffic demand '{demand_id}' not found.")
        db.delete(demand)
        db.commit()

    @staticmethod
    def to_in_memory(topo: TopologyModel) -> InMemoryTopology:
        return InMemoryTopology(
            topology_id=topo.id,
            name=topo.name,
            is_directed=topo.is_directed,
            nodes={
                n.node_id: InMemoryNode(
                    node_id=n.node_id,
                    name=n.name,
                    device_type=n.device_type,
                    processing_capacity_mbps=n.processing_capacity_mbps,
                    status=n.status,
                    location=n.location,
                    cost=n.cost,
                    x=n.x,
                    y=n.y,
                    metadata_json=dict(n.metadata_json or {}),
                )
                for n in topo.nodes
            },
            links={
                l.link_id: InMemoryLink(
                    link_id=l.link_id,
                    source=l.source,
                    target=l.target,
                    bandwidth_mbps=l.bandwidth_mbps,
                    latency_ms=l.latency_ms,
                    cost=l.cost,
                    reliability=l.reliability,
                    status=l.status,
                )
                for l in topo.links
            },
            demands=[
                InMemoryDemand(
                    demand_id=d.demand_id,
                    source=d.source,
                    destination=d.destination,
                    bandwidth_mbps=d.bandwidth_mbps,
                    priority=d.priority,
                    packet_size_bytes=d.packet_size_bytes,
                    volume_gb=d.volume_gb,
                )
                for d in topo.demands
            ],
        )

    @staticmethod
    def from_in_memory_snapshot(topo: InMemoryTopology) -> dict:
        return {
            "name": topo.name,
            "is_directed": topo.is_directed,
            "nodes": [
                NodeRead(
                    node_id=n.node_id,
                    name=n.name,
                    device_type=DeviceType(n.device_type),
                    processing_capacity_mbps=n.processing_capacity_mbps,
                    status=OperationalStatus(n.status),
                    location=n.location,
                    cost=n.cost,
                    x=n.x,
                    y=n.y,
                    metadata_json=n.metadata_json,
                ).model_dump()
                for n in topo.nodes.values()
            ],
            "links": [
                LinkRead(
                    link_id=l.link_id,
                    source=l.source,
                    target=l.target,
                    bandwidth_mbps=l.bandwidth_mbps,
                    latency_ms=l.latency_ms,
                    cost=l.cost,
                    reliability=l.reliability,
                    status=OperationalStatus(l.status),
                ).model_dump()
                for l in topo.links.values()
            ],
            "demands": [
                TrafficDemandRead(
                    demand_id=d.demand_id,
                    source=d.source,
                    destination=d.destination,
                    bandwidth_mbps=d.bandwidth_mbps,
                    priority=d.priority,
                    packet_size_bytes=d.packet_size_bytes,
                    volume_gb=d.volume_gb,
                ).model_dump()
                for d in topo.demands
            ],
        }

    @classmethod
    def to_read_schema(cls, topo: TopologyModel) -> TopologyRead:
        return TopologyRead.model_validate(topo)
