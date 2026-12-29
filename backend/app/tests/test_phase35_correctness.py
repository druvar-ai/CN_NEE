"""Phase 3.5 regressions. Count calls at the evaluator, independently of reported totals."""

import time
from unittest.mock import patch

import pytest

from app.schemas.agent import AgentGoalPreset
from app.schemas.optimization import OptimizationConstraints, OptimizationMethod, OptimizationRequest
from app.services.agent.budget_tracker import AgentBudgetTracker, BudgetExhaustedError
from app.services.agent.strategy_selector import StrategySelector
from app.services.evolution_engine import EvolutionEngine
from app.services.fitness_engine import FitnessEngine
from app.services.sample_data import load_sample_payloads
from app.services.topology_manager import TopologyManager


def topology(client, index=0):
    res = client.post("/api/topology", json=load_sample_payloads()[index].model_dump(mode="json"))
    assert res.status_code == 201
    return res.json()


def execute(client, **request):
    response = client.post("/api/agent/runs", json=request)
    assert response.status_code == 202, response.text
    url = "/api/agent/runs/" + response.json()["id"]
    for _ in range(300):
        run = client.get(url).json()
        if run["status"] in {"COMPLETED", "NO_FEASIBLE_SOLUTION_FOUND", "FAILED", "CANCELLED"}:
            return url, run
        time.sleep(0.05)
    pytest.fail(f"Run did not finish: {run}")


@pytest.mark.parametrize("method", list(OptimizationMethod))
def test_each_fitness_execution_charged_once(db_session, method):
    topo = TopologyManager.to_in_memory(TopologyManager.create_topology(db_session, load_sample_payloads()[0]))
    req = OptimizationRequest(topology_id=topo.topology_id, method=method, population_size=8, generations=2)
    for cap in (1, 25, None):
        with patch.object(FitnessEngine, "evaluate", wraps=FitnessEngine.evaluate) as spy:
            result = EvolutionEngine.run_optimization(topo, req, max_evaluations=cap)
        assert spy.call_count == result["evaluated_candidates"] <= (cap or 16)


@pytest.mark.parametrize("budget", [25, 59])
def test_exact_comparison_limit_and_no_false_winner(client, budget):
    with patch.object(FitnessEngine, "evaluate", wraps=FitnessEngine.evaluate) as spy:
        response = client.post("/api/optimization/compare", json={
            "topology_id": topology(client)["id"], "evaluation_budget": budget,
            "repeats": 1, "constraints": {"max_budget": 0},
        })
    assert response.status_code == 200
    report = response.json()
    assert report["evaluation_budget"] == budget
    assert report["winner_method"] == "NO_FEASIBLE_METHOD_FOUND"
    assert all(m["feasible_runs"] == 0 and m["trial_evaluations"][0] <= budget for m in report["methods"])
    assert spy.call_count == sum(sum(m["trial_evaluations"]) for m in report["methods"])


def test_agent_shared_reference_budget_and_snapshot(client):
    network = topology(client)
    with patch.object(FitnessEngine, "evaluate", wraps=FitnessEngine.evaluate) as spy:
        url, run = execute(client, topology_id=network["id"], evaluation_budget=120,
                           constraints={"min_delivery_ratio": 0.5, "budget_multiplier": 1.8},
                           failure_scenarios=[{"name": "Surge", "scenario_type": "traffic_surge",
                                               "traffic_multiplier": 1.5}])
    assert run["status"] == "COMPLETED", run
    report = client.get(url + "/report").json()
    budget = report["budget_summary"]
    assert len(report["attempts"]) > 1
    assert spy.call_count == run["evals_used"] == budget["total_used"] <= 120
    assert spy.call_count == 2 + sum(a["evals_used"] for a in report["attempts"])
    assert budget["baseline_evals"] == budget["validation_evals"] == 1
    refs = {(c.kwargs["baseline_cost"], c.kwargs["baseline_latency_ms"],
             c.kwargs["constraints"].max_budget) for c in spy.call_args_list}
    assert len(refs) == 1
    assert all([spec.name for spec in c.kwargs["failure_scenarios"]] == ["Surge"] for c in spy.call_args_list)
    assert report["effective_config"]["failure_scenarios"][0]["name"] == "Surge"
    assert run["effective_config"] == report["effective_config"]
    assert client.get(url + "/result").json()["original_topology"]["name"] == network["name"]
    for prev, current in zip(report["attempts"], report["attempts"][1:]):
        assert (prev["method"] != current["method"]) == (prev["adaptive_decision"] == "SWITCH_STRATEGY")


def test_infeasibility_gate_all_exports(client):
    with patch.object(FitnessEngine, "evaluate", wraps=FitnessEngine.evaluate) as spy:
        url, run = execute(client, topology_id=topology(client, 2)["id"], evaluation_budget=35,
                           random_seed=7, max_attempts=2, goal_preset="custom",
                           constraints={"budget_multiplier": 1, "require_two_edge_connected": True,
                                        "min_delivery_ratio": 1})
    assert run["status"] == "NO_FEASIBLE_SOLUTION_FOUND"
    assert spy.call_count == run["evals_used"] <= 35
    assert not client.get(url + "/result").json()["recommendations"]
    assert not client.get(url + "/report").json()["recommendations"]
    assert "No topology modifications recommended" in client.get(url + "/report?format=markdown").text


@pytest.mark.parametrize("path", ["agent/runs", "optimization", "optimization/compare", "optimization/compare/jobs"])
def test_explicit_failure_suite_cannot_be_truncated(client, path):
    spec = {"name": "Surge", "scenario_type": "traffic_surge"}
    response = client.post("/api/" + path, json={"topology_id": "test", "max_failure_scenarios": 1,
                                                "failure_scenarios": [spec, spec]})
    assert response.status_code == 422 and "max_failure_scenarios" in response.text


def test_zero_and_fractional_budget(db_session):
    topo = TopologyManager.to_in_memory(TopologyManager.create_topology(db_session, load_sample_payloads()[0]))
    for item in [*topo.links.values(), *topo.nodes.values()]:
        item.cost = 0
    constraints = OptimizationConstraints(budget_multiplier=1.5, min_delivery_ratio=0)
    for baseline in (0, 0.101):
        ceiling = constraints.ceiling(baseline)
        assert ceiling == (0 if baseline == 0 else 0.1515)
        next(iter(topo.nodes.values())).cost = ceiling + 0.0000001
        req = OptimizationRequest(topology_id=topo.topology_id, constraints=constraints)
        out = EvolutionEngine.run_optimization(topo, req, reference=(baseline, 10), max_evaluations=1)
        assert any("exceeds budget" in v for v in out["best_eval"].scores.constraint_violations)
        assert out["recommendations"] == []


def test_deadline_interrupts_inside_attempt(client, monkeypatch):
    original = FitnessEngine.evaluate
    calls = 0

    def counted(**kwargs):
        nonlocal calls
        calls += 1
        return original(**kwargs)

    monkeypatch.setattr(FitnessEngine, "evaluate", counted)
    monkeypatch.setattr(AgentBudgetTracker, "time_limit_exceeded", property(lambda self: calls >= 3))
    url, run = execute(client, topology_id=topology(client)["id"])
    assert run["status"] == "FAILED" and run["outcome"] == "timed_out"
    assert calls == run["evals_used"] == 3
    assert client.get(url + "/result").status_code == 409


def test_reserved_validation_and_forced_actions():
    tracker = AgentBudgetTracker(5, 1)
    tracker.consume_baseline()
    with pytest.raises(BudgetExhaustedError):
        tracker.consume_attempt(4)
    assert tracker.total_used == 1
    params = dict(features={}, remaining_budget=40, goal_preset=AgentGoalPreset.BALANCED,
                  attempt_number=2, previous_methods=["greedy"])
    selector = StrategySelector()
    assert selector.select(**params, retry_action="SWITCH_STRATEGY").selected_method == "genetic_algorithm"
    assert selector.select(**params, retry_action="RESTART_NEW_SEED").selected_method == "greedy"
    assert selector.select(**params, auto_select=False, preferred_method=OptimizationMethod.RANDOM_SEARCH,
                           retry_action="SWITCH_STRATEGY").selected_method == "random_search"


def test_rounded_delivery_does_not_pass_full_delivery_constraint(db_session):
    from app.services.topology_manager import InMemoryDemand

    topo = TopologyManager.to_in_memory(TopologyManager.create_topology(db_session, load_sample_payloads()[0]))
    topo.links = {"L1": topo.links["L1"]}
    topo.nodes = {key: topo.nodes[key] for key in ("GW1", "R1")}
    topo.demands = [InMemoryDemand("d", "GW1", "R1", 1000.001)]
    req = OptimizationRequest(topology_id=topo.topology_id, constraints=OptimizationConstraints(min_delivery_ratio=1))
    result = EvolutionEngine.run_optimization(topo, req, max_evaluations=1)["best_eval"]
    assert result.simulation.delivery_ratio == 1
    assert result.simulation.constraint_delivery_ratio < 1
    assert not result.scores.feasible
    assert any("delivery ratio" in v for v in result.scores.constraint_violations)


def test_fitness_cache_distinguishes_cost_and_failure_identity(db_session):
    topo = TopologyManager.to_in_memory(TopologyManager.create_topology(db_session, load_sample_payloads()[0]))
    original = EvolutionEngine._topology_signature(topo)
    for key, value in [("cost", 1.1), ("reliability", 0.5), ("link_id", "replacement"), ("bandwidth_mbps", 1000.001)]:
        other = topo.clone()
        setattr(other.links["L1"], key, value)
        assert EvolutionEngine._topology_signature(other) != original
