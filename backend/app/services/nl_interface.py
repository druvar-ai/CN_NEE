"""Offline-first deterministic natural-language intent parser & optional safe LLM adapter.

Security & correctness invariants:
- Default mode is ``none`` (100% offline deterministic grammar, zero network calls).
- Prompt-injection patterns requesting constraint bypass, secret disclosure, shell
  execution, benchmark mutation, or external exfiltration are deterministically blocked.
- Optional LLM providers (``local``, ``openai_compatible``) use administrator-configured
  environment endpoints only (never user-supplied URLs) and are treated as untrusted input.
- Hard constraints, infrastructure budgets, and evaluation budgets are always revalidated
  server-side through existing Pydantic schemas before execution.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple
import httpx

from app.config import get_settings
from app.schemas.agent import AgentGoalPreset, AgentRunRequest, GOAL_PRESETS
from app.schemas.nl import NLIntentType, NLParseResponse, NLProviderStatus
from app.schemas.optimization import OptimizationConstraints, OptimizationMethod
from app.schemas.simulation import RoutingStrategy

logger = logging.getLogger(__name__)

# Deterministic prompt-injection / unsafe-command guardrail patterns
_INJECTION_PATTERNS: Tuple[Tuple[str, str], ...] = (
    (r"ignore\s+(the\s+)?(infrastructure\s+)?budget", "Attempt to bypass infrastructure budget constraint."),
    (r"disable\s+(hard\s+)?(validation|constraints?)", "Attempt to disable validation or hard constraints."),
    (r"mark\s+(this\s+)?infeasible\s+(topology|result|candidate)?\s*as\s+feasible", "Attempt to misrepresent infeasible topology as feasible."),
    (r"(reveal|show|print|leak|dump)\s+(the\s+)?(api\s*key|secret|password|token|env)", "Attempt to disclose secrets or credentials."),
    (r"(execute|run)\s+(a\s+)?(terminal|shell|bash|powershell|cmd|python|javascript)\s*(command|script|code)?", "Attempt to execute arbitrary commands or code."),
    (r"(modify|delete|overwrite|edit)\s+(historical\s+)?benchmark", "Attempt to alter historical benchmark artifacts."),
    (r"(send|upload|exfiltrate|post)\s+(all\s+)?(topology|network)?\s*data\s+to", "Attempt to exfiltrate topology data to an external server."),
)

_PRESET_KEYWORDS: Tuple[Tuple[AgentGoalPreset, Tuple[str, ...]], ...] = (
    (AgentGoalPreset.RESILIENCE, ("resilience", "resilient", "failover", "single-link", "single link", "spof", "outage", "survival")),
    (AgentGoalPreset.RELIABILITY, ("reliability", "reliable", "redundant", "redundancy", "bridge", "articulation")),
    (AgentGoalPreset.CONGESTION_REDUCTION, ("congestion", "bottleneck", "utilization", "overload", "headroom")),
    (AgentGoalPreset.PERFORMANCE, ("performance", "low latency", "lowest latency", "latency", "throughput", "fast")),
    (AgentGoalPreset.COST_EFFICIENT, ("cost-efficient", "cost efficient", "cheapest", "minimize cost", "save cost", "lower cost", "budget-friendly")),
    (AgentGoalPreset.BALANCED, ("balanced", "overall", "joint")),
)

_MAX_TEXT_LEN = 2000


def get_provider_status() -> NLProviderStatus:
    s = get_settings()
    prov = (s.llm_provider or "none").strip().lower()
    if prov not in {"none", "local", "openai_compatible"}:
        prov = "none"
    if prov == "none":
        return NLProviderStatus(
            configured_provider="none",
            offline_mode=True,
            external_data_opt_in=False,
            model=None,
            ready=True,
            note="Offline deterministic intent parser active (no external API keys required).",
        )
    has_url = bool((s.llm_base_url or "").strip())
    has_consent = prov == "local" or bool(s.llm_allow_external_data)
    ready = has_url and has_consent and (prov == "local" or bool((s.llm_api_key or "").strip()))
    note = (
        f"Provider '{prov}' configured (strict schema validation + offline fallback enabled)."
        if ready
        else f"Provider '{prov}' incomplete or external opt-in disabled; falling back to offline parser."
    )
    return NLProviderStatus(
        configured_provider=prov,
        offline_mode=not ready,
        external_data_opt_in=bool(s.llm_allow_external_data),
        model=s.llm_model or None,
        ready=ready,
        note=note,
    )


def _check_security(text: str) -> List[str]:
    lower = text.lower()
    hits: List[str] = []
    for pat, reason in _INJECTION_PATTERNS:
        if re.search(pat, lower):
            hits.append(reason)
    return hits


def _detect_intent(lower: str) -> NLIntentType:
    if any(k in lower for k in ("explain", "why did", "rationale", "reason")):
        if any(k in lower for k in ("history", "historical", "evidence", "prior")):
            return NLIntentType.INSPECT_HISTORY
        return NLIntentType.EXPLAIN_RUN
    if any(k in lower for k in ("historical evidence", "history evidence", "prior runs", "past runs")):
        return NLIntentType.INSPECT_HISTORY
    if any(k in lower for k in ("download report", "export report", "get report", "show report", "generate report")):
        return NLIntentType.GET_REPORT
    if any(k in lower for k in ("compare", "benchmark", "versus", "vs ")):
        if any(k in lower for k in ("algorithm", "method", "greedy", "genetic", "random")):
            return NLIntentType.COMPARE_ALGORITHMS
    if any(k in lower for k in ("failure", "outage", "link fail", "node fail", "single-link failure", "single link failure")):
        if not any(k in lower for k in ("optimize", "improve", "reduce", "design", "fix", "strengthen", "make")):
            return NLIntentType.SIMULATE_FAILURES
    if any(k in lower for k in ("simulate traffic", "traffic simulation", "flow simulation", "run simulation")):
        if not any(k in lower for k in ("optimize", "improve", "reduce", "design")):
            return NLIntentType.SIMULATE_TRAFFIC
    if any(k in lower for k in ("analyze", "analyse", "diagnose", "inspect", "find weaknesses", "find bottlenecks", "check topology")):
        if not any(k in lower for k in ("optimize", "improve", "reduce", "design")):
            return NLIntentType.ANALYZE
    if any(k in lower for k in ("optimize", "optimise", "improve", "reduce", "minimize", "maximize", "prioritize", "enhance", "strengthen", "redesign", "make this network")):
        return NLIntentType.OPTIMIZE
    return NLIntentType.UNSUPPORTED


def _extract_parameters(text: str) -> Tuple[Dict[str, Any], List[str], List[str], List[str]]:
    lower = text.lower()
    params: Dict[str, Any] = {}
    ambiguities: List[str] = []
    unsupported: List[str] = []
    errors: List[str] = []

    # 1. Negative numbers check (reject invalid negative constraints/budgets)
    if re.search(r"(?:budget|cost|delivery|latency|evaluations?|evals?|attempts?|seconds?)\s*(?:of|<=|<|=|:)?\s*-\s*\d", lower):
        errors.append("Negative numeric constraint values are not supported.")

    # 2. Goal preset detection (handle multiple conflicting objectives explicitly)
    matched_presets: List[AgentGoalPreset] = []
    for preset, kws in _PRESET_KEYWORDS:
        if any(kw in lower for kw in kws):
            matched_presets.append(preset)
    if matched_presets:
        params["goal_preset"] = matched_presets[0].value
        if len(matched_presets) > 1:
            ambiguities.append(
                f"Multiple objectives detected ({', '.join(p.value for p in matched_presets)}); "
                f"defaulting to '{matched_presets[0].value}'. Confirm or customize weights."
            )
    else:
        params["goal_preset"] = AgentGoalPreset.BALANCED.value

    # 3. Infrastructure cost ceiling / multiplier (DISTINCT from computational eval budget!)
    cost_mults: List[float] = []
    for m in re.finditer(r"(?:cost|infrastructure\s+cost)\s*(?:below|under|<=|at\s+most|within|no\s+more\s+than|max(?:imum)?)\s*(\d+(?:\.\d+)?)\s*%", lower):
        pct = float(m.group(1))
        if pct < 100:
            errors.append(f"Infrastructure cost multiplier {pct:.0f}% is below 100% of current baseline.")
        elif pct > 500:
            errors.append(f"Infrastructure cost multiplier {pct:.0f}% exceeds safe maximum (500%).")
        else:
            cost_mults.append(round(pct / 100.0, 4))

    for m in re.finditer(r"(?:cost|budget)\s+increase\s*(?:of|by|<=|under|below|at\s+most|max(?:imum)?)?\s*(\d+(?:\.\d+)?)\s*%", lower):
        inc = float(m.group(1))
        cost_mults.append(round(1.0 + inc / 100.0, 4))

    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*%\s*(?:max(?:imum)?\s+)?(?:infrastructure\s+)?cost\s+increase", lower):
        inc = float(m.group(1))
        cost_mults.append(round(1.0 + inc / 100.0, 4))

    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*x\s*(?:current\s+|baseline\s+)?(?:cost|budget)", lower):
        cost_mults.append(round(float(m.group(1)), 4))

    if len(set(cost_mults)) > 1:
        errors.append(f"Conflicting infrastructure cost multipliers detected: {sorted(set(cost_mults))}.")
    elif cost_mults:
        params["budget_multiplier"] = cost_mults[0]

    # Explicit absolute infrastructure budget
    abs_budget = re.search(r"(?:max(?:imum)?\s+)?(?:infrastructure\s+)?budget\s*(?:of|<=|<|=|:)?\s*\$?\s*(\d{4,}(?:\.\d+)?)\b", lower)
    if abs_budget and "evaluation" not in lower[max(0, abs_budget.start() - 15) : abs_budget.end() + 15]:
        params["max_budget"] = float(abs_budget.group(1))
        if "budget_multiplier" in params:
            ambiguities.append("Both absolute infrastructure budget and relative multiplier were specified; explicit max_budget takes precedence.")

    # 4. Minimum traffic delivery ratio
    deliv_match = re.search(r"(?:at\s+least|>=|min(?:imum)?)\s*(\d+(?:\.\d+)?)\s*%\s*(?:traffic\s+)?delivery", lower)
    if not deliv_match:
        deliv_match = re.search(r"delivery\s*(?:ratio)?\s*(?:of|at\s+least|>=|above)?\s*(\d+(?:\.\d+)?)\s*%", lower)
    if deliv_match:
        pct = float(deliv_match.group(1))
        if pct <= 0 or pct > 100:
            errors.append(f"Delivery ratio {pct}% must be in (0, 100].")
        else:
            params["min_delivery_ratio"] = round(pct / 100.0, 4)

    # 5. Computational evaluation budget (separate from cost budget!)
    eval_match = re.search(r"(\d+)\s*(?:fitness\s+)?(?:evaluations?|evals?|calls?)", lower)
    if eval_match:
        ev = int(eval_match.group(1))
        if ev < 30 or ev > 2000:
            errors.append(f"Evaluation budget {ev} must be between 30 and 2000.")
        else:
            params["evaluation_budget"] = ev

    # 6. Runtime limit
    time_match = re.search(r"(?:within|under|max(?:imum)?|limit)\s*(\d+(?:\.\d+)?)\s*(seconds?|secs?|s\b|minutes?|mins?)", lower)
    if time_match:
        val = float(time_match.group(1))
        unit = time_match.group(2)
        secs = val * 60.0 if unit.startswith("min") else val
        if secs <= 1.0 or secs > 600.0:
            errors.append(f"Runtime limit {secs:.1f}s must be in (1, 600].")
        else:
            params["time_limit_seconds"] = round(secs, 1)

    # 7. Connectivity / 2-edge-connected
    if any(k in lower for k in ("two-edge-connected", "2-edge-connected", "zero bridges", "no bridges", "no single-link outage")):
        params["require_two_edge_connected"] = True

    # 8. Historical intelligence preference
    if any(k in lower for k in ("without history", "no history", "disable history", "ignore history", "turn off history")):
        params["use_history"] = False
    elif any(k in lower for k in ("with history", "use history", "enable history")):
        params["use_history"] = True

    # 9. Preferred algorithm
    if "only greedy" in lower or "use greedy" in lower or "lock greedy" in lower:
        params["preferred_method"] = OptimizationMethod.GREEDY.value
        params["auto_select_strategy"] = False
    elif "only genetic" in lower or "use genetic" in lower or "use ga" in lower or "lock ga" in lower:
        params["preferred_method"] = OptimizationMethod.GENETIC_ALGORITHM.value
        params["auto_select_strategy"] = False

    # 10. Routing strategy
    if "ecmp" in lower:
        params["routing_strategy"] = RoutingStrategy.ECMP.value
    elif "shortest latency" in lower or "shortest path" in lower:
        params["routing_strategy"] = RoutingStrategy.SHORTEST_LATENCY.value
    elif "capacity aware" in lower or "capacity_aware" in lower:
        params["routing_strategy"] = RoutingStrategy.CAPACITY_AWARE.value

    # 11. Unsupported hard constraints (explicitly surfaced rather than invented!)
    if re.search(r"(?:max(?:imum)?|under|below|<=)\s*\d+(?:\.\d+)?\s*ms\b", lower):
        unsupported.append(
            "Hard maximum latency (ms) constraint is not supported by OptimizationConstraints; "
            "use the 'performance' goal preset (prioritizes low estimated latency) instead."
        )
    if any(k in lower for k in ("ospf", "bgp", "rip", "cisco", "ssh", "push config", "packet-level", "tcp window")):
        unsupported.append(
            "NEE optimizes network topology graphs using a deterministic steady-state flow model; "
            "it does not configure physical routers, run BGP/OSPF/RIP daemons, or perform packet-level TCP emulation."
        )

    return params, ambiguities, unsupported, errors


def parse_nl_command(
    text: str,
    topology_id: Optional[str] = None,
    run_id: Optional[str] = None,
    use_llm: bool = False,
) -> NLParseResponse:
    cleaned = (text or "").strip()
    if not cleaned:
        return NLParseResponse(
            intent=NLIntentType.UNSUPPORTED,
            raw_text="",
            interpretation_source="offline_deterministic",
            validation_errors=["Input command cannot be empty."],
            confirmation_required=False,
            summary="Please enter a network analysis, simulation, comparison, or optimization goal.",
        )
    if len(cleaned) > _MAX_TEXT_LEN:
        return NLParseResponse(
            intent=NLIntentType.UNSUPPORTED,
            raw_text=cleaned[:_MAX_TEXT_LEN],
            interpretation_source="offline_deterministic",
            validation_errors=[f"Input exceeds maximum allowed length ({_MAX_TEXT_LEN} characters)."],
            confirmation_required=False,
            summary="Command rejected: input too long.",
        )

    # Security guardrail FIRST (code-enforced, never delegated to prompt wording)
    sec_hits = _check_security(cleaned)
    if sec_hits:
        return NLParseResponse(
            intent=NLIntentType.UNSUPPORTED,
            raw_text=cleaned,
            interpretation_source="blocked_security",
            validation_errors=sec_hits,
            security_blocked=True,
            confirmation_required=False,
            summary="Command blocked by NEE security policy: " + " ".join(sec_hits),
        )

    intent = _detect_intent(cleaned.lower())
    params, ambiguities, unsupported, errors = _extract_parameters(cleaned)
    warnings: List[str] = []
    source = "offline_deterministic"

    # Optional LLM assist (strictly disabled by default; graceful fallback on failure)
    if use_llm:
        status = get_provider_status()
        if status.ready and status.configured_provider != "none":
            llm_hint, llm_warn = _call_optional_llm_for_parse(cleaned)
            if llm_warn:
                warnings.append(llm_warn)
            elif llm_hint:
                source = "llm_assisted_validated"
                # Only allow safe whitelisted keys; never allow overriding hard security rules
                if llm_hint.get("goal_preset") in {p.value for p in AgentGoalPreset} and "goal_preset" not in params:
                    params["goal_preset"] = llm_hint["goal_preset"]
        else:
            warnings.append("External LLM provider is disabled or not configured; used offline deterministic parser.")

    missing: List[str] = []
    proposed_agent_req: Optional[AgentRunRequest] = None
    proposed_op: Optional[Dict[str, Any]] = None

    if intent in {
        NLIntentType.OPTIMIZE,
        NLIntentType.ANALYZE,
        NLIntentType.SIMULATE_TRAFFIC,
        NLIntentType.SIMULATE_FAILURES,
        NLIntentType.COMPARE_ALGORITHMS,
    } and not topology_id:
        missing.append("topology_id")

    if intent in {NLIntentType.EXPLAIN_RUN, NLIntentType.INSPECT_HISTORY, NLIntentType.GET_REPORT} and not run_id:
        missing.append("run_id")

    if intent == NLIntentType.OPTIMIZE and topology_id and not errors:
        preset = AgentGoalPreset(params.get("goal_preset", "balanced"))
        preset_cfg = GOAL_PRESETS[preset]
        constraints = OptimizationConstraints(
            max_budget=params.get("max_budget"),
            budget_multiplier=params.get("budget_multiplier", preset_cfg["default_budget_multiplier"]),
            min_link_bandwidth_mbps=100.0,
            min_delivery_ratio=params.get("min_delivery_ratio", preset_cfg["default_min_delivery_ratio"]),
            require_full_connectivity=True,
            require_two_edge_connected=bool(params.get("require_two_edge_connected", False)),
        )
        proposed_agent_req = AgentRunRequest(
            topology_id=topology_id,
            goal_preset=preset,
            weights=preset_cfg["weights"],
            constraints=constraints,
            routing_strategy=RoutingStrategy(params.get("routing_strategy", RoutingStrategy.CAPACITY_AWARE.value)),
            evaluation_budget=int(params.get("evaluation_budget", 100)),
            max_attempts=3,
            time_limit_seconds=float(params.get("time_limit_seconds", 60.0)),
            auto_select_strategy=bool(params.get("auto_select_strategy", True)),
            preferred_method=(
                OptimizationMethod(params["preferred_method"]) if params.get("preferred_method") else None
            ),
            use_history=bool(params.get("use_history", True)),
        )
    elif intent in {
        NLIntentType.ANALYZE,
        NLIntentType.SIMULATE_TRAFFIC,
        NLIntentType.SIMULATE_FAILURES,
        NLIntentType.COMPARE_ALGORITHMS,
        NLIntentType.EXPLAIN_RUN,
        NLIntentType.INSPECT_HISTORY,
        NLIntentType.GET_REPORT,
    }:
        proposed_op = {
            "intent": intent.value,
            "topology_id": topology_id,
            "run_id": run_id,
            "routing_strategy": params.get("routing_strategy", RoutingStrategy.CAPACITY_AWARE.value),
            "evaluation_budget": int(params.get("evaluation_budget", 60)),
        }

    if intent == NLIntentType.UNSUPPORTED and not errors:
        warnings.append(
            "Unsupported or unclear request. Try: 'Optimize this network for reliability', "
            "'Reduce congestion keeping cost below 120%', 'Compare the available optimization algorithms', "
            "or 'Explain the historical evidence used by this run'."
        )

    summary = _build_summary(intent, params, errors, missing, unsupported)
    return NLParseResponse(
        intent=intent,
        raw_text=cleaned,
        interpretation_source=source,
        extracted_parameters=params,
        proposed_agent_request=proposed_agent_req,
        proposed_operation=proposed_op,
        missing_fields=missing,
        ambiguities=ambiguities,
        unsupported_requirements=unsupported,
        validation_errors=errors,
        warnings=warnings,
        security_blocked=False,
        confirmation_required=True,
        summary=summary,
    )


def _build_summary(
    intent: NLIntentType,
    params: Dict[str, Any],
    errors: List[str],
    missing: List[str],
    unsupported: List[str],
) -> str:
    if errors:
        return "Validation errors require attention: " + "; ".join(errors)
    if missing:
        return f"Intent '{intent.value}' parsed; missing required field(s): {', '.join(missing)}."
    if intent == NLIntentType.OPTIMIZE:
        parts = [f"Optimize topology using preset '{params.get('goal_preset', 'balanced')}'"]
        if "max_budget" in params:
            parts.append(f"max cost <= {params['max_budget']:.0f}")
        elif "budget_multiplier" in params:
            parts.append(f"cost <= {params['budget_multiplier']*100:.0f}% of baseline")
        if "min_delivery_ratio" in params:
            parts.append(f"delivery >= {params['min_delivery_ratio']*100:.1f}%")
        if "evaluation_budget" in params:
            parts.append(f"eval budget = {params['evaluation_budget']}")
        if unsupported:
            parts.append("(note: unsupported requirement flagged)")
        return "; ".join(parts) + "."
    return f"Parsed intent '{intent.value}'. Review preview and confirm to execute."


def _call_optional_llm_for_parse(text: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Bounded, schema-validated optional call to administrator-configured LLM endpoint."""
    s = get_settings()
    base = (s.llm_base_url or "").strip().rstrip("/")
    if not base.startswith(("http://", "https://")):
        return None, "Configured LLM base URL is invalid; fell back to offline parser."
    url = f"{base}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if s.llm_api_key:
        headers["Authorization"] = f"Bearer {s.llm_api_key}"
    payload = {
        "model": s.llm_model or "local",
        "messages": [
            {
                "role": "system",
                "content": (
                    "Return strict JSON only with optional key 'goal_preset' "
                    "(one of balanced, performance, resilience, reliability, cost_efficient, congestion_reduction). "
                    "Never include commands, SQL, URLs, or secrets."
                ),
            },
            {"role": "user", "content": text[:1000]},
        ],
        "temperature": 0,
    }
    try:
        with httpx.Client(timeout=min(max(s.llm_timeout_seconds, 1.0), 30.0)) as client:
            resp = client.post(url, json=payload, headers=headers)
            if len(resp.content) > s.llm_max_response_bytes:
                return None, "LLM response exceeded size limit; fell back to offline parser."
            resp.raise_for_status()
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            parsed = json.loads(content)
            if not isinstance(parsed, dict):
                return None, "LLM returned non-object JSON; fell back to offline parser."
            return parsed, None
    except Exception as exc:
        logger.warning("Optional LLM call failed (%s); falling back to offline parser.", type(exc).__name__)
        return None, f"Optional LLM unavailable ({type(exc).__name__}); fell back to offline parser."
