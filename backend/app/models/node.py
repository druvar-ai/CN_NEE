"""SQLAlchemy model for topology nodes."""

from sqlalchemy import Float, ForeignKey, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class NodeModel(Base):
    """Represents a network device node within a topology."""

    __tablename__ = "nodes"
    __table_args__ = (UniqueConstraint("topology_id", "node_id", name="uq_topology_node_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    topology_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("topologies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    node_id: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    device_type: Mapped[str] = mapped_column(String(32), nullable=False)
    processing_capacity_mbps: Mapped[float] = mapped_column(Float, default=10000.0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    location: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    cost: Mapped[float] = mapped_column(Float, default=1000.0, nullable=False)
    x: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    y: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    topology = relationship("TopologyModel", back_populates="nodes")
