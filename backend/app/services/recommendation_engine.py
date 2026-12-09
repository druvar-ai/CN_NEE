"""Explainable Topology Recommendation Engine derived from actual computed metrics."""

from __future__ import annotations

from typing import Dict, List, Optional
from app.schemas.optimization import RecommendationItem
from app.services.fitness_engine import EvaluationOutcome


class RecommendationEngine:
    """Generates evidence-backed topology recommendations by comparing initial vs optimized states."""

    @staticmethod
    def generate(
        initial: EvaluationOutcome,
        optimized: EvaluationOutcome,
    ) -> List[RecommendationItem]:
        recommendations: List[RecommendationItem] = []

        init_topo = initial.topology
        opt_topo = optimized.topology

        init_by_pair = {
            init_topo.edge_key(l.source, l.target): l for l in init_topo.links.values()
        }
        opt_by_pair = {
            opt_topo.edge_key(l.source, l.target): l for l in opt_topo.links.values()
        }

        node_metric_map = {m.node_id: m for m in initial.analysis.node_metrics}
        init_link_util = {lr.link_id: lr for lr in initial.simulation.link_results}
        opt_link_util = {lr.link_id: lr for lr in optimized.simulation.link_results}

        worst_init_fail = (
            min(initial.failure_results, key=lambda r: r.delivery_ratio)
            if initial.failure_results
            else None
        )
        worst_opt_fail = (
            min(optimized.failure_results, key=lambda r: r.delivery_ratio)
            if optimized.failure_results
            else None
        )

        # 1. Added links
        for pair, new_link in opt_by_pair.items():
            if pair in init_by_pair:
                continue
            u, v = new_link.source, new_link.target
            um = node_metric_map.get(u)
            vm = node_metric_map.get(v)

            reasons: List[str] = []
            if um and um.betweenness_centrality >= 0.15:
                reasons.append(
                    f"{u} is a high-centrality node (betweenness {um.betweenness_centrality:.3f})."
                )
            if vm and vm.betweenness_centrality >= 0.15:
                reasons.append(
                    f"{v} is a high-centrality node (betweenness {vm.betweenness_centrality:.3f})."
                )
            if (um and um.is_articulation_point) or (vm and vm.is_articulation_point):
                ap_list = [x.node_id for x in (um, vm) if x and x.is_articulation_point]
                reasons.append(
                    f"Mitigates single point of failure around articulation point(s): {', '.join(ap_list)}."
                )
            if initial.analysis.bridge_links:
                reasons.append(
                    f"Original topology had {len(initial.analysis.bridge_links)} bridge link(s); new link adds an alternate path."
                )
            if not reasons:
                reasons.append(
                    f"Adds redundant capacity ({new_link.bandwidth_mbps:.0f} Mbps, {new_link.latency_ms:.1f} ms) between {u} and {v}."
                )

            if optimized.scores.resilience_score > initial.scores.resilience_score:
                reasons.append(
                    f"Simulated resilience score increases from {initial.scores.resilience_score:.3f} to {optimized.scores.resilience_score:.3f}."
                )

            lat_before = initial.simulation.average_end_to_end_latency_ms or 0.0
            lat_after = optimized.simulation.average_end_to_end_latency_ms or 0.0
            res_before = initial.scores.resilience_score
            res_after = optimized.scores.resilience_score

            recommendations.append(
                RecommendationItem(
                    action="ADD_LINK",
                    title=f"ADD LINK {u}–{v} ({new_link.bandwidth_mbps:.0f} Mbps)",
                    target_id=new_link.link_id,
                    reasons=reasons,
                    original_metric={
                        "resilience_score": res_before,
                        "avg_latency_ms": lat_before,
                        "articulation_points": len(initial.analysis.articulation_points),
                        "bridge_links": len(initial.analysis.bridge_links),
                    },
                    predicted_metric={
                        "resilience_score": res_after,
                        "avg_latency_ms": lat_after,
                        "articulation_points": len(optimized.analysis.articulation_points),
                        "bridge_links": len(optimized.analysis.bridge_links),
                    },
                    absolute_improvement={
                        "resilience_score": round(res_after - res_before, 4),
                        "latency_reduction_ms": round(lat_before - lat_after, 3),
                        "worst_failure_delivery_gain": round(
                            optimized.worst_case_delivery_ratio - initial.worst_case_delivery_ratio,
                            4,
                        ),
                    },
                    relative_improvement_pct={
                        "resilience_score_pct": _rel_pct(res_before, res_after),
                        "latency_reduction_pct": _rel_pct(lat_before, lat_after, lower_is_better=True),
                    },
                    cost_delta=round(new_link.cost, 2),
                    trade_offs=[
                        f"Increases infrastructure cost by {new_link.cost:.0f} units.",
                        "Requires physical/logical port provisioning on both endpoints.",
                    ],
                    relevant_failure_scenario=worst_init_fail.name if worst_init_fail else None,
                )
            )

        # 2. Capacity upgrades / downgrades on existing links
        for pair, old_link in init_by_pair.items():
            if pair not in opt_by_pair:
                continue
            new_link = opt_by_pair[pair]
            if abs(new_link.bandwidth_mbps - old_link.bandwidth_mbps) < 1e-3:
                continue

            old_lr = init_link_util.get(old_link.link_id)
            new_lr = opt_link_util.get(new_link.link_id)
            old_u = old_lr.utilization if old_lr else 0.0
            new_u = new_lr.utilization if new_lr else 0.0
            is_upgrade = new_link.bandwidth_mbps > old_link.bandwidth_mbps

            action = "UPGRADE_LINK" if is_upgrade else "DOWNGRADE_LINK"
            title = (
                f"{'UPGRADE' if is_upgrade else 'RIGHT-SIZE'} LINK {old_link.source}–{old_link.target} "
                f"({old_link.bandwidth_mbps:.0f} → {new_link.bandwidth_mbps:.0f} Mbps)"
            )
            reasons = (
                [
                    f"Link {old_link.link_id} had {old_u * 100:.1f}% baseline utilization.",
                    f"Upgrading capacity reduces link utilization to {new_u * 100:.1f}% and lowers estimated queuing delay.",
                ]
                if is_upgrade
                else [
                    f"Link {old_link.link_id} was underutilized at {old_u * 100:.1f}%.",
                    f"Right-sizing capacity lowers infrastructure cost while keeping utilization at {new_u * 100:.1f}%.",
                ]
            )
            cost_diff = round(new_link.cost - old_link.cost, 2)
            trade_offs = (
                [f"Increases link cost by {cost_diff:.0f} units."]
                if cost_diff > 0
                else [f"Saves {-cost_diff:.0f} cost units with slightly reduced peak burst headroom."]
            )
            recommendations.append(
                RecommendationItem(
                    action=action,
                    title=title,
                    target_id=old_link.link_id,
                    reasons=reasons,
                    original_metric={
                        "bandwidth_mbps": old_link.bandwidth_mbps,
                        "utilization": round(old_u, 4),
                    },
                    predicted_metric={
                        "bandwidth_mbps": new_link.bandwidth_mbps,
                        "utilization": round(new_u, 4),
                    },
                    absolute_improvement={
                        "bandwidth_delta_mbps": round(new_link.bandwidth_mbps - old_link.bandwidth_mbps, 2),
                        "utilization_reduction": round(old_u - new_u, 4),
                    },
                    relative_improvement_pct={
                        "bandwidth_change_pct": _rel_pct(old_link.bandwidth_mbps, new_link.bandwidth_mbps),
                    },
                    cost_delta=cost_diff,
                    trade_offs=trade_offs,
                    relevant_failure_scenario=None,
                )
            )

        # 3. Removed links
        for pair, old_link in init_by_pair.items():
            if pair in opt_by_pair:
                continue
            old_lr = init_link_util.get(old_link.link_id)
            old_u = old_lr.utilization if old_lr else 0.0
            recommendations.append(
                RecommendationItem(
                    action="REMOVE_LINK",
                    title=f"REMOVE UNDERUTILIZED LINK {old_link.source}–{old_link.target}",
                    target_id=old_link.link_id,
                    reasons=[
                        f"Link {old_link.link_id} carried {old_u * 100:.1f}% utilization and was not required for connectivity constraints.",
                        "Removing redundant low-value link improves cost efficiency.",
                    ],
                    original_metric={"link_cost": old_link.cost, "utilization": round(old_u, 4)},
                    predicted_metric={"link_cost": 0.0, "utilization": 0.0},
                    absolute_improvement={"cost_saved": round(old_link.cost, 2)},
                    relative_improvement_pct={"cost_saved_pct": 100.0},
                    cost_delta=round(-old_link.cost, 2),
                    trade_offs=[
                        "Reduces alternate path count along this corridor.",
                        f"Worst-case failure delivery ratio is {optimized.worst_case_delivery_ratio * 100:.1f}% (vs {initial.worst_case_delivery_ratio * 100:.1f}% originally).",
                    ],
                    relevant_failure_scenario=worst_opt_fail.name if worst_opt_fail else None,
                )
            )

        return recommendations


def _rel_pct(before: float, after: float, lower_is_better: bool = False) -> float:
    if abs(before) < 1e-9:
        return 0.0
    if lower_is_better:
        return round(((before - after) / abs(before)) * 100.0, 2)
    return round(((after - before) / abs(before)) * 100.0, 2)
