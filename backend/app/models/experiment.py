"""SQLAlchemy models for traffic demands, failures, optimization jobs, and experiments."""

from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TrafficDemandModel(Base):
    """Traffic flow requirement between a source and destination node."""

    __tablename__ = "traffic_demands"
    __table_args__ = (UniqueConstraint("topology_id", "demand_id", name="uq_topology_demand_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    topology_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("topologies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    demand_id: Mapped[str] = mapped_column(String(64), nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    destination: Mapped[str] = mapped_column(String(64), nullable=False)
    bandwidth_mbps: Mapped[float] = mapped_column(Float, nullable=False)
    priority: Mapped[str] = mapped_column(String(16), default="medium", nullable=False)
    packet_size_bytes: Mapped[int] = mapped_column(Integer, default=1500, nullable=False)
    volume_gb: Mapped[float] = mapped_column(Float, default=10.0, nullable=False)

    topology = relationship("TopologyModel", back_populates="demands")


class FailureScenarioModel(Base):
    """Saved failure-injection scenario attached to a topology."""

    __tablename__ = "failure_scenarios"
    __table_args__ = (UniqueConstraint("topology_id", "scenario_id", name="uq_topology_scenario_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    topology_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("topologies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scenario_id: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    scenario_type: Mapped[str] = mapped_column(String(48), nullable=False)
    config_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    topology = relationship("TopologyModel", back_populates="failure_scenarios")


class OptimizationJobModel(Base):
    """Tracks a background evolutionary or baseline optimization run."""

    __tablename__ = "optimization_jobs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: str(uuid4()))
    topology_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("topologies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    method: Mapped[str] = mapped_column(String(32), default="genetic_algorithm", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    progress: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    current_generation: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_generations: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    config_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    live_history_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    topology = relationship("TopologyModel", back_populates="optimization_jobs")
    result = relationship(
        "OptimizationResultModel", back_populates="job", uselist=False, cascade="all, delete-orphan"
    )


class OptimizationResultModel(Base):
    """Stores the computed outcome of a completed or cancelled optimization job."""

    __tablename__ = "optimization_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("optimization_jobs.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    initial_score: Mapped[float] = mapped_column(Float, nullable=False)
    final_score: Mapped[float] = mapped_column(Float, nullable=False)
    feasible: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    evaluated_candidates: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    runtime_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    objective_scores_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    initial_objective_scores_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    initial_metrics_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    final_metrics_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    generation_history_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    optimized_topology_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    recommendations_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    constraint_violations_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    job = relationship("OptimizationJobModel", back_populates="result")


class ExperimentModel(Base):
    """Saved optimization experiment record for longitudinal comparison."""

    __tablename__ = "experiments"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    topology_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("topologies.id", ondelete="SET NULL"), nullable=True
    )
    topology_name: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    job_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("optimization_jobs.id", ondelete="SET NULL"), nullable=True
    )
    method: Mapped[str] = mapped_column(String(32), nullable=False)
    config_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    summary_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    metrics = relationship("ExperimentMetricModel", back_populates="experiment", cascade="all, delete-orphan")


class ExperimentMetricModel(Base):
    """Individual normalized or raw metric comparison stored with an experiment."""

    __tablename__ = "experiment_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    experiment_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    metric_name: Mapped[str] = mapped_column(String(80), nullable=False)
    initial_value: Mapped[float] = mapped_column(Float, nullable=False)
    optimized_value: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    delta: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    experiment = relationship("ExperimentModel", back_populates="metrics")


class ComparisonJobModel(Base):
    """Tracks a non-blocking multi-method benchmark comparison run."""

    __tablename__ = "comparison_jobs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: str(uuid4()))
    topology_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("topologies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    progress: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    completed_steps: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_steps: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status_message: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    config_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    result_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
