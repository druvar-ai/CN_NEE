"""API routes for deterministic Traffic Simulation and Failure Laboratory."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.simulation import (
    FailureLabReport,
    FailureTestRequest,
    SimulationRequest,
    SimulationResult,
)
from app.services.failure_engine import FailureEngine
from app.services.simulation_engine import SimulationEngine
from app.services.topology_manager import TopologyManager, TopologyNotFoundError

router = APIRouter(prefix="/simulation", tags=["Simulation & Failures"])


@router.post("/{topology_id}", response_model=SimulationResult)
def simulate_traffic(
    topology_id: str,
    payload: Optional[SimulationRequest] = None,
    db: Session = Depends(get_db),
):
    try:
        topo = TopologyManager.get_topology(db, topology_id)
    except TopologyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    mem_topo = TopologyManager.to_in_memory(topo)
    return SimulationEngine.run(mem_topo, payload or SimulationRequest())


@router.post("/{topology_id}/failures", response_model=FailureLabReport)
def run_failure_laboratory(
    topology_id: str,
    payload: Optional[FailureTestRequest] = None,
    db: Session = Depends(get_db),
):
    try:
        topo = TopologyManager.get_topology(db, topology_id)
    except TopologyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    mem_topo = TopologyManager.to_in_memory(topo)
    return FailureEngine.run_failure_suite(mem_topo, payload or FailureTestRequest())
