"""Explainable rule-based optimization strategy selector and parameter configurator."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from app.schemas.agent import AgentGoalPreset, AgentStrategyDecision, HistoricalDecision
from app.schemas.optimization import OptimizationMethod


def derive_deterministic_seed(base_seed: int, attempt_number: int, method: str) -> int:
    """Stable cross-process deterministic seed derivation (never uses Python's hash())."""
    payload = f"{base_seed}:{attempt_number}:{method}".encode("utf-8")
    digest = hashlib.sha256(payload).digest()
    return int.from_bytes(digest[:4], byteorder="big") % 2_000_000_000


@dataclass(frozen=True)
class SelectorPolicy:
    tight_budget_threshold: int = 80
    large_graph_nodes: int = 16
    sparse_density_threshold: float = 0.25


class StrategySelector:
    """Deterministically selects between ``greedy`` and ``genetic_algorithm`` with full rationale.

    Policy note:
        These are explicit, auditable heuristic rules informed by graph structure and
        evaluation budget — NOT a trained ML classifier. Neither algorithm is treated
        as universally superior.
    """

    def __init__(self, policy: SelectorPolicy | None = None) -> None:
        self.policy = policy or SelectorPolicy()

    def select(
        self,
        features: Dict[str, Any],
        remaining_budget: int,
        goal_preset: AgentGoalPreset,
        attempt_number: int,
        previous_methods: List[str],
        auto_select: bool = True,
        preferred_method: Optional[OptimizationMethod] = None,
        previous_feasible: Optional[bool] = None,
        previous_stagnated: bool = False,
        retry_action: Optional[str] = None,
    ) -> AgentStrategyDecision:
        n = int(features.get("node_count", 0))
        density = float(features.get("density", 0.0))
        aps = int(features.get("articulation_points", 0))
        bridges = int(features.get("bridge_links", 0))
        overloaded = int(features.get("overloaded_links", 0))
        initial_feasible = bool(features.get("initial_feasible", True))
        cost_ratio = float(features.get("cost_ratio", 0.0))

        # Respect explicit user override throughout the run when auto_select is disabled
        if (not auto_select) and preferred_method is not None:
            method = preferred_method.value
            params = self._configure_params(method, n, remaining_budget, attempt_number)
            return AgentStrategyDecision(
                selected_method=method,
                alternative_methods=[m for m in ("greedy", "genetic_algorithm", "random_search") if m != method],
                scores={method: 1.0},
                network_features=dict(features),
                rationale=f"User explicitly disabled auto-selection and requested '{method}'.",
                policy_name="explicit_user_override",
                params=params,
                eval_allocation=remaining_budget,
            )

        # Compute transparent heuristic suitability scores for greedy vs genetic_algorithm
        greedy_score = 0.50
        ga_score = 0.50
        reasons: List[str] = []

        if remaining_budget <= self.policy.tight_budget_threshold:
            greedy_score += 0.25
            reasons.append(f"limited remaining budget ({remaining_budget} evals <= {self.policy.tight_budget_threshold}) favors targeted local search")
        else:
            ga_score += 0.15
            reasons.append(f"larger remaining budget ({remaining_budget} evals) supports population-based exploration")

        if aps > 0 or bridges > 0 or overloaded > 0:
            greedy_score += 0.12
            reasons.append(f"clear structural targets detected ({aps} APs, {bridges} bridges, {overloaded} overloaded links)")

        if n >= self.policy.large_graph_nodes or (not initial_feasible and cost_ratio >= 0.85):
            ga_score += 0.20
            reasons.append(f"larger/constrained search space (nodes={n}, cost_ratio={cost_ratio:.2f}) benefits from global recombination")

        if goal_preset in {AgentGoalPreset.COST_EFFICIENT, AgentGoalPreset.BALANCED} and density > self.policy.sparse_density_threshold:
            ga_score += 0.10
            reasons.append(f"higher density ({density:.3f}) creates non-local link pruning/rewiring trade-offs")

        # Adaptation diversity bias on subsequent attempts
        last_method = previous_methods[-1] if previous_methods else None
        if attempt_number > 1 and last_method is not None:
            if previous_feasible is False or previous_stagnated:
                if last_method == "greedy":
                    ga_score += 0.45
                    reasons.append("previous greedy attempt stagnated or remained infeasible; diversifying to genetic_algorithm")
                elif last_method == "genetic_algorithm":
                    greedy_score += 0.40
                    reasons.append("previous genetic_algorithm attempt stagnated or remained infeasible; intensifying with greedy")

        scores = {
            "greedy": round(greedy_score, 3),
            "genetic_algorithm": round(ga_score, 3),
            "random_search": 0.10,  # kept as baseline reference only
        }

        if ga_score > greedy_score:
            selected = "genetic_algorithm"
            policy = "heuristic_exploration_preferred"
        else:
            selected = "greedy"
            policy = "heuristic_intensification_preferred"

        if last_method and retry_action == "SWITCH_STRATEGY":
            selected = "genetic_algorithm" if last_method == "greedy" else "greedy"
            reasons.append(f"controller requires a switch from {last_method}")
        elif last_method and retry_action == "RESTART_NEW_SEED":
            selected = last_method
            policy = "adaptive_seed_restart"
            reasons.append(f"controller requires another seed for {last_method}")

        if attempt_number > 1 and last_method and last_method != selected:
            policy = "adaptive_strategy_switch"

        params = self._configure_params(selected, n, remaining_budget, attempt_number)
        rationale = f"Selected '{selected}' (greedy={scores['greedy']:.2f}, ga={scores['genetic_algorithm']:.2f}) because: " + "; ".join(reasons) + "."
        return AgentStrategyDecision(
            selected_method=selected,
            alternative_methods=[m for m in ("greedy", "genetic_algorithm", "random_search") if m != selected],
            scores=scores,
            network_features=dict(features),
            rationale=rationale,
            policy_name=policy,
            params=params,
            eval_allocation=remaining_budget,
        )

    def apply_history(self, decision: AgentStrategyDecision, history: HistoricalDecision, allocation: int) -> AgentStrategyDecision:
        if history.mode != "adapted":
            return decision
        method = history.selected_method
        # Preserve the existing parameter convention when only the policy scores change.
        parameter_budget = allocation if history.budget_shift else decision.eval_allocation
        return decision.model_copy(update={
            "selected_method": method,
            "scores": history.adjusted_scores,
            "alternative_methods": [m for m in history.heuristic_scores if m != method],
            "params": self._configure_params(method, int(decision.network_features["node_count"]), parameter_budget, 1),
            "eval_allocation": allocation,
            "policy_name": history.policy_version,
            "rationale": history.explanation,
        })

    def _configure_params(
        self, method: str, node_count: int, eval_allocation: int, attempt_number: int
    ) -> Dict[str, Any]:
        if method == "genetic_algorithm":
            # Keep population within Pydantic schema limits [6, 200] and proportional to allocation
            pop = max(6, min(24, max(8, eval_allocation // 5)))
            if node_count >= 16:
                pop = max(8, min(28, eval_allocation // 4))
            gens = max(2, min(40, max(4, (eval_allocation // pop) + 2)))
            mut_rate = min(0.90, 0.65 + 0.08 * max(0, attempt_number - 1))
            cross_rate = max(0.15, 0.30 - 0.04 * max(0, attempt_number - 1))
            return {
                "population_size": pop,
                "generations": gens,
                "mutation_rate": round(mut_rate, 2),
                "crossover_rate": round(cross_rate, 2),
                "elite_count": 2,
                "tournament_size": 3,
                "stagnation_limit": 8,
            }
        # Greedy or Random Search
        steps = max(4, min(60, eval_allocation // 3))
        return {
            "population_size": 8,
            "generations": steps,
            "mutation_rate": 0.65,
            "crossover_rate": 0.25,
            "elite_count": 2,
            "tournament_size": 3,
            "stagnation_limit": 8,
        }
