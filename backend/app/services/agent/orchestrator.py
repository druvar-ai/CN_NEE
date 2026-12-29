"""Main Autonomous Network Optimization Agent orchestrator.

Executes directly inside an allocated ``BoundedJobExecutor`` worker thread —
NEVER submits child jobs back into the same executor (preventing deadlock).
"""

from __future__ import annotations

from datetime import datetime, timezone
import logging
from typing import Callable, Dict, List, Optional

from sqlalchemy.orm import Session, sessionmaker

from app.models.agent import (
    AgentAttemptModel,
    AgentResultModel,
    AgentRunModel,
    AgentStepModel,
)
from app.schemas.agent import (
    AgentRunRequest,
    AgentState,
    GOAL_PRESETS,
)
from app.schemas.optimization import (
    ObjectiveWeights,
    OptimizationConstraints,
    OptimizationMethod,
    OptimizationRequest,
)
from app.schemas.simulation import FailureTestRequest, SimulationRequest
from app.services.agent.adaptive_controller import AdaptiveController
from app.services.agent.budget_tracker import AgentBudgetTracker
from app.services.agent.decision_trace import DecisionEvent, DecisionTracer, validate_transition
from app.services.agent.diagnosis import NetworkDiagnoser
from app.services.agent.history import describe, plan_from_history
from app.services.agent.planner import AgentPlanner
from app.services.agent.report_generator import ReportGenerator
from app.services.agent.result_validator import ResultValidator, snapshot_fingerprint
from app.services.agent.strategy_selector import StrategySelector, derive_deterministic_seed
from app.services.agent.tool_registry import AgentToolRegistry
from app.services.evolution_engine import OptimizationCancelledError
from app.services.failure_engine import FailureEngine
from app.services.fitness_engine import EvaluationOutcome
from app.services.topology_manager import (
    InMemoryDemand,
    InMemoryLink,
    InMemoryNode,
    InMemoryTopology,
    TopologyManager,
)

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _clamp01(v: float, max_val: float = 0.99) -> float:
    return round(max(0.0, min(max_val, float(v))), 3)


def _metrics_dict(outcome: EvaluationOutcome) -> Dict[str, object]:
    return {
        "total_cost": outcome.total_cost,
        "node_count": len(outcome.topology.nodes),
        "link_count": len(outcome.topology.links),
        "is_connected": outcome.analysis.is_connected,
        "articulation_points": len(outcome.analysis.articulation_points),
        "bridge_links": len(outcome.analysis.bridge_links),
        "min_edge_cut": outcome.analysis.min_edge_cut,
        "delivery_ratio": outcome.simulation.constraint_delivery_ratio,
        "avg_end_to_end_latency_ms": outcome.simulation.average_end_to_end_latency_ms,
        "max_link_utilization": outcome.simulation.max_link_utilization,
        "overloaded_links": len(outcome.simulation.overloaded_links),
        "worst_case_failure_delivery_ratio": outcome.worst_case_delivery_ratio,
        "mean_failure_delivery_ratio": outcome.mean_failure_delivery_ratio,
    }


def resolve_effective_config(req: AgentRunRequest) -> tuple[ObjectiveWeights, OptimizationConstraints]:
    preset = GOAL_PRESETS[req.goal_preset]
    weights = (req.weights or preset["weights"]).normalized()
    constraints = (
        req.constraints
        if req.constraints is not None
        else OptimizationConstraints(
            budget_multiplier=preset["default_budget_multiplier"],
            min_delivery_ratio=preset["default_min_delivery_ratio"],
        )
    )
    return weights, constraints


def build_topology_from_snapshot(snapshot: dict, topology_id: str) -> InMemoryTopology:
    return InMemoryTopology(
        topology_id=topology_id,
        name=snapshot["name"],
        is_directed=bool(snapshot["is_directed"]),
        nodes={n["node_id"]: InMemoryNode(**n) for n in snapshot["nodes"]},
        links={l["link_id"]: InMemoryLink(**l) for l in snapshot["links"]},
        demands=[InMemoryDemand(**d) for d in snapshot["demands"]],
    )


class AgentOrchestrator:
    """Offline-first deterministic autonomous network optimization agent."""

    def __init__(self) -> None:
        self.tools = AgentToolRegistry()
        self.diagnoser = NetworkDiagnoser()
        self.selector = StrategySelector()
        self.planner = AgentPlanner()
        self.controller = AdaptiveController()
        self.validator = ResultValidator()
        self.reporter = ReportGenerator()

    def execute_run(
        self,
        run_id: str,
        bind_engine,
        executor_cancelled: Callable[[], bool],
    ) -> None:
        LocalSession = sessionmaker(autocommit=False, autoflush=False, bind=bind_engine, future=True)
        db: Session = LocalSession()
        state = AgentState.PENDING
        tracker: Optional[AgentBudgetTracker] = None

        def get_run() -> Optional[AgentRunModel]:
            return db.query(AgentRunModel).filter(AgentRunModel.id == run_id).first()

        def is_cancelled() -> bool:
            if executor_cancelled():
                return True
            db.expire_all()
            r = get_run()
            return bool(r and r.cancel_requested)

        def persist_event(evt: DecisionEvent) -> None:
            db.add(
                AgentStepModel(
                    run_id=run_id,
                    sequence=evt.sequence,
                    stage=evt.stage,
                    event_type=evt.event_type,
                    decision=evt.decision,
                    supporting_metrics_json=evt.supporting_metrics,
                    policy_name=evt.policy_name,
                    alternative_action=evt.alternative_action,
                    tool_invoked=evt.tool_invoked,
                    duration_ms=evt.duration_ms,
                    outcome=evt.outcome,
                    created_at=evt.created_at,
                )
            )
            db.commit()

        tracer = DecisionTracer(on_event=persist_event)

        def transition(target: AgentState, progress: Optional[float] = None) -> None:
            nonlocal state
            validate_transition(state, target)
            state = target
            r = get_run()
            if r:
                r.status = target.value
                r.current_stage = target.value
                if progress is not None:
                    r.progress = max(r.progress, _clamp01(progress, max_val=1.0 if target in {
                        AgentState.COMPLETED, AgentState.NO_FEASIBLE_SOLUTION_FOUND
                    } else 0.99))
                db.commit()

        try:
            run = get_run()
            if not run or run.status == AgentState.CANCELLED.value or is_cancelled():
                if run and run.status not in {AgentState.COMPLETED.value, AgentState.FAILED.value, AgentState.CANCELLED.value}:
                    run.status = AgentState.CANCELLED.value
                    run.outcome = "cancelled"
                    run.termination_reason = "Cancelled before execution started."
                    run.completed_at = _utcnow()
                    db.commit()
                return

            run.started_at = _utcnow()
            db.commit()

            # 1. VALIDATING_INPUT
            transition(AgentState.VALIDATING_INPUT, 0.05)
            req = AgentRunRequest.model_validate(run.request_json)
            weights, constraints = resolve_effective_config(req)
            snapshot = dict(run.snapshot_json)
            fp = run.input_fingerprint or snapshot_fingerprint(snapshot)
            mem_topo = build_topology_from_snapshot(snapshot, run.topology_id or "snapshot")
            tracker = AgentBudgetTracker(
                total_authorized=req.evaluation_budget,
                max_attempts=req.max_attempts,
                time_limit_seconds=req.time_limit_seconds,
                reserved_validation=1,
            )
            if len(mem_topo.nodes) < 2:
                raise ValueError("Topology must contain at least 2 nodes.")
            tracer.record(
                AgentState.VALIDATING_INPUT,
                "input_validated",
                f"Validated immutable snapshot '{mem_topo.name}' ({len(mem_topo.nodes)}N/{len(mem_topo.links)}L, fingerprint={fp[:12]}...).",
                supporting_metrics={"nodes": len(mem_topo.nodes), "links": len(mem_topo.links), "demands": len(mem_topo.demands)},
                policy_name="snapshot_immutability_policy",
            )
            if is_cancelled():
                raise OptimizationCancelledError("Cancelled during input validation.")

            # 2. ANALYZING
            transition(AgentState.ANALYZING, 0.12)
            analysis, an_ms = self.tools.analyze(mem_topo, include_heavy_metrics=True)
            tracer.record(
                AgentState.ANALYZING,
                "tool_result",
                f"Graph analysis complete: connected={analysis.is_connected}, APs={len(analysis.articulation_points)}, bridges={len(analysis.bridge_links)}.",
                supporting_metrics={"connected": analysis.is_connected, "aps": len(analysis.articulation_points), "bridges": len(analysis.bridge_links)},
                tool_invoked="network_analyzer",
                duration_ms=an_ms,
            )

            tracker.check_deadline()
            sim, sim_ms = self.tools.simulate_traffic(
                mem_topo,
                SimulationRequest(routing_strategy=req.routing_strategy, random_seed=req.random_seed),
            )
            tracer.record(
                AgentState.ANALYZING,
                "tool_result",
                f"Traffic simulation complete: delivery={sim.delivery_ratio:.3f}, max_util={sim.max_link_utilization:.3f}.",
                supporting_metrics={"delivery_ratio": sim.delivery_ratio, "max_link_utilization": sim.max_link_utilization},
                tool_invoked="traffic_simulator",
                duration_ms=sim_ms,
            )

            tracker.check_deadline()
            failure_suite = (
                list(req.failure_scenarios)
                if req.failure_scenarios
                else FailureEngine.build_systematic_single_link_scenarios(mem_topo, req.max_failure_scenarios)
            )
            failures, fail_ms = self.tools.simulate_failures(
                mem_topo,
                FailureTestRequest(
                    routing_strategy=req.routing_strategy,
                    random_seed=req.random_seed,
                    include_systematic_single_link=not bool(req.failure_scenarios),
                    max_systematic_scenarios=req.max_failure_scenarios,
                    custom_scenarios=list(req.failure_scenarios),
                ),
                check_deadline=tracker.check_deadline,
            )
            tracer.record(
                AgentState.ANALYZING,
                "tool_result",
                f"Failure suite evaluated {failures.scenarios_tested} scenario(s); worst delivery={failures.worst_case_delivery_ratio:.3f}.",
                supporting_metrics={"scenarios_tested": failures.scenarios_tested, "worst_case_delivery": failures.worst_case_delivery_ratio},
                tool_invoked="failure_simulator",
                duration_ms=fail_ms,
            )
            if is_cancelled():
                raise OptimizationCancelledError("Cancelled during baseline analysis.")

            baseline_cost = mem_topo.total_cost()
            baseline_lat = sim.average_end_to_end_latency_ms or 10.0
            # Freeze explicit max_budget from the ORIGINAL topology so warm-started attempts
            # can NEVER drift above the user-authorized infrastructure budget.
            constraints = constraints.model_copy(update={"max_budget": constraints.ceiling(baseline_cost)})
            run.effective_config_json = {
                **run.effective_config_json,
                "constraints": constraints.model_dump(),
                "failure_scenarios": [spec.model_dump(mode="json") for spec in failure_suite],
            }
            tracker.check_deadline()
            tracker.consume_baseline(1)
            initial_eval, fit_ms = self.tools.evaluate_fitness(
                topo=mem_topo.clone(),
                baseline_cost=baseline_cost,
                baseline_latency_ms=baseline_lat,
                weights=weights,
                constraints=constraints,
                failure_scenarios=failure_suite,
                routing_strategy=req.routing_strategy,
                random_seed=req.random_seed,
                check_deadline=tracker.check_deadline,
            )
            initial_eval.analysis = analysis
            tracer.record(
                AgentState.ANALYZING,
                "baseline_fitness",
                f"Baseline fitness={initial_eval.scores.weighted_fitness:.4f}, feasible={initial_eval.scores.feasible}.",
                supporting_metrics={"fitness": initial_eval.scores.weighted_fitness, "feasible": initial_eval.scores.feasible},
                tool_invoked="fitness_evaluator",
                duration_ms=fit_ms,
            )

            # 3. DIAGNOSING
            transition(AgentState.DIAGNOSING, 0.22)
            diagnosis, features = self.diagnoser.diagnose(mem_topo, analysis, sim, failures, initial_eval, constraints)
            r = get_run()
            if r:
                r.diagnosis_json = [d.model_dump() for d in diagnosis]
                r.budget_summary_json = tracker.summary().model_dump()
                db.commit()
            tracer.record(
                AgentState.DIAGNOSING,
                "diagnosis_complete",
                f"Identified {len(diagnosis)} structured finding(s) ({sum(1 for d in diagnosis if d.severity in {'critical','high'})} critical/high).",
                supporting_metrics=features,
                policy_name="threshold_diagnosis_v1",
            )

            # 4. PLANNING
            transition(AgentState.PLANNING, 0.28)
            initial_strategy = self.selector.select(
                features=features,
                remaining_budget=tracker.remaining_for_attempts,
                goal_preset=req.goal_preset,
                attempt_number=1,
                previous_methods=[],
                auto_select=req.auto_select_strategy,
                preferred_method=req.preferred_method,
            )
            history = plan_from_history(
                db, run, req, describe(features, sim, baseline_cost), initial_strategy,
                self.planner.default_allocations(tracker.remaining_for_attempts, req.max_attempts),
            )
            tracker.check_deadline()
            initial_strategy = self.selector.apply_history(
                initial_strategy, history, history.default_allocations[0] + history.budget_shift
            )
            tracer.record(
                AgentState.PLANNING, "historical_evidence", history.explanation,
                supporting_metrics={
                    "history_run_ids": [case.run_id for case in history.cases],
                    "digest": history.evidence_digest, "confidence": history.confidence,
                    "default_scores": history.heuristic_scores, "adjusted_scores": history.adjusted_scores,
                    "budget_shift": history.budget_shift,
                },
                policy_name=history.policy_version, outcome=history.mode,
            )
            plan = self.planner.create_plan(
                history=history,
                goal_preset=req.goal_preset,
                features=features,
                diagnosis=diagnosis,
                initial_strategy=initial_strategy,
                total_eval_budget=req.evaluation_budget,
                attempt_budget=tracker.remaining_for_attempts,
                max_attempts=req.max_attempts,
                failure_suite_size=len(failure_suite),
                routing_strategy=req.routing_strategy.value,
            )
            r = get_run()
            if r:
                r.plan_json = plan.model_dump()
                db.commit()
            tracer.record(
                AgentState.PLANNING,
                "plan_created",
                plan.rationale,
                supporting_metrics={"attempt_allocations": plan.attempt_allocations, "failure_suite_size": len(failure_suite)},
                policy_name="evidence_based_planner_v1",
            )

            # Adaptive Optimization Loop
            best_feasible: Optional[EvaluationOutcome] = initial_eval if initial_eval.scores.feasible else None
            best_overall: EvaluationOutcome = initial_eval
            previous_methods: List[str] = []
            previous_feasible: Optional[bool] = None
            previous_stagnated = False
            retry_action = None
            attempt_records: List[Dict[str, object]] = []
            termination_reason = "Completed optimization."

            for attempt_idx in range(1, req.max_attempts + 1):
                tracker.check_deadline()
                if is_cancelled():
                    raise OptimizationCancelledError(f"Cancelled before attempt {attempt_idx}.")
                planned_alloc = (
                    plan.attempt_allocations[attempt_idx - 1]
                    if attempt_idx - 1 < len(plan.attempt_allocations)
                    else tracker.remaining_for_attempts
                )
                alloc = tracker.allocate_for_next_attempt(planned_alloc)
                if alloc <= 0:
                    termination_reason = "Global evaluation budget exhausted."
                    break

                # SELECTING_STRATEGY
                transition(AgentState.SELECTING_STRATEGY, 0.30 + 0.50 * ((attempt_idx - 1) / req.max_attempts))
                decision_strat = (
                    initial_strategy
                    if attempt_idx == 1
                    else self.selector.select(
                        features=features,
                        remaining_budget=alloc,
                        goal_preset=req.goal_preset,
                        attempt_number=attempt_idx,
                        previous_methods=previous_methods,
                        auto_select=req.auto_select_strategy,
                        preferred_method=req.preferred_method,
                        previous_feasible=previous_feasible,
                        previous_stagnated=previous_stagnated,
                        retry_action=retry_action,
                    )
                )
                tracer.record(
                    AgentState.SELECTING_STRATEGY,
                    "strategy_selected",
                    decision_strat.rationale,
                    supporting_metrics={"scores": decision_strat.scores, "eval_allocation": alloc},
                    policy_name=decision_strat.policy_name,
                    alternative_action=f"Alternatives: {', '.join(decision_strat.alternative_methods)}",
                )

                # CONFIGURING
                transition(AgentState.CONFIGURING)
                attempt_seed = derive_deterministic_seed(req.random_seed, attempt_idx, decision_strat.selected_method)
                opt_req = OptimizationRequest(
                    topology_id=mem_topo.topology_id,
                    method=OptimizationMethod(decision_strat.selected_method),
                    population_size=decision_strat.params["population_size"],
                    generations=decision_strat.params["generations"],
                    mutation_rate=decision_strat.params["mutation_rate"],
                    crossover_rate=decision_strat.params["crossover_rate"],
                    elite_count=decision_strat.params["elite_count"],
                    tournament_size=decision_strat.params["tournament_size"],
                    stagnation_limit=decision_strat.params["stagnation_limit"],
                    target_fitness=req.target_fitness,
                    random_seed=attempt_seed,
                    routing_strategy=req.routing_strategy,
                    weights=weights,
                    constraints=constraints,
                    failure_scenarios=failure_suite,
                    max_failure_scenarios=req.max_failure_scenarios,
                )
                r = get_run()
                if r:
                    r.current_attempt = attempt_idx
                    r.active_strategy = decision_strat.selected_method
                    db.commit()

                # OPTIMIZING
                transition(AgentState.OPTIMIZING, 0.35 + 0.45 * ((attempt_idx - 0.5) / req.max_attempts))
                start_topo = best_feasible.topology.clone() if (best_feasible is not None and attempt_idx > 1) else mem_topo.clone()
                tracker.begin_attempt()
                out, opt_ms = self.tools.optimize(
                    topo=start_topo,
                    req=opt_req,
                    max_evaluations=alloc,
                    reference=(baseline_cost, baseline_lat),
                    check_deadline=tracker.check_deadline,
                    on_evaluation=tracker.consume_evaluation,
                    cancel_check=is_cancelled,
                )
                attempt_best: EvaluationOutcome = out["best_eval"]
                evals_used = int(out["evaluated_candidates"])
                cache_hits = int(out.get("cache_hits", 0))
                tracker.cache_hits += cache_hits
                tracker.check_deadline()
                transition(AgentState.EVALUATING)
                prev_best_feas_score = best_feasible.scores.weighted_fitness if best_feasible else None
                if (best_overall.scores.feasible, best_overall.scores.weighted_fitness) < (
                    attempt_best.scores.feasible,
                    attempt_best.scores.weighted_fitness,
                ):
                    best_overall = attempt_best
                if attempt_best.scores.feasible:
                    if best_feasible is None or attempt_best.scores.weighted_fitness > best_feasible.scores.weighted_fitness:
                        best_feasible = attempt_best

                hist = out.get("history", [])
                stagnated = len(hist) >= 3 and (hist[-1].best_fitness - hist[0].best_fitness) < 0.005
                previous_methods.append(decision_strat.selected_method)
                previous_feasible = attempt_best.scores.feasible
                previous_stagnated = stagnated

                # ADAPTING
                transition(AgentState.ADAPTING)
                adapt = self.controller.decide(
                    attempt_feasible=attempt_best.scores.feasible,
                    attempt_fitness=attempt_best.scores.weighted_fitness,
                    best_feasible_fitness=best_feasible.scores.weighted_fitness if best_feasible else None,
                    previous_best_feasible_fitness=prev_best_feas_score,
                    attempt_method=decision_strat.selected_method,
                    attempt_stagnated=stagnated,
                    tracker=tracker,
                    target_fitness=req.target_fitness,
                    cancelled=is_cancelled(),
                    method_locked=not req.auto_select_strategy and req.preferred_method is not None,
                )
                retry_action = adapt.action
                db.add(
                    AgentAttemptModel(
                        run_id=run_id,
                        attempt_number=attempt_idx,
                        method=decision_strat.selected_method,
                        seed=attempt_seed,
                        params_json=decision_strat.params,
                        evals_allocated=alloc,
                        evals_used=evals_used,
                        cache_hits=cache_hits,
                        initial_fitness=out["initial_eval"].scores.weighted_fitness,
                        final_fitness=attempt_best.scores.weighted_fitness,
                        feasible=attempt_best.scores.feasible,
                        violations_json=attempt_best.scores.constraint_violations,
                        stagnated=stagnated,
                        duration_ms=opt_ms,
                        adaptive_decision=adapt.action,
                        rationale=adapt.rationale,
                    )
                )
                attempt_records.append(
                    {
                        "attempt_number": attempt_idx,
                        "method": decision_strat.selected_method,
                        "seed": attempt_seed,
                        "evals_used": evals_used,
                        "initial_fitness": out["initial_eval"].scores.weighted_fitness,
                        "final_fitness": attempt_best.scores.weighted_fitness,
                        "feasible": attempt_best.scores.feasible,
                        "adaptive_decision": adapt.action,
                    }
                )
                r = get_run()
                if r:
                    r.evals_used = tracker.total_used
                    r.cache_hits = tracker.cache_hits
                    r.best_feasible_fitness = best_feasible.scores.weighted_fitness if best_feasible else None
                    r.budget_summary_json = tracker.summary().model_dump()
                    db.commit()

                tracer.record(
                    AgentState.ADAPTING,
                    "adaptive_decision",
                    adapt.rationale,
                    supporting_metrics={
                        "attempt": attempt_idx,
                        "method": decision_strat.selected_method,
                        "attempt_fitness": attempt_best.scores.weighted_fitness,
                        "feasible": attempt_best.scores.feasible,
                        "evals_used": evals_used,
                        "remaining": tracker.remaining_for_attempts,
                    },
                    policy_name="adaptive_controller_v1",
                    tool_invoked="optimization_engine",
                    duration_ms=opt_ms,
                    outcome=adapt.action,
                )

                if not adapt.should_continue:
                    termination_reason = adapt.rationale
                    break

            if is_cancelled():
                raise OptimizationCancelledError("Cancelled before final validation.")

            # 5. VALIDATING_RESULT
            transition(AgentState.VALIDATING_RESULT, 0.88)
            candidate_eval = best_feasible if best_feasible is not None else best_overall
            tracker.check_deadline()
            evidence, recomputed = self.validator.validate(
                candidate=candidate_eval.topology,
                on_validation=tracker.consume_validation,
                reported_eval=candidate_eval,
                original_snapshot_fingerprint=fp,
                current_snapshot_copy=snapshot,
                baseline_cost=baseline_cost,
                baseline_latency_ms=baseline_lat,
                weights=weights,
                constraints=constraints,
                failure_scenarios=failure_suite,
                routing_strategy=req.routing_strategy,
                random_seed=req.random_seed,
                check_deadline=tracker.check_deadline,
            )
            tracker.check_deadline()
            if not evidence.metrics_consistent or not evidence.original_snapshot_unchanged or not evidence.structure_valid:
                raise ValueError("Independent result validation failed integrity checks")
            recommended_feasible = bool(best_feasible is not None and evidence.passed and evidence.constraints_satisfied)
            tracer.record(
                AgentState.VALIDATING_RESULT,
                "independent_validation",
                f"Validation passed={evidence.passed}, feasible={recommended_feasible}, recomputed_fitness={evidence.recomputed_fitness:.4f}.",
                supporting_metrics=evidence.checks,
                policy_name="independent_result_validator_v1",
                tool_invoked="fitness_evaluator",
                outcome="passed" if recommended_feasible else "infeasible_or_failed",
            )

            # 6. EXPLAINING
            transition(AgentState.EXPLAINING, 0.93)
            recomputed.analysis, _ = self.tools.analyze(recomputed.topology, include_heavy_metrics=True)
            recs, rec_ms = self.tools.recommend(initial_eval, recomputed) if recommended_feasible else ([], 0.0)
            tracer.record(
                AgentState.EXPLAINING,
                "explanations_generated",
                f"Generated {len(recs)} evidence-backed recommendation(s) from validated initial vs final diff.",
                tool_invoked="recommendation_engine",
                duration_ms=rec_ms,
            )

            # 7. GENERATING_REPORT
            transition(AgentState.GENERATING_REPORT, 0.97)
            init_metrics = _metrics_dict(initial_eval)
            final_metrics = _metrics_dict(recomputed)
            decision_dicts = [
                {
                    "sequence": e.sequence,
                    "stage": e.stage,
                    "event_type": e.event_type,
                    "decision": e.decision,
                    "policy_name": e.policy_name,
                    "outcome": e.outcome,
                }
                for e in tracer.events
            ]
            report_json, report_md = self.reporter.generate(
                run_id=run_id,
                topology_name=mem_topo.name,
                goal_preset=req.goal_preset.value,
                input_fingerprint=fp,
                effective_config=run.effective_config_json,
                diagnosis=diagnosis,
                plan=plan,
                initial_metrics=init_metrics,
                final_metrics=final_metrics,
                initial_score=initial_eval.scores.weighted_fitness,
                final_score=recomputed.scores.weighted_fitness,
                recommended_feasible=recommended_feasible,
                attempts=attempt_records,
                decisions=decision_dicts,
                recommendations=recs,
                validation=evidence,
                budget=tracker.summary(),
                termination_reason=termination_reason,
            )

            opt_snap = TopologyManager.from_in_memory_snapshot(recomputed.topology)
            opt_snap["name"] = f"{mem_topo.name} (Agent Optimized)"

            db.add(
                AgentResultModel(
                    run_id=run_id,
                    recommended_feasible=recommended_feasible,
                    initial_score=initial_eval.scores.weighted_fitness,
                    final_score=recomputed.scores.weighted_fitness,
                    initial_metrics_json=init_metrics,
                    final_metrics_json=final_metrics,
                    initial_objective_scores_json=initial_eval.scores.model_dump(),
                    final_objective_scores_json=recomputed.scores.model_dump(),
                    optimized_topology_json=opt_snap if recommended_feasible else None,
                    best_infeasible_json=(
                        {"snapshot": opt_snap, "violations": evidence.violations, "fitness": recomputed.scores.weighted_fitness}
                        if not recommended_feasible
                        else None
                    ),
                    recommendations_json=[x.model_dump() for x in recs] if recommended_feasible else [],
                    validation_json=evidence.model_dump(),
                    report_json=report_json,
                    report_markdown=report_md,
                    termination_reason=termination_reason,
                )
            )
            # Keep the result and terminal state in one transaction.
            tracker.check_deadline()
            if is_cancelled():
                raise OptimizationCancelledError("Cancelled before final state transition.")

            final_state = AgentState.COMPLETED if recommended_feasible else AgentState.NO_FEASIBLE_SOLUTION_FOUND
            r = get_run()
            if r:
                r.evals_used = tracker.total_used
                r.cache_hits = tracker.cache_hits
                r.best_feasible_fitness = recomputed.scores.weighted_fitness if recommended_feasible else None
                r.budget_summary_json = tracker.summary().model_dump()
                r.termination_reason = termination_reason
                r.outcome = "feasible_found" if recommended_feasible else "no_feasible_solution_found"
                r.completed_at = _utcnow()
            transition(final_state, 1.0)

        except OptimizationCancelledError as exc:
            logger.info("Agent run %s cancelled: %s", run_id, exc)
            db.rollback()
            r = get_run()
            if r:
                r.status = AgentState.CANCELLED.value
                r.current_stage = AgentState.CANCELLED.value
                r.outcome = "cancelled"
                r.termination_reason = str(exc)
                if tracker:
                    r.evals_used = tracker.total_used
                    r.budget_summary_json = tracker.summary().model_dump()
                r.error_message = str(exc)
                r.completed_at = _utcnow()
                db.commit()
        except Exception as exc:
            logger.exception("Agent run %s failed", run_id)
            db.rollback()
            r = get_run()
            if r:
                r.status = AgentState.FAILED.value
                r.current_stage = AgentState.FAILED.value
                r.outcome = "timed_out" if isinstance(exc, TimeoutError) else "failed"
                r.termination_reason = f"Execution failed: {exc}"
                if tracker:
                    r.evals_used = tracker.total_used
                    r.budget_summary_json = tracker.summary().model_dump()
                r.error_message = str(exc)
                r.completed_at = _utcnow()
                db.commit()
        finally:
            db.close()
