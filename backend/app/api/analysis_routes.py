"""API routes for graph-theoretic Network Analysis."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.analysis import NetworkAnalysisReport
from app.services.network_analyzer import NetworkAnalyzer
from app.services.topology_manager import TopologyManager, TopologyNotFoundError

router = APIRouter(prefix="/analysis", tags=["Analysis"])


@router.post("/{topology_id}", response_model=NetworkAnalysisReport)
def analyze_topology(topology_id: str, db: Session = Depends(get_db)):
    try:
        topo = TopologyManager.get_topology(db, topology_id)
    except TopologyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    mem_topo = TopologyManager.to_in_memory(topo)
    return NetworkAnalyzer.analyze(mem_topo)
