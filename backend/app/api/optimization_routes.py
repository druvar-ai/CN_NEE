"""API routes for bounded Evolutionary Optimization, async comparison, polling, and cancellation."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
from typing import Callable, List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.database import get_db
from app.models.experiment import ComparisonJobModel, OptimizationJobModel, OptimizationResultModel
from app.schemas.optimization import (
    BenchmarkComparisonReport,
    BenchmarkComparisonRequest,
    ComparisonJobRead,
    GenerationHistoryPoint,
    ObjectiveScores,
    OptimizationJobRead,
    OptimizationRequest,
    OptimizationResultRead,
    OptimizedTopologySnapshot,
    RecommendationItem,
)
from app.schemas.topology import LinkCreate, NodeCreate, TopologyCreate, TrafficDemandCreate
from app.services.evolution_engine import EvolutionEngine, OptimizationCancelledError
from app.services.fitness_engine import EvaluationOutcome
from app.services.job_executor import (
    JobExecutorShutdownError,
    JobQueueFullError,
    get_job_executor,
)
from app.services.topology_manager import TopologyManager, TopologyNotFoundError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/optimization", tags=["Optimization"])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _clamp_progress(value: float, max_val: float = 0.99) -> float:
    return round(max(0.0, min(max_val, float(value))), 3)


def _outcome_metrics_dict(outcome: EvaluationOutcome) -> dict:
    return {
        "total_cost": outcome.total_cost,
        "node_count": len(outcome.topology.nodes),
        "link_count": len(outcome.topology.links),
        "is_connected": outcome.analysis.is_connected,
        "articulation_points": len(outcome.analysis.articulation_points),
        "bridge_links": len(outcome.analysis.bridge_links),
        "min_edge_cut": outcome.analysis.min_edge_cut,
        "algebraic_connectivity": outcome.analysis.algebraic_connectivity,
        "avg_shortest_path_latency_ms": outcome.analysis.average_shortest_path_latency_ms,
        "delivery_ratio": outcome.simulation.delivery_ratio,
        "avg_base_latency_ms": outcome.simulation.average_base_latency_ms,
        "avg_congestion_delay_ms": outcome.simulation.average_congestion_delay_ms,
        "avg_end_to_end_latency_ms": outcome.simulation.average_end_to_end_latency_ms,
        "max_link_utilization": outcome.simulation.max_link_utilization,
        "avg_link_utilization": outcome.simulation.average_link_utilization,
        "overloaded_links": len(outcome.simulation.overloaded_links),
        "worst_case_failure_delivery_ratio": outcome.worst_case_delivery_ratio,
        "mean_failure_delivery_ratio": outcome.mean_failure_delivery_ratio,
        "failure_scenarios_evaluated": len(outcome.failure_results),
        "failure_results_summary": [
            {
                "scenario_id": fr.scenario_id,
                "name": fr.name,
                "delivery_ratio": fr.delivery_ratio,
                "is_connected": fr.is_connected,
                "performance_degradation_pct": fr.performance_degradation_pct,
                "average_latency_ms": fr.average_latency_ms,
            }
            for fr in outcome.failure_results
        ],
    }


def _mark_opt_job_cancelled(job_id: str, bind_engine, reason: str) -> None:
    LocalSession = sessionmaker(autocommit=False, autoflush=False, bind=bind_engine, future=True)
    db = LocalSession()
    try:
        job = db.query(OptimizationJobModel).filter(OptimizationJobModel.id == job_id).first()
        if job and job.status not in {"completed", "failed", "cancelled"}:
            job.status = "cancelled"
            job.cancel_requested = True
            job.error_message = reason
            job.completed_at = _utcnow()
            db.commit()
    finally:
        db.close()


def _run_opt_job_task(
    job_id: str,
    topology_id: str,
    req_dict: dict,
    bind_engine,
    executor_cancelled: Callable[[], bool],
) -> None:
    LocalSession = sessionmaker(autocommit=False, autoflush=False, bind=bind_engine, future=True)
    db = LocalSession()
    last_progress = 0.0
    try:
        job = db.query(OptimizationJobModel).filter(OptimizationJobModel.id == job_id).first()
        if not job or job.status == "cancelled" or job.cancel_requested or executor_cancelled():
            if job and job.status not in {"completed", "failed", "cancelled"}:
                job.status = "cancelled"
                job.error_message = "Cancelled before execution started."
                job.completed_at = _utcnow()
                db.commit()
            return
        job.status = "running"
        job.started_at = _utcnow()
        db.commit()

        req = OptimizationRequest.model_validate(req_dict)
        topo_model = TopologyManager.get_topology(db, topology_id)
        mem_topo = TopologyManager.to_in_memory(topo_model)

        def progress_cb(gen: int, total: int, history: List[GenerationHistoryPoint]) -> None:
            nonlocal last_progress
            j = db.query(OptimizationJobModel).filter(OptimizationJobModel.id == job_id).first()
            if j and j.status == "running":
                computed = _clamp_progress(gen / max(total, 1), max_val=0.99)
                last_progress = max(last_progress, computed)
                j.current_generation = gen
                j.total_generations = max(total, gen)
                j.progress = last_progress
                j.live_history_json = [h.model_dump() for h in history]
                db.commit()

        def cancel_check() -> bool:
            if executor_cancelled():
                return True
            db.expire_all()
            j = db.query(OptimizationJobModel).filter(OptimizationJobModel.id == job_id).first()
            return bool(j and j.cancel_requested)

        output = EvolutionEngine.run_optimization(
            initial_topo=mem_topo,
            req=req,
            progress_cb=progress_cb,
            cancel_check=cancel_check,
        )

        # Final race-condition guard: if cancel was requested right before commit, do not report completed
        if cancel_check():
            raise OptimizationCancelledError("Optimization cancelled before final result persistence.")

        init_eval: EvaluationOutcome = output["initial_eval"]
        best_eval: EvaluationOutcome = output["best_eval"]
        history: List[GenerationHistoryPoint] = output["history"]
        recommendations = output["recommendations"]

        opt_snapshot = TopologyManager.from_in_memory_snapshot(best_eval.topology)
        opt_snapshot["name"] = f"{mem_topo.name} (Optimized)"

        result_row = OptimizationResultModel(
            job_id=job_id,
            initial_score=init_eval.scores.weighted_fitness,
            final_score=best_eval.scores.weighted_fitness,
            feasible=best_eval.scores.feasible,
            evaluated_candidates=output["evaluated_candidates"],
            runtime_seconds=output["runtime_seconds"],
            initial_objective_scores_json=init_eval.scores.model_dump(),
            objective_scores_json=best_eval.scores.model_dump(),
            initial_metrics_json=_outcome_metrics_dict(init_eval),
            final_metrics_json=_outcome_metrics_dict(best_eval),
            generation_history_json=[h.model_dump() for h in history],
            optimized_topology_json=opt_snapshot,
            recommendations_json=[r.model_dump() for r in recommendations],
            constraint_violations_json=best_eval.scores.constraint_violations,
        )
        db.add(result_row)

        if req.apply_to_new_topology and best_eval.scores.feasible:
            new_payload = TopologyCreate(
                name=f"{mem_topo.name} (Optimized)",
                description=f"Auto-saved from optimization job {job_id} ({req.method.value})",
                is_directed=mem_topo.is_directed,
                is_synthetic=True,
                nodes=[NodeCreate(**n) for n in opt_snapshot["nodes"]],
                links=[LinkCreate(**l) for l in opt_snapshot["links"]],
                demands=[TrafficDemandCreate(**d) for d in opt_snapshot["demands"]],
            )
            TopologyManager.create_topology(db, new_payload)

        job = db.query(OptimizationJobModel).filter(OptimizationJobModel.id == job_id).first()
        if job:
            if job.cancel_requested or executor_cancelled():
                db.rollback()
                job = db.query(OptimizationJobModel).filter(OptimizationJobModel.id == job_id).first()
                if job:
                    job.status = "cancelled"
                    job.error_message = "Optimization cancelled before completion."
                    job.completed_at = _utcnow()
                    db.commit()
                return
            job.status = "completed"
            job.progress = 1.0
            job.current_generation = len(history)
            job.completed_at = _utcnow()
        db.commit()

    except OptimizationCancelledError as exc:
        logger.info("Optimization job %s cancelled: %s", job_id, exc)
        db.rollback()
        job = db.query(OptimizationJobModel).filter(OptimizationJobModel.id == job_id).first()
        if job:
            job.status = "cancelled"
            job.error_message = str(exc)
            job.completed_at = _utcnow()
            db.commit()
    except Exception as exc:
        logger.exception("Optimization job %s failed", job_id)
        db.rollback()
        job = db.query(OptimizationJobModel).filter(OptimizationJobModel.id == job_id).first()
        if job:
            job.status = "failed"
            job.error_message = str(exc)
            job.completed_at = _utcnow()
            db.commit()
    finally:
        db.close()


def _mark_cmp_job_cancelled(job_id: str, bind_engine, reason: str) -> None:
    LocalSession = sessionmaker(autocommit=False, autoflush=False, bind=bind_engine, future=True)
    db = LocalSession()
    try:
        job = db.query(ComparisonJobModel).filter(ComparisonJobModel.id == job_id).first()
        if job and job.status not in {"completed", "failed", "cancelled"}:
            job.status = "cancelled"
            job.cancel_requested = True
            job.error_message = reason
            job.status_message = "Cancelled"
            job.completed_at = _utcnow()
            db.commit()
    finally:
        db.close()


def _run_cmp_job_task(
    job_id: str,
    topology_id: str,
    req_dict: dict,
    bind_engine,
    executor_cancelled: Callable[[], bool],
) -> None:
    LocalSession = sessionmaker(autocommit=False, autoflush=False, bind=bind_engine, future=True)
    db = LocalSession()
    last_progress = 0.0
    try:
        job = db.query(ComparisonJobModel).filter(ComparisonJobModel.id == job_id).first()
        if not job or job.status == "cancelled" or job.cancel_requested or executor_cancelled():
            if job and job.status not in {"completed", "failed", "cancelled"}:
                job.status = "cancelled"
                job.error_message = "Cancelled before execution started."
                job.completed_at = _utcnow()
                db.commit()
            return

        job.status = "running"
        job.started_at = _utcnow()
        job.status_message = "Running equal-budget comparison..."
        db.commit()

        req = BenchmarkComparisonRequest.model_validate(req_dict)
        topo_model = TopologyManager.get_topology(db, topology_id)
        mem_topo = TopologyManager.to_in_memory(topo_model)

        def progress_cb(done: int, total: int, msg: str) -> None:
            nonlocal last_progress
            j = db.query(ComparisonJobModel).filter(ComparisonJobModel.id == job_id).first()
            if j and j.status == "running":
                computed = _clamp_progress(done / max(total, 1), max_val=0.99)
                last_progress = max(last_progress, computed)
                j.completed_steps = done
                j.total_steps = total
                j.progress = last_progress
                j.status_message = msg[:240]
                db.commit()

        def cancel_check() -> bool:
            if executor_cancelled():
                return True
            db.expire_all()
            j = db.query(ComparisonJobModel).filter(ComparisonJobModel.id == job_id).first()
            return bool(j and j.cancel_requested)

        report = EvolutionEngine.run_benchmark_comparison(
            mem_topo,
            req,
            progress_cb=progress_cb,
            cancel_check=cancel_check,
        )

        if cancel_check():
            raise OptimizationCancelledError("Comparison cancelled before final result persistence.")

        job = db.query(ComparisonJobModel).filter(ComparisonJobModel.id == job_id).first()
        if job:
            job.status = "completed"
            job.progress = 1.0
            job.completed_steps = job.total_steps
            job.status_message = (
                "No feasible method found" if report.winner_method == "NO_FEASIBLE_METHOD_FOUND"
                else f"Completed with winner {report.winner_method}"
            )
            job.result_json = report.model_dump(mode="json")
            job.completed_at = _utcnow()
            db.commit()

    except OptimizationCancelledError as exc:
        logger.info("Comparison job %s cancelled: %s", job_id, exc)
        db.rollback()
        job = db.query(ComparisonJobModel).filter(ComparisonJobModel.id == job_id).first()
        if job:
            job.status = "cancelled"
            job.error_message = str(exc)
            job.status_message = "Cancelled"
            job.completed_at = _utcnow()
            db.commit()
    except Exception as exc:
        logger.exception("Comparison job %s failed", job_id)
        db.rollback()
        job = db.query(ComparisonJobModel).filter(ComparisonJobModel.id == job_id).first()
        if job:
            job.status = "failed"
            job.error_message = str(exc)
            job.status_message = "Failed"
            job.completed_at = _utcnow()
            db.commit()
    finally:
        db.close()


def _serialize_job(job: OptimizationJobModel) -> OptimizationJobRead:
    result_schema = None
    if job.result is not None:
        r = job.result
        result_schema = OptimizationResultRead(
            job_id=r.job_id,
            initial_score=r.initial_score,
            final_score=r.final_score,
            feasible=r.feasible,
            evaluated_candidates=r.evaluated_candidates,
            runtime_seconds=r.runtime_seconds,
            initial_objective_scores=ObjectiveScores.model_validate(r.initial_objective_scores_json),
            objective_scores=ObjectiveScores.model_validate(r.objective_scores_json),
            initial_metrics=r.initial_metrics_json,
            final_metrics=r.final_metrics_json,
            generation_history=[GenerationHistoryPoint.model_validate(h) for h in r.generation_history_json],
            optimized_topology=OptimizedTopologySnapshot.model_validate(r.optimized_topology_json),
            recommendations=[RecommendationItem.model_validate(rec) for rec in r.recommendations_json] if r.feasible else [],
            constraint_violations=r.constraint_violations_json,
        )

    return OptimizationJobRead(
        id=job.id,
        topology_id=job.topology_id,
        method=job.method,
        status=job.status,
        progress=max(0.0, min(1.0, float(job.progress))),
        current_generation=job.current_generation,
        total_generations=job.total_generations,
        config=job.config_json,
        live_history=[GenerationHistoryPoint.model_validate(h) for h in (job.live_history_json or [])],
        error_message=job.error_message,
        created_at=job.created_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
        result=result_schema,
    )


def _serialize_cmp_job(job: ComparisonJobModel) -> ComparisonJobRead:
    result_schema = (
        BenchmarkComparisonReport.model_validate(job.result_json)
        if job.result_json is not None
        else None
    )
    return ComparisonJobRead(
        id=job.id,
        topology_id=job.topology_id,
        status=job.status,
        progress=max(0.0, min(1.0, float(job.progress))),
        completed_steps=job.completed_steps,
        total_steps=job.total_steps,
        status_message=job.status_message or "",
        config=job.config_json,
        error_message=job.error_message,
        created_at=job.created_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
        result=result_schema,
    )


@router.get("/executor/status")
def get_executor_status():
    return get_job_executor().stats()


@router.post("", response_model=OptimizationJobRead, status_code=status.HTTP_202_ACCEPTED)
def start_optimization(payload: OptimizationRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    if payload.population_size * payload.generations > settings.max_optimization_evaluations:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Evaluation budget exceeds limit ({settings.max_optimization_evaluations}).",
        )
    try:
        topo = TopologyManager.get_topology(db, payload.topology_id)
    except TopologyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    if len(topo.nodes) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Topology must contain at least 2 nodes to optimize.",
        )

    job = OptimizationJobModel(
        topology_id=payload.topology_id,
        method=payload.method.value,
        status="pending",
        progress=0.0,
        current_generation=0,
        total_generations=payload.generations,
        config_json=payload.model_dump(mode="json"),
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    bind_engine = db.get_bind()
    req_dump = payload.model_dump(mode="json")
    executor = get_job_executor()
    try:
        executor.submit(
            job_id=job.id,
            job_kind="optimization",
            task_fn=lambda is_cancelled: _run_opt_job_task(
                job.id, payload.topology_id, req_dump, bind_engine, is_cancelled
            ),
            on_queued_cancel=lambda reason: _mark_opt_job_cancelled(job.id, bind_engine, reason),
        )
    except JobQueueFullError as exc:
        job.status = "failed"
        job.error_message = str(exc)
        job.completed_at = _utcnow()
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc
    except JobExecutorShutdownError as exc:
        job.status = "failed"
        job.error_message = str(exc)
        job.completed_at = _utcnow()
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    return _serialize_job(job)


@router.get("", response_model=List[OptimizationJobRead])
def list_optimization_jobs(limit: int = 20, db: Session = Depends(get_db)):
    jobs = (
        db.query(OptimizationJobModel)
        .order_by(OptimizationJobModel.created_at.desc())
        .limit(min(max(limit, 1), 100))
        .all()
    )
    return [_serialize_job(j) for j in jobs]


@router.post("/compare/jobs", response_model=ComparisonJobRead, status_code=status.HTTP_202_ACCEPTED)
def start_comparison_job(payload: BenchmarkComparisonRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    total_evals = payload.evaluation_budget * payload.repeats * 3
    if total_evals > settings.max_optimization_evaluations:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Comparison workload ({total_evals} evals) exceeds limit "
                f"({settings.max_optimization_evaluations})."
            ),
        )
    try:
        topo = TopologyManager.get_topology(db, payload.topology_id)
    except TopologyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    if len(topo.nodes) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Topology must contain at least 2 nodes to compare methods.",
        )

    cjob = ComparisonJobModel(
        topology_id=payload.topology_id,
        status="pending",
        progress=0.0,
        completed_steps=0,
        total_steps=3 * payload.repeats,
        status_message="Queued for execution...",
        config_json=payload.model_dump(mode="json"),
    )
    db.add(cjob)
    db.commit()
    db.refresh(cjob)

    bind_engine = db.get_bind()
    req_dump = payload.model_dump(mode="json")
    executor = get_job_executor()
    try:
        executor.submit(
            job_id=cjob.id,
            job_kind="comparison",
            task_fn=lambda is_cancelled: _run_cmp_job_task(
                cjob.id, payload.topology_id, req_dump, bind_engine, is_cancelled
            ),
            on_queued_cancel=lambda reason: _mark_cmp_job_cancelled(cjob.id, bind_engine, reason),
        )
    except JobQueueFullError as exc:
        cjob.status = "failed"
        cjob.error_message = str(exc)
        cjob.status_message = "Rejected (queue full)"
        cjob.completed_at = _utcnow()
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc
    except JobExecutorShutdownError as exc:
        cjob.status = "failed"
        cjob.error_message = str(exc)
        cjob.status_message = "Rejected (shutting down)"
        cjob.completed_at = _utcnow()
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    return _serialize_cmp_job(cjob)


@router.get("/compare/jobs", response_model=List[ComparisonJobRead])
def list_comparison_jobs(limit: int = 20, db: Session = Depends(get_db)):
    rows = (
        db.query(ComparisonJobModel)
        .order_by(ComparisonJobModel.created_at.desc())
        .limit(min(max(limit, 1), 100))
        .all()
    )
    return [_serialize_cmp_job(r) for r in rows]


@router.get("/compare/jobs/{job_id}", response_model=ComparisonJobRead)
def get_comparison_job(job_id: str, db: Session = Depends(get_db)):
    db.expire_all()
    cjob = db.query(ComparisonJobModel).filter(ComparisonJobModel.id == job_id).first()
    if not cjob:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Comparison job '{job_id}' not found."
        )
    return _serialize_cmp_job(cjob)


@router.post("/compare/jobs/{job_id}/cancel", response_model=ComparisonJobRead)
def cancel_comparison_job(job_id: str, db: Session = Depends(get_db)):
    cjob = db.query(ComparisonJobModel).filter(ComparisonJobModel.id == job_id).first()
    if not cjob:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Comparison job '{job_id}' not found."
        )
    if cjob.status in {"completed", "failed", "cancelled"}:
        return _serialize_cmp_job(cjob)

    cjob.cancel_requested = True
    cjob.status_message = "Cancellation requested..."
    db.commit()

    cancel_state = get_job_executor().cancel(job_id, reason="Cancelled by user.")
    db.expire_all()
    cjob = db.query(ComparisonJobModel).filter(ComparisonJobModel.id == job_id).first()
    if cjob and cancel_state == "cancelled_queued" and cjob.status not in {"completed", "failed", "cancelled"}:
        cjob.status = "cancelled"
        cjob.error_message = "Cancelled while queued."
        cjob.status_message = "Cancelled"
        cjob.completed_at = _utcnow()
        db.commit()
        db.refresh(cjob)
    elif cjob and cjob.status == "pending" and cancel_state is None:
        cjob.status = "cancelled"
        cjob.status_message = "Cancelled"
        cjob.completed_at = _utcnow()
        db.commit()
        db.refresh(cjob)
    assert cjob is not None
    return _serialize_cmp_job(cjob)


@router.post("/compare", response_model=BenchmarkComparisonReport)
def compare_optimization_methods(payload: BenchmarkComparisonRequest, db: Session = Depends(get_db)):
    """Backward-compatible synchronous comparison endpoint guarded by workload limits."""
    settings = get_settings()
    if (
        payload.evaluation_budget > settings.max_sync_compare_budget
        or payload.repeats > settings.max_sync_compare_repeats
        or payload.evaluation_budget * payload.repeats * 3 > settings.max_optimization_evaluations
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Synchronous /compare is limited to budget <= {settings.max_sync_compare_budget} "
                f"and repeats <= {settings.max_sync_compare_repeats}. "
                "Use POST /api/optimization/compare/jobs for larger non-blocking comparisons."
            ),
        )
    try:
        topo = TopologyManager.get_topology(db, payload.topology_id)
    except TopologyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    mem_topo = TopologyManager.to_in_memory(topo)
    return EvolutionEngine.run_benchmark_comparison(mem_topo, payload)


@router.get("/{job_id}", response_model=OptimizationJobRead)
def get_optimization_job(job_id: str, db: Session = Depends(get_db)):
    db.expire_all()
    job = db.query(OptimizationJobModel).filter(OptimizationJobModel.id == job_id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Job '{job_id}' not found.")
    return _serialize_job(job)


@router.post("/{job_id}/cancel", response_model=OptimizationJobRead)
def cancel_optimization_job(job_id: str, db: Session = Depends(get_db)):
    job = db.query(OptimizationJobModel).filter(OptimizationJobModel.id == job_id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Job '{job_id}' not found.")
    if job.status in {"completed", "failed", "cancelled"}:
        return _serialize_job(job)

    job.cancel_requested = True
    db.commit()

    cancel_state = get_job_executor().cancel(job_id, reason="Cancelled by user.")
    db.expire_all()
    job = db.query(OptimizationJobModel).filter(OptimizationJobModel.id == job_id).first()
    if job and cancel_state == "cancelled_queued" and job.status not in {"completed", "failed", "cancelled"}:
        job.status = "cancelled"
        job.error_message = "Cancelled while queued."
        job.completed_at = _utcnow()
        db.commit()
        db.refresh(job)
    elif job and job.status == "pending" and cancel_state is None:
        job.status = "cancelled"
        job.completed_at = _utcnow()
        db.commit()
        db.refresh(job)
    assert job is not None
    return _serialize_job(job)
