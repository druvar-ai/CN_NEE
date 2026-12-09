"""Phase 3 Generalized Multi-Topology, Checkpointed Benchmark & Paired Statistical Analysis.

Runs 30 distinct topologies (10 Campus, 10 Enterprise, 10 Data-Center) x 5 seeds x 3 algorithms = 450 runs.
Tracks exact best-so-far feasible fitness at evaluation checkpoints [10, 20, 40, 60, 80, 100].
Computes paired Wilcoxon signed-rank tests, paired t-tests, Cohen's d_z, rank-biserial r,
and Holm-Bonferroni multiple-comparison corrections.
"""

from __future__ import annotations

import csv
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Dict, List, Tuple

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
from app.schemas.simulation import RoutingStrategy  # noqa: E402
from app.services.evolution_engine import EvolutionEngine  # noqa: E402
from app.services.failure_engine import FailureEngine  # noqa: E402
from app.services.fitness_engine import FitnessEngine  # noqa: E402
from app.services.network_analyzer import NetworkAnalyzer  # noqa: E402
from scripts.topology_generators import generate_all_30_topologies  # noqa: E402

CHECKPOINTS = [10, 20, 40, 60, 80, 100]
EVAL_BUDGET = 100
SEEDS = [201, 202, 203, 204, 205]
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


def _normal_cdf_two_sided(z: float) -> float:
    return math.erfc(abs(z) / math.sqrt(2.0))


def wilcoxon_signed_rank(x: List[float], y: List[float]) -> Dict[str, float]:
    """Compute exact-tie-adjusted paired Wilcoxon signed-rank test + rank-biserial r."""
    diffs = [a - b for a, b in zip(x, y) if abs(a - b) > 1e-12]
    n = len(diffs)
    if n == 0:
        return {"n_nonzero": 0, "w_stat": 0.0, "z": 0.0, "p_value": 1.0, "rank_biserial_r": 0.0}

    abs_vals = sorted((abs(d), idx, d) for idx, d in enumerate(diffs))
    ranks = [0.0] * n
    tie_correction = 0.0
    i = 0
    while i < n:
        j = i
        while j + 1 < n and abs(abs_vals[j + 1][0] - abs_vals[i][0]) <= 1e-12:
            j += 1
        avg_rank = (i + 1 + j + 1) / 2.0
        t = j - i + 1
        if t > 1:
            tie_correction += t * (t * t - 1)
        for k in range(i, j + 1):
            ranks[k] = avg_rank
        i = j + 1

    w_plus = sum(ranks[k] for k in range(n) if abs_vals[k][2] > 0)
    w_minus = sum(ranks[k] for k in range(n) if abs_vals[k][2] < 0)
    total_rank_sum = n * (n + 1) / 2.0
    w_stat = min(w_plus, w_minus)

    mean_w = n * (n + 1) / 4.0
    var_w = (n * (n + 1) * (2 * n + 1) - tie_correction / 2.0) / 24.0
    if var_w <= 0:
        z = 0.0
        p = 1.0
    else:
        # Continuity correction toward mean
        diff_w = w_plus - mean_w
        corr = 0.5 if diff_w > 0 else (-0.5 if diff_w < 0 else 0.0)
        z = (diff_w - corr) / math.sqrt(var_w)
        p = min(1.0, max(0.0, _normal_cdf_two_sided(z)))

    r_rb = (w_plus - w_minus) / total_rank_sum if total_rank_sum > 0 else 0.0
    return {
        "n_nonzero": float(n),
        "w_stat": round(w_stat, 2),
        "z": round(z, 4),
        "p_value": p,
        "rank_biserial_r": round(r_rb, 4),
    }


def paired_t_stats(x: List[float], y: List[float]) -> Dict[str, float]:
    """Compute paired mean diff, 95% CI, Cohen's d_z, and normal/t-approx p-value."""
    diffs = [a - b for a, b in zip(x, y)]
    n = len(diffs)
    mean_d = statistics.mean(diffs)
    sd_d = statistics.stdev(diffs) if n > 1 else 0.0
    se_d = sd_d / math.sqrt(n) if n > 0 else 0.0
    # Use t_0.975 approximation via Cornish-Fisher / conservative df lookup
    t_crit = 2.0096 if n == 50 else (1.976 if n >= 140 else 2.045)
    ci_half = t_crit * se_d
    cohen_dz = mean_d / sd_d if sd_d > 1e-12 else 0.0
    t_stat = mean_d / se_d if se_d > 1e-12 else 0.0
    p_approx = min(1.0, max(0.0, _normal_cdf_two_sided(t_stat)))
    return {
        "mean_diff": round(mean_d, 4),
        "ci95_low": round(mean_d - ci_half, 4),
        "ci95_high": round(mean_d + ci_half, 4),
        "cohen_dz": round(cohen_dz, 4),
        "t_stat": round(t_stat, 4),
        "p_ttest": p_approx,
    }


def apply_holm_bonferroni(rows: List[dict], p_key: str = "p_wilcoxon") -> None:
    """Apply Holm-Bonferroni step-down and Bonferroni correction within a family."""
    m = len(rows)
    indexed = sorted(enumerate(rows), key=lambda x: x[1][p_key])
    prev_adj = 0.0
    for rank_idx, (orig_idx, r) in enumerate(indexed):
        raw_p = r[p_key]
        holm = min(1.0, max(prev_adj, (m - rank_idx) * raw_p))
        prev_adj = holm
        bonf = min(1.0, m * raw_p)
        rows[orig_idx][f"{p_key}_holm"] = float(f"{holm:.6g}")
        rows[orig_idx][f"{p_key}_bonferroni"] = float(f"{bonf:.6g}")
        rows[orig_idx]["significant_holm_0_05"] = holm < 0.05


def main() -> int:
    out_dir = ROOT / "experiments"
    out_dir.mkdir(parents=True, exist_ok=True)

    topologies = generate_all_30_topologies()
    manifest_rows: List[dict] = []

    for cat, topo in topologies:
        ana = NetworkAnalyzer.analyze(topo, include_heavy_metrics=False)
        fl = FailureEngine.build_systematic_single_link_scenarios(topo, MAX_FAILURE_SCENARIOS)
        ev0 = FitnessEngine.evaluate(topo, topo.total_cost(), 10.0, WEIGHTS, CONSTRAINTS, fl)
        ref_lat = ev0.simulation.average_end_to_end_latency_ms or 10.0
        ev = FitnessEngine.evaluate(topo, topo.total_cost(), ref_lat, WEIGHTS, CONSTRAINTS, fl)
        manifest_rows.append({
            "category": cat,
            "topology_id": topo.topology_id,
            "name": topo.name,
            "nodes": len(topo.nodes),
            "edges": len(topo.links),
            "edge_density": round(len(topo.links) / max(len(topo.nodes), 1), 3),
            "demands": len(topo.demands),
            "initial_cost": round(topo.total_cost(), 2),
            "articulation_points": len(ana.articulation_points),
            "bridge_links": len(ana.bridge_links),
            "initial_delivery_ratio": ev.simulation.delivery_ratio,
            "initial_feasible": ev.scores.feasible,
            "initial_fitness": ev.scores.weighted_fitness,
        })

    manifest_csv = out_dir / "phase3_topologies_manifest.csv"
    with manifest_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(manifest_rows[0].keys()))
        w.writeheader()
        w.writerows(manifest_rows)

    methods = [
        OptimizationMethod.GENETIC_ALGORITHM,
        OptimizationMethod.GREEDY,
        OptimizationMethod.RANDOM_SEARCH,
    ]

    final_rows: List[dict] = []
    checkpoint_rows: List[dict] = []

    print(f"Running Phase 3 Benchmark: {len(topologies)} topologies x {len(SEEDS)} seeds x {len(methods)} methods = {len(topologies)*len(SEEDS)*len(methods)} runs...")
    for t_idx, (cat, topo) in enumerate(topologies):
        for seed in SEEDS:
            for method in methods:
                req = OptimizationRequest(
                    topology_id=topo.topology_id,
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
                best_ev = out["best_eval"]
                init_ev = out["initial_eval"]
                sc = best_ev.scores
                div = out.get("diversity_stats", {})

                final_rows.append({
                    "category": cat,
                    "topology_id": topo.topology_id,
                    "nodes": len(topo.nodes),
                    "edges": len(topo.links),
                    "method": method.value,
                    "seed": seed,
                    "initial_fitness": init_ev.scores.weighted_fitness,
                    "final_fitness": sc.weighted_fitness,
                    "feasible": sc.feasible,
                    "best_feasible_fitness": sc.weighted_fitness if sc.feasible else 0.0,
                    "performance_score": sc.performance_score,
                    "resilience_score": sc.resilience_score,
                    "reliability_score": sc.reliability_score,
                    "bandwidth_efficiency_score": sc.bandwidth_efficiency_score,
                    "cost_efficiency_score": sc.cost_efficiency_score,
                    "total_cost": best_ev.total_cost,
                    "delivery_ratio": best_ev.simulation.delivery_ratio,
                    "worst_failure_delivery": best_ev.worst_case_delivery_ratio,
                    "evaluated_candidates": out["evaluated_candidates"],
                    "cache_hits": out["cache_hits"],
                    "ga_diversity_ratio": div.get("diversity_ratio", ""),
                    "runtime_seconds": out["runtime_seconds"],
                    "constraint_violations": "; ".join(sc.constraint_violations),
                })

                for cp in out["checkpoints"]:
                    checkpoint_rows.append({
                        "category": cat,
                        "topology_id": topo.topology_id,
                        "method": method.value,
                        "seed": seed,
                        "checkpoint_evals": cp["checkpoint"],
                        "actual_evaluations": cp["actual_evaluations"],
                        "feasible_found": cp["feasible_found"],
                        "best_feasible_fitness": cp["best_feasible_fitness"] if cp["best_feasible_fitness"] is not None else 0.0,
                        "best_overall_fitness": cp["best_overall_fitness"],
                        "elapsed_seconds": cp["elapsed_seconds"],
                        "performance_score": cp["performance_score"],
                        "resilience_score": cp["resilience_score"],
                        "bandwidth_efficiency_score": cp["bandwidth_efficiency_score"],
                        "cost_efficiency_score": cp["cost_efficiency_score"],
                        "constraint_violations": "; ".join(cp["constraint_violations"]),
                    })

        if (t_idx + 1) % 5 == 0:
            print(f"  Completed {t_idx + 1}/{len(topologies)} topologies ({len(final_rows)} runs so far)...")

    # Save raw CSVs
    final_csv = out_dir / "phase3_final_runs.csv"
    with final_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(final_rows[0].keys()))
        w.writeheader()
        w.writerows(final_rows)

    cp_csv = out_dir / "phase3_checkpoint_runs.csv"
    with cp_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(checkpoint_rows[0].keys()))
        w.writeheader()
        w.writerows(checkpoint_rows)

    # Summary by category and overall at final checkpoint (100 evals)
    summary_rows: List[dict] = []
    for cat in ["campus", "enterprise", "datacenter", "overall"]:
        subset = final_rows if cat == "overall" else [r for r in final_rows if r["category"] == cat]
        for method in methods:
            mrows = [r for r in subset if r["method"] == method.value]
            vals = [r["final_fitness"] for r in mrows]
            feas_vals = [r["best_feasible_fitness"] for r in mrows]
            n = len(vals)
            mean_v = statistics.mean(vals)
            sd_v = statistics.stdev(vals)
            t_crit = 2.0096 if n == 50 else 1.976
            ci = t_crit * sd_v / math.sqrt(n)
            feas_cnt = sum(1 for r in mrows if r["feasible"])
            summary_rows.append({
                "category": cat,
                "method": method.value,
                "runs": n,
                "feasible_runs": feas_cnt,
                "feasibility_rate": round(feas_cnt / n, 4),
                "mean_fitness": round(mean_v, 4),
                "median_fitness": round(statistics.median(vals), 4),
                "std_fitness": round(sd_v, 4),
                "ci95_low": round(mean_v - ci, 4),
                "ci95_high": round(mean_v + ci, 4),
                "best_fitness": round(max(vals), 4),
                "worst_fitness": round(min(vals), 4),
                "mean_feasible_fitness_zero_if_infeas": round(statistics.mean(feas_vals), 4),
                "mean_evals": round(statistics.mean(r["evaluated_candidates"] for r in mrows), 2),
                "mean_cache_hits": round(statistics.mean(r["cache_hits"] for r in mrows), 2),
                "mean_runtime_s": round(statistics.mean(r["runtime_seconds"] for r in mrows), 4),
                "mean_performance": round(statistics.mean(r["performance_score"] for r in mrows), 4),
                "mean_resilience": round(statistics.mean(r["resilience_score"] for r in mrows), 4),
                "mean_bw_eff": round(statistics.mean(r["bandwidth_efficiency_score"] for r in mrows), 4),
                "mean_cost_eff": round(statistics.mean(r["cost_efficiency_score"] for r in mrows), 4),
            })

    summary_csv = out_dir / "phase3_summary_by_category.csv"
    with summary_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
        w.writeheader()
        w.writerows(summary_rows)

    # Checkpoint summary (fitness vs evaluation checkpoints 10..100)
    cp_summary_rows: List[dict] = []
    for cat in ["campus", "enterprise", "datacenter", "overall"]:
        sub_cp = checkpoint_rows if cat == "overall" else [r for r in checkpoint_rows if r["category"] == cat]
        for method in methods:
            for cp_val in CHECKPOINTS:
                crows = [
                    r for r in sub_cp
                    if r["method"] == method.value and r["checkpoint_evals"] == cp_val
                ]
                fvals = [r["best_feasible_fitness"] for r in crows]
                ovals = [r["best_overall_fitness"] for r in crows]
                feas_rate = sum(1 for r in crows if r["feasible_found"]) / len(crows)
                cp_summary_rows.append({
                    "category": cat,
                    "method": method.value,
                    "checkpoint_evals": cp_val,
                    "mean_actual_evals": round(statistics.mean(r["actual_evaluations"] for r in crows), 2),
                    "feasibility_rate": round(feas_rate, 4),
                    "mean_best_feasible_fitness": round(statistics.mean(fvals), 4),
                    "median_best_feasible_fitness": round(statistics.median(fvals), 4),
                    "mean_best_overall_fitness": round(statistics.mean(ovals), 4),
                    "mean_elapsed_s": round(statistics.mean(r["elapsed_seconds"] for r in crows), 4),
                })

    cp_summary_csv = out_dir / "phase3_checkpoint_summary.csv"
    with cp_summary_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(cp_summary_rows[0].keys()))
        w.writeheader()
        w.writerows(cp_summary_rows)

    # Paired statistical tests per category + overall with Holm-Bonferroni correction
    pairs = [
        ("genetic_algorithm", "greedy"),
        ("genetic_algorithm", "random_search"),
        ("greedy", "random_search"),
    ]
    paired_rows: List[dict] = []
    lookup: Dict[Tuple[str, int, str], dict] = {
        (r["topology_id"], r["seed"], r["method"]): r for r in final_rows
    }

    for cat in ["campus", "enterprise", "datacenter", "overall"]:
        cat_keys = sorted({
            (r["topology_id"], r["seed"])
            for r in final_rows
            if cat == "overall" or r["category"] == cat
        })
        cat_paired: List[dict] = []
        for m_a, m_b in pairs:
            x = [lookup[(tid, sd, m_a)]["final_fitness"] for tid, sd in cat_keys]
            y = [lookup[(tid, sd, m_b)]["final_fitness"] for tid, sd in cat_keys]
            w_res = wilcoxon_signed_rank(x, y)
            t_res = paired_t_stats(x, y)
            wins_a = sum(1 for a, b in zip(x, y) if a > b + 1e-12)
            wins_b = sum(1 for a, b in zip(x, y) if b > a + 1e-12)
            ties = len(x) - wins_a - wins_b
            cat_paired.append({
                "category": cat,
                "method_a": m_a,
                "method_b": m_b,
                "pairs_n": len(x),
                "wins_a": wins_a,
                "wins_b": wins_b,
                "ties": ties,
                "mean_diff_a_minus_b": t_res["mean_diff"],
                "ci95_low": t_res["ci95_low"],
                "ci95_high": t_res["ci95_high"],
                "cohen_dz": t_res["cohen_dz"],
                "t_stat": t_res["t_stat"],
                "p_ttest": float(f"{t_res['p_ttest']:.6g}"),
                "wilcoxon_w": w_res["w_stat"],
                "wilcoxon_z": w_res["z"],
                "rank_biserial_r": w_res["rank_biserial_r"],
                "p_wilcoxon": float(f"{w_res['p_value']:.6g}"),
            })
        apply_holm_bonferroni(cat_paired, p_key="p_wilcoxon")
        paired_rows.extend(cat_paired)

    paired_csv = out_dir / "phase3_paired_stats.csv"
    with paired_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(paired_rows[0].keys()))
        w.writeheader()
        w.writerows(paired_rows)

    print("\n=== Phase 3 Summary (100-Eval Budget) ===")
    for r in summary_rows:
        print(
            f"  {r['category']:10s} | {r['method']:17s} | feas={r['feasible_runs']}/{r['runs']} "
            f"| mean={r['mean_fitness']:.4f} [{r['ci95_low']:.4f},{r['ci95_high']:.4f}] "
            f"med={r['median_fitness']:.4f} | evals={r['mean_evals']} time={r['mean_runtime_s']:.3f}s"
        )

    print("\n=== Paired Statistical Comparisons (Holm-Bonferroni corrected within each category) ===")
    for pr in paired_rows:
        print(
            f"  {pr['category']:10s} | {pr['method_a']:17s} vs {pr['method_b']:13s} | "
            f"Δ={pr['mean_diff_a_minus_b']:+.4f} d_z={pr['cohen_dz']:+.3f} r={pr['rank_biserial_r']:+.3f} "
            f"p_holm={pr['p_wilcoxon_holm']} sig={pr['significant_holm_0_05']}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
