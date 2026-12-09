"""SQLAlchemy model for topology links."""

from sqlalchemy import Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class LinkModel(Base):
    """Represents a physical or logical link between two nodes in a topology."""

    __tablename__ = "links"
    __table_args__ = (UniqueConstraint("topology_id", "link_id", name="uq_topology_link_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    topology_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("topologies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    link_id: Mapped[str] = mapped_column(String(64), nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    target: Mapped[str] = mapped_column(String(64), nullable=False)
    bandwidth_mbps: Mapped[float] = mapped_column(Float, nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    cost: Mapped[float] = mapped_column(Float, nullable=False)
    reliability: Mapped[float] = mapped_column(Float, default=0.999, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)

    topology = relationship("TopologyModel", back_populates="links")
