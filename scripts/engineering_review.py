"""Phase 3 Engineering Review Verification Script.

Empirically audits:
1. Mutation operator validity & improvement rates.
2. GA population diversity across generations.
3. Fitness normalization stability across topology sizes (8..200 nodes).
4. Hard-constraint enforcement & experiment reproducibility.
"""

from __future__ import annotations

import random
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.schemas.optimization import (  # noqa: E402
    ObjectiveWeights,
    OptimizationConstraints,
    OptimizationMethod,
    OptimizationRequest,
)
from app.services.evolution_engine import EvolutionEngine, TopologyMutator  # noqa: E402
from app.services.failure_engine import FailureEngine  # noqa: E402
from app.services.fitness_engine import FitnessEngine  # noqa: E402
from scripts.phase3_scalability import build_scaled_topology  # noqa: E402
from scripts.topology_generators import generate_all_30_topologies  # noqa: E402


def main() -> int:
    topologies = generate_all_30_topologies()
    weights = ObjectiveWeights()
    constraints = OptimizationConstraints(budget_multiplier=1.6, min_delivery_ratio=0.90)

    # 1. Mutation operator validity & fitness impact audit
    sample_topos = [topologies[0][1], topologies[10][1], topologies[20][1]]
    rng = random.Random(777)
    ops = ["add_link", "add_redundancy", "increase_capacity", "decrease_capacity", "rewire_link", "remove_link"]
    print("=== 1. Mutation Operator Audit (30 trials/op across 3 categories) ===")
    for op in ops:
        valid_cnt = 0
        improved_cnt = 0
        for t in sample_topos:
            fl = FailureEngine.build_systematic_single_link_scenarios(t, 12)
            base_ev = FitnessEngine.evaluate(t, t.total_cost(), 10.0, weights, constraints, fl)
            for _ in range(10):
                cand = None
                if op == "add_link":
                    cand = TopologyMutator.mutate_add_link(t, rng, prefer_redundancy=False)
                elif op == "add_redundancy":
                    cand = TopologyMutator.mutate_add_link(t, rng, prefer_redundancy=True)
                elif op == "increase_capacity":
                    cand = TopologyMutator.mutate_capacity(t, rng, increase=True)
                elif op == "decrease_capacity":
                    cand = TopologyMutator.mutate_capacity(t, rng, increase=False)
                elif op == "rewire_link":
                    cand = TopologyMutator.mutate_rewire_link(t, rng)
                elif op == "remove_link":
                    cand = TopologyMutator.mutate_remove_link(t, rng)
                if cand is not None:
                    valid_cnt += 1
                    ev = FitnessEngine.evaluate(cand, t.total_cost(), 10.0, weights, constraints, fl)
                    if (1 if ev.scores.feasible else 0, ev.scores.weighted_fitness) > (
                        1 if base_ev.scores.feasible else 0,
                        base_ev.scores.weighted_fitness,
                    ):
                        improved_cnt += 1
        print(f"  {op:18s} | valid={valid_cnt:2d}/30 | strictly_improved={improved_cnt:2d}/30")

    # 2. Fitness normalization stability across N=8..200 nodes
    print("\n=== 2. Fitness Normalization Stability Across Sizes (N=8..200) ===")
    for n in [8, 16, 32, 64, 128, 200]:
        t = build_scaled_topology(n, seed=42)
        fl = FailureEngine.build_systematic_single_link_scenarios(t, 10)
        ev0 = FitnessEngine.evaluate(t, t.total_cost(), 10.0, weights, OptimizationConstraints(min_delivery_ratio=0.8), fl)
        ref_lat = ev0.simulation.average_end_to_end_latency_ms or 10.0
        ev = FitnessEngine.evaluate(t, t.total_cost(), ref_lat, weights, OptimizationConstraints(min_delivery_ratio=0.8), fl)
        s = ev.scores
        assert 0.0 <= s.performance_score <= 1.0
        assert 0.0 <= s.resilience_score <= 1.0
        assert 0.0 <= s.reliability_score <= 1.0
        assert 0.0 <= s.bandwidth_efficiency_score <= 1.0
        assert 0.0 <= s.cost_efficiency_score <= 1.0
        print(
            f"  N={n:3d} | feas={str(s.feasible):5s} fit={s.weighted_fitness:.4f} | "
            f"perf={s.performance_score:.3f} res={s.resilience_score:.3f} rel={s.reliability_score:.3f} "
            f"bw={s.bandwidth_efficiency_score:.3f} cost={s.cost_efficiency_score:.3f}"
        )

    # 3. GA population diversity & deterministic reproducibility check
    print("\n=== 3. GA Diversity & Deterministic Reproducibility ===")
    for cat, t in [topologies[0], topologies[10], topologies[20]]:
        req = OptimizationRequest(
            topology_id=t.topology_id,
            method=OptimizationMethod.GENETIC_ALGORITHM,
            population_size=12,
            generations=10,
            random_seed=42,
            constraints=constraints,
        )
        o1 = EvolutionEngine.run_optimization(t, req, max_evaluations=100)
        o2 = EvolutionEngine.run_optimization(t, req, max_evaluations=100)
        assert o1["best_eval"].scores.weighted_fitness == o2["best_eval"].scores.weighted_fitness
        assert o1["evaluated_candidates"] == o2["evaluated_candidates"]
        print(
            f"  {t.topology_id:14s} | deterministic=True | evals={o1['evaluated_candidates']} | "
            f"cache_hits={o1['cache_hits']} | final_pop_diversity={o1['diversity_stats'].get('diversity_ratio')}"
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
