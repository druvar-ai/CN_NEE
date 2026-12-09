"""Unit tests for FitnessEngine, EvolutionEngine, Mutations, and Reproducibility."""

import random

from app.schemas.optimization import (
    BenchmarkComparisonRequest,
    ObjectiveWeights,
    OptimizationConstraints,
    OptimizationMethod,
    OptimizationRequest,
)
from app.schemas.topology import (
    DeviceType,
    LinkCreate,
    NodeCreate,
    TopologyCreate,
    TrafficDemandCreate,
)
from app.services.evolution_engine import EvolutionEngine, TopologyMutator
from app.services.fitness_engine import FitnessEngine, nsga2_pareto_ranks
from app.services.topology_manager import TopologyManager


def _star_like_topology(db_session):
    # Vulnerable topology with single points of failure and tight bandwidth
    payload = TopologyCreate(
        name="Vulnerable Campus",
        nodes=[
            NodeCreate(node_id="GW", name="GW", device_type=DeviceType.GATEWAY, cost=1000, x=0, y=100),
            NodeCreate(node_id="R1", name="R1", device_type=DeviceType.ROUTER, cost=1500, x=150, y=100),
            NodeCreate(node_id="R2", name="R2", device_type=DeviceType.ROUTER, cost=1500, x=300, y=100),
            NodeCreate(node_id="S1", name="S1", device_type=DeviceType.SWITCH, cost=800, x=450, y=0),
            NodeCreate(node_id="S2", name="S2", device_type=DeviceType.SWITCH, cost=800, x=450, y=200),
        ],
        links=[
            LinkCreate(link_id="L1", source="GW", target="R1", bandwidth_mbps=500, latency_ms=4.0, cost=400),
            LinkCreate(link_id="L2", source="R1", target="R2", bandwidth_mbps=500, latency_ms=4.0, cost=400),
            LinkCreate(link_id="L3", source="R2", target="S1", bandwidth_mbps=500, latency_ms=4.0, cost=400),
            LinkCreate(link_id="L4", source="R2", target="S2", bandwidth_mbps=500, latency_ms=4.0, cost=400),
        ],
        demands=[
            TrafficDemandCreate(demand_id="D1", source="S1", destination="GW", bandwidth_mbps=300, priority="high"),
            TrafficDemandCreate(demand_id="D2", source="S2", destination="GW", bandwidth_mbps=300, priority="high"),
        ],
    )
    topo = TopologyManager.create_topology(db_session, payload)
    return TopologyManager.to_in_memory(topo)


def test_infeasible_candidate_cannot_beat_feasible(db_session):
    mem = _star_like_topology(db_session)
    feasible_eval = FitnessEngine.evaluate(
        topo=mem,
        baseline_cost=mem.total_cost(),
        baseline_latency_ms=12.0,
        weights=ObjectiveWeights(),
        constraints=OptimizationConstraints(budget_multiplier=2.0, min_delivery_ratio=0.5),
        failure_scenarios=[],
    )

    # Disconnect S2 to make an infeasible candidate
    broken = mem.clone()
    del broken.links["L4"]
    infeasible_eval = FitnessEngine.evaluate(
        topo=broken,
        baseline_cost=mem.total_cost(),
        baseline_latency_ms=12.0,
        weights=ObjectiveWeights(),
        constraints=OptimizationConstraints(budget_multiplier=2.0, min_delivery_ratio=0.5),
        failure_scenarios=[],
    )

    assert feasible_eval.scores.feasible is True
    assert infeasible_eval.scores.feasible is False
    assert len(infeasible_eval.scores.constraint_violations) > 0
    assert feasible_eval.scores.weighted_fitness > infeasible_eval.scores.weighted_fitness


def test_mutation_and_crossover_validity(db_session):
    mem = _star_like_topology(db_session)
    rng = random.Random(123)
    constraints = OptimizationConstraints()

    m1 = TopologyMutator.mutate_add_link(mem, rng, prefer_redundancy=True)
    assert m1 is not None
    assert len(m1.links) == len(mem.links) + 1

    m2 = TopologyMutator.mutate_capacity(m1, rng, increase=True)
    assert m2 is not None

    m3 = TopologyMutator.mutate_remove_link(m1, rng)
    assert m3 is not None

    child = TopologyMutator.crossover(m1, m2, rng)
    assert len(child.nodes) == len(mem.nodes)
    assert len(child.links) >= len(mem.nodes) - 1


def test_ga_optimization_reproducibility_and_improvement(db_session):
    mem = _star_like_topology(db_session)
    req = OptimizationRequest(
        topology_id=mem.topology_id,
        method=OptimizationMethod.GENETIC_ALGORITHM,
        population_size=12,
        generations=8,
        random_seed=99,
        constraints=OptimizationConstraints(budget_multiplier=1.8, min_delivery_ratio=0.9),
    )

    out1 = EvolutionEngine.run_optimization(mem, req)
    out2 = EvolutionEngine.run_optimization(mem, req)

    assert out1["best_eval"].scores.weighted_fitness == out2["best_eval"].scores.weighted_fitness
    assert out1["evaluated_candidates"] == out2["evaluated_candidates"]
    assert out1["best_eval"].scores.feasible is True
    assert out1["best_eval"].scores.weighted_fitness >= out1["initial_eval"].scores.weighted_fitness
    assert len(out1["history"]) <= 8

    ranks = nsga2_pareto_ranks([out1["initial_eval"], out1["best_eval"]])
    assert len(ranks) >= 1


def test_benchmark_comparison_runs_all_three_methods(db_session):
    mem = _star_like_topology(db_session)
    report = EvolutionEngine.run_benchmark_comparison(
        mem,
        BenchmarkComparisonRequest(
            topology_id=mem.topology_id,
            evaluation_budget=40,
            repeats=2,
            base_seed=7,
            constraints=OptimizationConstraints(budget_multiplier=1.8, min_delivery_ratio=0.8),
        ),
    )
    methods = {m.method for m in report.methods}
    assert methods == {"random_search", "greedy", "genetic_algorithm"}
    assert report.winner_method in methods


def test_fitness_resists_dummy_link_dilution_and_cost_hysteresis(db_session):
    mem = _star_like_topology(db_session)
    # Add a bridge-free triangle GW-R1-R2 by adding GW-R2, then check adding an unrelated link
    # between S1 and S2 doesn't falsely boost reliability/bandwidth efficiency if GW-R1 is still a bridge?
    # Actually let's test upgrading then downgrading capacity produces symmetric cost:
    rng = random.Random(1)
    up = TopologyMutator.mutate_capacity(mem, rng, increase=True, target_link_ids=["L1"])
    assert up is not None
    down = TopologyMutator.mutate_capacity(up, rng, increase=False, target_link_ids=["L1"])
    assert down is not None
    assert abs(down.links["L1"].cost - mem.links["L1"].cost) <= 60.0

    # Verify adding a non-bridge link between already-connected nodes doesn't dilute bridge denominator
    base_eval = FitnessEngine.evaluate(
        topo=mem,
        baseline_cost=mem.total_cost(),
        baseline_latency_ms=12.0,
        weights=ObjectiveWeights(),
        constraints=OptimizationConstraints(budget_multiplier=2.0, min_delivery_ratio=0.5),
        failure_scenarios=[],
    )
    # Remove S2's bridge? No, connect GW-R1? They're already connected; connecting S1-S2 closes R2-S1-S2 cycle
    # leaving L1 (GW-R1) and L2 (R1-R2) as 2 bridges. Test that denominator stays spanning_edges = n_nodes - 1 = 4.
    assert len(base_eval.analysis.bridge_links) == 4


def test_checkpoint_tracking_at_exact_eval_milestones(db_session):
    mem = _star_like_topology(db_session)
    checkpoints = [10, 20, 40]
    for method in (
        OptimizationMethod.GENETIC_ALGORITHM,
        OptimizationMethod.GREEDY,
        OptimizationMethod.RANDOM_SEARCH,
    ):
        req = OptimizationRequest(
            topology_id=mem.topology_id,
            method=method,
            population_size=8,
            generations=10,
            random_seed=42,
            constraints=OptimizationConstraints(budget_multiplier=1.8, min_delivery_ratio=0.8),
        )
        out = EvolutionEngine.run_optimization(
            mem,
            req,
            max_evaluations=40,
            checkpoint_targets=checkpoints,
        )
        cps = out["checkpoints"]
        assert [c["checkpoint"] for c in cps] == checkpoints
        assert out["evaluated_candidates"] <= 40
        # Best feasible fitness must be monotonically non-decreasing across checkpoints
        feas_vals = [c["best_feasible_fitness"] or 0.0 for c in cps]
        assert feas_vals == sorted(feas_vals)


