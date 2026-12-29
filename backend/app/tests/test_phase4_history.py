"""Phase 4: isolated policy tests plus real, persisted agent executions."""

import time
from unittest.mock import patch

import pytest

from app.models.agent import AgentRunModel, AgentResultModel
from app.schemas.agent import HistoricalCase, HistoricalDecision
from app.services.agent.history import apply_evidence, similarity
from app.services.fitness_engine import FitnessEngine
from app.services.sample_data import load_sample_payloads


@pytest.fixture
def campus(client):
    response = client.post("/api/topology", json=load_sample_payloads()[0].model_dump(mode="json"))
    assert response.status_code == 201
    return response.json()["id"]


def run(client, campus, seed, method=None, **options):
    payload = {
        "topology_id": campus, "random_seed": seed, "max_attempts": 1, "evaluation_budget": 90,
        "auto_select_strategy": method is None, "preferred_method": method, **options,
    }
    response = client.post("/api/agent/runs", json=payload)
    assert response.status_code == 202, response.text
    url = "/api/agent/runs/" + response.json()["id"]
    for _ in range(300):
        info = client.get(url).json()
        if info["completed_at"]:
            break
        time.sleep(0.05)
    assert info["status"] in ("COMPLETED", "NO_FEASIBLE_SOLUTION_FOUND"), info
    report = client.get(url + "/report").json()
    assert report["execution_plan"] == info["plan"]
    assert report["budget_summary"]["total_used"] == info["evals_used"] <= payload["evaluation_budget"]
    return report


def history(report):
    return report["execution_plan"]["history"]


def test_real_method_change_explicit_replay_and_opt_out(client, campus):
    baseline = run(client, campus, 44, use_history=False)
    assert history(baseline)["mode"] == "disabled"
    assert baseline["execution_plan"]["initial_strategy"] == "genetic_algorithm"
    sources = []
    for seed in (41, 42):
        for method in ("greedy", "genetic_algorithm"):
            source = run(client, campus, seed, method)
            assert history(source)["mode"] == "manual" and source["attempts"][0]["method"] == method
            sources.append(source["run_id"])
    with patch.object(FitnessEngine, "evaluate", wraps=FitnessEngine.evaluate) as calls:
        learned = run(client, campus, 44)
    evidence = history(learned)
    assert calls.call_count == learned["budget_summary"]["total_used"]
    assert evidence["pair_count"] == evidence["paired_wins"]["greedy"] == 2
    assert evidence["mode"] == "adapted" and evidence["confidence"] == "moderate"
    assert evidence["heuristic_method"] == "genetic_algorithm"
    assert evidence["selected_method"] == learned["attempts"][0]["method"] == "greedy"
    assert learned["validation"]["passed"]
    assert learned["effective_config"]["constraints"] == baseline["effective_config"]["constraints"]
    assert set(sources) <= set(learned["reproducibility"]["history_run_ids"])
    md = client.get(f"/api/agent/runs/{learned['run_id']}/report?format=markdown").text
    assert all(i in md for i in sources) and evidence["evidence_digest"] in md
    replay = run(client, campus, 44, history_run_ids=learned["reproducibility"]["history_run_ids"])
    assert history(replay) == evidence
    assert replay["final_score"] == learned["final_score"]
    assert replay["attempts"] == learned["attempts"]
    disabled = run(client, campus, 44, use_history=False)
    assert history(disabled)["cases"] == [] and disabled["attempts"] == baseline["attempts"]


def test_automatic_retry_allocation_no_budget_drift(client, campus):
    settings = {"evaluation_budget": 60, "max_attempts": 3}
    first = run(client, campus, 41, **settings)
    assert history(first)["mode"] == "fallback" and not history(first)["cases"]
    repeat = run(client, campus, 41, **settings)
    assert history(repeat)["retry_samples"] == 1
    second = run(client, campus, 42, **settings)
    assert history(second)["retry_samples"] == 1  # duplicate seed has one vote
    assert history(second)["mode"] == "fallback"
    learned = run(client, campus, 43, **settings)
    h = history(learned)
    assert h["retry_samples"] == h["useful_retries"] == 2
    assert h["budget_shift"] == -5 and h["default_allocations"] == [31, 13, 14]
    assert learned["execution_plan"]["attempt_allocations"] == [26, 16, 16]
    assert sum(learned["execution_plan"]["attempt_allocations"]) == 58
    assert learned["validation"]["checks"]["max_budget"] == first["validation"]["checks"]["max_budget"]
    assert learned["validation"]["passed"]
    # A different hard requirement, failure suite, routing policy or version is a cold start.
    for change in ({"constraints": {"max_budget": 0}}, {"routing_strategy": "ecmp"},
                   {"failure_scenarios": [{"name": "Surge", "scenario_type": "traffic_surge", "traffic_multiplier": 2}]}):
        other = run(client, campus, 43, **settings, **change)
        assert history(other)["cases"] == []
        if "constraints" in change:
            assert other["validation"]["checks"]["max_budget"] == 0
            assert not other["validation"]["passed"] and not other["recommendations"]


def test_untrusted_or_legacy_history_is_ignored(client, campus, db_session):
    ref = run(client, campus, 8, evaluation_budget=30)
    run_id = ref["run_id"]
    record = db_session.get(AgentRunModel, run_id)
    result = db_session.query(AgentResultModel).filter_by(run_id=run_id).one()
    plan = record.plan_json
    for owner, field, bad in [
        (record, "status", "CANCELLED"), (record, "status", "FAILED"),
        (record, "completed_at", None),
        (record, "plan_json", {**plan, "history": {**plan["history"], "engine_version": "obsolete"}}),
        (record, "plan_json", {k: v for k, v in plan.items() if k != "history"}),
        (record, "plan_json", {**plan, "history": {**plan["history"], "policy_version": "obsolete"}}),
        (record, "snapshot_json", {}), (record, "evals_used", 10000),
        (result, "validation_json", {**result.validation_json, "metrics_consistent": False}),
    ]:
        original = getattr(owner, field)
        setattr(owner, field, bad)
        db_session.commit()
        other = run(client, campus, 9, history_run_ids=[run_id], evaluation_budget=30)
        assert history(other)["cases"] == [], field
        setattr(owner, field, original)
        db_session.commit()
    other = run(client, campus, 9, history_run_ids=[run_id], evaluation_budget=30)
    assert [case["run_id"] for case in history(other)["cases"]] == [run_id]


def example_case(method, seed, gain, first_gain=0.1):
    return HistoricalCase(
        run_id=f"{method}-{seed}", topology_fingerprint="network", similarity=1, method=method,
        locked=False, seed=seed, feasible=gain is not None, gain=gain,
        first_feasible=first_gain is not None, first_gain=first_gain, evaluations=60, attempts=3,
    )


def decision(cases):
    scores = {"greedy": 0.7, "genetic_algorithm": 0.5}
    result = HistoricalDecision(
        policy_version="test", context_key="key", features={}, mode="fallback", cases=cases,
        heuristic_method="greedy", selected_method="greedy", heuristic_scores=scores,
        adjusted_scores=scores.copy(), default_allocations=[31, 13, 14],
    )
    apply_evidence(result)
    return result


def test_conflicting_pairs_and_infeasibility():
    cases = [
        example_case("greedy", 1, 0.2), example_case("genetic_algorithm", 1, 0.1),
        example_case("greedy", 2, 0.1), example_case("genetic_algorithm", 2, 0.2),
    ]
    conflict = decision(cases)
    assert conflict.confidence == "conflicting" and conflict.mode == "fallback"
    cases = [c for i in range(4) for c in (
        example_case("greedy", i, None, None), example_case("genetic_algorithm", i, 0.1),
    )]
    strong = decision(cases)
    assert strong.selected_method == "genetic_algorithm" and strong.confidence == "strong"
    assert strong.method_stats["greedy"]["mean_feasible_gain"] is None
    assert strong.budget_shift == 5
    rejected = decision([example_case("greedy", i, None, None) for i in range(4)])
    assert rejected.mode == "fallback" and not rejected.budget_shift


def test_direct_split_comparisons_can_reverse_a_retry_adjustment():
    controls = [example_case("greedy", i, 0.2) for i in (1, 2)]
    assert decision(controls).budget_shift == -5
    shifted = [c.model_copy(update={"budget_shift": -5, "gain": 0.19}) for c in controls]
    revised = decision(controls + shifted)
    assert revised.split_pairs == 2 and revised.split_wins == 0
    assert revised.retry_samples == 2 and revised.budget_shift == 0
    assert "Retained the default split" in revised.explanation


def test_similar_networks_and_disconnected_or_distant_networks():
    base = dict(nodes=10, links=15, delivery=0.99, connected=1, initial_feasible=1)
    assert similarity(base, base) == 1
    assert 0.85 <= similarity(base, dict(base, nodes=11, delivery=0.97)) < 1
    for changed in (dict(nodes=30), dict(connected=0), dict(initial_feasible=0), dict(delivery=float("nan"))):
        assert similarity(base, {**base, **changed}) == 0
