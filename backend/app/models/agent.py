"""SQLAlchemy ORM models for the Autonomous Network Optimization Agent."""

from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AgentRunModel(Base):
    """Persists an autonomous optimization agent run and its immutable input snapshot."""

    __tablename__ = "agent_runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: str(uuid4()))
    topology_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("topologies.id", ondelete="SET NULL"), nullable=True, index=True
    )
    topology_name: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    goal_preset: Mapped[str] = mapped_column(String(48), default="balanced", nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="PENDING", nullable=False, index=True)
    outcome: Mapped[str] = mapped_column(String(40), default="pending", nullable=False)
    current_stage: Mapped[str] = mapped_column(String(40), default="PENDING", nullable=False)
    progress: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    current_attempt: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    active_strategy: Mapped[str | None] = mapped_column(String(32), nullable=True)
    best_feasible_fitness: Mapped[float | None] = mapped_column(Float, nullable=True)

    eval_budget_total: Mapped[int] = mapped_column(Integer, default=160, nullable=False)
    evals_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cache_hits: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    input_fingerprint: Mapped[str] = mapped_column(String(64), default="", nullable=False, index=True)
    request_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    snapshot_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    effective_config_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    diagnosis_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    plan_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    budget_summary_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    termination_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    steps = relationship(
        "AgentStepModel",
        back_populates="run",
        cascade="all, delete-orphan",
        order_by="AgentStepModel.sequence",
    )
    attempts = relationship(
        "AgentAttemptModel",
        back_populates="run",
        cascade="all, delete-orphan",
        order_by="AgentAttemptModel.attempt_number",
    )
    result = relationship(
        "AgentResultModel",
        back_populates="run",
        uselist=False,
        cascade="all, delete-orphan",
    )


class AgentStepModel(Base):
    """Ordered, timestamped, evidence-backed decision event produced during an agent run."""

    __tablename__ = "agent_steps"
    __table_args__ = (UniqueConstraint("run_id", "sequence", name="uq_agent_step_sequence"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    stage: Mapped[str] = mapped_column(String(40), nullable=False)
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    decision: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_metrics_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    policy_name: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    alternative_action: Mapped[str | None] = mapped_column(Text, nullable=True)
    tool_invoked: Mapped[str | None] = mapped_column(String(80), nullable=True)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    outcome: Mapped[str] = mapped_column(String(48), default="ok", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    run = relationship("AgentRunModel", back_populates="steps")


class AgentAttemptModel(Base):
    """Records an individual bounded optimization attempt executed by the agent."""

    __tablename__ = "agent_attempts"
    __table_args__ = (UniqueConstraint("run_id", "attempt_number", name="uq_agent_attempt_number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    method: Mapped[str] = mapped_column(String(32), nullable=False)
    seed: Mapped[int] = mapped_column(Integer, nullable=False)
    params_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    evals_allocated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    evals_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cache_hits: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    initial_fitness: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    final_fitness: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    feasible: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    violations_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    stagnated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    adaptive_decision: Mapped[str] = mapped_column(String(48), default="", nullable=False)
    rationale: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    run = relationship("AgentRunModel", back_populates="attempts")


class AgentResultModel(Base):
    """Stores the independently validated final output and offline reports for an agent run."""

    __tablename__ = "agent_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    recommended_feasible: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    initial_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    final_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    initial_metrics_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    final_metrics_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    initial_objective_scores_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    final_objective_scores_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    optimized_topology_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    best_infeasible_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    recommendations_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    validation_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    report_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    report_markdown: Mapped[str] = mapped_column(Text, default="", nullable=False)
    termination_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)

    run = relationship("AgentRunModel", back_populates="result")
