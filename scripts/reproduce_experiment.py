"""Reproduce any individual benchmark run from phase3_final_runs.csv and verify exact match."""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.schemas.optimization import (  # noqa: E402
    ObjectiveWeights,
    OptimizationConstraints,
    OptimizationMethod,
    OptimizationRequest,
)
from app.schemas.simulation import RoutingStrategy  # noqa: E402
from app.services.evolution_engine import EvolutionEngine  # noqa: E402
from scripts.phase3_benchmark import (  # noqa: E402
    CHECKPOINTS,
    CONSTRAINTS,
    EVAL_BUDGET,
    MAX_FAILURE_SCENARIOS,
    WEIGHTS,
)
from scripts.topology_generators import generate_all_30_topologies  # noqa: E402


def reproduce_run(topology_id: str, method_name: str, seed: int) -> dict:
    topos = {t.topology_id: t for _, t in generate_all_30_topologies()}
    if topology_id not in topos:
        raise ValueError(f"Unknown topology_id '{topology_id}'.")
    topo = topos[topology_id]
    method = OptimizationMethod(method_name)

    req = OptimizationRequest(
        topology_id=topology_id,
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
    out = EvolutionEngine.run_optimization(
        topo,
        req,
        max_evaluations=EVAL_BUDGET,
        checkpoint_targets=CHECKPOINTS,
    )

    csv_path = ROOT / "experiments" / "phase3_final_runs.csv"
    with csv_path.open("r", encoding="utf-8") as f:
        recorded = next(
            (
                r for r in csv.DictReader(f)
                if r["topology_id"] == topology_id
                and r["method"] == method_name
                and int(r["seed"]) == seed
            ),
            None,
        )
    if recorded is None:
        raise ValueError(f"Run {(topology_id, method_name, seed)} not found in phase3_final_runs.csv")

    actual_fit = out["best_eval"].scores.weighted_fitness
    recorded_fit = float(recorded["final_fitness"])
    actual_evals = out["evaluated_candidates"]
    recorded_evals = int(recorded["evaluated_candidates"])

    assert abs(actual_fit - recorded_fit) < 1e-9, f"Fitness mismatch: {actual_fit} vs {recorded_fit}"
    assert actual_evals == recorded_evals, f"Eval count mismatch: {actual_evals} vs {recorded_evals}"
    assert str(out["best_eval"].scores.feasible) == recorded["feasible"]

    return {
        "topology_id": topology_id,
        "method": method_name,
        "seed": seed,
        "reproduced_fitness": actual_fit,
        "recorded_fitness": recorded_fit,
        "evaluated_candidates": actual_evals,
        "feasible": out["best_eval"].scores.feasible,
        "exact_match": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Reproduce a single Phase 3 benchmark experiment.")
    parser.add_argument("--topology", default="enterprise_03")
    parser.add_argument("--method", default="genetic_algorithm")
    parser.add_argument("--seed", type=int, default=203)
    args = parser.parse_args()

    res = reproduce_run(args.topology, args.method, args.seed)
    print("Exact reproduction verified:", res)
    return 0


if __name__ == "__main__":
    sys.exit(main())
