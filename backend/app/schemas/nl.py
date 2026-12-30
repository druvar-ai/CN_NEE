"""Pydantic v2 schemas for the Phase 5 Natural-Language AI Interface."""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.schemas.agent import AgentRunRequest


class NLIntentType(str, Enum):
    ANALYZE = "analyze"
    SIMULATE_TRAFFIC = "simulate_traffic"
    SIMULATE_FAILURES = "simulate_failures"
    OPTIMIZE = "optimize"
    COMPARE_ALGORITHMS = "compare_algorithms"
    EXPLAIN_RUN = "explain_run"
    INSPECT_HISTORY = "inspect_history"
    GET_REPORT = "get_report"
    UNSUPPORTED = "unsupported"


class NLParseRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)
    topology_id: Optional[str] = Field(default=None, max_length=64)
    run_id: Optional[str] = Field(default=None, max_length=64)
    use_llm: bool = False


class NLParseResponse(BaseModel):
    intent: NLIntentType
    raw_text: str
    interpretation_source: str  # offline_deterministic | llm_assisted_validated | blocked_security
    extracted_parameters: Dict[str, Any] = Field(default_factory=dict)
    proposed_agent_request: Optional[AgentRunRequest] = None
    proposed_operation: Optional[Dict[str, Any]] = None
    missing_fields: List[str] = Field(default_factory=list)
    ambiguities: List[str] = Field(default_factory=list)
    unsupported_requirements: List[str] = Field(default_factory=list)
    validation_errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    security_blocked: bool = False
    confirmation_required: bool = True
    summary: str = ""


class NLExecuteRequest(BaseModel):
    intent: NLIntentType
    confirmed: bool = False
    topology_id: Optional[str] = Field(default=None, max_length=64)
    run_id: Optional[str] = Field(default=None, max_length=64)
    agent_request: Optional[AgentRunRequest] = None
    operation_params: Dict[str, Any] = Field(default_factory=dict)


class NLProviderStatus(BaseModel):
    configured_provider: str  # none | local | openai_compatible
    offline_mode: bool
    external_data_opt_in: bool
    model: Optional[str] = None
    ready: bool
    note: str
