"""API routes for persistent Optimization Experiments."""

from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.experiment import ExperimentMetricModel, ExperimentModel, OptimizationJobModel
from app.schemas.optimization import ExperimentCreate, ExperimentMetricRead, ExperimentRead
from app.services.topology_manager import TopologyManager

router = APIRouter(prefix="/experiments", tags=["Experiments"])


def _serialize_experiment(exp: ExperimentModel) -> ExperimentRead:
    return ExperimentRead(
        id=exp.id,
        name=exp.name,
        description=exp.description,
        topology_id=exp.topology_id,
        topology_name=exp.topology_name,
        job_id=exp.job_id,
        method=exp.method,
        config_json=exp.config_json,
        summary_json=exp.summary_json,
        created_at=exp.created_at,
        metrics=[
            ExperimentMetricRead(
                metric_name=m.metric_name,
                initial_value=m.initial_value,
                optimized_value=m.optimized_value,
                unit=m.unit,
                delta=m.delta,
            )
            for m in exp.metrics
        ],
    )


@router.get("", response_model=List[ExperimentRead])
def list_experiments(db: Session = Depends(get_db)):
    rows = db.query(ExperimentModel).order_by(ExperimentModel.created_at.desc()).all()
    return [_serialize_experiment(r) for r in rows]


@router.post("", response_model=ExperimentRead, status_code=status.HTTP_201_CREATED)
def save_experiment(payload: ExperimentCreate, db: Session = Depends(get_db)):
    job = db.query(OptimizationJobModel).filter(OptimizationJobModel.id == payload.job_id).first()
    if not job or not job.result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Completed optimization job '{payload.job_id}' with result not found.",
        )

    res = job.result
    try:
        topo = TopologyManager.get_topology(db, job.topology_id)
        topo_name = topo.name
    except Exception:
        topo_name = "Unknown Topology"

    init_m = res.initial_metrics_json
    fin_m = res.final_metrics_json

    summary = {
        "initial_score": res.initial_score,
        "final_score": res.final_score,
        "score_delta": round(res.final_score - res.initial_score, 4),
        "feasible": res.feasible,
        "evaluated_candidates": res.evaluated_candidates,
        "runtime_seconds": res.runtime_seconds,
        "recommendations_count": len(res.recommendations_json),
        "initial_metrics": init_m,
        "final_metrics": fin_m,
        "initial_objective_scores": res.initial_objective_scores_json,
        "objective_scores": res.objective_scores_json,
        "recommendations": res.recommendations_json,
        "optimized_topology": res.optimized_topology_json,
    }

    exp = ExperimentModel(
        name=payload.name,
        description=payload.description,
        topology_id=job.topology_id,
        topology_name=topo_name,
        job_id=job.id,
        method=job.method,
        config_json=job.config_json,
        summary_json=summary,
    )
    db.add(exp)
    db.flush()

    metric_specs = [
        ("Weighted Fitness", res.initial_score, res.final_score, "score"),
        (
            "Avg End-to-End Latency",
            float(init_m.get("avg_end_to_end_latency_ms") or 0.0),
            float(fin_m.get("avg_end_to_end_latency_ms") or 0.0),
            "ms",
        ),
        (
            "Max Link Utilization",
            float(init_m.get("max_link_utilization") or 0.0) * 100.0,
            float(fin_m.get("max_link_utilization") or 0.0) * 100.0,
            "%",
        ),
        (
            "Worst-Case Failure Delivery",
            float(init_m.get("worst_case_failure_delivery_ratio") or 0.0) * 100.0,
            float(fin_m.get("worst_case_failure_delivery_ratio") or 0.0) * 100.0,
            "%",
        ),
        (
            "Total Infrastructure Cost",
            float(init_m.get("total_cost") or 0.0),
            float(fin_m.get("total_cost") or 0.0),
            "units",
        ),
        (
            "Articulation Points",
            float(init_m.get("articulation_points") or 0.0),
            float(fin_m.get("articulation_points") or 0.0),
            "count",
        ),
    ]

    for m_name, v0, v1, unit in metric_specs:
        db.add(
            ExperimentMetricModel(
                experiment_id=exp.id,
                metric_name=m_name,
                initial_value=round(v0, 4),
                optimized_value=round(v1, 4),
                unit=unit,
                delta=round(v1 - v0, 4),
            )
        )

    db.commit()
    db.refresh(exp)
    return _serialize_experiment(exp)


@router.get("/{experiment_id}", response_model=ExperimentRead)
def get_experiment(experiment_id: str, db: Session = Depends(get_db)):
    exp = db.query(ExperimentModel).filter(ExperimentModel.id == experiment_id).first()
    if not exp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Experiment '{experiment_id}' not found."
        )
    return _serialize_experiment(exp)


@router.delete("/{experiment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_experiment(experiment_id: str, db: Session = Depends(get_db)):
    exp = db.query(ExperimentModel).filter(ExperimentModel.id == experiment_id).first()
    if not exp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Experiment '{experiment_id}' not found."
        )
    db.delete(exp)
    db.commit()
