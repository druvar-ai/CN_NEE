"""Reproducible 30-seed Scientific Benchmark Suite for NEE.

Compares Genetic Algorithm, Greedy Optimization, and Random Search across
Campus, Enterprise, and Data-Center synthetic topologies with identical
constraints, failure suites, objective weights, and equal evaluation budgets.
Outputs raw per-seed CSV, summary statistics CSV (with 95% CI), and config JSON.
"""

from __future__ import annotations

import csv
import json
import math
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.schemas.optimization import (  # noqa: E402
    ObjectiveWeights,
    OptimizationConstraints,
    OptimizationMethod,
    OptimizationRequest,
)
from app.schemas.simulation import RoutingStrategy  # noqa: E402
from app.schemas.topology import TopologyCreate  # noqa: E402
from app.services.evolution_engine import EvolutionEngine  # noqa: E402
from app.services.topology_manager import (  # noqa: E402
    InMemoryDemand,
    InMemoryLink,
    InMemoryNode,
    InMemoryTopology,
)

SEEDS = list(range(100, 130))  # 30 independent random seeds
POP_SIZE = 10
GENERATIONS = 10
EVAL_BUDGET = POP_SIZE * GENERATIONS  # 100 evaluations per run
MAX_FAILURE_SCENARIOS = 12

WEIGHTS = ObjectiveWeights(
    performance=0.25,
    resilience=0.25,
    reliability=0.20,
    bandwidth_efficiency=0.15,
    cost_efficiency=0.15,
)

CONSTRAINTS = OptimizationConstraints(
    budget_multiplier=1.6,
    min_link_bandwidth_mbps=100.0,
    min_delivery_ratio=0.90,
    require_full_connectivity=True,
    require_two_edge_connected=False,
)

TOPOLOGY_FILES = [
    ("campus", ROOT / "data" / "campus_network.json"),
    ("enterprise", ROOT / "data" / "enterprise_office.json"),
    ("datacenter", ROOT / "data" / "datacenter_fabric.json"),
]


def load_in_memory(topo_key: str, path: Path) -> InMemoryTopology:
    raw = json.loads(path.read_text(encoding="utf-8"))
    schema = TopologyCreate.model_validate(raw)
    return InMemoryTopology(
        topology_id=topo_key,
        name=schema.name,
        is_directed=schema.is_directed,
        nodes={
            n.node_id: InMemoryNode(
                node_id=n.node_id,
                name=n.name,
                device_type=n.device_type.value,
                processing_capacity_mbps=n.processing_capacity_mbps,
                status=n.status.value,
                location=n.location,
                cost=n.cost,
                x=n.x,
                y=n.y,
                metadata_json=n.metadata_json,
            )
            for n in schema.nodes
        },
        links={
            l.link_id: InMemoryLink(
                link_id=l.link_id,
                source=l.source,
                target=l.target,
                bandwidth_mbps=l.bandwidth_mbps,
                latency_ms=l.latency_ms,
                cost=l.cost,
                reliability=l.reliability,
                status=l.status.value,
            )
            for l in schema.links
        },
        demands=[
            InMemoryDemand(
                demand_id=d.demand_id,
                source=d.source,
                destination=d.destination,
                bandwidth_mbps=d.bandwidth_mbps,
                priority=d.priority.value,
                packet_size_bytes=d.packet_size_bytes,
                volume_gb=d.volume_gb,
            )
            for d in schema.demands
        ],
    )


def main() -> int:
    out_dir = ROOT / "experiments"
    out_dir.mkdir(parents=True, exist_ok=True)

    config_snapshot = {
        "seeds": SEEDS,
        "num_seeds": len(SEEDS),
        "population_size": POP_SIZE,
        "generations": GENERATIONS,
        "evaluation_budget": EVAL_BUDGET,
        "max_failure_scenarios": MAX_FAILURE_SCENARIOS,
        "routing_strategy": RoutingStrategy.CAPACITY_AWARE.value,
        "weights": WEIGHTS.model_dump(),
        "constraints": CONSTRAINTS.model_dump(),
        "topologies": [str(p.relative_to(ROOT)) for _, p in TOPOLOGY_FILES],
        "methods": [
            OptimizationMethod.GENETIC_ALGORITHM.value,
            OptimizationMethod.GREEDY.value,
            OptimizationMethod.RANDOM_SEARCH.value,
        ],
    }
    (out_dir / "benchmark_config.json").write_text(
        json.dumps(config_snapshot, indent=2), encoding="utf-8"
    )

    raw_rows: list[dict] = []
    summary_rows: list[dict] = []

    methods = [
        OptimizationMethod.GENETIC_ALGORITHM,
        OptimizationMethod.GREEDY,
        OptimizationMethod.RANDOM_SEARCH,
    ]

    for topo_key, path in TOPOLOGY_FILES:
        topo = load_in_memory(topo_key, path)
        print(f"\n=== Benchmarking Topology: {topo.name} ({len(topo.nodes)}N / {len(topo.links)}L) ===")

        for method in methods:
            method_runs: list[dict] = []
            for seed in SEEDS:
                req = OptimizationRequest(
                    topology_id=topo_key,
                    method=method,
                    population_size=POP_SIZE,
                    generations=GENERATIONS,
                    random_seed=seed,
                    routing_strategy=RoutingStrategy.CAPACITY_AWARE,
                    weights=WEIGHTS,
                    constraints=CONSTRAINTS,
                    max_failure_scenarios=MAX_FAILURE_SCENARIOS,
                )
                out = EvolutionEngine.run_optimization(topo, req)
                init_ev = out["initial_eval"]
                best_ev = out["best_eval"]
                sc = best_ev.scores

                row = {
                    "topology": topo_key,
                    "topology_name": topo.name,
                    "nodes": len(topo.nodes),
                    "links_initial": len(topo.links),
                    "links_final": len(best_ev.topology.links),
                    "method": method.value,
                    "seed": seed,
                    "initial_fitness": init_ev.scores.weighted_fitness,
                    "initial_feasible": init_ev.scores.feasible,
                    "final_fitness": sc.weighted_fitness,
                    "feasible": sc.feasible,
                    "constraint_violations_count": len(sc.constraint_violations),
                    "constraint_violations": "; ".join(sc.constraint_violations),
                    "performance_score": sc.performance_score,
                    "resilience_score": sc.resilience_score,
                    "reliability_score": sc.reliability_score,
                    "bandwidth_efficiency_score": sc.bandwidth_efficiency_score,
                    "cost_efficiency_score": sc.cost_efficiency_score,
                    "initial_cost": init_ev.total_cost,
                    "final_cost": best_ev.total_cost,
                    "avg_e2e_latency_ms": best_ev.simulation.average_end_to_end_latency_ms or 0.0,
                    "delivery_ratio": best_ev.simulation.delivery_ratio,
                    "worst_failure_delivery": best_ev.worst_case_delivery_ratio,
                    "evaluated_candidates": out["evaluated_candidates"],
                    "runtime_seconds": out["runtime_seconds"],
                }
                raw_rows.append(row)
                method_runs.append(row)

            fitness_vals = [r["final_fitness"] for r in method_runs]
            runtimes = [r["runtime_seconds"] for r in method_runs]
            evals = [r["evaluated_candidates"] for r in method_runs]
            feasible_cnt = sum(1 for r in method_runs if r["feasible"])
            n = len(fitness_vals)
            mean_f = statistics.mean(fitness_vals)
            std_f = statistics.stdev(fitness_vals) if n > 1 else 0.0
            ci95 = 1.96 * std_f / math.sqrt(n) if n > 0 else 0.0

            summary = {
                "topology": topo_key,
                "method": method.value,
                "runs": n,
                "feasible_runs": feasible_cnt,
                "feasibility_rate": round(feasible_cnt / n, 4),
                "initial_fitness": method_runs[0]["initial_fitness"],
                "best_fitness": round(max(fitness_vals), 4),
                "median_fitness": round(statistics.median(fitness_vals), 4),
                "mean_fitness": round(mean_f, 4),
                "std_fitness": round(std_f, 4),
                "ci95_low": round(mean_f - ci95, 4),
                "ci95_high": round(mean_f + ci95, 4),
                "worst_fitness": round(min(fitness_vals), 4),
                "mean_performance": round(statistics.mean(r["performance_score"] for r in method_runs), 4),
                "mean_resilience": round(statistics.mean(r["resilience_score"] for r in method_runs), 4),
                "mean_bandwidth_eff": round(
                    statistics.mean(r["bandwidth_efficiency_score"] for r in method_runs), 4
                ),
                "mean_cost_eff": round(statistics.mean(r["cost_efficiency_score"] for r in method_runs), 4),
                "mean_final_cost": round(statistics.mean(r["final_cost"] for r in method_runs), 2),
                "mean_evals": round(statistics.mean(evals), 1),
                "mean_runtime_s": round(statistics.mean(runtimes), 3),
                "total_runtime_s": round(sum(runtimes), 2),
            }
            summary_rows.append(summary)
            print(
                f"  {method.value:18s} | feas={feasible_cnt}/{n} | "
                f"best={summary['best_fitness']:.4f} med={summary['median_fitness']:.4f} "
                f"mean={summary['mean_fitness']:.4f}±{ci95:.4f} std={std_f:.4f} worst={summary['worst_fitness']:.4f} | "
                f"evals={summary['mean_evals']} time={summary['mean_runtime_s']:.3f}s"
            )

    raw_csv = out_dir / "benchmark_raw_runs.csv"
    with raw_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(raw_rows[0].keys()))
        writer.writeheader()
        writer.writerows(raw_rows)

    summary_csv = out_dir / "benchmark_summary.csv"
    with summary_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
        writer.writeheader()
        writer.writerows(summary_rows)

    print(f"\nSaved raw runs to {raw_csv}")
    print(f"Saved summary to {summary_csv}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
