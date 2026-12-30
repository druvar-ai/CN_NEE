"""REST API routes for the Phase 5 Natural-Language AI Interface."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.agent_routes import create_agent_run
from app.database import get_db
from app.models.agent import AgentAttemptModel, AgentResultModel, AgentRunModel
from app.schemas.nl import NLExecuteRequest, NLIntentType, NLParseRequest, NLParseResponse, NLProviderStatus
from app.schemas.simulation import FailureTestRequest, RoutingStrategy, SimulationRequest
from app.services.failure_engine import FailureEngine
from app.services.network_analyzer import NetworkAnalyzer
from app.services.nl_interface import get_provider_status, parse_nl_command
from app.services.simulation_engine import SimulationEngine
from app.services.topology_manager import TopologyManager, TopologyNotFoundError

router = APIRouter(prefix="/agent/nl", tags=["Natural Language AI"])


@router.get("/status", response_model=NLProviderStatus)
def nl_status():
    """Return offline/optional LLM provider status (never exposes API keys)."""
    return get_provider_status()


@router.post("/parse", response_model=NLParseResponse)
def nl_parse(payload: NLParseRequest):
    """Translate a natural-language command into a validated structured preview."""
    return parse_nl_command(
        text=payload.text,
        topology_id=payload.topology_id,
        run_id=payload.run_id,
        use_llm=payload.use_llm,
    )


@router.post("/execute")
def nl_execute(payload: NLExecuteRequest, db: Session = Depends(get_db)):
    """Execute a user-confirmed structured command derived from natural language."""
    if not payload.confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Execution requires explicit user confirmation (confirmed=true).",
        )

    if payload.intent == NLIntentType.OPTIMIZE:
        if payload.agent_request is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="agent_request is required for optimize intent.",
            )
        return create_agent_run(payload.agent_request, db)

    if payload.intent in {NLIntentType.ANALYZE, NLIntentType.SIMULATE_TRAFFIC, NLIntentType.SIMULATE_FAILURES}:
        if not payload.topology_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="topology_id is required.")
        try:
            topo = TopologyManager.get_topology(db, payload.topology_id)
        except TopologyNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        mem = TopologyManager.to_in_memory(topo)
        strat = RoutingStrategy(payload.operation_params.get("routing_strategy", RoutingStrategy.CAPACITY_AWARE.value))
        if payload.intent == NLIntentType.ANALYZE:
            return NetworkAnalyzer.analyze(mem, include_heavy_metrics=True)
        if payload.intent == NLIntentType.SIMULATE_TRAFFIC:
            return SimulationEngine.run(mem, SimulationRequest(routing_strategy=strat))
        return FailureEngine.run_failure_suite(mem, FailureTestRequest(routing_strategy=strat))

    if payload.intent in {NLIntentType.EXPLAIN_RUN, NLIntentType.INSPECT_HISTORY, NLIntentType.GET_REPORT}:
        if not payload.run_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="run_id is required.")
        run = db.query(AgentRunModel).filter(AgentRunModel.id == payload.run_id).first()
        if not run:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Agent run '{payload.run_id}' not found.")
        if payload.intent == NLIntentType.INSPECT_HISTORY:
            history = (run.plan_json or {}).get("history") or {}
            return {
                "run_id": run.id,
                "explanation": history.get("explanation", "No historical evidence recorded for this run."),
                "history": history,
            }
        if payload.intent == NLIntentType.GET_REPORT:
            res = db.query(AgentResultModel).filter(AgentResultModel.run_id == run.id).first()
            if not res:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Report not yet available.")
            return res.report_json
        attempts = (
            db.query(AgentAttemptModel)
            .filter(AgentAttemptModel.run_id == run.id)
            .order_by(AgentAttemptModel.attempt_number.asc())
            .all()
        )
        first = attempts[0] if attempts else None
        return {
            "run_id": run.id,
            "status": run.status,
            "opening_method": first.method if first else None,
            "plan_rationale": (run.plan_json or {}).get("rationale"),
            "termination_reason": run.termination_reason,
            "attempts": [
                {"attempt": a.attempt_number, "method": a.method, "feasible": a.feasible, "final_fitness": a.final_fitness, "decision": a.adaptive_decision, "rationale": a.rationale}
                for a in attempts
            ],
        }

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"Intent '{payload.intent.value}' cannot be executed via /api/agent/nl/execute.",
    )
