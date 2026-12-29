"""Offline deterministic JSON and Markdown report generator for completed agent runs."""

from __future__ import annotations

from typing import Any, Dict, List

from app.schemas.agent import (
    AgentBudgetSummary,
    AgentDiagnosisItem,
    AgentPlan,
    AgentValidationEvidence,
)
from app.schemas.optimization import RecommendationItem


class ReportGenerator:
    """Builds 20-section assessment reports strictly from actual persisted metrics."""

    def generate(
        self,
        run_id: str,
        topology_name: str,
        goal_preset: str,
        input_fingerprint: str,
        effective_config: Dict[str, Any],
        diagnosis: List[AgentDiagnosisItem],
        plan: AgentPlan,
        initial_metrics: Dict[str, Any],
        final_metrics: Dict[str, Any],
        initial_score: float,
        final_score: float,
        recommended_feasible: bool,
        attempts: List[Dict[str, Any]],
        decisions: List[Dict[str, Any]],
        recommendations: List[RecommendationItem],
        validation: AgentValidationEvidence,
        budget: AgentBudgetSummary,
        termination_reason: str,
    ) -> tuple[Dict[str, Any], str]:
        report_json: Dict[str, Any] = {
            "report_version": "1.1",
            "run_id": run_id,
            "topology_name": topology_name,
            "goal_preset": goal_preset,
            "outcome": "FEASIBLE_RECOMMENDED" if recommended_feasible else "NO_FEASIBLE_SOLUTION_FOUND",
            "executive_summary": (
                f"NEE Autonomous Optimization Agent evaluated '{topology_name}' under goal '{goal_preset}'. "
                + (
                    f"Validated feasible topology achieved fitness {final_score:.4f} (from {initial_score:.4f}, delta {final_score - initial_score:+.4f})."
                    if recommended_feasible
                    else "No feasible topology satisfying all hard constraints was found within the authorized computational budget."
                )
            ),
            "effective_config": effective_config,
            "diagnosis": [d.model_dump() for d in diagnosis],
            "execution_plan": plan.model_dump(),
            "initial_metrics": initial_metrics,
            "final_metrics": final_metrics,
            "initial_score": initial_score,
            "final_score": final_score,
            "attempts": attempts,
            "decision_events": decisions,
            "recommendations": [r.model_dump() for r in recommendations] if recommended_feasible else [],
            "validation": validation.model_dump(),
            "budget_summary": budget.model_dump(),
            "termination_reason": termination_reason,
            "reproducibility": {
                "input_fingerprint": input_fingerprint,
                "random_seed": effective_config.get("random_seed"),
                "simulation_mode": "deterministic_graph_flow_model",
                "offline_mode": True,
                "history_digest": plan.history.evidence_digest if plan.history else None,
                "history_run_ids": [case.run_id for case in plan.history.cases] if plan.history else [],
            },
            "limitations": [
                "Traffic simulation is a deterministic steady-state graph flow model, not packet-level or Mininet emulation.",
                "Global optimality is not guaranteed under bounded evaluation budgets.",
                "No physical network devices were accessed or modified.",
            ],
        }

        md_lines = [
            f"# NEE Autonomous Optimization Report — {topology_name}",
            "",
            f"- **Run ID**: `{run_id}`",
            f"- **Goal Preset**: `{goal_preset}`",
            f"- **Outcome**: **{'FEASIBLE RECOMMENDATION' if recommended_feasible else 'NO FEASIBLE SOLUTION FOUND'}**",
            f"- **Fitness**: `{initial_score:.4f}` → `{final_score:.4f}` (`{final_score - initial_score:+.4f}`)",
            f"- **Termination Reason**: {termination_reason}",
            f"- **Input Fingerprint**: `{input_fingerprint}`",
            "",
            "## 1. Executive Summary",
            report_json["executive_summary"],
            "",
            "## 2. Initial Network Diagnosis",
        ]
        for d in diagnosis:
            md_lines.append(f"- **[{d.severity.upper()}] {d.finding_id} ({d.category})**: {d.explanation}")

        md_lines.extend(
            [
                "",
                "## 3. Execution Plan",
                f"- **Initial Strategy**: `{plan.initial_strategy}`",
                f"- **Attempt Allocations**: `{plan.attempt_allocations}`",
                f"- **Rationale**: {plan.rationale}",
                "",
            ]
        )
        if plan.history:
            history = plan.history
            md_lines.extend([
                "### Local experiment evidence",
                f"Policy `{history.policy_version}` ({history.mode}), method evidence {history.confidence}.",
                history.explanation,
                f"Opening method {history.heuristic_method} -> {history.selected_method}.",
                f"Default allocation {history.default_allocations}. Matched pairs {history.pair_count}.",
                f"Evidence digest `{history.evidence_digest}`.",
                *[f"- Run `{c.run_id}`, {c.method}, similarity {c.similarity:.3f}, "
                  f"seed {c.seed}, budget shift {c.budget_shift:+d}, feasible {c.feasible}, gain {c.gain if c.feasible else 'n/a'}." for c in history.cases],
                "",
            ])
        md_lines.extend([
            "## 4. Optimization Attempts",
            "| Attempt | Method | Seed | Evals Used | Initial | Final | Feasible | Decision |",
            "| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :--- |",
        ])
        for a in attempts:
            md_lines.append(
                f"| {a['attempt_number']} | `{a['method']}` | {a['seed']} | {a['evals_used']} | "
                f"{a['initial_fitness']:.4f} | {a['final_fitness']:.4f} | {a['feasible']} | `{a['adaptive_decision']}` |"
            )

        md_lines.extend(
            [
                "",
                "## 5. Before vs. After Metrics",
                "| Metric | Initial | Final |",
                "| :--- | :---: | :---: |",
                f"| Weighted Fitness | {initial_score:.4f} | {final_score:.4f} |",
                f"| Infrastructure Cost | {initial_metrics.get('total_cost')} | {final_metrics.get('total_cost')} |",
                f"| Delivery Ratio | {initial_metrics.get('delivery_ratio')} | {final_metrics.get('delivery_ratio')} |",
                f"| Avg E2E Latency (ms) | {initial_metrics.get('avg_end_to_end_latency_ms')} | {final_metrics.get('avg_end_to_end_latency_ms')} |",
                f"| Articulation Points | {initial_metrics.get('articulation_points')} | {final_metrics.get('articulation_points')} |",
                f"| Bridge Links | {initial_metrics.get('bridge_links')} | {final_metrics.get('bridge_links')} |",
                f"| Worst-Case Failure Delivery | {initial_metrics.get('worst_case_failure_delivery_ratio')} | {final_metrics.get('worst_case_failure_delivery_ratio')} |",
                "",
                "## 6. Hard-Constraint Validation",
                f"- **Passed**: `{validation.passed}`",
                f"- **Structure Valid**: `{validation.structure_valid}`",
                f"- **Cost Within Budget**: `{validation.cost_within_budget}`",
                f"- **Delivery Meets Minimum**: `{validation.delivery_meets_minimum}`",
                f"- **Connectivity Satisfied**: `{validation.connectivity_satisfied}`",
                f"- **Snapshot Unchanged**: `{validation.original_snapshot_unchanged}`",
            ]
        )
        if validation.violations:
            md_lines.append("- **Violations**: " + "; ".join(validation.violations))

        md_lines.extend(
            [
                "",
                "## 7. Budget Accounting",
                f"- Total Authorized: `{budget.total_authorized}` | Used: `{budget.total_used}` | Remaining: `{budget.remaining}` | Cache Hits: `{budget.cache_hits}` | Attempts: `{budget.attempts_used}/{budget.max_attempts}` | Elapsed: `{budget.elapsed_seconds}s`",
                "",
                f"Fitness calls by stage: baseline {budget.baseline_evals}, attempts {budget.attempt_evals_used}, validation {budget.validation_evals}.",
                "Failure scenarios evaluated: " + ", ".join(str(item.get("name") or item.get("scenario_id")) for item in effective_config.get("failure_scenarios", [])),
                "",
                "## 8. Recommendations",
            ]
        )
        if recommended_feasible and recommendations:
            for r in recommendations:
                md_lines.append(f"- **{r.title}** (Cost Δ `{r.cost_delta:+.2f}`): " + " ".join(r.reasons))
        else:
            md_lines.append("- No topology modifications recommended.")

        md_lines.extend(
            [
                "",
                "## 9. Limitations",
                *[f"- {lim}" for lim in report_json["limitations"]],
                "",
            ]
        )
        return report_json, "\n".join(md_lines)
