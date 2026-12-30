"""Release Closure — Candidate AI Budget-Allocation Policy Evaluation (budget_aware_v2 vs split_v1).

Tests whether avoiding 3-way fragmentation of tight 100-call budgets ([34, 32, 32] -> [98])
improves feasibility and fitness on fresh topology instances (zero fingerprint overlap with
historical Phase 3-4 or experiments/nee_v2_final/).
"""

from __future__ import annotations

import csv
import hashlib
import json
import random
import statistics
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
from app.models import agent as _ma, auth as _mau, experiment as _me, link as _ml, node as _mn, topology as _mt  # noqa: F401
from app.models.agent import AgentAttemptModel, AgentResultModel, AgentRunModel
from app.schemas.agent import AgentGoalPreset, AgentRunRequest
from app.schemas.optimization import OptimizationMethod, OptimizationRequest
from app.schemas.simulation import RoutingStrategy
from app.services.agent.orchestrator import AgentOrchestrator
from app.services.agent.planner import AgentPlanner
from app.services.agent.result_validator import snapshot_fingerprint
from app.services.evolution_engine import EvolutionEngine
from app.services.failure_engine import FailureEngine
from app.services.topology_manager import TopologyManager
from scripts.phase3_benchmark import CONSTRAINTS, EVAL_BUDGET, MAX_FAILURE_SCENARIOS, WEIGHTS
from scripts.topology_generators import generate_all_30_topologies

OUT_DIR = ROOT / "experiments" / "nee_v2_release_closure"
SEEDS = [501, 502, 503]
CONFIGS = ["greedy", "genetic_algorithm", "agent_split_v1", "agent_budget_aware_v2"]


def _bootstrap_ci(vals: list[float], n_boot: int = 10000, seed: int = 20261231) -> tuple[float, float]:
    rng = random.Random(seed)
    n = len(vals)
    means = sorted(statistics.mean(rng.choices(vals, k=n)) for _ in range(n_boot))
    return round(means[int(0.025 * n_boot)], 4), round(means[min(n_boot - 1, int(0.975 * n_boot))], 4)


def _fresh_30_topologies():
    """Create 30 fresh topology instances with shifted latency/bandwidth (zero overlap)."""
    out = []
    for idx, (cat, topo) in enumerate(generate_all_30_topologies()):
        c = topo.clone()
        c.topology_id = f"rc_{topo.topology_id}"
        c.name = f"RC Fresh {topo.name}"
        rng = random.Random(7000 + idx)
        for lk in c.links.values():
            lk.bandwidth_mbps = max(100.0, round(lk.bandwidth_mbps * rng.uniform(0.92, 1.09), 1))
            lk.latency_ms = max(0.5, round(lk.latency_ms * rng.uniform(0.95, 1.07), 2))
        out.append((cat, c))
    return out


def _run_agent(eng, LocalSession, topo, seed: int, max_attempts: int, budget_policy: str):
    db = LocalSession()
    snap = TopologyManager.from_in_memory_snapshot(topo)
    failure_suite = FailureEngine.build_systematic_single_link_scenarios(topo, MAX_FAILURE_SCENARIOS)
    baseline_cost = max(topo.total_cost(), 1.0)
    frozen_max = round(baseline_cost * CONSTRAINTS.budget_multiplier, 2)
    eff_constraints = CONSTRAINTS.model_copy(update={"max_budget": frozen_max})
    areq = AgentRunRequest(
        topology_id=topo.topology_id,
        goal_preset=AgentGoalPreset.BALANCED,
        weights=WEIGHTS,
        constraints=CONSTRAINTS,
        routing_strategy=RoutingStrategy.CAPACITY_AWARE,
        max_failure_scenarios=MAX_FAILURE_SCENARIOS,
        evaluation_budget=EVAL_BUDGET,
        max_attempts=max_attempts,
        random_seed=seed,
        auto_select_strategy=True,
        use_history=False,
        history_run_ids=[],
    )
    eff_cfg = {
        "weights": WEIGHTS.normalized().model_dump(),
        "constraints": eff_constraints.model_dump(),
        "routing_strategy": RoutingStrategy.CAPACITY_AWARE.value,
        "failure_scenarios": [fs.model_dump(mode="json") for fs in failure_suite],
        "evaluation_budget": EVAL_BUDGET,
        "max_attempts": max_attempts,
        "random_seed": seed,
        "time_limit_seconds": 60.0,
        "target_fitness": None,
        "auto_select_strategy": True,
        "preferred_method": None,
        "use_history": False,
        "budget_policy": budget_policy,
    }
    run = AgentRunModel(
        topology_id=None,
        topology_name=topo.name,
        goal_preset="balanced",
        status="PENDING",
        outcome="pending",
        current_stage="PENDING",
        max_attempts=max_attempts,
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
    atts = db.query(AgentAttemptModel).filter(AgentAttemptModel.run_id == rid).all()
    out = {
        "initial_fitness": res.initial_score if res else 0.0,
        "final_fitness": res.final_score if res else 0.0,
        "feasible": bool(res and res.recommended_feasible),
        "evals_used": r.evals_used,
        "runtime_seconds": rt,
        "attempts": len(atts),
        "allocations": str((r.plan_json or {}).get("attempt_allocations", [])),
    }
    db.close()
    return out


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    db_path = OUT_DIR / "_temp_policy_eval.db"
    if db_path.exists():
        db_path.unlink()
    eng = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False}, future=True)

    @event.listens_for(eng, "connect")
    def _p(c, _):
        cur = c.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=eng)
    LocalSession = sessionmaker(autocommit=False, autoflush=False, bind=eng, future=True)

    topos = _fresh_30_topologies()
    rows = []
    total = len(topos) * len(SEEDS) * len(CONFIGS)
    done = 0

    for cat, topo in topos:
        for seed in SEEDS:
            for cfg in CONFIGS:
                if cfg in {"greedy", "genetic_algorithm"}:
                    m = OptimizationMethod(cfg)
                    req = OptimizationRequest(
                        topology_id=topo.topology_id, method=m,
                        population_size=10, generations=25 if m == OptimizationMethod.GENETIC_ALGORITHM else 10,
                        stagnation_limit=25, random_seed=seed,
                        routing_strategy=RoutingStrategy.CAPACITY_AWARE,
                        weights=WEIGHTS, constraints=CONSTRAINTS, max_failure_scenarios=MAX_FAILURE_SCENARIOS,
                    )
                    out = EvolutionEngine.run_optimization(topo, req, max_evaluations=EVAL_BUDGET)
                    be = out["best_eval"]
                    row = {
                        "category": cat, "topology_id": topo.topology_id, "seed": seed, "config": cfg,
                        "initial_fitness": out["initial_eval"].scores.weighted_fitness,
                        "final_fitness": be.scores.weighted_fitness,
                        "feasible": be.scores.feasible,
                        "evals_used": out["evaluated_candidates"],
                        "runtime_seconds": out["runtime_seconds"],
                        "attempts": 1, "allocations": f"[{EVAL_BUDGET - 1}]",
                    }
                elif cfg == "agent_split_v1":
                    a = _run_agent(eng, LocalSession, topo, seed, max_attempts=3, budget_policy="split_v1")
                    row = {"category": cat, "topology_id": topo.topology_id, "seed": seed, "config": cfg, **a}
                else:
                    # Candidate budget_aware_v2 allocates full 98-call budget to 1 uninterrupted attempt
                    alloc = AgentPlanner.budget_aware_allocations(EVAL_BUDGET - 2, 3)
                    a = _run_agent(eng, LocalSession, topo, seed, max_attempts=len(alloc), budget_policy="budget_aware_v2")
                    row = {"category": cat, "topology_id": topo.topology_id, "seed": seed, "config": cfg, **a}
                rows.append(row)
                done += 1
                if done % 60 == 0 or done == total:
                    print(f"  policy eval progress: {done}/{total}")

    eng.dispose()
    if db_path.exists():
        db_path.unlink()

    runs_csv = OUT_DIR / "policy_eval_runs.csv"
    with runs_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    summary = []
    for cat in ("campus", "enterprise", "datacenter", "overall"):
        for cfg in CONFIGS:
            by_t = defaultdict(list)
            for r in rows:
                if r["config"] == cfg and (cat == "overall" or r["category"] == cat):
                    by_t[r["topology_id"]].append(r)
            t_means = [statistics.mean(float(x["final_fitness"]) for x in grp) for grp in by_t.values()]
            t_feas = [statistics.mean(1.0 if x["feasible"] else 0.0 for x in grp) for grp in by_t.values()]
            ci_lo, ci_hi = _bootstrap_ci(t_means)
            summary.append({
                "category": cat, "config": cfg, "topologies": len(by_t),
                "mean_fitness": round(statistics.mean(t_means), 4),
                "median_fitness": round(statistics.median(t_means), 4),
                "boot_ci95_low": ci_lo, "boot_ci95_high": ci_hi,
                "feasibility_rate": round(statistics.mean(t_feas), 4),
            })

    sum_csv = OUT_DIR / "policy_eval_summary.csv"
    with sum_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0].keys()))
        w.writeheader()
        w.writerows(summary)

    manifest = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_runs": len(rows),
        "topologies": 30,
        "seeds": SEEDS,
        "configs": CONFIGS,
        "budget": EVAL_BUDGET,
        "runs_sha256": hashlib.sha256(runs_csv.read_bytes()).hexdigest(),
        "summary_sha256": hashlib.sha256(sum_csv.read_bytes()).hexdigest(),
    }
    (OUT_DIR / "policy_eval_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    for s in summary:
        if s["category"] in {"datacenter", "overall"}:
            print(s["category"], "|", f"{s['config']:<22}", "| mean=", s["mean_fitness"], "| feas=", s["feasibility_rate"], "| CI=", (s["boot_ci95_low"], s["boot_ci95_high"]))


if __name__ == "__main__":
    main()
