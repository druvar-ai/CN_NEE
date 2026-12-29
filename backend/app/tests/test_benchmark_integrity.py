"""Automated experimental integrity, statistical consistency, and reproducibility tests."""

import csv
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
EXP_DIR = ROOT / "experiments"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.phase4_statistical_and_integrity import validate_artifacts  # noqa: E402
from scripts.reproduce_experiment import reproduce_run  # noqa: E402


def _read_csv(name: str):
    with (EXP_DIR / name).open("r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_benchmark_raw_artifacts_integrity():
    manifest = _read_csv("phase3_topologies_manifest.csv")
    final_runs = _read_csv("phase3_final_runs.csv")
    checkpoints = _read_csv("phase3_checkpoint_runs.csv")

    res = validate_artifacts(manifest, final_runs, checkpoints)
    assert res["topologies"] == 30
    assert res["final_runs"] == 450
    assert res["checkpoint_rows"] == 2700
    assert res["topology_seed_pairs"] == 150
    assert res["all_integrity_checks_passed"] is True


def test_cluster_summaries_reproduce_from_raw_runs():
    final_runs = _read_csv("phase3_final_runs.csv")
    topo_agg = _read_csv("phase4_topology_level_aggregates.csv")
    cluster_summary = _read_csv("phase4_cluster_summary.csv")

    assert len(topo_agg) == 90  # 30 topologies x 3 methods
    # Verify topology-level means match raw runs
    for agg in topo_agg:
        tid = agg["topology_id"]
        method = agg["method"]
        vals = [
            float(r["final_fitness"])
            for r in final_runs
            if r["topology_id"] == tid and r["method"] == method
        ]
        assert len(vals) == 5
        assert abs(statistics.mean(vals) - float(agg["mean_fitness"])) < 5e-4

    # Verify overall cluster mean matches mean of the 30 topology means
    for row in cluster_summary:
        if row["category"] == "overall":
            m_means = [
                float(a["mean_fitness"]) for a in topo_agg if a["method"] == row["method"]
            ]
            assert len(m_means) == 30
            assert abs(statistics.mean(m_means) - float(row["cluster_mean_fitness"])) < 5e-4


def test_reproducibility_manifest_and_corrected_determinism():
    """Verify historical manifest integrity separately from corrected-weight determinism.

    Phase 2 fixed ``TopologyMutator.mutate_random`` where ``rng.shuffle(ops)`` previously
    decoupled mutation operators from their intended weights. Therefore:
    - Historical CSVs remain untouched and verified via SHA-256 / cluster summaries.
    - Greedy (which does not use ``mutate_random``) still matches historical output bit-for-bit.
    - GA and Random Search are verified for exact deterministic replay under corrected weights.
    """
    from app.schemas.optimization import OptimizationMethod, OptimizationRequest
    from app.schemas.simulation import RoutingStrategy
    from app.services.evolution_engine import EvolutionEngine
    from scripts.phase3_benchmark import CONSTRAINTS, EVAL_BUDGET, MAX_FAILURE_SCENARIOS, WEIGHTS
    from scripts.topology_generators import generate_all_30_topologies

    manifest_json = json.loads((EXP_DIR / "phase4_experiment_manifest.json").read_text(encoding="utf-8"))
    assert manifest_json["benchmark_parameters"]["topologies_count"] == 30
    assert manifest_json["benchmark_parameters"]["evaluation_budget"] == 100
    assert manifest_json["integrity_verification"]["all_integrity_checks_passed"] is True

    # 1. Greedy does not call mutate_random -> still matches historical artifact exactly
    greedy_replay = reproduce_run("enterprise_05", "greedy", 203)
    assert greedy_replay["exact_match"] is True

    # 2. GA & Random Search under corrected mutation weights must be 100% deterministic across runs
    topos = {t.topology_id: t for _, t in generate_all_30_topologies()}
    for tid, method_name, seed in [
        ("campus_01", "genetic_algorithm", 201),
        ("datacenter_02", "random_search", 205),
    ]:
        topo = topos[tid]
        method = OptimizationMethod(method_name)
        req = OptimizationRequest(
            topology_id=tid,
            method=method,
            population_size=10,
            generations=25 if method == OptimizationMethod.GENETIC_ALGORITHM else 10,
            stagnation_limit=25,
            random_seed=seed,
            routing_strategy=RoutingStrategy.CAPACITY_AWARE,
            weights=WEIGHTS,
            constraints=CONSTRAINTS,
            max_failure_scenarios=MAX_FAILURE_SCENARIOS,
        )
        run1 = EvolutionEngine.run_optimization(topo, req, max_evaluations=EVAL_BUDGET)
        run2 = EvolutionEngine.run_optimization(topo, req, max_evaluations=EVAL_BUDGET)
        assert run1["best_eval"].scores.weighted_fitness == run2["best_eval"].scores.weighted_fitness
        assert run1["evaluated_candidates"] == run2["evaluated_candidates"]
        assert run1["cache_hits"] == run2["cache_hits"]
