"""Deterministic traffic demand preparation and queuing delay helpers."""

from __future__ import annotations

from typing import List
from app.services.topology_manager import InMemoryDemand


PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}


def sort_demands_deterministically(demands: List[InMemoryDemand]) -> List[InMemoryDemand]:
    """Order demands by priority (high -> medium -> low), then demand_id."""
    return sorted(
        demands,
        key=lambda d: (PRIORITY_RANK.get(d.priority, 1), d.demand_id),
    )


def estimate_congestion_delay_ms(utilization: float, queue_factor_ms: float = 2.5) -> float:
    """Estimate nonlinear queuing delay on a link using a bounded M/M/1-inspired curve.

    Clearly separates base propagation/serialization latency from congestion delay.
    When utilization approaches or reaches 1.0, the delay is capped smoothly so
    metrics remain finite and strictly increasing with utilization.
    """
    if utilization <= 0.0 or queue_factor_ms <= 0.0:
        return 0.0
    if utilization < 0.98:
        return float(queue_factor_ms * (utilization / (1.0 - utilization)))
    # Smoothly bounded penalty above 98% utilization
    base_at_98 = queue_factor_ms * (0.98 / 0.02)
    return float(base_at_98 + (utilization - 0.98) * 120.0)
