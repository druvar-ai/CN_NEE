"""API routes for Network Topology CRUD, nodes, links, demands, and JSON import/export."""

from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.topology import (
    LinkCreate,
    LinkRead,
    LinkUpdate,
    NodeCreate,
    NodeRead,
    NodeUpdate,
    TopologyCreate,
    TopologyRead,
    TopologySummary,
    TopologyUpdate,
    TopologyValidationResult,
    TrafficDemandCreate,
    TrafficDemandRead,
)
from app.services.sample_data import seed_sample_topologies
from app.services.topology_manager import (
    TopologyManager,
    TopologyNotFoundError,
    TopologyValidationError,
)

router = APIRouter(prefix="/topology", tags=["Topology"])


@router.get("", response_model=List[TopologySummary])
def list_topologies(db: Session = Depends(get_db)):
    return TopologyManager.list_topologies(db)


@router.post("", response_model=TopologyRead, status_code=status.HTTP_201_CREATED)
def create_topology(payload: TopologyCreate, db: Session = Depends(get_db)):
    try:
        topo = TopologyManager.create_topology(db, payload)
        return TopologyManager.to_read_schema(topo)
    except TopologyValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/seed-samples", response_model=List[TopologySummary])
def seed_samples(force: bool = True, db: Session = Depends(get_db)):
    seed_sample_topologies(db, force=force)
    return TopologyManager.list_topologies(db)


@router.post("/import", response_model=TopologyRead, status_code=status.HTTP_201_CREATED)
def import_topology(payload: TopologyCreate, db: Session = Depends(get_db)):
    try:
        topo = TopologyManager.create_topology(db, payload)
        return TopologyManager.to_read_schema(topo)
    except TopologyValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/{topology_id}", response_model=TopologyRead)
def get_topology(topology_id: str, db: Session = Depends(get_db)):
    try:
        topo = TopologyManager.get_topology(db, topology_id)
        return TopologyManager.to_read_schema(topo)
    except TopologyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.put("/{topology_id}", response_model=TopologyRead)
def update_topology(topology_id: str, payload: TopologyUpdate, db: Session = Depends(get_db)):
    try:
        topo = TopologyManager.update_topology(db, topology_id, payload)
        return TopologyManager.to_read_schema(topo)
    except TopologyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except TopologyValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.delete("/{topology_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_topology(topology_id: str, db: Session = Depends(get_db)):
    try:
        TopologyManager.delete_topology(db, topology_id)
    except TopologyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/{topology_id}/export", response_model=TopologyCreate)
def export_topology(topology_id: str, db: Session = Depends(get_db)):
    try:
        topo = TopologyManager.get_topology(db, topology_id)
        read_schema = TopologyManager.to_read_schema(topo)
        return TopologyCreate(
            name=read_schema.name,
            description=read_schema.description,
            is_directed=read_schema.is_directed,
            is_synthetic=read_schema.is_synthetic,
            metadata_json=read_schema.metadata_json,
            nodes=[NodeCreate(**n.model_dump()) for n in read_schema.nodes],
            links=[LinkCreate(**l.model_dump()) for l in read_schema.links],
            demands=[TrafficDemandCreate(**d.model_dump()) for d in read_schema.demands],
            failure_scenarios=read_schema.failure_scenarios,
        )
    except TopologyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/{topology_id}/validate", response_model=TopologyValidationResult)
def validate_topology(topology_id: str, db: Session = Depends(get_db)):
    try:
        topo = TopologyManager.get_topology(db, topology_id)
        read = TopologyManager.to_read_schema(topo)
        return TopologyManager.validate_components(
            [NodeCreate(**n.model_dump()) for n in read.nodes],
            [LinkCreate(**l.model_dump()) for l in read.links],
            [TrafficDemandCreate(**d.model_dump()) for d in read.demands],
            read.is_directed,
        )
    except TopologyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/{topology_id}/nodes", response_model=NodeRead, status_code=status.HTTP_201_CREATED)
def add_node(topology_id: str, node: NodeCreate, db: Session = Depends(get_db)):
    try:
        row = TopologyManager.add_node(db, topology_id, node)
        return NodeRead.model_validate(row)
    except TopologyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except TopologyValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.put("/{topology_id}/nodes/{node_id}", response_model=NodeRead)
def update_node(topology_id: str, node_id: str, payload: NodeUpdate, db: Session = Depends(get_db)):
    try:
        row = TopologyManager.update_node(db, topology_id, node_id, payload)
        return NodeRead.model_validate(row)
    except TopologyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.delete("/{topology_id}/nodes/{node_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_node(topology_id: str, node_id: str, db: Session = Depends(get_db)):
    try:
        TopologyManager.delete_node(db, topology_id, node_id)
    except TopologyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/{topology_id}/links", response_model=LinkRead, status_code=status.HTTP_201_CREATED)
def add_link(topology_id: str, link: LinkCreate, db: Session = Depends(get_db)):
    try:
        row = TopologyManager.add_link(db, topology_id, link)
        return LinkRead.model_validate(row)
    except TopologyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except TopologyValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.put("/{topology_id}/links/{link_id}", response_model=LinkRead)
def update_link(topology_id: str, link_id: str, payload: LinkUpdate, db: Session = Depends(get_db)):
    try:
        row = TopologyManager.update_link(db, topology_id, link_id, payload)
        return LinkRead.model_validate(row)
    except TopologyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.delete("/{topology_id}/links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_link(topology_id: str, link_id: str, db: Session = Depends(get_db)):
    try:
        TopologyManager.delete_link(db, topology_id, link_id)
    except TopologyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/{topology_id}/demands", response_model=TrafficDemandRead, status_code=status.HTTP_201_CREATED)
def add_demand(topology_id: str, demand: TrafficDemandCreate, db: Session = Depends(get_db)):
    try:
        row = TopologyManager.add_demand(db, topology_id, demand)
        return TrafficDemandRead.model_validate(row)
    except TopologyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except TopologyValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.delete("/{topology_id}/demands/{demand_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_demand(topology_id: str, demand_id: str, db: Session = Depends(get_db)):
    try:
        TopologyManager.delete_demand(db, topology_id, demand_id)
    except TopologyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
