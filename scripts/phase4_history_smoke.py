"""Exercise offline learning with the actual API, a new SQLite database and paired controls.

Run from the repository root. Never writes to a pre-existing output directory.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import sys
import tempfile
import time

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]


def execute(client, topology_id, records, label, seed, budget, attempts, **extra):
    payload = dict(topology_id=topology_id, random_seed=seed, evaluation_budget=budget,
                   max_attempts=attempts, **extra)
    response = client.post("/api/agent/runs", json=payload)
    response.raise_for_status()
    run_id = response.json()["id"]
    path = f"/api/agent/runs/{run_id}"
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        run = client.get(path).json()
        if run["completed_at"]:
            break
        time.sleep(0.05)
    if run["status"] not in {"COMPLETED", "NO_FEASIBLE_SOLUTION_FOUND"}:
        raise RuntimeError(run.get("error_message") or run["status"])
    report = client.get(path + "/report").json()
    plan = report["execution_plan"]
    history = plan["history"]
    checks = report["validation"]["checks"]
    total = report["budget_summary"]["total_used"]
    assert total == 2 + sum(a["evals_used"] for a in report["attempts"]) <= budget
    assert sum(plan["attempt_allocations"]) == budget - 2
    if report["validation"]["passed"]:
        assert checks["total_cost"] <= checks["max_budget"]
    else:
        assert not report["recommendations"]
    record = {
        "label": label, "request": payload, "run_id": run_id, "status": run["status"],
        "opening": plan["initial_strategy"], "allocation": plan["attempt_allocations"],
        "fitness": report["final_score"], "initial_fitness": report["initial_score"],
        "attempts": report["attempts"], "validation": report["validation"],
        "input_fingerprint": run["input_fingerprint"], "calls": total,
        "history": history,
    }
    records.append(record)
    print(label, seed, record["status"], record["opening"], record["allocation"], total, record["fitness"])
    return record


def experiment(app, records):
    # Close and re-open the application between acquiring and using experience.
    with TestClient(app) as client:
        campus = next(t["id"] for t in client.get("/api/topology").json() if "Small Campus" in t["name"])
        methods = [
            execute(client, campus, records, "locked", seed, 90, 1,
                    auto_select_strategy=False, preferred_method=method)["run_id"]
            for seed in (41, 42) for method in ("greedy", "genetic_algorithm")
        ]
        retries = [
            execute(client, campus, records, "automatic", seed, 60, 3)["run_id"] for seed in (41, 42)
        ]
    with TestClient(app) as client:
        for budget, attempts, sources in [(90, 1, methods), (60, 3, retries)]:
            for seed in (43, 44, 45):
                plain = execute(client, campus, records, "disabled", seed, budget, attempts, use_history=False)
                learned = execute(client, campus, records, "enabled", seed, budget, attempts, history_run_ids=sources)
                assert {c["run_id"] for c in learned["history"]["cases"]} == set(sources)
                assert learned["history"]["mode"] == "adapted"
                assert plain["validation"]["checks"]["max_budget"] == learned["validation"]["checks"]["max_budget"]
                if attempts == 1:
                    assert plain["opening"] != learned["opening"]
                else:
                    assert plain["allocation"] != learned["allocation"]
        # Reconsider the policy using the new evidence, without a frozen allowlist.
        for budget, attempts in [(90, 1), (60, 3)]:
            updated = execute(client, campus, records, "feedback", 46, budget, attempts)
            h = updated["history"]
            print("Feedback:", h["explanation"])
        strict = execute(client, campus, records, "zero_ceiling", 44, 90, 1,
                         history_run_ids=methods, constraints={"max_budget": 0})
        assert not strict["history"]["cases"] and strict["status"] == "NO_FEASIBLE_SOLUTION_FOUND"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, help="New directory to store evidence")
    args = parser.parse_args()
    if args.output and args.output.exists():
        parser.error("Choose a new directory. Existing evidence is never overwritten.")
    sys.path.insert(0, str(ROOT / "backend"))
    records = []
    with tempfile.TemporaryDirectory(prefix="nee-history-") as temp:
        os.environ["NEE_DATABASE_URL"] = f"sqlite:///{Path(temp).as_posix()}/history.db"
        os.environ["NEE_LOG_LEVEL"] = "WARNING"
        from app.main import app
        from app.database import engine
        from app.services.agent.history import POLICY, ENGINE, FEATURES
        try:
            experiment(app, records)
        finally:
            engine.dispose()
    if args.output:
        args.output.mkdir(parents=True, exist_ok=False)
        raw = json.dumps(records, indent=2, sort_keys=True).encode()
        (args.output / "runs.json").write_bytes(raw)
        files = [Path(__file__).resolve(), ROOT / "data/campus_network.json", ROOT / "backend/requirements.txt"]
        files.extend(sorted((ROOT / "backend/app").rglob("*.py")))
        manifest = {
            "scope": "Behavioral smoke test on one synthetic campus. No superiority claim.",
            "python": platform.python_version(), "policy": POLICY, "engine": ENGINE, "features": FEATURES,
            "runs": len(records), "runs_sha256": hashlib.sha256(raw).hexdigest(),
            "sources_sha256": {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
        }
        (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
