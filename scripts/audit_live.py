"""Comprehensive live audit script exercising every NEE workflow through the Vite proxy."""

import sys
import time
import httpx

VITE_ROOT = "http://127.0.0.1:5173"
API_BASE = "http://127.0.0.1:5173/api"


def assert_status(resp: httpx.Response, expected: int, label: str) -> None:
    if resp.status_code != expected:
        raise AssertionError(f"[{label}] expected HTTP {expected}, got {resp.status_code}: {resp.text}")


def main() -> int:
    with httpx.Client(timeout=60.0, trust_env=False) as client:
        # 1. Frontend Vite HTML check
        html = client.get(VITE_ROOT)
        assert_status(html, 200, "Vite index.html")
        assert "Network Evolution Engine" in html.text
        print("1. Vite frontend index.html OK (HTTP 200)")

        # 2. Health via Vite -> FastAPI proxy
        health = client.get(f"{API_BASE}/health")
        assert_status(health, 200, "Health via Vite proxy")
        print("2. Health via Vite proxy:", health.json())

        # 3. Create custom topology
        custom_payload = {
            "name": "Audit Live Topology",
            "description": "Created during live audit",
            "is_directed": False,
            "is_synthetic": False,
            "nodes": [
                {"node_id": "GW", "name": "Gateway", "device_type": "Gateway", "processing_capacity_mbps": 10000, "cost": 2000, "x": 50, "y": 150},
                {"node_id": "R1", "name": "Core 1", "device_type": "Router", "processing_capacity_mbps": 10000, "cost": 2500, "x": 200, "y": 150},
                {"node_id": "SW1", "name": "Switch 1", "device_type": "Switch", "processing_capacity_mbps": 5000, "cost": 1000, "x": 350, "y": 80},
                {"node_id": "SRV1", "name": "Server 1", "device_type": "Server", "processing_capacity_mbps": 5000, "cost": 1500, "x": 500, "y": 150},
            ],
            "links": [
                {"link_id": "L1", "source": "GW", "target": "R1", "bandwidth_mbps": 500, "latency_ms": 3.0, "cost": 450, "reliability": 0.999},
                {"link_id": "L2", "source": "R1", "target": "SW1", "bandwidth_mbps": 500, "latency_ms": 3.0, "cost": 450, "reliability": 0.998},
                {"link_id": "L3", "source": "SW1", "target": "SRV1", "bandwidth_mbps": 500, "latency_ms": 2.0, "cost": 430, "reliability": 0.999},
            ],
            "demands": [
                {"demand_id": "D1", "source": "GW", "destination": "SRV1", "bandwidth_mbps": 450, "priority": "high"},
            ],
        }
        r_create = client.post(f"{API_BASE}/topology", json=custom_payload)
        assert_status(r_create, 201, "Create custom topology")
        topo_id = r_create.json()["id"]
        print(f"3. Created custom topology {topo_id}")

        # 4. Add, edit, and delete nodes and links
        r_add_n = client.post(f"{API_BASE}/topology/{topo_id}/nodes", json={
            "node_id": "SW2", "name": "Switch 2", "device_type": "Switch", "processing_capacity_mbps": 4000, "cost": 900, "x": 350, "y": 240
        })
        assert_status(r_add_n, 201, "Add node SW2")
        r_edit_n = client.put(f"{API_BASE}/topology/{topo_id}/nodes/SW2", json={"name": "Switch 2 Edited", "cost": 950})
        assert_status(r_edit_n, 200, "Edit node SW2")
        assert r_edit_n.json()["name"] == "Switch 2 Edited"

        r_add_l = client.post(f"{API_BASE}/topology/{topo_id}/links", json={
            "link_id": "L4", "source": "R1", "target": "SW2", "bandwidth_mbps": 1000, "latency_ms": 2.5, "cost": 700, "reliability": 0.999
        })
        assert_status(r_add_l, 201, "Add link L4")
        r_edit_l = client.put(f"{API_BASE}/topology/{topo_id}/links/L4", json={"bandwidth_mbps": 2500, "latency_ms": 2.0})
        assert_status(r_edit_l, 200, "Edit link L4")
        assert r_edit_l.json()["bandwidth_mbps"] == 2500

        assert_status(client.delete(f"{API_BASE}/topology/{topo_id}/links/L4"), 204, "Delete link L4")
        assert_status(client.delete(f"{API_BASE}/topology/{topo_id}/nodes/SW2"), 204, "Delete node SW2")
        print("4. Node/link add, edit, delete verified")

        # 5. API error handling and invalid inputs
        assert_status(client.get(f"{API_BASE}/topology/does-not-exist"), 404, "404 missing topology")
        assert_status(client.post(f"{API_BASE}/topology/{topo_id}/nodes", json={
            "node_id": "GW", "name": "Dup", "device_type": "Gateway"
        }), 400, "400 duplicate node")
        assert_status(client.post(f"{API_BASE}/topology/{topo_id}/links", json={
            "link_id": "L_SELF", "source": "GW", "target": "GW", "bandwidth_mbps": 100, "latency_ms": 1.0, "cost": 100
        }), 422, "422 self-loop link")
        assert_status(client.post(f"{API_BASE}/topology/{topo_id}/links", json={
            "link_id": "L_DUP", "source": "R1", "target": "GW", "bandwidth_mbps": 100, "latency_ms": 1.0, "cost": 100
        }), 400, "400 duplicate undirected link")
        assert_status(client.post(f"{API_BASE}/topology/{topo_id}/links", json={
            "link_id": "L_NEG", "source": "GW", "target": "SRV1", "bandwidth_mbps": -50, "latency_ms": 1.0, "cost": 100
        }), 422, "422 negative bandwidth")
        assert_status(client.post(f"{API_BASE}/optimization", json={
            "topology_id": topo_id, "population_size": 200, "generations": 200
        }), 400, "400 evaluation budget cap")
        print("5. API validation & error handling (400/404/422) verified")

        # 6. Network analysis
        r_ana = client.post(f"{API_BASE}/analysis/{topo_id}")
        assert_status(r_ana, 200, "Network analysis")
        ana = r_ana.json()
        assert ana["is_connected"] is True
        assert set(ana["articulation_points"]) == {"R1", "SW1"}
        assert set(ana["bridge_links"]) == {"L1", "L2", "L3"}
        print(f"6. Analysis verified: APs={ana['articulation_points']}, bridges={ana['bridge_links']}")

        # 7. Traffic simulation across all 3 routing strategies
        for strat in ("shortest_latency", "ecmp", "capacity_aware"):
            r_sim = client.post(f"{API_BASE}/simulation/{topo_id}", json={"routing_strategy": strat})
            assert_status(r_sim, 200, f"Sim {strat}")
            s = r_sim.json()
            assert s["delivery_ratio"] == 1.0
            assert s["max_link_utilization"] == 0.9
            assert s["average_congestion_delay_ms"] > 0
        print("7. Simulation across shortest_latency, ecmp, capacity_aware verified")

        # 8. Failure lab
        r_fail = client.post(f"{API_BASE}/simulation/{topo_id}/failures", json={
            "include_systematic_single_link": True,
            "custom_scenarios": [
                {"name": "R1 Outage", "scenario_type": "single_node", "failed_nodes": ["R1"]},
                {"name": "Traffic Surge 1.5x", "scenario_type": "traffic_surge", "traffic_multiplier": 1.5},
            ],
        })
        assert_status(r_fail, 200, "Failure lab")
        fl = r_fail.json()
        assert fl["scenarios_tested"] == 5
        assert fl["worst_case_delivery_ratio"] == 0.0
        print(f"8. Failure Lab verified: scenarios={fl['scenarios_tested']}, worst={fl['worst_case_scenario']}")

        # 9. GA optimization & hard constraint check
        budget_mult = 1.6
        r_opt = client.post(f"{API_BASE}/optimization", json={
            "topology_id": topo_id,
            "method": "genetic_algorithm",
            "population_size": 14,
            "generations": 8,
            "random_seed": 42,
            "constraints": {
                "budget_multiplier": budget_mult,
                "min_link_bandwidth_mbps": 100,
                "min_delivery_ratio": 0.95,
                "require_full_connectivity": True,
            },
        })
        assert_status(r_opt, 202, "Start GA optimization")
        job_id = r_opt.json()["id"]
        job = None
        for _ in range(60):
            job = client.get(f"{API_BASE}/optimization/{job_id}").json()
            if job["status"] in {"completed", "failed", "cancelled"}:
                break
            time.sleep(0.2)
        assert job and job["status"] == "completed"
        res = job["result"]
        assert res["feasible"] is True
        assert res["constraint_violations"] == []
        assert len(res["generation_history"]) == 8  # Off-by-one bug fixed: full 8 generations!
        init_cost = res["initial_metrics"]["total_cost"]
        final_cost = res["final_metrics"]["total_cost"]
        assert final_cost <= init_cost * budget_mult + 1e-6
        assert res["final_metrics"]["delivery_ratio"] >= 0.95
        assert res["final_metrics"]["is_connected"] is True
        print(
            f"9. GA Optimization verified: gens={len(res['generation_history'])}, "
            f"score {res['initial_score']:.4f}->{res['final_score']:.4f}, cost {init_cost}->{final_cost} (max {init_cost*budget_mult:.0f})"
        )

        # 10. 3-Method Benchmark comparison
        r_cmp = client.post(f"{API_BASE}/optimization/compare", json={
            "topology_id": topo_id,
            "evaluation_budget": 60,
            "repeats": 2,
            "base_seed": 42,
        })
        assert_status(r_cmp, 200, "Benchmark compare")
        cmp_data = r_cmp.json()
        print("10. Benchmark comparison:", cmp_data["winner_method"], [
            (m["method"], m["best_score"], m["median_score"], m["evaluations_per_run"])
            for m in cmp_data["methods"]
        ])

        # 11. Save and reload experiment
        r_exp = client.post(f"{API_BASE}/experiments", json={
            "name": "Audit Live Exp",
            "description": "Live proxy verification",
            "job_id": job_id,
        })
        assert_status(r_exp, 201, "Save experiment")
        exp_id = r_exp.json()["id"]
        r_get_exp = client.get(f"{API_BASE}/experiments/{exp_id}")
        assert_status(r_get_exp, 200, "Reload experiment")
        assert r_get_exp.json()["name"] == "Audit Live Exp"
        print(f"11. Experiment {exp_id} saved and reloaded")

        # Cleanup temporary audit topology & experiment so sample DB stays clean
        assert_status(client.delete(f"{API_BASE}/experiments/{exp_id}"), 204, "Cleanup experiment")
        assert_status(client.delete(f"{API_BASE}/topology/{topo_id}"), 204, "Cleanup topology")
        print("12. Cleanup completed cleanly.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
