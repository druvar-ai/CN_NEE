"""SQLAlchemy model for network topologies."""

from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import Boolean, DateTime, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TopologyModel(Base):
    """Represents a stored network topology."""

    __tablename__ = "topologies"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_directed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    nodes = relationship("NodeModel", back_populates="topology", cascade="all, delete-orphan")
    links = relationship("LinkModel", back_populates="topology", cascade="all, delete-orphan")
    demands = relationship("TrafficDemandModel", back_populates="topology", cascade="all, delete-orphan")
    failure_scenarios = relationship(
        "FailureScenarioModel", back_populates="topology", cascade="all, delete-orphan"
    )
    optimization_jobs = relationship(
        "OptimizationJobModel", back_populates="topology", cascade="all, delete-orphan"
    )
