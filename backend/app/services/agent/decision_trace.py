"""Explicit agent state machine transitions and auditable decision tracer."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Set

from app.schemas.agent import AgentState


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


TERMINAL_STATES: Set[AgentState] = {
    AgentState.COMPLETED,
    AgentState.NO_FEASIBLE_SOLUTION_FOUND,
    AgentState.CANCELLED,
    AgentState.FAILED,
}

ALLOWED_TRANSITIONS: Dict[AgentState, Set[AgentState]] = {
    AgentState.PENDING: {AgentState.VALIDATING_INPUT, AgentState.CANCELLED, AgentState.FAILED},
    AgentState.VALIDATING_INPUT: {AgentState.ANALYZING, AgentState.CANCELLED, AgentState.FAILED},
    AgentState.ANALYZING: {AgentState.DIAGNOSING, AgentState.CANCELLED, AgentState.FAILED},
    AgentState.DIAGNOSING: {AgentState.PLANNING, AgentState.CANCELLED, AgentState.FAILED},
    AgentState.PLANNING: {AgentState.SELECTING_STRATEGY, AgentState.CANCELLED, AgentState.FAILED},
    AgentState.SELECTING_STRATEGY: {AgentState.CONFIGURING, AgentState.CANCELLED, AgentState.FAILED},
    AgentState.CONFIGURING: {AgentState.OPTIMIZING, AgentState.CANCELLED, AgentState.FAILED},
    AgentState.OPTIMIZING: {AgentState.EVALUATING, AgentState.CANCELLED, AgentState.FAILED},
    AgentState.EVALUATING: {AgentState.ADAPTING, AgentState.VALIDATING_RESULT, AgentState.CANCELLED, AgentState.FAILED},
    AgentState.ADAPTING: {
        AgentState.SELECTING_STRATEGY,
        AgentState.CONFIGURING,
        AgentState.OPTIMIZING,
        AgentState.VALIDATING_RESULT,
        AgentState.NO_FEASIBLE_SOLUTION_FOUND,
        AgentState.CANCELLED,
        AgentState.FAILED,
    },
    AgentState.VALIDATING_RESULT: {
        AgentState.EXPLAINING,
        AgentState.NO_FEASIBLE_SOLUTION_FOUND,
        AgentState.CANCELLED,
        AgentState.FAILED,
    },
    AgentState.EXPLAINING: {AgentState.GENERATING_REPORT, AgentState.CANCELLED, AgentState.FAILED},
    AgentState.GENERATING_REPORT: {
        AgentState.COMPLETED,
        AgentState.NO_FEASIBLE_SOLUTION_FOUND,
        AgentState.CANCELLED,
        AgentState.FAILED,
    },
    AgentState.COMPLETED: set(),
    AgentState.NO_FEASIBLE_SOLUTION_FOUND: set(),
    AgentState.CANCELLED: set(),
    AgentState.FAILED: set(),
}


class InvalidStateTransitionError(RuntimeError):
    """Raised when attempting an illegal transition in the agent state machine."""


def validate_transition(current: AgentState, target: AgentState) -> None:
    if target not in ALLOWED_TRANSITIONS.get(current, set()):
        raise InvalidStateTransitionError(
            f"Illegal agent state transition: {current.value} -> {target.value}"
        )


@dataclass
class DecisionEvent:
    sequence: int
    stage: str
    event_type: str
    decision: str
    supporting_metrics: Dict[str, Any] = field(default_factory=dict)
    policy_name: str = ""
    alternative_action: Optional[str] = None
    tool_invoked: Optional[str] = None
    duration_ms: float = 0.0
    outcome: str = "ok"
    created_at: datetime = field(default_factory=_utcnow)


class DecisionTracer:
    """Records ordered, evidence-backed decision events with optional persistence hook."""

    def __init__(self, on_event: Optional[Callable[[DecisionEvent], None]] = None) -> None:
        self._seq = 0
        self.events: List[DecisionEvent] = []
        self._on_event = on_event

    def record(
        self,
        stage: AgentState | str,
        event_type: str,
        decision: str,
        supporting_metrics: Optional[Dict[str, Any]] = None,
        policy_name: str = "",
        alternative_action: Optional[str] = None,
        tool_invoked: Optional[str] = None,
        duration_ms: float = 0.0,
        outcome: str = "ok",
    ) -> DecisionEvent:
        self._seq += 1
        stage_val = stage.value if isinstance(stage, AgentState) else str(stage)
        evt = DecisionEvent(
            sequence=self._seq,
            stage=stage_val,
            event_type=event_type,
            decision=decision,
            supporting_metrics=dict(supporting_metrics or {}),
            policy_name=policy_name,
            alternative_action=alternative_action,
            tool_invoked=tool_invoked,
            duration_ms=round(float(duration_ms), 2),
            outcome=outcome,
        )
        self.events.append(evt)
        if self._on_event is not None:
            self._on_event(evt)
        return evt
