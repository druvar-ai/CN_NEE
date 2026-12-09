"""Fitness-Function Adversarial Testing and Topology Scalability Benchmark."""

from __future__ import annotations

import csv
import json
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
from app.schemas.topology import TopologyCreate  # noqa: E402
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


def load_campus() -> InMemoryTopology:
    raw = json.loads((ROOT / "data" / "campus_network.json").read_text(encoding="utf-8"))
    s = TopologyCreate.model_validate(raw)
    return InMemoryTopology(
        topology_id="campus",
        name=s.name,
        is_directed=s.is_directed,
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
            )
            for n in s.nodes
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
            for l in s.links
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
            for d in s.demands
        ],
    )


def run_adversarial_tests(out_dir: Path) -> None:
    base = load_campus()
    weights = ObjectiveWeights()
    constraints = OptimizationConstraints(budget_multiplier=1.6, min_delivery_ratio=0.90)
    failures = FailureEngine.build_systematic_single_link_scenarios(base, 12)
    base_cost = base.total_cost()

    # Reference baseline
    init_ev = FitnessEngine.evaluate(base, base_cost, 10.0, weights, constraints, failures)
    ref_lat = init_ev.simulation.average_end_to_end_latency_ms or 10.0
    baseline = FitnessEngine.evaluate(base, base_cost, ref_lat, weights, constraints, failures)

    def eval_case(name: str, cand: InMemoryTopology, custom_failures=None):
        f_list = custom_failures if custom_failures is not None else FailureEngine.build_systematic_single_link_scenarios(cand, 12)
        ev = FitnessEngine.evaluate(cand, base_cost, ref_lat, weights, constraints, f_list)
        return {
            "case": name,
            "feasible": ev.scores.feasible,
            "weighted_fitness": ev.scores.weighted_fitness,
            "delta_vs_baseline": round(ev.scores.weighted_fitness - baseline.scores.weighted_fitness, 4),
            "performance": ev.scores.performance_score,
            "resilience": ev.scores.resilience_score,
            "reliability": ev.scores.reliability_score,
            "bandwidth_eff": ev.scores.bandwidth_efficiency_score,
            "cost_eff": ev.scores.cost_efficiency_score,
            "total_cost": ev.total_cost,
            "delivery_ratio": ev.simulation.delivery_ratio,
            "violations": "; ".join(ev.scores.constraint_violations),
        }

    cases = [eval_case("0_baseline", base.clone())]

    # 1. Adding unused dummy link on a feasible base (upgrade L6 first so base delivers 100%, then compare adding an unused 80ms link)
    feasible_base = base.clone()
    feasible_base.links["L6"].bandwidth_mbps = 1500.0
    feasible_base.links["L6"].cost = 950.0
    fb_failures = FailureEngine.build_systematic_single_link_scenarios(feasible_base, 12)
    fb_eval = FitnessEngine.evaluate(feasible_base, base_cost, ref_lat, weights, constraints, fb_failures)
    cases.append({
        "case": "0b_feasible_base_for_dummy_test",
        "feasible": fb_eval.scores.feasible,
        "weighted_fitness": fb_eval.scores.weighted_fitness,
        "delta_vs_baseline": round(fb_eval.scores.weighted_fitness - baseline.scores.weighted_fitness, 4),
        "performance": fb_eval.scores.performance_score,
        "resilience": fb_eval.scores.resilience_score,
        "reliability": fb_eval.scores.reliability_score,
        "bandwidth_eff": fb_eval.scores.bandwidth_efficiency_score,
        "cost_eff": fb_eval.scores.cost_efficiency_score,
        "total_cost": fb_eval.total_cost,
        "delivery_ratio": fb_eval.simulation.delivery_ratio,
        "violations": "; ".join(fb_eval.scores.constraint_violations),
    })

    c1 = feasible_base.clone()
    c1.links["L_DUMMY"] = InMemoryLink("L_DUMMY", "GW1", "SRV1", bandwidth_mbps=100, latency_ms=80.0, cost=800, reliability=0.999)
    c1_eval = FitnessEngine.evaluate(c1, base_cost, ref_lat, weights, constraints, fb_failures)
    cases.append({
        "case": "1_add_unused_dummy_link_vs_0b",
        "feasible": c1_eval.scores.feasible,
        "weighted_fitness": c1_eval.scores.weighted_fitness,
        "delta_vs_baseline": round(c1_eval.scores.weighted_fitness - fb_eval.scores.weighted_fitness, 4),
        "performance": c1_eval.scores.performance_score,
        "resilience": c1_eval.scores.resilience_score,
        "reliability": c1_eval.scores.reliability_score,
        "bandwidth_eff": c1_eval.scores.bandwidth_efficiency_score,
        "cost_eff": c1_eval.scores.cost_efficiency_score,
        "total_cost": c1_eval.total_cost,
        "delivery_ratio": c1_eval.simulation.delivery_ratio,
        "violations": "; ".join(c1_eval.scores.constraint_violations),
    })

    # 2. Adding useful redundant link (SW3-SRV2 eliminates SW3 and SRV2 bridges)
    c2 = base.clone()
    c2.links["L_REDUNDANT"] = InMemoryLink("L_REDUNDANT", "SW3", "SRV2", bandwidth_mbps=1000, latency_ms=3.0, cost=720, reliability=0.999)
    cases.append(eval_case("2_add_useful_redundant_link", c2))

    # 3. Increasing bandwidth on congested link (L6 R2-SW3 is congested at 500M -> 2500M)
    c3 = base.clone()
    c3.links["L6"].bandwidth_mbps = 2500.0
    c3.links["L6"].cost = 1500.0
    cases.append(eval_case("3_upgrade_congested_link_L6", c3))

    # 4. Increasing bandwidth on uncongested link (L1 GW1-R1 1000M -> 10000M)
    c4 = base.clone()
    c4.links["L1"].bandwidth_mbps = 10000.0
    c4.links["L1"].cost = 5600.0
    cases.append(eval_case("4_upgrade_uncongested_link_L1", c4))

    # 5. Removing expensive redundant link (L5 R2-SW2 when SW2 also connects to R1, lowering cost)
    c5 = base.clone()
    del c5.links["L5"]
    cases.append(eval_case("5_remove_redundant_link_L5", c5))

    # 6. Removing critical bridge link (L6 R2-SW3 -> disconnects SW3)
    c6 = base.clone()
    del c6.links["L6"]
    cases.append(eval_case("6_remove_critical_bridge_L6", c6))

    # 7. Disconnecting network components (remove L1 GW1-R1 and L6)
    c7 = base.clone()
    del c7.links["L1"]
    del c7.links["L6"]
    cases.append(eval_case("7_disconnect_components", c7))

    # 8. Increasing topology cost beyond budget (max_budget = 1.6 * 19930 = 31888)
    c8 = base.clone()
    c8.links["L_OVERBUDGET"] = InMemoryLink("L_OVERBUDGET", "SW3", "SRV2", bandwidth_mbps=10000, latency_ms=2.0, cost=15000, reliability=0.999)
    cases.append(eval_case("8_cost_beyond_budget", c8))

    # 9. Increasing traffic demand (2.5x surge exceeding capacity)
    c9 = base.clone()
    for d in c9.demands:
        d.bandwidth_mbps *= 2.5
    cases.append(eval_case("9_traffic_demand_surge_2.5x", c9))

    # 10. Multiple simultaneous failures (R2 and L3 failed)
    c10 = base.clone()
    c10.nodes["R2"].status = "failed"
    c10.links["L3"].status = "failed"
    cases.append(eval_case("10_multi_simultaneous_failures", c10))

    csv_path = out_dir / "adversarial_fitness_results.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(cases[0].keys()))
        writer.writeheader()
        writer.writerows(cases)

    print("\n=== Adversarial Fitness Test Results ===")
    for row in cases:
        print(
            f"  {row['case']:32s} | feas={str(row['feasible']):5s} | "
            f"fit={row['weighted_fitness']:.4f} (Δ={row['delta_vs_baseline']:+.4f}) | "
            f"perf={row['performance']:.3f} res={row['resilience']:.3f} rel={row['reliability']:.3f} "
            f"bw={row['bandwidth_eff']:.3f} cost={row['cost_eff']:.3f}"
        )


def build_synthetic_graph(n_nodes: int, seed: int = 42) -> InMemoryTopology:
    rng = random.Random(seed)
    g = nx.connected_watts_strogatz_graph(n_nodes, k=4, p=0.25, seed=seed)
    nodes = {}
    for i in range(n_nodes):
        nid = f"N{i}"
        dtype = "Gateway" if i == 0 else ("Router" if i < n_nodes // 3 else ("Switch" if i < 2 * n_nodes // 3 else "Server"))
        nodes[nid] = InMemoryNode(
            node_id=nid,
            name=f"Node {i}",
            device_type=dtype,
            processing_capacity_mbps=20000.0,
            cost=1500.0,
            x=float((i % 10) * 100),
            y=float((i // 10) * 100),
        )
    links = {}
    for idx, (u, v) in enumerate(g.edges()):
        lid = f"L{idx}"
        links[lid] = InMemoryLink(
            link_id=lid,
            source=f"N{u}",
            target=f"N{v}",
            bandwidth_mbps=float(rng.choice([500, 1000, 2500])),
            latency_ms=round(rng.uniform(1.0, 6.0), 2),
            cost=700.0,
            reliability=0.998,
        )
    demands = []
    num_demands = max(4, n_nodes // 3)
    for j in range(num_demands):
        s_idx = rng.randrange(n_nodes)
        t_idx = (s_idx + rng.randint(1, n_nodes - 1)) % n_nodes
        demands.append(
            InMemoryDemand(
                demand_id=f"D{j}",
                source=f"N{s_idx}",
                destination=f"N{t_idx}",
                bandwidth_mbps=float(rng.choice([150, 250, 400])),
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


def run_scalability_tests(out_dir: Path) -> None:
    sizes = [8, 16, 24, 36, 50, 75]
    rows = []
    print("\n=== Scalability Benchmark Results ===")
    for n in sizes:
        topo = build_synthetic_graph(n, seed=42)

        t0 = time.perf_counter()
        NetworkAnalyzer.analyze(topo, include_heavy_metrics=True)
        analysis_ms = (time.perf_counter() - t0) * 1000.0

        t1 = time.perf_counter()
        SimulationEngine.run(topo, SimulationRequest(routing_strategy=RoutingStrategy.CAPACITY_AWARE))
        sim_ms = (time.perf_counter() - t1) * 1000.0

        req = OptimizationRequest(
            topology_id=topo.topology_id,
            method=OptimizationMethod.GENETIC_ALGORITHM,
            population_size=10,
            generations=5,
            random_seed=42,
            max_failure_scenarios=10,
        )
        t2 = time.perf_counter()
        out = EvolutionEngine.run_optimization(topo, req)
        opt_s = time.perf_counter() - t2

        # Measure peak traced memory cleanly on an isolated single fitness evaluation
        tracemalloc.start()
        fl = FailureEngine.build_systematic_single_link_scenarios(topo, 10)
        FitnessEngine.evaluate(topo, topo.total_cost(), 10.0, ObjectiveWeights(), OptimizationConstraints(), fl)
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        row = {
            "nodes": len(topo.nodes),
            "edges": len(topo.links),
            "demands": len(topo.demands),
            "analysis_ms": round(analysis_ms, 2),
            "simulation_ms": round(sim_ms, 2),
            "ga_evaluated_candidates": out["evaluated_candidates"],
            "ga_runtime_s": round(opt_s, 3),
            "ms_per_eval": round((opt_s * 1000.0) / max(out["evaluated_candidates"], 1), 2),
            "peak_memory_mb": round(peak_bytes / (1024 * 1024), 2),
        }
        rows.append(row)
        print(
            f"  N={row['nodes']:2d} E={row['edges']:3d} D={row['demands']:2d} | "
            f"analysis={row['analysis_ms']:6.1f}ms sim={row['simulation_ms']:5.1f}ms | "
            f"GA({row['ga_evaluated_candidates']} evals)={row['ga_runtime_s']:.3f}s "
            f"({row['ms_per_eval']:.1f}ms/eval) | peak_mem={row['peak_memory_mb']:.2f} MB"
        )

    csv_path = out_dir / "scalability_results.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    out_dir = ROOT / "experiments"
    out_dir.mkdir(parents=True, exist_ok=True)
    run_adversarial_tests(out_dir)
    run_scalability_tests(out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
