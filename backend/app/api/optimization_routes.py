"""API routes for background Evolutionary Optimization, polling, cancellation, and comparison."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
import threading
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.database import get_db
from app.models.experiment import OptimizationJobModel, OptimizationResultModel
from app.schemas.optimization import (
    BenchmarkComparisonReport,
    BenchmarkComparisonRequest,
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
from app.services.topology_manager import TopologyManager, TopologyNotFoundError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/optimization", tags=["Optimization"])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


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


def _run_job_in_background(
    job_id: str,
    topology_id: str,
    req_dict: dict,
    bind_engine,
) -> None:
    LocalSession = sessionmaker(autocommit=False, autoflush=False, bind=bind_engine, future=True)
    db = LocalSession()
    try:
        job = db.query(OptimizationJobModel).filter(OptimizationJobModel.id == job_id).first()
        if not job:
            return
        job.status = "running"
        job.started_at = _utcnow()
        db.commit()

        req = OptimizationRequest.model_validate(req_dict)
        topo_model = TopologyManager.get_topology(db, topology_id)
        mem_topo = TopologyManager.to_in_memory(topo_model)

        def progress_cb(gen: int, total: int, history: List[GenerationHistoryPoint]) -> None:
            j = db.query(OptimizationJobModel).filter(OptimizationJobModel.id == job_id).first()
            if j:
                j.current_generation = gen
                j.total_generations = total
                j.progress = round(min(0.99, gen / max(total, 1)), 3)
                j.live_history_json = [h.model_dump() for h in history]
                db.commit()

        def cancel_check() -> bool:
            db.expire_all()
            j = db.query(OptimizationJobModel).filter(OptimizationJobModel.id == job_id).first()
            return bool(j and j.cancel_requested)

        output = EvolutionEngine.run_optimization(
            initial_topo=mem_topo,
            req=req,
            progress_cb=progress_cb,
            cancel_check=cancel_check,
        )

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
            job.status = "completed"
            job.progress = 1.0
            job.current_generation = len(history)
            job.completed_at = _utcnow()
        db.commit()

    except OptimizationCancelledError as exc:
        logger.info("Optimization job %s cancelled: %s", job_id, exc)
        job = db.query(OptimizationJobModel).filter(OptimizationJobModel.id == job_id).first()
        if job:
            job.status = "cancelled"
            job.error_message = str(exc)
            job.completed_at = _utcnow()
            db.commit()
    except Exception as exc:
        logger.exception("Optimization job %s failed", job_id)
        job = db.query(OptimizationJobModel).filter(OptimizationJobModel.id == job_id).first()
        if job:
            job.status = "failed"
            job.error_message = str(exc)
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
            recommendations=[RecommendationItem.model_validate(rec) for rec in r.recommendations_json],
            constraint_violations=r.constraint_violations_json,
        )

    return OptimizationJobRead(
        id=job.id,
        topology_id=job.topology_id,
        method=job.method,
        status=job.status,
        progress=job.progress,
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
    worker = threading.Thread(
        target=_run_job_in_background,
        args=(job.id, payload.topology_id, payload.model_dump(mode="json"), bind_engine),
        daemon=True,
    )
    worker.start()

    return _serialize_job(job)


@router.get("", response_model=List[OptimizationJobRead])
def list_optimization_jobs(limit: int = 20, db: Session = Depends(get_db)):
    jobs = (
        db.query(OptimizationJobModel)
        .order_by(OptimizationJobModel.created_at.desc())
        .limit(min(limit, 100))
        .all()
    )
    return [_serialize_job(j) for j in jobs]


@router.get("/{job_id}", response_model=OptimizationJobRead)
def get_optimization_job(job_id: str, db: Session = Depends(get_db)):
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
    if job.status == "pending":
        job.status = "cancelled"
        job.completed_at = _utcnow()
    db.commit()
    db.refresh(job)
    return _serialize_job(job)


@router.post("/compare", response_model=BenchmarkComparisonReport)
def compare_optimization_methods(payload: BenchmarkComparisonRequest, db: Session = Depends(get_db)):
    try:
        topo = TopologyManager.get_topology(db, payload.topology_id)
    except TopologyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    mem_topo = TopologyManager.to_in_memory(topo)
    return EvolutionEngine.run_benchmark_comparison(mem_topo, payload)
