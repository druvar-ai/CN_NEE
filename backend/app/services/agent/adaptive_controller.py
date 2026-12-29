"""Adaptive decision controller evaluating each optimization attempt."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from app.services.agent.budget_tracker import AgentBudgetTracker


@dataclass(frozen=True)
class AdaptiveDecision:
    action: str  # ACCEPT_RESULT, SWITCH_STRATEGY, RESTART_NEW_SEED, STOP_BUDGET_EXHAUSTED, STOP_MAX_ATTEMPTS, STOP_TIME_LIMIT, STOP_NO_FEASIBLE, STOP_CANCELLED
    should_continue: bool
    rationale: str


class AdaptiveController:
    """Decides whether to accept, adapt/retry, or stop after each bounded attempt.

    Strictly enforces:
    - Never relaxes hard constraints.
    - Never increases infrastructure budget.
    - Never exceeds global evaluation budget or max attempts.
    """

    def __init__(self, min_meaningful_improvement: float = 0.005, min_evals_to_retry: int = 8) -> None:
        self.min_meaningful_improvement = min_meaningful_improvement
        self.min_evals_to_retry = min_evals_to_retry

    def decide(
        self,
        attempt_feasible: bool,
        attempt_fitness: float,
        best_feasible_fitness: Optional[float],
        previous_best_feasible_fitness: Optional[float],
        attempt_method: str,
        attempt_stagnated: bool,
        tracker: AgentBudgetTracker,
        target_fitness: Optional[float],
        cancelled: bool,
        method_locked: bool = False,
    ) -> AdaptiveDecision:
        if cancelled:
            return AdaptiveDecision("STOP_CANCELLED", False, "Cancellation requested by user.")

        if target_fitness is not None and best_feasible_fitness is not None and best_feasible_fitness >= target_fitness:
            return AdaptiveDecision(
                "ACCEPT_RESULT",
                False,
                f"Best feasible fitness ({best_feasible_fitness:.4f}) met target ({target_fitness:.4f}).",
            )

        if tracker.time_limit_exceeded:
            return AdaptiveDecision(
                "STOP_TIME_LIMIT",
                False,
                f"Cooperative time limit reached ({tracker.elapsed_seconds:.2f}s >= {tracker.time_limit_seconds}s).",
            )

        if not tracker.has_attempt_allowance:
            if best_feasible_fitness is not None:
                return AdaptiveDecision(
                    "STOP_MAX_ATTEMPTS",
                    False,
                    f"Maximum attempts ({tracker.max_attempts}) reached; retaining best feasible candidate ({best_feasible_fitness:.4f}).",
                )
            return AdaptiveDecision(
                "STOP_NO_FEASIBLE",
                False,
                f"Maximum attempts ({tracker.max_attempts}) reached without finding a feasible solution within hard constraints.",
            )

        if tracker.remaining_for_attempts < self.min_evals_to_retry:
            if best_feasible_fitness is not None:
                return AdaptiveDecision(
                    "STOP_BUDGET_EXHAUSTED",
                    False,
                    f"Remaining evaluation budget ({tracker.remaining_for_attempts}) below retry threshold ({self.min_evals_to_retry}); accepting best feasible candidate.",
                )
            return AdaptiveDecision(
                "STOP_NO_FEASIBLE",
                False,
                "Evaluation budget exhausted before finding a feasible solution under the specified hard constraints.",
            )

        if method_locked:
            return AdaptiveDecision(
                "RESTART_NEW_SEED", True, f"Retrying user-selected {attempt_method} with a new seed."
            )

        # Infeasible attempt while budget & attempts remain -> switch strategy
        if not attempt_feasible and best_feasible_fitness is None:
            alt = "genetic_algorithm" if attempt_method == "greedy" else "greedy"
            return AdaptiveDecision(
                "SWITCH_STRATEGY",
                True,
                f"Attempt using '{attempt_method}' found no feasible candidate; switching to '{alt}' with {tracker.remaining_for_attempts} eval(s) remaining.",
            )

        # Feasible candidate exists: check whether meaningful improvement occurred
        improvement = (
            (attempt_fitness - previous_best_feasible_fitness)
            if (previous_best_feasible_fitness is not None and attempt_feasible)
            else (attempt_fitness if attempt_feasible else 0.0)
        )
        if attempt_stagnated or (previous_best_feasible_fitness is not None and improvement < self.min_meaningful_improvement):
            return AdaptiveDecision(
                "SWITCH_STRATEGY",
                True,
                (
                    f"Improvement ({improvement:+.4f}) below threshold ({self.min_meaningful_improvement:.4f}) "
                    f"or search stagnated on '{attempt_method}'; switching strategy to escape local optimum."
                ),
            )

        return AdaptiveDecision(
            "RESTART_NEW_SEED",
            True,
            f"Progressing feasible search (best={best_feasible_fitness:.4f}, remaining={tracker.remaining_for_attempts} evals); continuing with next deterministic seed.",
        )
