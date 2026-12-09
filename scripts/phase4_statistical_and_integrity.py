"""Phase 4 Statistical Integrity & Benchmark Artifact Validator.

Preserves raw Phase 3 data and performs proper clustered inference:
1. Aggregates 5 seeds per topology instance (30 independent topology clusters).
2. Computes topology-level paired Wilcoxon signed-rank tests and paired t-tests
   with exact Student-t critical values and Holm-Bonferroni correction.
3. Computes 10,000-resample cluster bootstrap 95% confidence intervals by
   resampling complete topology clusters (with all 5 seeds intact).
4. Validates complete experimental integrity across all 450 runs & 2,700 checkpoints.
5. Writes reproducibility manifest (environment, versions, hashes, git revision).
"""

from __future__ import annotations

import csv
import hashlib
import importlib.metadata
import json
import math
import platform
import random
import statistics
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[1]
EXP_DIR = ROOT / "experiments"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from scripts.phase3_benchmark import (  # noqa: E402
    CHECKPOINTS,
    CONSTRAINTS,
    EVAL_BUDGET,
    MAX_FAILURE_SCENARIOS,
    SEEDS,
    WEIGHTS,
    apply_holm_bonferroni,
    wilcoxon_signed_rank,
)

# Exact two-tailed Student-t 97.5% quantile for df = 9 (10 topologies) and df = 29 (30 topologies)
T_CRIT_975 = {9: 2.2622, 29: 2.0452}
BOOTSTRAP_RESAMPLES = 10000
BOOTSTRAP_SEED = 20261209


def _read_csv(path: Path) -> List[dict]:
    with path.open("r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def _git_revision() -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode == 0:
            return res.stdout.strip()
    except Exception:
        pass
    return "uncommitted_or_no_git_head"


def validate_artifacts(
    manifest_rows: List[dict], final_rows: List[dict], cp_rows: List[dict]
) -> dict:
    """Strictly verify completeness and internal consistency of raw experimental outputs."""
    assert len(manifest_rows) == 30, f"Expected 30 topologies, got {len(manifest_rows)}"
    assert len(final_rows) == 450, f"Expected 450 runs, got {len(final_rows)}"
    assert len(cp_rows) == 2700, f"Expected 2700 checkpoint rows, got {len(cp_rows)}"

    methods = {"genetic_algorithm", "greedy", "random_search"}
    expected_seeds = {str(s) for s in SEEDS}
    topo_ids = {r["topology_id"] for r in manifest_rows}
    assert len(topo_ids) == 30

    # Check every topology has 5 seeds x 3 methods and identical initial_fitness across algorithms
    by_topo_seed: Dict[Tuple[str, str], List[dict]] = {}
    for row in final_rows:
        tid = row["topology_id"]
        sd = row["seed"]
        assert tid in topo_ids
        assert sd in expected_seeds
        assert row["method"] in methods
        # Check feasibility <-> violations consistency
        feas = row["feasible"] == "True"
        viol = row["constraint_violations"].strip()
        if feas:
            assert viol == "", f"Feasible run has violations: {row}"
        else:
            assert viol != "", f"Infeasible run missing violations: {row}"
        by_topo_seed.setdefault((tid, sd), []).append(row)

    assert len(by_topo_seed) == 150
    for (tid, sd), grp in by_topo_seed.items():
        assert {g["method"] for g in grp} == methods, f"Missing method for {(tid, sd)}"
        init_fits = {float(g["initial_fitness"]) for g in grp}
        assert len(init_fits) == 1, f"Initial fitness mismatch across algorithms at {(tid, sd)}: {init_fits}"

    # Check checkpoints completeness and monotonicity
    by_run_cp: Dict[Tuple[str, str, str], List[dict]] = {}
    for row in cp_rows:
        by_run_cp.setdefault((row["topology_id"], row["seed"], row["method"]), []).append(row)
    assert len(by_run_cp) == 450
    for key, cps in by_run_cp.items():
        cps_sorted = sorted(cps, key=lambda x: int(x["checkpoint_evals"]))
        assert [int(c["checkpoint_evals"]) for c in cps_sorted] == CHECKPOINTS, f"Bad checkpoints for {key}"
        feas_curve = [float(c["best_feasible_fitness"]) for c in cps_sorted]
        assert feas_curve == sorted(feas_curve), f"Non-monotonic best_feasible_fitness for {key}: {feas_curve}"

    return {
        "topologies": len(manifest_rows),
        "final_runs": len(final_rows),
        "checkpoint_rows": len(cp_rows),
        "topology_seed_pairs": len(by_topo_seed),
        "all_integrity_checks_passed": True,
    }


def cluster_bootstrap_ci(
    clusters: List[List[float]],
    n_resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
) -> Tuple[float, float]:
    """Resample complete topology clusters (all 5 seeds per topology) with replacement."""
    rng = random.Random(seed)
    k = len(clusters)
    means: List[float] = []
    for _ in range(n_resamples):
        sampled = [clusters[rng.randrange(k)] for _ in range(k)]
        # Equal weight per topology cluster (identical cluster size=5)
        cluster_means = [sum(c) / len(c) for c in sampled]
        means.append(sum(cluster_means) / k)
    means.sort()
    lo_idx = int(0.025 * (n_resamples - 1))
    hi_idx = int(0.975 * (n_resamples - 1))
    return round(means[lo_idx], 4), round(means[hi_idx], 4)


def main() -> int:
    manifest_rows = _read_csv(EXP_DIR / "phase3_topologies_manifest.csv")
    final_rows = _read_csv(EXP_DIR / "phase3_final_runs.csv")
    cp_rows = _read_csv(EXP_DIR / "phase3_checkpoint_runs.csv")

    integrity = validate_artifacts(manifest_rows, final_rows, cp_rows)
    print("Integrity checks passed:", integrity)

    # 1. Aggregate across seeds per (category, topology_id, method) -> 30 independent clusters/method
    clusters: Dict[Tuple[str, str], List[float]] = {}
    cluster_feas: Dict[Tuple[str, str], List[float]] = {}
    cluster_evals: Dict[Tuple[str, str], List[float]] = {}
    cluster_time: Dict[Tuple[str, str], List[float]] = {}
    topo_cat: Dict[str, str] = {r["topology_id"]: r["category"] for r in manifest_rows}

    for row in final_rows:
        key = (row["topology_id"], row["method"])
        clusters.setdefault(key, []).append(float(row["final_fitness"]))
        cluster_feas.setdefault(key, []).append(1.0 if row["feasible"] == "True" else 0.0)
        cluster_evals.setdefault(key, []).append(float(row["evaluated_candidates"]))
        cluster_time.setdefault(key, []).append(float(row["runtime_seconds"]))

    topo_agg_rows: List[dict] = []
    methods = ["genetic_algorithm", "greedy", "random_search"]
    for m_row in manifest_rows:
        tid = m_row["topology_id"]
        cat = m_row["category"]
        for method in methods:
            vals = clusters[(tid, method)]
            f_vals = cluster_feas[(tid, method)]
            topo_agg_rows.append({
                "category": cat,
                "topology_id": tid,
                "nodes": int(m_row["nodes"]),
                "edges": int(m_row["edges"]),
                "method": method,
                "seeds_count": len(vals),
                "mean_fitness": round(statistics.mean(vals), 4),
                "median_fitness": round(statistics.median(vals), 4),
                "std_across_seeds": round(statistics.stdev(vals), 4),
                "feasibility_rate": round(statistics.mean(f_vals), 4),
                "mean_evals": round(statistics.mean(cluster_evals[(tid, method)]), 2),
                "mean_runtime_s": round(statistics.mean(cluster_time[(tid, method)]), 4),
            })

    topo_agg_csv = EXP_DIR / "phase4_topology_level_aggregates.csv"
    with topo_agg_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(topo_agg_rows[0].keys()))
        w.writeheader()
        w.writerows(topo_agg_rows)

    # 2. Cluster-level summary with cluster bootstrap 95% CIs + Student-t CIs
    summary_rows: List[dict] = []
    for cat in ["campus", "enterprise", "datacenter", "overall"]:
        tids = sorted([tid for tid, c in topo_cat.items() if cat == "overall" or c == cat])
        n_clusters = len(tids)
        t_crit = T_CRIT_975[n_clusters - 1]
        for method in methods:
            topo_means = [statistics.mean(clusters[(tid, method)]) for tid in tids]
            seed_clusters = [clusters[(tid, method)] for tid in tids]
            feas_means = [statistics.mean(cluster_feas[(tid, method)]) for tid in tids]

            mean_m = statistics.mean(topo_means)
            sd_m = statistics.stdev(topo_means)
            ci_half = t_crit * sd_m / math.sqrt(n_clusters)
            b_lo, b_hi = cluster_bootstrap_ci(seed_clusters)

            summary_rows.append({
                "category": cat,
                "method": method,
                "topology_clusters": n_clusters,
                "total_runs": n_clusters * len(SEEDS),
                "cluster_mean_fitness": round(mean_m, 4),
                "cluster_median_fitness": round(statistics.median(topo_means), 4),
                "cluster_std_fitness": round(sd_m, 4),
                "t_ci95_low": round(mean_m - ci_half, 4),
                "t_ci95_high": round(mean_m + ci_half, 4),
                "cluster_boot_ci95_low": b_lo,
                "cluster_boot_ci95_high": b_hi,
                "cluster_feasibility_rate": round(statistics.mean(feas_means), 4),
            })

    summary_csv = EXP_DIR / "phase4_cluster_summary.csv"
    with summary_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
        w.writeheader()
        w.writerows(summary_rows)

    # 3. Topology-level paired comparisons (N=10 per category, N=30 overall) + cluster bootstrap diff CIs
    pairs = [
        ("genetic_algorithm", "greedy"),
        ("genetic_algorithm", "random_search"),
        ("greedy", "random_search"),
    ]
    paired_rows: List[dict] = []
    for cat in ["campus", "enterprise", "datacenter", "overall"]:
        tids = sorted([tid for tid, c in topo_cat.items() if cat == "overall" or c == cat])
        n_clusters = len(tids)
        t_crit = T_CRIT_975[n_clusters - 1]
        cat_rows: List[dict] = []

        for m_a, m_b in pairs:
            x = [statistics.mean(clusters[(tid, m_a)]) for tid in tids]
            y = [statistics.mean(clusters[(tid, m_b)]) for tid in tids]
            diffs = [a - b for a, b in zip(x, y)]
            diff_clusters = [
                [a - b for a, b in zip(clusters[(tid, m_a)], clusters[(tid, m_b)])]
                for tid in tids
            ]

            mean_d = statistics.mean(diffs)
            sd_d = statistics.stdev(diffs)
            se_d = sd_d / math.sqrt(n_clusters)
            ci_half = t_crit * se_d
            b_lo, b_hi = cluster_bootstrap_ci(diff_clusters)
            cohen_dz = mean_d / sd_d if sd_d > 1e-12 else 0.0
            t_stat = mean_d / se_d if se_d > 1e-12 else 0.0
            w_res = wilcoxon_signed_rank(x, y)

            wins_a = sum(1 for a, b in zip(x, y) if a > b + 1e-12)
            wins_b = sum(1 for a, b in zip(x, y) if b > a + 1e-12)

            cat_rows.append({
                "category": cat,
                "method_a": m_a,
                "method_b": m_b,
                "topology_pairs_n": n_clusters,
                "wins_a": wins_a,
                "wins_b": wins_b,
                "ties": n_clusters - wins_a - wins_b,
                "mean_diff_a_minus_b": round(mean_d, 4),
                "median_diff_a_minus_b": round(statistics.median(diffs), 4),
                "t_ci95_low": round(mean_d - ci_half, 4),
                "t_ci95_high": round(mean_d + ci_half, 4),
                "cluster_boot_ci95_low": b_lo,
                "cluster_boot_ci95_high": b_hi,
                "cohen_dz": round(cohen_dz, 4),
                "t_stat": round(t_stat, 4),
                "wilcoxon_w": w_res["w_stat"],
                "wilcoxon_z": w_res["z"],
                "rank_biserial_r": w_res["rank_biserial_r"],
                "p_wilcoxon": float(f"{w_res['p_value']:.6g}"),
            })
        apply_holm_bonferroni(cat_rows, p_key="p_wilcoxon")
        paired_rows.extend(cat_rows)

    paired_csv = EXP_DIR / "phase4_topology_paired_stats.csv"
    with paired_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(paired_rows[0].keys()))
        w.writeheader()
        w.writerows(paired_rows)

    # 4. Write Reproducibility Manifest
    pkg_versions = {}
    for pkg in ("fastapi", "networkx", "numpy", "pandas", "pydantic", "sqlalchemy"):
        try:
            pkg_versions[pkg] = importlib.metadata.version(pkg)
        except Exception:
            pkg_versions[pkg] = "unknown"

    manifest_json = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "git_revision": _git_revision(),
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "package_versions": pkg_versions,
        "benchmark_parameters": {
            "topologies_count": 30,
            "categories": {"campus": 10, "enterprise": 10, "datacenter": 10},
            "topology_generator_seeds": {"campus": "1000..1009", "enterprise": "2000..2009", "datacenter": "3000..3009"},
            "algorithm_seeds": SEEDS,
            "evaluation_budget": EVAL_BUDGET,
            "checkpoints": CHECKPOINTS,
            "max_failure_scenarios": MAX_FAILURE_SCENARIOS,
            "routing_strategy": "capacity_aware",
            "ga_config": {"population_size": 10, "generations": 25, "mutation_rate": 0.65, "crossover_rate": 0.25, "elite_count": 2, "tournament_size": 3},
            "weights": WEIGHTS.model_dump(),
            "constraints": CONSTRAINTS.model_dump(),
            "cluster_bootstrap_resamples": BOOTSTRAP_RESAMPLES,
            "cluster_bootstrap_seed": BOOTSTRAP_SEED,
        },
        "artifact_sha256": {
            "phase3_topologies_manifest.csv": _sha256(EXP_DIR / "phase3_topologies_manifest.csv"),
            "phase3_final_runs.csv": _sha256(EXP_DIR / "phase3_final_runs.csv"),
            "phase3_checkpoint_runs.csv": _sha256(EXP_DIR / "phase3_checkpoint_runs.csv"),
            "phase4_topology_level_aggregates.csv": _sha256(topo_agg_csv),
            "phase4_cluster_summary.csv": _sha256(summary_csv),
            "phase4_topology_paired_stats.csv": _sha256(paired_csv),
        },
        "integrity_verification": integrity,
    }
    (EXP_DIR / "phase4_experiment_manifest.json").write_text(
        json.dumps(manifest_json, indent=2), encoding="utf-8"
    )

    print("\n=== Phase 4 Topology-Level Cluster Summary ===")
    for r in summary_rows:
        print(
            f"  {r['category']:10s} | {r['method']:17s} | N_topo={r['topology_clusters']:2d} | "
            f"mean={r['cluster_mean_fitness']:.4f} boot_CI=[{r['cluster_boot_ci95_low']:.4f},{r['cluster_boot_ci95_high']:.4f}] | "
            f"feas={r['cluster_feasibility_rate']:.4f}"
        )

    print("\n=== Phase 4 Topology-Level Paired Inference (Holm-Bonferroni corrected) ===")
    for pr in paired_rows:
        print(
            f"  {pr['category']:10s} | {pr['method_a']:17s} vs {pr['method_b']:13s} | N_topo={pr['topology_pairs_n']:2d} | "
            f"wins={pr['wins_a']}/{pr['wins_b']} | Δ={pr['mean_diff_a_minus_b']:+.4f} "
            f"boot_CI=[{pr['cluster_boot_ci95_low']:+.4f},{pr['cluster_boot_ci95_high']:+.4f}] "
            f"d_z={pr['cohen_dz']:+.3f} r={pr['rank_biserial_r']:+.3f} p_holm={pr['p_wilcoxon_holm']} sig={pr['significant_holm_0_05']}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
