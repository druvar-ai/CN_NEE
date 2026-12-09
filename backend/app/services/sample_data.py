"""Sample synthetic topology loader and seeder."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import List
from sqlalchemy.orm import Session

from app.models.topology import TopologyModel
from app.schemas.topology import TopologyCreate
from app.services.topology_manager import TopologyManager

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
SAMPLE_FILES = [
    "campus_network.json",
    "enterprise_office.json",
    "datacenter_fabric.json",
]


def load_sample_payloads() -> List[TopologyCreate]:
    payloads: List[TopologyCreate] = []
    for fname in SAMPLE_FILES:
        path = DATA_DIR / fname
        if not path.exists():
            logger.warning("Sample topology file missing: %s", path)
            continue
        raw = json.loads(path.read_text(encoding="utf-8"))
        payloads.append(TopologyCreate.model_validate(raw))
    return payloads


def seed_sample_topologies(db: Session, force: bool = False) -> List[TopologyModel]:
    """Ensure sample synthetic topologies exist in the database."""
    existing = db.query(TopologyModel).all()
    existing_names = {t.name for t in existing}
    if existing and not force:
        return existing

    created: List[TopologyModel] = []
    for payload in load_sample_payloads():
        if payload.name in existing_names:
            continue
        topo = TopologyManager.create_topology(db, payload)
        created.append(topo)
        logger.info("Seeded synthetic sample topology '%s' (%s)", topo.name, topo.id)

    return db.query(TopologyModel).order_by(TopologyModel.created_at.asc()).all()
