"""REST API routes for the Autonomous Network Optimization Agent."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.database import get_db
from app.models.agent import AgentAttemptModel, AgentResultModel, AgentRunModel, AgentStepModel
from app.schemas.agent import (
    AgentAttemptRead,
    AgentBudgetSummary,
    AgentDiagnosisItem,
    AgentGoalPreset,
    AgentPlan,
    AgentResultRead,
    AgentRunRead,
    AgentRunRequest,
    AgentRunSummary,
    AgentState,
    AgentStepRead,
    AgentValidationEvidence,
    GOAL_PRESETS,
)
from app.schemas.optimization import ObjectiveScores, RecommendationItem
from app.services.agent.orchestrator import AgentOrchestrator, resolve_effective_config
from app.services.agent.result_validator import snapshot_fingerprint
from app.services.job_executor import (
    JobExecutorShutdownError,
    JobQueueFullError,
    get_job_executor,
)
from app.services.topology_manager import TopologyManager, TopologyNotFoundError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/agent", tags=["AI Agent"])

TERMINAL = {
    AgentState.COMPLETED.value,
    AgentState.NO_FEASIBLE_SOLUTION_FOUND.value,
    AgentState.CANCELLED.value,
    AgentState.FAILED.value,
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _serialize_summary(r: AgentRunModel) -> AgentRunSummary:
    return AgentRunSummary(
        id=r.id,
        topology_id=r.topology_id,
        topology_name=r.topology_name,
        goal_preset=r.goal_preset,
        status=r.status,
        outcome=r.outcome,
        current_stage=r.current_stage,
        progress=max(0.0, min(1.0, float(r.progress))),
        current_attempt=r.current_attempt,
        max_attempts=r.max_attempts,
        active_strategy=r.active_strategy,
        best_feasible_fitness=r.best_feasible_fitness,
        eval_budget_total=r.eval_budget_total,
        evals_used=r.evals_used,
        created_at=r.created_at,
        started_at=r.started_at,
        completed_at=r.completed_at,
    )


def _serialize_run(r: AgentRunModel) -> AgentRunRead:
    plan = AgentPlan.model_validate(r.plan_json) if r.plan_json else None
    budget = AgentBudgetSummary.model_validate(r.budget_summary_json) if r.budget_summary_json else None
    diag = [AgentDiagnosisItem.model_validate(d) for d in (r.diagnosis_json or [])]
    return AgentRunRead(
        **_serialize_summary(r).model_dump(),
        cache_hits=r.cache_hits,
        input_fingerprint=r.input_fingerprint,
        effective_config=r.effective_config_json or {},
        diagnosis=diag,
        plan=plan,
        budget_summary=budget,
        termination_reason=r.termination_reason,
        error_message=r.error_message,
    )


def _mark_agent_run_cancelled(run_id: str, bind_engine, reason: str) -> None:
    LocalSession = sessionmaker(autocommit=False, autoflush=False, bind=bind_engine, future=True)
    db = LocalSession()
    try:
        r = db.query(AgentRunModel).filter(AgentRunModel.id == run_id).first()
        if r and r.status not in TERMINAL:
            r.status = AgentState.CANCELLED.value
            r.current_stage = AgentState.CANCELLED.value
            r.outcome = "cancelled"
            r.cancel_requested = True
            r.termination_reason = reason
            r.error_message = reason
            r.completed_at = _utcnow()
            db.commit()
    finally:
        db.close()


@router.get("/presets")
def list_goal_presets():
    """Return documented optimization goal presets and their resolved defaults."""
    return [
        {
            "id": key.value,
            "label": val["label"],
            "description": val["description"],
            "weights": val["weights"].model_dump(),
            "default_budget_multiplier": val["default_budget_multiplier"],
            "default_min_delivery_ratio": val["default_min_delivery_ratio"],
        }
        for key, val in GOAL_PRESETS.items()
    ]


@router.post("/runs", response_model=AgentRunRead, status_code=status.HTTP_202_ACCEPTED)
def create_agent_run(payload: AgentRunRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    if payload.evaluation_budget > settings.max_optimization_evaluations:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Evaluation budget exceeds server limit ({settings.max_optimization_evaluations}).",
        )
    try:
        topo = TopologyManager.get_topology(db, payload.topology_id)
    except TopologyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    if len(topo.nodes) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Topology must contain at least 2 nodes for agent optimization.",
        )

    mem_topo = TopologyManager.to_in_memory(topo)
    weights, constraints = resolve_effective_config(payload)
    snapshot = TopologyManager.from_in_memory_snapshot(mem_topo)
    snapshot_meta = {
        "topology": snapshot,
        "weights": weights.model_dump(),
        "constraints": constraints.model_dump(),
        "routing_strategy": payload.routing_strategy.value,
        "random_seed": payload.random_seed,
        "evaluation_budget": payload.evaluation_budget,
        "max_attempts": payload.max_attempts,
        "goal_preset": payload.goal_preset.value,
        "request": payload.model_dump(mode="json"),
    }
    fp = snapshot_fingerprint(snapshot)
    effective_cfg = {
        "weights": weights.model_dump(),
        "constraints": constraints.model_dump(),
        "routing_strategy": payload.routing_strategy.value,
        "evaluation_budget": payload.evaluation_budget,
        "max_attempts": payload.max_attempts,
        "random_seed": payload.random_seed,
        "time_limit_seconds": payload.time_limit_seconds,
        "target_fitness": payload.target_fitness,
        "auto_select_strategy": payload.auto_select_strategy,
        "use_history": payload.use_history,
        "history_run_ids": payload.history_run_ids,
        "preferred_method": payload.preferred_method.value if payload.preferred_method else None,
        "snapshot_config_hash": snapshot_fingerprint(snapshot_meta)[:16],
    }

    run = AgentRunModel(
        topology_id=topo.id,
        topology_name=topo.name,
        goal_preset=payload.goal_preset.value,
        status=AgentState.PENDING.value,
        outcome="pending",
        current_stage=AgentState.PENDING.value,
        progress=0.0,
        current_attempt=0,
        max_attempts=payload.max_attempts,
        eval_budget_total=payload.evaluation_budget,
        input_fingerprint=fp,
        request_json=payload.model_dump(mode="json"),
        snapshot_json=snapshot,
        effective_config_json=effective_cfg,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    bind_engine = db.get_bind()
    orchestrator = AgentOrchestrator()
    executor = get_job_executor()
    try:
        executor.submit(
            job_id=run.id,
            job_kind="agent",
            task_fn=lambda is_cancelled: orchestrator.execute_run(run.id, bind_engine, is_cancelled),
            on_queued_cancel=lambda reason: _mark_agent_run_cancelled(run.id, bind_engine, reason),
        )
    except JobQueueFullError as exc:
        run.status = AgentState.FAILED.value
        run.current_stage = AgentState.FAILED.value
        run.outcome = "failed"
        run.error_message = str(exc)
        run.termination_reason = str(exc)
        run.completed_at = _utcnow()
        db.commit()
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except JobExecutorShutdownError as exc:
        run.status = AgentState.FAILED.value
        run.current_stage = AgentState.FAILED.value
        run.outcome = "failed"
        run.error_message = str(exc)
        run.termination_reason = str(exc)
        run.completed_at = _utcnow()
        db.commit()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    return _serialize_run(run)


@router.get("/runs", response_model=List[AgentRunSummary])
def list_agent_runs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    db.expire_all()
    rows = (
        db.query(AgentRunModel)
        .order_by(AgentRunModel.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [_serialize_summary(r) for r in rows]


@router.get("/runs/{run_id}", response_model=AgentRunRead)
def get_agent_run(run_id: str, db: Session = Depends(get_db)):
    db.expire_all()
    run = db.query(AgentRunModel).filter(AgentRunModel.id == run_id).first()
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Agent run '{run_id}' not found.")
    return _serialize_run(run)


@router.get("/runs/{run_id}/steps", response_model=List[AgentStepRead])
def get_agent_steps(run_id: str, db: Session = Depends(get_db)):
    db.expire_all()
    run = db.query(AgentRunModel).filter(AgentRunModel.id == run_id).first()
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Agent run '{run_id}' not found.")
    rows = (
        db.query(AgentStepModel)
        .filter(AgentStepModel.run_id == run_id)
        .order_by(AgentStepModel.sequence.asc())
        .all()
    )
    return [
        AgentStepRead(
            sequence=s.sequence,
            stage=s.stage,
            event_type=s.event_type,
            decision=s.decision,
            supporting_metrics=s.supporting_metrics_json or {},
            policy_name=s.policy_name,
            alternative_action=s.alternative_action,
            tool_invoked=s.tool_invoked,
            duration_ms=s.duration_ms,
            outcome=s.outcome,
            created_at=s.created_at,
        )
        for s in rows
    ]


@router.get("/runs/{run_id}/attempts", response_model=List[AgentAttemptRead])
def get_agent_attempts(run_id: str, db: Session = Depends(get_db)):
    db.expire_all()
    run = db.query(AgentRunModel).filter(AgentRunModel.id == run_id).first()
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Agent run '{run_id}' not found.")
    rows = (
        db.query(AgentAttemptModel)
        .filter(AgentAttemptModel.run_id == run_id)
        .order_by(AgentAttemptModel.attempt_number.asc())
        .all()
    )
    return [
        AgentAttemptRead(
            attempt_number=a.attempt_number,
            method=a.method,
            seed=a.seed,
            params=a.params_json or {},
            evals_allocated=a.evals_allocated,
            evals_used=a.evals_used,
            cache_hits=a.cache_hits,
            initial_fitness=a.initial_fitness,
            final_fitness=a.final_fitness,
            feasible=a.feasible,
            violations=a.violations_json or [],
            stagnated=a.stagnated,
            duration_ms=a.duration_ms,
            adaptive_decision=a.adaptive_decision,
            rationale=a.rationale,
            created_at=a.created_at,
        )
        for a in rows
    ]


@router.post("/runs/{run_id}/cancel", response_model=AgentRunRead)
def cancel_agent_run(run_id: str, db: Session = Depends(get_db)):
    run = db.query(AgentRunModel).filter(AgentRunModel.id == run_id).first()
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Agent run '{run_id}' not found.")
    if run.status in TERMINAL:
        return _serialize_run(run)

    run.cancel_requested = True
    db.commit()
    cancel_state = get_job_executor().cancel(run_id, reason="Cancelled by user.")
    db.expire_all()
    run = db.query(AgentRunModel).filter(AgentRunModel.id == run_id).first()
    if run and cancel_state == "cancelled_queued" and run.status not in TERMINAL:
        run.status = AgentState.CANCELLED.value
        run.current_stage = AgentState.CANCELLED.value
        run.outcome = "cancelled"
        run.termination_reason = "Cancelled while queued."
        run.completed_at = _utcnow()
        db.commit()
        db.refresh(run)
    assert run is not None
    return _serialize_run(run)


@router.get("/runs/{run_id}/result", response_model=AgentResultRead)
def get_agent_result(run_id: str, db: Session = Depends(get_db)):
    db.expire_all()
    res = db.query(AgentResultModel).filter(AgentResultModel.run_id == run_id).first()
    if not res:
        run = db.query(AgentRunModel).filter(AgentRunModel.id == run_id).first()
        if not run:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Agent run '{run_id}' not found.")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Result not yet available for run '{run_id}' (status={run.status}).",
        )
    return AgentResultRead(
        run_id=res.run_id,
        recommended_feasible=res.recommended_feasible,
        initial_score=res.initial_score,
        final_score=res.final_score,
        initial_metrics=res.initial_metrics_json or {},
        final_metrics=res.final_metrics_json or {},
        initial_objective_scores=ObjectiveScores.model_validate(res.initial_objective_scores_json),
        final_objective_scores=ObjectiveScores.model_validate(res.final_objective_scores_json),
        original_topology=db.get(AgentRunModel, run_id).snapshot_json,
        optimized_topology=res.optimized_topology_json,
        best_infeasible=res.best_infeasible_json,
        recommendations=[RecommendationItem.model_validate(r) for r in (res.recommendations_json or [])] if res.recommended_feasible else [],
        validation=AgentValidationEvidence.model_validate(res.validation_json),
        termination_reason=res.termination_reason,
    )


@router.get("/runs/{run_id}/report")
def get_agent_report(
    run_id: str,
    format: str = Query(default="json", pattern="^(json|markdown)$"),
    db: Session = Depends(get_db),
):
    db.expire_all()
    res = db.query(AgentResultModel).filter(AgentResultModel.run_id == run_id).first()
    if not res:
        run = db.query(AgentRunModel).filter(AgentRunModel.id == run_id).first()
        if not run:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Agent run '{run_id}' not found.")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Report not yet available for run '{run_id}' (status={run.status}).",
        )
    if format == "markdown":
        markdown = res.report_markdown
        if not res.recommended_feasible:
            # Protect historical exports generated before the feasibility gate.
            start, heading, rest = markdown.partition("## 8. Recommendations")
            if heading:
                _, end, tail = rest.partition("## 9. Limitations")
                markdown = start + heading + "\n- No topology modifications recommended.\n\n" + end + tail
        return PlainTextResponse(
            content=markdown,
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="nee_agent_report_{run_id[:8]}.md"'},
        )
    return res.report_json if res.recommended_feasible else {**res.report_json, "recommendations": []}
