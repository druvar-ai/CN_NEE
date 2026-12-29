"""Comprehensive unit and integration tests for the Phase 3 Autonomous Agent."""

import time
import pytest

from app.models.agent import AgentRunModel
from app.schemas.agent import AgentGoalPreset, AgentState
from app.services.agent.adaptive_controller import AdaptiveController
from app.services.agent.budget_tracker import AgentBudgetTracker
from app.services.agent.decision_trace import InvalidStateTransitionError, validate_transition
from app.services.agent.planner import AgentPlanner
from app.services.agent.strategy_selector import StrategySelector, derive_deterministic_seed
from app.services.job_executor import recover_interrupted_jobs
from app.services.sample_data import load_sample_payloads


def test_agent_state_transitions():
    validate_transition(AgentState.PENDING, AgentState.VALIDATING_INPUT)
    validate_transition(AgentState.ANALYZING, AgentState.DIAGNOSING)
    validate_transition(AgentState.GENERATING_REPORT, AgentState.COMPLETED)

    with pytest.raises(InvalidStateTransitionError):
        validate_transition(AgentState.COMPLETED, AgentState.OPTIMIZING)
    with pytest.raises(InvalidStateTransitionError):
        validate_transition(AgentState.PENDING, AgentState.COMPLETED)


def test_deterministic_seed_derivation():
    s1 = derive_deterministic_seed(42, 1, "greedy")
    s2 = derive_deterministic_seed(42, 1, "greedy")
    s3 = derive_deterministic_seed(42, 2, "greedy")
    s4 = derive_deterministic_seed(42, 1, "genetic_algorithm")
    assert s1 == s2
    assert s1 != s3
    assert s1 != s4


def test_budget_tracker_boundaries():
    bt = AgentBudgetTracker(total_authorized=50, max_attempts=3, reserved_validation=2)
    bt.consume_baseline(1)
    assert bt.remaining_for_attempts == 47
    alloc = bt.allocate_for_next_attempt(30)
    assert alloc == 30
    bt.consume_attempt(30, cache_hits=5)
    assert bt.cache_hits == 5
    assert bt.remaining_for_attempts == 17
    assert bt.allocate_for_next_attempt(100) == 17
    bt.consume_attempt(17)
    assert bt.remaining_for_attempts == 0
    assert bt.allocate_for_next_attempt(10) == 0
    bt.consume_validation(2)
    assert bt.total_used == 50
    assert bt.remaining_total == 0


def test_strategy_selector_and_planner_adapt_to_network_conditions():
    sel = StrategySelector()
    planner = AgentPlanner()

    tight_sparse = {"node_count": 8, "link_count": 8, "density": 0.2, "articulation_points": 3, "bridge_links": 4, "overloaded_links": 2, "initial_feasible": True, "cost_ratio": 0.6}
    d1 = sel.select(tight_sparse, remaining_budget=60, goal_preset=AgentGoalPreset.RESILIENCE, attempt_number=1, previous_methods=[])
    assert d1.selected_method == "greedy"
    assert d1.selected_method == sel.select(tight_sparse, remaining_budget=60, goal_preset=AgentGoalPreset.RESILIENCE, attempt_number=1, previous_methods=[]).selected_method

    large_constrained = {"node_count": 20, "link_count": 40, "density": 0.35, "articulation_points": 0, "bridge_links": 0, "overloaded_links": 0, "initial_feasible": False, "cost_ratio": 0.95}
    d2 = sel.select(large_constrained, remaining_budget=180, goal_preset=AgentGoalPreset.COST_EFFICIENT, attempt_number=1, previous_methods=[])
    assert d2.selected_method == "genetic_algorithm"

    # Switching behavior after stagnant greedy attempt
    d_switch = sel.select(tight_sparse, remaining_budget=60, goal_preset=AgentGoalPreset.RESILIENCE, attempt_number=2, previous_methods=["greedy"], previous_feasible=True, previous_stagnated=True)
    assert d_switch.selected_method == "genetic_algorithm"
    assert d_switch.policy_name == "adaptive_strategy_switch"

    p1 = planner.create_plan(AgentGoalPreset.RESILIENCE, tight_sparse, [], d1, 62, 60, 2, 6, "capacity_aware")
    p2 = planner.create_plan(AgentGoalPreset.COST_EFFICIENT, large_constrained, [], d2, 182, 180, 3, 12, "capacity_aware")
    assert p1.initial_strategy != p2.initial_strategy
    assert len(p1.attempt_allocations) == 2
    assert len(p2.attempt_allocations) == 3


def test_adaptive_controller_decisions():
    ctrl = AdaptiveController(min_meaningful_improvement=0.005, min_evals_to_retry=8)
    bt = AgentBudgetTracker(total_authorized=100, max_attempts=3, reserved_validation=1)
    bt.consume_baseline(1)
    bt.consume_attempt(30)

    # Infeasible with remaining budget -> switch strategy
    dec = ctrl.decide(False, 0.1, None, None, "greedy", False, bt, None, False)
    assert dec.should_continue is True
    assert dec.action == "SWITCH_STRATEGY"

    # Target fitness satisfied -> accept
    dec2 = ctrl.decide(True, 0.85, 0.85, 0.70, "greedy", False, bt, 0.80, False)
    assert dec2.should_continue is False
    assert dec2.action == "ACCEPT_RESULT"

    # Cancelled -> stop
    dec3 = ctrl.decide(True, 0.85, 0.85, 0.70, "greedy", False, bt, None, True)
    assert dec3.should_continue is False
    assert dec3.action == "STOP_CANCELLED"


def test_agent_api_end_to_end_concurrent_and_reports(client):
    # Presets endpoint
    presets = client.get("/api/agent/presets")
    assert presets.status_code == 200
    assert len(presets.json()) == 7

    sample_payload = load_sample_payloads()[0].model_dump(mode="json")
    topo = client.post("/api/topology", json=sample_payload).json()
    topo_id = topo["id"]
    orig_link_count = len(topo["links"])

    # Launch 2 concurrent agent runs (verifies NO nested-executor deadlock)
    r1 = client.post(
        "/api/agent/runs",
        json={
            "topology_id": topo_id,
            "goal_preset": "balanced",
            "evaluation_budget": 50,
            "max_attempts": 2,
            "random_seed": 42,
        },
    )
    r2 = client.post(
        "/api/agent/runs",
        json={
            "topology_id": topo_id,
            "goal_preset": "resilience",
            "evaluation_budget": 50,
            "max_attempts": 2,
            "random_seed": 43,
        },
    )
    assert r1.status_code == 202
    assert r2.status_code == 202
    id1, id2 = r1.json()["id"], r2.json()["id"]

    # Poll both to terminal state
    terminal = {"COMPLETED", "NO_FEASIBLE_SOLUTION_FOUND", "CANCELLED", "FAILED"}
    for rid in (id1, id2):
        st = None
        for _ in range(120):
            data = client.get(f"/api/agent/runs/{rid}").json()
            assert 0.0 <= data["progress"] <= 1.0
            st = data["status"]
            if st in terminal:
                break
            time.sleep(0.15)
        assert st in {"COMPLETED", "NO_FEASIBLE_SOLUTION_FOUND"}, f"Unexpected status {st} for {rid}"
        assert data["evals_used"] <= data["eval_budget_total"]

        steps = client.get(f"/api/agent/runs/{rid}/steps").json()
        assert len(steps) >= 5
        assert [s["sequence"] for s in steps] == sorted(s["sequence"] for s in steps)

        attempts = client.get(f"/api/agent/runs/{rid}/attempts").json()
        assert 1 <= len(attempts) <= 2

        res = client.get(f"/api/agent/runs/{rid}/result").json()
        assert res["validation"]["original_snapshot_unchanged"] is True

        rep_json = client.get(f"/api/agent/runs/{rid}/report?format=json")
        assert rep_json.status_code == 200
        assert rep_json.json()["run_id"] == rid

        rep_md = client.get(f"/api/agent/runs/{rid}/report?format=markdown")
        assert rep_md.status_code == 200
        assert "NEE Autonomous Optimization Report" in rep_md.text

    # Original topology was NEVER modified
    after_topo = client.get(f"/api/topology/{topo_id}").json()
    assert len(after_topo["links"]) == orig_link_count


def test_agent_infeasible_outcome_and_recovery(client, db_session):
    sample_payload = load_sample_payloads()[2].model_dump(mode="json")  # datacenter
    topo_id = client.post("/api/topology", json=sample_payload).json()["id"]

    # Impossible hard constraints: min_delivery=1.0 AND budget_multiplier=1.0 AND 2-edge-connected
    r = client.post(
        "/api/agent/runs",
        json={
            "topology_id": topo_id,
            "goal_preset": "custom",
            "constraints": {
                "budget_multiplier": 1.0,
                "min_link_bandwidth_mbps": 100,
                "min_delivery_ratio": 1.0,
                "require_full_connectivity": True,
                "require_two_edge_connected": True,
            },
            "evaluation_budget": 35,
            "max_attempts": 2,
            "random_seed": 7,
        },
    )
    assert r.status_code == 202
    rid = r.json()["id"]

    data = None
    for _ in range(100):
        data = client.get(f"/api/agent/runs/{rid}").json()
        if data["status"] in {"COMPLETED", "NO_FEASIBLE_SOLUTION_FOUND", "CANCELLED", "FAILED"}:
            break
        time.sleep(0.15)
    assert data is not None
    assert data["status"] == "NO_FEASIBLE_SOLUTION_FOUND"
    res = client.get(f"/api/agent/runs/{rid}/result").json()
    assert res["recommended_feasible"] is False
    assert res["optimized_topology"] is None
    assert res["best_infeasible"] is not None

    # Interrupted agent run recovery test
    stale = AgentRunModel(topology_id=topo_id, topology_name="Stale", status="OPTIMIZING", current_stage="OPTIMIZING")
    db_session.add(stale)
    db_session.commit()
    rec = recover_interrupted_jobs(db_session)
    assert rec["agent_runs_recovered"] == 1
    db_session.refresh(stale)
    assert stale.status == "FAILED"
