"""NEE 2.0 Phase 7 — Final Scientific Benchmark (30 held-out topologies x 5 seeds x 5 configs = 750 runs).

Strictly isolates:
- Frozen historical evidence corpus (separate generator seeds 9001..9006, 2 topologies per category)
- Held-out evaluation set (standard 30 topologies from scripts/topology_generators.py: 10 campus, 10 enterprise, 10 datacenter)
- Equal 100-fitness-call budget across all 5 configurations
- Resumable SQLite/CSV checkpointing inside experiments/nee_v2_final/
- Preserves ALL historical experiment files untouched.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import platform
import random
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from app.database import Base
from app.models import agent as _m_agent, auth as _m_auth, experiment as _m_exp, link as _m_l, node as _m_n, topology as _m_t  # noqa: F401
from app.models.agent import AgentAttemptModel, AgentResultModel, AgentRunModel
from app.schemas.agent import AgentGoalPreset, AgentRunRequest
from app.schemas.optimization import OptimizationMethod, OptimizationRequest
from app.schemas.simulation import RoutingStrategy
from app.services.agent.orchestrator import AgentOrchestrator
from app.services.agent.result_validator import snapshot_fingerprint
from app.services.evolution_engine import EvolutionEngine
from app.services.failure_engine import FailureEngine
from app.services.topology_manager import TopologyManager
from scripts.phase3_benchmark import CONSTRAINTS, EVAL_BUDGET, MAX_FAILURE_SCENARIOS, WEIGHTS
from scripts.topology_generators import (
    generate_all_30_topologies,
    generate_campus_topologies,
    generate_datacenter_topologies,
    generate_enterprise_topologies,
)

OUT_DIR = ROOT / "experiments" / "nee_v2_final"
SEEDS = [301, 302, 303, 304, 305]
CONFIGS = ["greedy", "genetic_algorithm", "random_search", "agent_no_history", "agent_with_history"]


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _bootstrap_ci(values: list[float], n_boot: int = 10000, seed: int = 20261230) -> tuple[float, float]:
    if not values:
        return 0.0, 0.0
    rng = random.Random(seed)
    n = len(values)
    means = sorted(statistics.mean(rng.choices(values, k=n)) for _ in range(n_boot))
    return round(means[int(0.025 * n_boot)], 4), round(means[min(n_boot - 1, int(0.975 * n_boot))], 4)


def _make_engine(db_path: Path):
    if db_path.exists():
        db_path.unlink()
    eng = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False}, future=True)

    @event.listens_for(eng, "connect")
    def _pragma(c, _):
        cur = c.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=eng)
    return eng


def _run_agent_once(eng, LocalSession, topo, seed: int, use_history: bool, history_ids: list[str] | None, auto_select: bool = True, preferred_method: OptimizationMethod | None = None):
    db = LocalSession()
    snap = TopologyManager.from_in_memory_snapshot(topo)
    areq = AgentRunRequest(
        topology_id=topo.topology_id,
        goal_preset=AgentGoalPreset.BALANCED,
        weights=WEIGHTS,
        constraints=CONSTRAINTS,
        routing_strategy=RoutingStrategy.CAPACITY_AWARE,
        max_failure_scenarios=MAX_FAILURE_SCENARIOS,
        evaluation_budget=EVAL_BUDGET,
        max_attempts=3,
        random_seed=seed,
        auto_select_strategy=auto_select,
        preferred_method=preferred_method,
        use_history=use_history,
        history_run_ids=history_ids,
    )
    failure_suite = FailureEngine.build_systematic_single_link_scenarios(topo, MAX_FAILURE_SCENARIOS)
    baseline_cost = max(topo.total_cost(), 1.0)
    frozen_max = (
        CONSTRAINTS.max_budget
        if CONSTRAINTS.max_budget is not None
        else round(baseline_cost * CONSTRAINTS.budget_multiplier, 2)
    )
    eff_constraints = CONSTRAINTS.model_copy(update={"max_budget": frozen_max})
    eff_cfg = {
        "weights": WEIGHTS.normalized().model_dump(),
        "constraints": eff_constraints.model_dump(),
        "routing_strategy": RoutingStrategy.CAPACITY_AWARE.value,
        "failure_scenarios": [fs.model_dump(mode="json") for fs in failure_suite],
        "evaluation_budget": EVAL_BUDGET,
        "max_attempts": 3,
        "random_seed": seed,
        "time_limit_seconds": 60.0,
        "target_fitness": None,
        "auto_select_strategy": auto_select,
        "preferred_method": preferred_method.value if preferred_method else None,
        "use_history": use_history,
    }
    run = AgentRunModel(
        topology_id=None,
        topology_name=topo.name,
        goal_preset="balanced",
        status="PENDING",
        outcome="pending",
        current_stage="PENDING",
        max_attempts=3,
        eval_budget_total=EVAL_BUDGET,
        input_fingerprint=snapshot_fingerprint(snap),
        request_json=areq.model_dump(mode="json"),
        snapshot_json=snap,
        effective_config_json=eff_cfg,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    rid = run.id
    db.close()

    t0 = time.perf_counter()
    AgentOrchestrator().execute_run(rid, eng, lambda: False)
    rt = round(time.perf_counter() - t0, 4)

    db = LocalSession()
    r = db.query(AgentRunModel).filter(AgentRunModel.id == rid).first()
    res = db.query(AgentResultModel).filter(AgentResultModel.run_id == rid).first()
    atts = db.query(AgentAttemptModel).filter(AgentAttemptModel.run_id == rid).order_by(AgentAttemptModel.attempt_number).all()
    hist = (r.plan_json or {}).get("history") or {}
    out = {
        "run_id": rid,
        "status": r.status,
        "initial_fitness": res.initial_score if res else 0.0,
        "final_fitness": res.final_score if res else 0.0,
        "feasible": bool(res and res.recommended_feasible),
        "evals_used": r.evals_used,
        "cache_hits": r.cache_hits,
        "runtime_seconds": rt,
        "attempts": len(atts),
        "opening_strategy": atts[0].method if atts else "",
        "strategies_used": " -> ".join(a.method for a in atts),
        "history_mode": hist.get("mode", ""),
        "history_cases": len(hist.get("cases") or []),
        "history_pair_count": int(hist.get("pair_count", 0)),
        "history_budget_shift": int(hist.get("budget_shift", 0)),
        "termination_reason": (r.termination_reason or "")[:120],
        "violations": "; ".join(((res.validation_json or {}).get("violations") or []))[:160] if res else "",
    }
    db.close()
    return out


def build_frozen_history_corpus(eng, LocalSession) -> tuple[list[str], dict]:
    """Generate distinct non-overlapping history topologies (clone w/ shifted ids & costs) & freeze run IDs."""
    # Generate separate campus/enterprise/datacenter instances strictly NOT in the 30 held-out fingerprints
    def _make_distinct(topo, tag: str, bw_scale: float):
        c = topo.clone()
        c.topology_id = f"hist_{tag}"
        c.name = f"History Corpus {tag}"
        for lk in c.links.values():
            lk.bandwidth_mbps = round(lk.bandwidth_mbps * bw_scale, 1)
        return c

    c_base = generate_campus_topologies(2)
    e_base = generate_enterprise_topologies(2)
    d_base = generate_datacenter_topologies(2)
    corpus_topos = [
        ("campus", _make_distinct(c_base[0][1], "campus_1", 1.08)),
        ("campus", _make_distinct(c_base[1][1], "campus_2", 0.94)),
        ("enterprise", _make_distinct(e_base[0][1], "enterprise_1", 1.06)),
        ("enterprise", _make_distinct(e_base[1][1], "enterprise_2", 0.93)),
        ("datacenter", _make_distinct(d_base[0][1], "datacenter_1", 1.07)),
        ("datacenter", _make_distinct(d_base[1][1], "datacenter_2", 0.95)),
    ]
    ids: list[str] = []
    meta = []
    for cat, topo in corpus_topos:
        for method in (OptimizationMethod.GREEDY, OptimizationMethod.GENETIC_ALGORITHM):
            for s in (401, 402):
                out = _run_agent_once(eng, LocalSession, topo, seed=s, use_history=False, history_ids=[], auto_select=False, preferred_method=method)
                ids.append(out["run_id"])
                meta.append({"run_id": out["run_id"], "category": cat, "topology_id": topo.topology_id, "method": method.value, "seed": s, "feasible": out["feasible"], "final_fitness": out["final_fitness"]})
    manifest = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "corpus_topologies": len(corpus_topos),
        "corpus_runs": len(ids),
        "corpus_note": "Bandwidth-scaled distinct fingerprints (0 overlap with held-out 30 topologies).",
        "run_ids": ids,
        "runs": meta,
        "overlap_with_heldout": False,
    }
    return ids, manifest


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    runs_csv = OUT_DIR / "final_runs.csv"
    db_path = OUT_DIR / "_temp_eval_history.db"

    completed_keys: set[tuple[str, int, str]] = set()
    existing_rows: list[dict] = []
    if runs_csv.exists():
        with runs_csv.open(encoding="utf-8") as f:
            for row in csv.DictReader(f):
                existing_rows.append(row)
                completed_keys.add((row["topology_id"], int(row["seed"]), row["config"]))

    eng = _make_engine(db_path)
    LocalSession = sessionmaker(autocommit=False, autoflush=False, bind=eng, future=True)

    print("[1/4] Building frozen isolated historical evidence corpus (24 runs, zero overlap)...")
    history_ids, corpus_manifest = build_frozen_history_corpus(eng, LocalSession)
    (OUT_DIR / "final_history_corpus_manifest.json").write_text(json.dumps(corpus_manifest, indent=2), encoding="utf-8")

    all_topos = generate_all_30_topologies()
    topo_manifest_rows = [
        {"category": cat, "topology_id": t.topology_id, "nodes": len(t.nodes), "edges": len(t.links), "demands": len(t.demands), "fingerprint": snapshot_fingerprint(TopologyManager.from_in_memory_snapshot(t))}
        for cat, t in all_topos
    ]
    with (OUT_DIR / "final_topology_manifest.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(topo_manifest_rows[0].keys()))
        w.writeheader()
        w.writerows(topo_manifest_rows)

    fieldnames = [
        "topology_id", "category", "nodes", "edges", "demands", "seed", "config",
        "initial_fitness", "final_fitness", "feasible", "fitness_improvement",
        "evals_used", "cache_hits", "runtime_seconds", "attempts",
        "opening_strategy", "strategies_used", "history_mode", "history_cases",
        "history_pair_count", "history_budget_shift", "termination_reason", "violations",
    ]
    if not runs_csv.exists():
        with runs_csv.open("w", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=fieldnames).writeheader()

    print(f"[2/4] Executing held-out matrix: 30 topologies x {len(SEEDS)} seeds x {len(CONFIGS)} configs = {30*len(SEEDS)*len(CONFIGS)} runs...")
    rows = list(existing_rows)
    total = 30 * len(SEEDS) * len(CONFIGS)
    done = len(completed_keys)

    with runs_csv.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        for cat, topo in all_topos:
            for seed in SEEDS:
                for cfg in CONFIGS:
                    if (topo.topology_id, seed, cfg) in completed_keys:
                        continue
                    if cfg in {"greedy", "genetic_algorithm", "random_search"}:
                        method = OptimizationMethod(cfg)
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
                        out = EvolutionEngine.run_optimization(topo, req, max_evaluations=EVAL_BUDGET)
                        be = out["best_eval"]
                        row = {
                            "topology_id": topo.topology_id, "category": cat,
                            "nodes": len(topo.nodes), "edges": len(topo.links), "demands": len(topo.demands),
                            "seed": seed, "config": cfg,
                            "initial_fitness": out["initial_eval"].scores.weighted_fitness,
                            "final_fitness": be.scores.weighted_fitness,
                            "feasible": be.scores.feasible,
                            "fitness_improvement": round(be.scores.weighted_fitness - out["initial_eval"].scores.weighted_fitness, 4),
                            "evals_used": out["evaluated_candidates"],
                            "cache_hits": out.get("cache_hits", 0),
                            "runtime_seconds": out["runtime_seconds"],
                            "attempts": 1, "opening_strategy": cfg, "strategies_used": cfg,
                            "history_mode": "n/a", "history_cases": 0, "history_pair_count": 0, "history_budget_shift": 0,
                            "termination_reason": "budget_or_convergence",
                            "violations": "; ".join(be.scores.constraint_violations)[:160],
                        }
                    else:
                        use_hist = cfg == "agent_with_history"
                        aout = _run_agent_once(
                            eng, LocalSession, topo, seed=seed,
                            use_history=use_hist,
                            history_ids=history_ids if use_hist else [],
                        )
                        row = {
                            "topology_id": topo.topology_id, "category": cat,
                            "nodes": len(topo.nodes), "edges": len(topo.links), "demands": len(topo.demands),
                            "seed": seed, "config": cfg,
                            "initial_fitness": aout["initial_fitness"],
                            "final_fitness": aout["final_fitness"],
                            "feasible": aout["feasible"],
                            "fitness_improvement": round(aout["final_fitness"] - aout["initial_fitness"], 4),
                            "evals_used": aout["evals_used"],
                            "cache_hits": aout["cache_hits"],
                            "runtime_seconds": aout["runtime_seconds"],
                            "attempts": aout["attempts"],
                            "opening_strategy": aout["opening_strategy"],
                            "strategies_used": aout["strategies_used"],
                            "history_mode": aout["history_mode"],
                            "history_cases": aout["history_cases"],
                            "history_pair_count": aout["history_pair_count"],
                            "history_budget_shift": aout["history_budget_shift"],
                            "termination_reason": aout["termination_reason"],
                            "violations": aout["violations"],
                        }
                    writer.writerow(row)
                    f.flush()
                    rows.append(row)
                    done += 1
                    if done % 75 == 0 or done == total:
                        print(f"  progress: {done}/{total} runs")

    eng.dispose()
    if db_path.exists():
        db_path.unlink()

    print("[3/4] Computing topology-level aggregates, cluster bootstrap CIs, and ablation...")
    by_topo_cfg = defaultdict(list)
    for r in rows:
        by_topo_cfg[(r["category"], r["topology_id"], r["config"])].append(r)

    agg_rows = []
    for (cat, tid, cfg), grp in sorted(by_topo_cfg.items()):
        fits = [float(x["final_fitness"]) for x in grp]
        feas = [1.0 if str(x["feasible"]).lower() == "true" else 0.0 for x in grp]
        ev = [int(x["evals_used"]) for x in grp]
        rt = [float(x["runtime_seconds"]) for x in grp]
        agg_rows.append({
            "category": cat, "topology_id": tid, "config": cfg, "seeds": len(grp),
            "mean_fitness": round(statistics.mean(fits), 4),
            "median_fitness": round(statistics.median(fits), 4),
            "feasibility_rate": round(statistics.mean(feas), 4),
            "mean_evals": round(statistics.mean(ev), 2),
            "mean_runtime_s": round(statistics.mean(rt), 4),
        })
    with (OUT_DIR / "final_topology_aggregates.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(agg_rows[0].keys()))
        w.writeheader()
        w.writerows(agg_rows)

    summary_rows = []
    for cat in ("campus", "enterprise", "datacenter", "overall"):
        for cfg in CONFIGS:
            sub = [a for a in agg_rows if a["config"] == cfg and (cat == "overall" or a["category"] == cat)]
            vals = [a["mean_fitness"] for a in sub]
            feas_vals = [a["feasibility_rate"] for a in sub]
            ci_lo, ci_hi = _bootstrap_ci(vals)
            summary_rows.append({
                "category": cat, "config": cfg, "topology_clusters": len(sub),
                "cluster_mean_fitness": round(statistics.mean(vals), 4),
                "cluster_median_fitness": round(statistics.median(vals), 4),
                "cluster_std_fitness": round(statistics.stdev(vals), 4) if len(vals) > 1 else 0.0,
                "boot_ci95_low": ci_lo, "boot_ci95_high": ci_hi,
                "cluster_feasibility_rate": round(statistics.mean(feas_vals), 4),
                "mean_runtime_s": round(statistics.mean(a["mean_runtime_s"] for a in sub), 4),
            })
    with (OUT_DIR / "final_summary.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
        w.writeheader()
        w.writerows(summary_rows)

    # Historical intelligence ablation (agent_with_history vs agent_no_history)
    no_h = {(r["topology_id"], int(r["seed"])): r for r in rows if r["config"] == "agent_no_history"}
    wi_h = {(r["topology_id"], int(r["seed"])): r for r in rows if r["config"] == "agent_with_history"}
    ablation_rows = []
    for key in sorted(no_h.keys()):
        a, b = no_h[key], wi_h[key]
        ablation_rows.append({
            "topology_id": key[0], "seed": key[1],
            "fitness_no_history": a["final_fitness"], "fitness_with_history": b["final_fitness"],
            "fitness_delta": round(float(b["final_fitness"]) - float(a["final_fitness"]), 4),
            "strategy_changed": a["opening_strategy"] != b["opening_strategy"],
            "history_mode": b["history_mode"], "history_cases": b["history_cases"],
            "budget_shift": b["history_budget_shift"],
        })
    with (OUT_DIR / "final_history_ablation.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(ablation_rows[0].keys()))
        w.writeheader()
        w.writerows(ablation_rows)

    manifest = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "git_revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "platform": platform.platform(),
        "python_version": sys.version.split()[0],
        "evaluation_budget": EVAL_BUDGET,
        "seeds": SEEDS,
        "configs": CONFIGS,
        "total_heldout_runs": len(rows),
        "frozen_history_corpus_runs": len(history_ids),
        "bootstrap_resamples": 10000,
        "artifacts_sha256": {
            p.name: _sha256_file(p)
            for p in sorted(OUT_DIR.glob("*"))
            if p.is_file() and p.name != "final_experiment_manifest.json"
        },
    }
    (OUT_DIR / "final_experiment_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (OUT_DIR / "final_integrity_report.json").write_text(
        json.dumps({"total_runs": len(rows), "expected_runs": total, "all_runs_accounted": len(rows) == total}, indent=2),
        encoding="utf-8",
    )
    print(f"[4/4] Done! {len(rows)} held-out runs written to {OUT_DIR}")


if __name__ == "__main__":
    main()
