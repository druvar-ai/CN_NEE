"""Central computational evaluation budget and time-limit tracker for the agent."""

from __future__ import annotations

import time
from typing import Optional

from app.schemas.agent import AgentBudgetSummary


class BudgetExhaustedError(RuntimeError):
    """Raised when an operation attempts to exceed the authorized evaluation budget."""


class AgentBudgetTracker:
    """Tracks fitness calls, cache hits, attempts, and cooperative time limits.

    Explicitly separates:
    - ``baseline_evals`` (initial topology evaluation)
    - ``reserved_validation`` (reserved for independent final validation)
    - ``attempt_evals_used`` (all fitness calls inside optimization attempts)
    - ``cache_hits`` (memoized re-evaluations; no fitness call)
    """

    def __init__(
        self,
        total_authorized: int,
        max_attempts: int,
        time_limit_seconds: Optional[float] = None,
        reserved_validation: int = 1,
    ) -> None:
        if total_authorized < 1:
            raise ValueError("total_authorized must be >= 1")
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")

        self.total_authorized = int(total_authorized)
        self.max_attempts = int(max_attempts)
        self.time_limit_seconds = time_limit_seconds
        self.reserved_validation = min(max(0, reserved_validation), max(0, total_authorized - 1))

        self.baseline_evals = 0
        self.attempt_evals_used = 0
        self.validation_evals_used = 0
        self.cache_hits = 0
        self.attempts_used = 0
        self._start_time = time.monotonic()

    @property
    def elapsed_seconds(self) -> float:
        return round(time.monotonic() - self._start_time, 3)

    @property
    def total_used(self) -> int:
        return self.baseline_evals + self.attempt_evals_used + self.validation_evals_used

    @property
    def remaining_for_attempts(self) -> int:
        reserved_left = max(0, self.reserved_validation - self.validation_evals_used)
        return max(0, self.total_authorized - self.total_used - reserved_left)

    @property
    def remaining_total(self) -> int:
        return max(0, self.total_authorized - self.total_used)

    @property
    def time_limit_exceeded(self) -> bool:
        return self.time_limit_seconds is not None and self.elapsed_seconds >= self.time_limit_seconds

    @property
    def has_attempt_allowance(self) -> bool:
        return self.attempts_used < self.max_attempts

    def check_deadline(self) -> None:
        if self.time_limit_exceeded:
            raise TimeoutError(f"Agent time limit of {self.time_limit_seconds}s reached")

    def consume_evaluation(self, count: int = 1) -> None:
        if count < 0 or count > self.remaining_for_attempts:
            raise BudgetExhaustedError("Attempt would consume reserved validation or exceed budget")
        self.attempt_evals_used += count

    def consume_baseline(self, count: int = 1) -> None:
        if count < 0 or count > self.remaining_for_attempts:
            raise BudgetExhaustedError("Insufficient baseline allowance")
        self.baseline_evals += max(0, int(count))

    def begin_attempt(self) -> None:
        if not self.has_attempt_allowance:
            raise BudgetExhaustedError("Attempt limit reached")
        self.attempts_used += 1

    def consume_attempt(self, evals_used: int, cache_hits: int = 0) -> None:
        """Record a completed batch for callers without per-evaluation instrumentation."""
        if not self.has_attempt_allowance:
            raise BudgetExhaustedError("Attempt limit reached")
        self.consume_evaluation(evals_used)
        self.begin_attempt()
        self.cache_hits += max(0, int(cache_hits))

    def consume_validation(self, count: int = 1) -> None:
        if count < 0 or count > self.remaining_total:
            raise BudgetExhaustedError("Insufficient validation allowance")
        self.validation_evals_used += count

    def allocate_for_next_attempt(self, requested: int) -> int:
        """Clamp requested evaluation allocation to remaining authorized attempt budget."""
        if requested <= 0 or not self.has_attempt_allowance:
            return 0
        return min(int(requested), self.remaining_for_attempts)

    def summary(self) -> AgentBudgetSummary:
        return AgentBudgetSummary(
            total_authorized=self.total_authorized,
            reserved_validation=self.reserved_validation,
            baseline_evals=self.baseline_evals,
            validation_evals=self.validation_evals_used,
            attempt_evals_used=self.attempt_evals_used,
            total_used=self.total_used,
            remaining=self.remaining_for_attempts,
            cache_hits=self.cache_hits,
            attempts_used=self.attempts_used,
            max_attempts=self.max_attempts,
            elapsed_seconds=self.elapsed_seconds,
            time_limit_seconds=self.time_limit_seconds,
        )
