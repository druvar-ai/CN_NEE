"""Live end-to-end verification script against a running NEE backend server."""

import argparse
import sys
import time
import httpx

DEFAULT_BASE_URL = "http://127.0.0.1:8000/api"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    args = parser.parse_args()
    with httpx.Client(base_url=args.base_url, timeout=60.0, trust_env=False) as client:
        health = client.get("/health")
        health.raise_for_status()
        print("Health:", health.json())

        topos = client.get("/topology").json()
        print(f"Loaded {len(topos)} topology/topologies.")
        if not topos:
            topos = client.post("/topology/seed-samples?force=true").json()

        topo_id = topos[0]["id"]
        print(f"Testing workflow on topology: {topos[0]['name']} ({topo_id})")

        analysis = client.post(f"/analysis/{topo_id}")
        analysis.raise_for_status()
        rep = analysis.json()
        print(
            f"Analysis: connected={rep['is_connected']}, APs={rep['articulation_points']}, "
            f"bridges={rep['bridge_links']}, avg_lat={rep['average_shortest_path_latency_ms']} ms"
        )

        sim = client.post(f"/simulation/{topo_id}", json={"routing_strategy": "capacity_aware"})
        sim.raise_for_status()
        sim_data = sim.json()
        print(
            f"Simulation: delivered={sim_data['delivery_ratio']*100:.1f}%, "
            f"max_util={sim_data['max_link_utilization']*100:.1f}%, "
            f"avg_e2e={sim_data['average_end_to_end_latency_ms']} ms"
        )

        fail = client.post(
            f"/simulation/{topo_id}/failures",
            json={"include_systematic_single_link": True, "max_systematic_scenarios": 10},
        )
        fail.raise_for_status()
        fail_data = fail.json()
        print(
            f"Failure Lab: scenarios={fail_data['scenarios_tested']}, "
            f"worst_delivery={fail_data['worst_case_delivery_ratio']*100:.1f}% ({fail_data['worst_case_scenario']})"
        )

        opt = client.post(
            "/optimization",
            json={
                "topology_id": topo_id,
                "method": "genetic_algorithm",
                "population_size": 14,
                "generations": 8,
                "random_seed": 42,
                "constraints": {"budget_multiplier": 1.6, "min_delivery_ratio": 0.9},
            },
        )
        opt.raise_for_status()
        job_id = opt.json()["id"]

        job = None
        for _ in range(60):
            job = client.get(f"/optimization/{job_id}").json()
            if job["status"] in {"completed", "failed", "cancelled"}:
                break
            time.sleep(0.25)
        assert job and job["status"] == "completed", f"Optimization failed: {job}"
        res = job["result"]
        print(
            f"GA Optimization: score {res['initial_score']:.4f} -> {res['final_score']:.4f}, "
            f"evals={res['evaluated_candidates']}, recs={len(res['recommendations'])}"
        )
        for rec in res["recommendations"]:
            print(f"  - {rec['title']} (cost_delta={rec['cost_delta']})")

        cmp_rep = client.post(
            "/optimization/compare",
            json={
                "topology_id": topo_id,
                "evaluation_budget": 48,
                "repeats": 2,
                "base_seed": 42,
            },
        )
        cmp_rep.raise_for_status()
        cmp_data = cmp_rep.json()
        print(f"Benchmark winner: {cmp_data['winner_method']}")
        for m in cmp_data["methods"]:
            print(
                f"  * {m['method']}: best={m['best_score']:.4f}, median={m['median_score']:.4f}, "
                f"worst_fail={m['worst_case_delivery_ratio']*100:.1f}%"
            )

        exp = client.post(
            "/experiments",
            json={
                "name": "E2E Verification Experiment",
                "description": "Automated live E2E verification run",
                "job_id": job_id,
            },
        )
        exp.raise_for_status()
        exp_id = exp.json()["id"]
        reloaded = client.get(f"/experiments/{exp_id}")
        reloaded.raise_for_status()
        print(f"Persisted and reloaded experiment {exp_id} successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
