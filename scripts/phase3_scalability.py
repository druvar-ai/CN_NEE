"""Phase 3 Scalability Benchmark across 100, 150, 200, and 300 node topologies."""

from __future__ import annotations

import csv
import random
import sys
import time
import tracemalloc
from pathlib import Path
import networkx as nx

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
from app.schemas.simulation import RoutingStrategy, SimulationRequest  # noqa: E402
from app.services.evolution_engine import EvolutionEngine  # noqa: E402
from app.services.failure_engine import FailureEngine  # noqa: E402
from app.services.fitness_engine import FitnessEngine  # noqa: E402
from app.services.network_analyzer import NetworkAnalyzer  # noqa: E402
from app.services.simulation_engine import SimulationEngine  # noqa: E402
from app.services.topology_manager import (  # noqa: E402
    InMemoryDemand,
    InMemoryLink,
    InMemoryNode,
    InMemoryTopology,
)

SIZES = [24, 50, 100, 150, 200, 300]
POP_SIZE = 8
GENERATIONS = 5
MAX_FAILURE_SCENARIOS = 8


def build_scaled_topology(n_nodes: int, seed: int = 42) -> InMemoryTopology:
    rng = random.Random(seed + n_nodes)
    g = nx.connected_watts_strogatz_graph(n_nodes, k=4, p=0.25, seed=seed)
    nodes = {}
    for i in range(n_nodes):
        nid = f"N{i}"
        dtype = (
            "Gateway"
            if i == 0
            else ("Router" if i < n_nodes // 3 else ("Switch" if i < 2 * n_nodes // 3 else "Server"))
        )
        nodes[nid] = InMemoryNode(
            node_id=nid,
            name=f"Node {i}",
            device_type=dtype,
            processing_capacity_mbps=40000.0,
            cost=1500.0,
            x=float((i % 20) * 100),
            y=float((i // 20) * 100),
        )

    links = {}
    for idx, (u, v) in enumerate(g.edges()):
        lid = f"L{idx}"
        links[lid] = InMemoryLink(
            link_id=lid,
            source=f"N{u}",
            target=f"N{v}",
            bandwidth_mbps=float(rng.choice([1000, 2500, 5000])),
            latency_ms=round(rng.uniform(1.0, 5.0), 2),
            cost=900.0,
            reliability=0.998,
        )

    demands = []
    num_demands = max(6, n_nodes // 5)
    for j in range(num_demands):
        s_idx = (j * 5) % n_nodes
        t_idx = (s_idx + max(2, n_nodes // 3)) % n_nodes
        demands.append(
            InMemoryDemand(
                demand_id=f"D{j}",
                source=f"N{s_idx}",
                destination=f"N{t_idx}",
                bandwidth_mbps=float(rng.choice([200, 350, 500])),
                priority=rng.choice(["high", "medium", "low"]),
            )
        )

    return InMemoryTopology(
        topology_id=f"scale_{n_nodes}",
        name=f"Scale-{n_nodes}",
        is_directed=False,
        nodes=nodes,
        links=links,
        demands=demands,
    )


def main() -> int:
    out_dir = ROOT / "experiments"
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []

    print(
        f"Running Phase 3 Scalability Benchmark (sizes={SIZES}, pop={POP_SIZE}, gens={GENERATIONS}, failures={MAX_FAILURE_SCENARIOS})..."
    )
    for n in SIZES:
        topo = build_scaled_topology(n, seed=42)

        t0 = time.perf_counter()
        NetworkAnalyzer.analyze(topo, include_heavy_metrics=True)
        analysis_ms = (time.perf_counter() - t0) * 1000.0

        t1 = time.perf_counter()
        SimulationEngine.run(topo, SimulationRequest(routing_strategy=RoutingStrategy.CAPACITY_AWARE))
        sim_ms = (time.perf_counter() - t1) * 1000.0

        tracemalloc.start()
        t_fit0 = time.perf_counter()
        fl = FailureEngine.build_systematic_single_link_scenarios(topo, MAX_FAILURE_SCENARIOS)
        FitnessEngine.evaluate(
            topo,
            topo.total_cost(),
            10.0,
            ObjectiveWeights(),
            OptimizationConstraints(budget_multiplier=1.6, min_delivery_ratio=0.8),
            fl,
        )
        fitness_eval_ms = (time.perf_counter() - t_fit0) * 1000.0
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        req = OptimizationRequest(
            topology_id=topo.topology_id,
            method=OptimizationMethod.GENETIC_ALGORITHM,
            population_size=POP_SIZE,
            generations=GENERATIONS,
            random_seed=42,
            max_failure_scenarios=MAX_FAILURE_SCENARIOS,
            constraints=OptimizationConstraints(budget_multiplier=1.6, min_delivery_ratio=0.8),
        )
        t2 = time.perf_counter()
        out = EvolutionEngine.run_optimization(topo, req)
        opt_s = time.perf_counter() - t2

        row = {
            "nodes": len(topo.nodes),
            "edges": len(topo.links),
            "demands": len(topo.demands),
            "analysis_ms": round(analysis_ms, 2),
            "simulation_ms": round(sim_ms, 2),
            "fitness_eval_ms": round(fitness_eval_ms, 2),
            "evaluated_candidates": out["evaluated_candidates"],
            "ga_runtime_s": round(opt_s, 3),
            "ms_per_eval_amortized": round((opt_s * 1000.0) / max(out["evaluated_candidates"], 1), 2),
            "single_eval_peak_memory_mb": round(peak_bytes / (1024 * 1024), 2),
        }
        rows.append(row)
        print(
            f"  N={row['nodes']:3d} E={row['edges']:3d} D={row['demands']:2d} | "
            f"analysis={row['analysis_ms']:7.1f}ms sim={row['simulation_ms']:6.1f}ms "
            f"fit_eval={row['fitness_eval_ms']:6.1f}ms | GA({row['evaluated_candidates']} evals)={row['ga_runtime_s']:.3f}s | "
            f"peak_mem={row['single_eval_peak_memory_mb']:.2f} MB"
        )

    csv_path = out_dir / "phase3_scalability_results.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"Saved scalability results to {csv_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
