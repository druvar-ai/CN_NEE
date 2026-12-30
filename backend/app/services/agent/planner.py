"""Evidence-based execution planner for the Autonomous Network Optimization Agent."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import uuid4

from app.schemas.agent import AgentDiagnosisItem, AgentGoalPreset, AgentPlan, AgentStrategyDecision, HistoricalDecision


class AgentPlanner:
    """Builds a topology- and diagnosis-specific optimization execution plan."""

    @staticmethod
    def default_allocations(total_for_attempts: int, max_attempts: int) -> List[int]:
        if max_attempts <= 1:
            return [total_for_attempts]
        # Front-load slightly when tight, reserve remainder for adaptation/diversification
        if total_for_attempts < 30 * max_attempts:
            first = max(12, int(total_for_attempts * 0.55))
            rem = total_for_attempts - first
            rest_each = max(1, rem // (max_attempts - 1))
            allocs = [first] + [rest_each] * (max_attempts - 1)
            allocs[-1] += total_for_attempts - sum(allocs)
            return [a for a in allocs if a > 0]
        base = total_for_attempts // max_attempts
        allocs = [base] * max_attempts
        allocs[0] += total_for_attempts - sum(allocs)
        return allocs

    @staticmethod
    def budget_aware_allocations(total_for_attempts: int, max_attempts: int) -> List[int]:
        """Versioned candidate policy (``budget_aware_v2``): avoid fragmenting tight budgets.

        - Under tight budgets (<= 110 attempt calls), allocate the entire allowance to
          a single uninterrupted search so hard-to-repair topologies (e.g., Data-Center
          spine-leaf fabrics) reach feasibility instead of being chopped into ~32-call runs.
        - Under larger budgets (> 110), front-load 70% into attempt 1 and reserve 30% for
          adaptive diversification/retries.
        """
        if total_for_attempts <= 0:
            return []
        if max_attempts <= 1 or total_for_attempts <= 110:
            return [total_for_attempts]
        first = max(80, int(total_for_attempts * 0.70))
        rem = total_for_attempts - first
        if rem < 16:
            return [total_for_attempts]
        rest_count = max_attempts - 1
        share, extra = divmod(rem, rest_count)
        allocs = [first] + [share + int(i < extra) for i in range(rest_count)]
        return [a for a in allocs if a > 0]

    def create_plan(
        self,
        goal_preset: AgentGoalPreset,
        features: Dict[str, Any],
        diagnosis: List[AgentDiagnosisItem],
        initial_strategy: AgentStrategyDecision,
        total_eval_budget: int,
        attempt_budget: int,
        max_attempts: int,
        failure_suite_size: int,
        routing_strategy: str,
        history: Optional[HistoricalDecision] = None,
    ) -> AgentPlan:
        allocations = self.default_allocations(attempt_budget, max_attempts)
        if history and history.budget_shift:
            # Transfer calls rather than adding them. Preserve the validation reserve.
            allocations[0] += history.budget_shift
            remaining = attempt_budget - allocations[0]
            share, extra = divmod(remaining, max_attempts - 1)
            allocations[1:] = [share + int(i < extra) for i in range(max_attempts - 1)]
            if min(allocations) < 1 or sum(allocations) != attempt_budget:
                raise ValueError("Invalid learned allocation")
        categories = {d.category for d in diagnosis}
        high_crit = sum(1 for d in diagnosis if d.severity in {"critical", "high"})

        adaptation_rules = [
            "Never relax hard constraints or increase infrastructure budget automatically.",
            "If an attempt yields no feasible candidate and budget/attempts remain, switch optimization strategy unless the user locked the method.",
            "If a feasible attempt stagnates with marginal gain (< 0.005) and budget/attempts remain, diversify via alternate strategy or seed.",
            "Retain the strictly highest-ranked feasible candidate across all attempts.",
        ]
        termination_conditions = [
            f"Global evaluation budget exhausted ({total_eval_budget} fitness calls max).",
            f"Maximum optimization attempts reached ({max_attempts}).",
            "Cooperative time limit exceeded.",
            "User cancellation requested.",
            "Satisfactory feasible target reached (if target_fitness specified).",
        ]
        validation_checks = [
            "Revalidate graph structure (no self-loops, duplicates, missing endpoints).",
            "Independently recompute NetworkAnalyzer, SimulationEngine, FailureEngine, and FitnessEngine outputs.",
            "Confirm hard constraints (connectivity, delivery ratio, min bandwidth, cost <= max_budget).",
            "Confirm original topology snapshot remained unchanged.",
            "Verify metric consistency between reported and independently recomputed values.",
        ]

        rationale = (
            f"Plan tailored for {features.get('node_count')}N/{features.get('link_count')}L graph "
            f"(density={features.get('density')}, {high_crit} critical/high finding(s), "
            f"initial_feasible={features.get('initial_feasible')}). "
            f"Starting with '{initial_strategy.selected_method}' allocated across {len(allocations)} attempt(s): {allocations}."
        )
        if "tight_budget" in categories:
            rationale += " Prioritizing cost-aware feasibility under tight budget ratio."
        if "congestion_bottleneck" in categories:
            rationale += " Prioritizing bottleneck capacity relief and utilization headroom."

        return AgentPlan(
            history=history,
            plan_id=f"plan-{uuid4().hex[:8]}",
            goal_preset=goal_preset.value,
            analysis_tools=[
                "network_analyzer",
                "traffic_simulator",
                "failure_simulator",
                "fitness_evaluator",
                "optimization_engine",
                "recommendation_engine",
            ],
            simulation_strategy=routing_strategy,
            failure_suite_size=failure_suite_size,
            initial_strategy=initial_strategy.selected_method,
            initial_params=dict(initial_strategy.params),
            total_eval_budget=total_eval_budget,
            attempt_allocations=allocations,
            validation_checks=validation_checks,
            adaptation_rules=adaptation_rules,
            termination_conditions=termination_conditions,
            rationale=rationale,
        )
