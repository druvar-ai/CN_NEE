"""Offline, read-only case retrieval and bounded, explainable planning policy."""

from collections import Counter, defaultdict
from math import isfinite
from statistics import mean
from typing import Optional

from sqlalchemy.orm import Session, defer

from app.models.agent import AgentAttemptModel, AgentResultModel, AgentRunModel
from app.schemas.agent import (
    AgentRunRequest, AgentStrategyDecision, AgentValidationEvidence, HistoricalCase, HistoricalDecision,
)
from app.services.agent.result_validator import snapshot_fingerprint

POLICY = "paired_cases_v1"
ENGINE = "fitness_calls_v35"
FEATURES = "network_v1"
METHODS = ("greedy", "genetic_algorithm")
MAX_CASES = 24
MIN_SIMILARITY = 0.85
MIN_GAIN = 0.005


def context_key(request: AgentRunRequest, config: dict, directed: bool) -> str:
    """Exact problem settings. Seeds, search choices and topology identity vary across cases."""
    constraints = dict(config["constraints"])
    if request.constraints is None or request.constraints.max_budget is None:
        # Relative ceilings scale with the original topology. Match the multiplier.
        constraints.pop("max_budget", None)
    suite = (config["failure_scenarios"] if request.failure_scenarios else
             {"systematic_links": len(config["failure_scenarios"]), "limit": request.max_failure_scenarios})
    return snapshot_fingerprint({
        "engine": ENGINE, "features": FEATURES, "policy": POLICY,
        "goal": request.goal_preset.value, "weights": config["weights"], "constraints": constraints,
        "directed": directed, "routing": request.routing_strategy.value, "failure_suite": suite,
        "budget": request.evaluation_budget, "attempts": request.max_attempts,
        "target": request.target_fitness, "time_limit": request.time_limit_seconds,
    })


def describe(features: dict, simulation, original_cost: float) -> dict:
    nodes, links = features["node_count"], features["link_count"]
    return {
        "nodes": nodes, "links": links, "density": features["density"],
        "articulation_share": features["articulation_points"] / nodes,
        "bridge_share": features["bridge_links"] / max(1, links),
        "overload_share": features["overloaded_links"] / max(1, links),
        "delivery": features["delivery_ratio"], "peak_utilization": features["max_link_utilization"],
        "worst_delivery": features["worst_case_failure_delivery"], "cost": original_cost,
        "demand_mbps": simulation.total_requested_mbps, "demands": simulation.total_demands,
        "initial_feasible": float(features["initial_feasible"]),
        "connected": float(features["is_connected"]), "initial_fitness": features["initial_fitness"],
    }


def similarity(current: dict, prior: dict) -> float:
    if current.keys() != prior.keys() or any(not isfinite(v) for v in prior.values()):
        return 0.0
    if any(current[k] != prior[k] for k in ("initial_feasible", "connected")):
        return 0.0
    distances = []
    for key, value in current.items():
        if key in ("connected", "initial_feasible"):
            continue
        other = prior[key]
        delta = abs(value - other) / max(1, abs(value), abs(other))
        if delta > 0.4:
            return 0.0
        distances.append(delta)
    return round(1 - mean(distances), 6)


def _network_identity(snapshot: dict) -> str:
    # Renaming or moving nodes in the editor does not create new evidence.
    network = {
        "is_directed": snapshot["is_directed"],
        "nodes": sorted(
            (n["node_id"], n["cost"], n["processing_capacity_mbps"], n["status"])
            for n in snapshot["nodes"]
        ),
        "links": sorted(snapshot["links"], key=lambda link: link["link_id"]),
        "demands": sorted(snapshot["demands"], key=lambda demand: demand["demand_id"]),
    }
    return snapshot_fingerprint(network)


def _case(row, decision: HistoricalDecision) -> Optional[HistoricalCase]:
    run, result, first = row
    previous = run.plan_json.get("history") or {}
    if previous.get("policy_version") != POLICY or previous.get("context_key") != decision.context_key:
        return None
    if previous.get("engine_version") != ENGINE or previous.get("feature_version") != FEATURES:
        return None
    allocations = run.plan_json["attempt_allocations"]
    shift = previous["budget_shift"]
    if (previous["default_allocations"] != decision.default_allocations
            or len(allocations) != len(decision.default_allocations) or min(allocations) < 1
            or sum(allocations) != run.eval_budget_total - 2
            or allocations[0] != decision.default_allocations[0] + shift):
        return None
    source = AgentRunRequest.model_validate(run.request_json)
    if context_key(source, run.effective_config_json, run.snapshot_json["is_directed"]) != decision.context_key:
        return None
    if (source.evaluation_budget != run.eval_budget_total or first.method != previous["selected_method"]
            or source.random_seed != run.effective_config_json["random_seed"]):
        return None
    match = similarity(decision.features, previous["features"])
    if match < MIN_SIMILARITY or first.method not in METHODS:
        return None
    validation = AgentValidationEvidence.model_validate(result.validation_json)
    passed = run.status == "COMPLETED"
    budget = run.budget_summary_json
    if not (
        validation.original_snapshot_unchanged and validation.structure_valid and validation.metrics_consistent
        and validation.passed == validation.constraints_satisfied == result.recommended_feasible == passed
        and (not passed or (validation.cost_within_budget and validation.connectivity_satisfied
                            and validation.delivery_meets_minimum and not validation.violations))
        and (passed or validation.violations)
        and validation.checks["max_budget"] == run.effective_config_json["constraints"]["max_budget"]
        and result.final_score == validation.recomputed_fitness
        and first.initial_fitness == result.initial_score
        and run.input_fingerprint == snapshot_fingerprint(run.snapshot_json)
        and 0 < run.evals_used == budget["total_used"] <= run.eval_budget_total
        and budget["validation_evals"] == budget["baseline_evals"] == 1
        and budget["attempt_evals_used"] + 2 == run.evals_used
        and 1 <= budget["attempts_used"] <= source.max_attempts
        and first.evals_allocated == allocations[0]
        and 0 < first.evals_used <= first.evals_allocated
        and all(isfinite(v) for v in (result.final_score, result.initial_score, first.final_fitness))
    ):
        return None
    return HistoricalCase(
        run_id=run.id, topology_fingerprint=_network_identity(run.snapshot_json), similarity=match,
        seed=run.request_json["random_seed"], method=first.method,
        locked=not run.request_json["auto_select_strategy"], feasible=passed, budget_shift=shift,
        gain=round(result.final_score - result.initial_score, 6) if passed else None,
        first_feasible=first.feasible,
        first_gain=round(first.final_fitness - result.initial_score, 6) if first.feasible else None,
        evaluations=run.evals_used, attempts=budget["attempts_used"],
    )


def retrieve(db: Session, run: AgentRunModel, request: AgentRunRequest,
             decision: HistoricalDecision) -> list[HistoricalCase]:
    # The submission timestamp excludes queued/concurrent work finishing during this run.
    query = (
        db.query(AgentRunModel, AgentResultModel, AgentAttemptModel)
        .options(
            defer(AgentResultModel.report_json), defer(AgentResultModel.report_markdown),
            defer(AgentResultModel.optimized_topology_json), defer(AgentResultModel.best_infeasible_json),
            defer(AgentResultModel.recommendations_json), defer(AgentRunModel.diagnosis_json),
        )
        .join(AgentResultModel, AgentResultModel.run_id == AgentRunModel.id)
        .join(AgentAttemptModel, AgentAttemptModel.run_id == AgentRunModel.id)
        .filter(
            AgentAttemptModel.attempt_number == 1,
            AgentRunModel.id != run.id,
            AgentRunModel.status.in_(["COMPLETED", "NO_FEASIBLE_SOLUTION_FOUND"]),
            AgentRunModel.cancel_requested.is_(False),
            AgentRunModel.completed_at < run.created_at,
            AgentRunModel.eval_budget_total == request.evaluation_budget,
            AgentRunModel.goal_preset == request.goal_preset.value,
            AgentRunModel.plan_json["history"]["context_key"].as_string() == decision.context_key,
        )
    )
    if request.history_run_ids is not None:
        query = query.filter(AgentRunModel.id.in_(request.history_run_ids))
    unique = {}
    for row in query.order_by(AgentRunModel.completed_at.desc(), AgentRunModel.id).limit(128):
        try:
            case = _case(row, decision)
        except (KeyError, TypeError, ValueError, AttributeError):
            continue  # Incomplete or incompatible historical records cannot vote.
        if case:
            key = (case.topology_fingerprint, case.seed, case.method, case.locked, case.budget_shift)
            unique.setdefault(key, case)
    ordered = sorted(unique.values(), key=lambda c: (-c.similarity, c.topology_fingerprint, c.seed, c.locked, c.method, c.budget_shift))
    return ordered[:MAX_CASES]


def _winner(greedy: HistoricalCase, ga: HistoricalCase) -> Optional[str]:
    if greedy.feasible != ga.feasible:
        return greedy.method if greedy.feasible else ga.method
    if not greedy.feasible or abs(greedy.gain - ga.gain) < MIN_GAIN:
        return None
    return greedy.method if greedy.gain > ga.gain else ga.method


def apply_evidence(decision: HistoricalDecision) -> None:
    """Compare matched complete runs. Mixed-method results describe opening policies."""
    pairs = defaultdict(dict)
    controls = [c for c in decision.cases if not c.budget_shift]
    for case in controls:
        pairs[case.topology_fingerprint, case.seed, case.locked][case.method] = case
    wins = Counter()
    seen = set()
    for (fingerprint, seed, _), group in pairs.items():
        if len(group) != 2 or (fingerprint, seed) in seen:
            continue
        seen.add((fingerprint, seed))
        winner = _winner(group["greedy"], group["genetic_algorithm"])
        if winner:
            wins[winner] += 1
    decision.pair_count = len(seen)
    decision.paired_wins = {m: wins[m] for m in METHODS}
    for method in METHODS:
        subset = [c for c in controls if c.method == method]
        gains = [c.gain for c in subset if c.feasible]
        decision.method_stats[method] = {
            "runs": len(subset), "feasible": len(gains),
            "mean_feasible_gain": round(mean(gains), 6) if gains else None,
        }

    reason = "Need two matched topology/seed pairs to adjust method scores."
    if decision.pair_count >= 2:
        leader = max(METHODS, key=lambda m: wins[m])
        agreement = wins[leader] / decision.pair_count
        if agreement >= 0.75:
            decision.confidence = "strong" if decision.pair_count >= 4 else "moderate"
            bonus = round((0.45 if decision.confidence == "strong" else 0.25) * agreement, 4)
            decision.adjusted_scores[leader] = round(decision.heuristic_scores[leader] + bonus, 4)
            decision.selected_method = max(
                METHODS, key=lambda m: (decision.adjusted_scores[m], m == decision.heuristic_method)
            )
            reason = f"{leader} won {wins[leader]}/{decision.pair_count} matched pairs. Added {bonus:g} to its heuristic score."
        else:
            decision.confidence = "conflicting"
            reason = "No method won at least 75% of matched pairs. Kept heuristic scores."

    # Only automatic, multi-attempt runs inform the retry split.
    retries = [c for c in controls if not c.locked and c.method == decision.selected_method and c.attempts > 1]
    decision.retry_samples = len(retries)
    decision.useful_retries = sum(
        c.feasible and (not c.first_feasible or c.gain - c.first_gain >= MIN_GAIN) for c in retries
    )
    allocations = decision.default_allocations
    if len(retries) >= 2 and len(allocations) > 1:
        share = decision.useful_retries / len(retries)
        # Avoid treating repeated infeasibility as proof that retries are wasteful.
        step = max(1, sum(allocations) // 10)
        if share >= 0.75:
            decision.budget_shift = -min(step, max(0, allocations[0] - 8))
        elif share <= 0.25 and all(c.first_feasible and c.feasible for c in retries):
            reserve = max(8, 4 * (len(allocations) - 1))
            decision.budget_shift = min(step, max(0, sum(allocations[1:]) - reserve))
        reason += f" Retries helped in {decision.useful_retries}/{len(retries)} comparable runs."
    if decision.budget_shift:
        # Never let an adjusted plan act as its own baseline. When matched
        # outcomes exist, prefer direct evidence over inferred retry value.
        controls_by_key = {(c.topology_fingerprint, c.seed): c for c in retries}
        for case in decision.cases:
            if case.locked or case.method != decision.selected_method or case.budget_shift != decision.budget_shift:
                continue
            baseline = controls_by_key.get((case.topology_fingerprint, case.seed))
            if baseline:
                decision.split_pairs += 1
                if case.feasible and (not baseline.feasible or case.gain - baseline.gain >= MIN_GAIN):
                    decision.split_wins += 1
        if decision.split_pairs >= 2 and decision.split_wins / decision.split_pairs < 0.75:
            reason += (f" The adjusted split helped in only {decision.split_wins}/{decision.split_pairs}"
                       " matched runs. Retained the default split.")
            decision.budget_shift = 0
    if decision.budget_shift:
        reason += f" First allocation changed by {decision.budget_shift:+d} calls within the same cap."
    if decision.budget_shift or decision.adjusted_scores != decision.heuristic_scores:
        decision.mode = "adapted"
    decision.explanation = f"{reason} Opening method: {decision.selected_method}."


def plan_from_history(db: Session, run: AgentRunModel, request: AgentRunRequest, features: dict,
                      heuristic: AgentStrategyDecision, allocations: list[int]) -> HistoricalDecision:
    decision = HistoricalDecision(
        policy_version=POLICY, feature_version=FEATURES, engine_version=ENGINE,
        context_key=context_key(request, run.effective_config_json, run.snapshot_json["is_directed"]),
        features=features, mode="fallback", heuristic_method=heuristic.selected_method,
        selected_method=heuristic.selected_method, heuristic_scores=heuristic.scores,
        adjusted_scores=heuristic.scores.copy(), default_allocations=allocations,
    )
    if not request.auto_select_strategy:
        decision.mode = "manual"
        decision.explanation = "Automatic history adjustments bypassed for manual selection."
    elif not request.use_history:
        decision.mode = "disabled"
        decision.explanation = "History disabled. Using the original heuristic and allocation."
    else:
        decision.cases = retrieve(db, run, request, decision)
        if decision.cases:
            apply_evidence(decision)
        else:
            decision.explanation = "No compatible validated runs. Using the original heuristic and allocation."
    decision.evidence_digest = snapshot_fingerprint({
        "context": decision.context_key, "features": decision.features,
        "cases": [c.model_dump() for c in decision.cases],
    })
    return decision
