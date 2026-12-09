"""End-to-end API integration tests covering the full NEE workflow."""

import time
from app.services.sample_data import load_sample_payloads


def test_health_endpoint(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "healthy"


def test_full_end_to_end_workflow_and_persistence(client):
    # 1. Create / import topology from synthetic campus sample
    sample_payload = load_sample_payloads()[0].model_dump(mode="json")
    create_resp = client.post("/api/topology", json=sample_payload)
    assert create_resp.status_code == 201
    topo = create_resp.json()
    topo_id = topo["id"]

    # 2. Add a traffic demand
    demand_resp = client.post(
        f"/api/topology/{topo_id}/demands",
        json={
            "demand_id": "D_EXTRA",
            "source": "SW1",
            "destination": "SRV2",
            "bandwidth_mbps": 150,
            "priority": "medium",
            "packet_size_bytes": 1500,
            "volume_gb": 10.0,
        },
    )
    assert demand_resp.status_code == 201

    # Export / validate check
    val_resp = client.post(f"/api/topology/{topo_id}/validate")
    assert val_resp.status_code == 200
    assert val_resp.json()["valid"] is True

    # 3. Analyze network
    analysis_resp = client.post(f"/api/analysis/{topo_id}")
    assert analysis_resp.status_code == 200
    analysis = analysis_resp.json()
    assert analysis["total_nodes"] == 8
    assert len(analysis["articulation_points"]) >= 1

    # 4. Simulate baseline
    sim_resp = client.post(f"/api/simulation/{topo_id}", json={"routing_strategy": "capacity_aware"})
    assert sim_resp.status_code == 200
    sim = sim_resp.json()
    assert sim["total_demands"] == 6
    assert sim["delivery_ratio"] > 0

    # 5. Inject failures
    fail_resp = client.post(
        f"/api/simulation/{topo_id}/failures",
        json={"include_systematic_single_link": True, "max_systematic_scenarios": 5},
    )
    assert fail_resp.status_code == 200
    assert fail_resp.json()["scenarios_tested"] == 5

    # 6. Start optimization background job
    opt_resp = client.post(
        "/api/optimization",
        json={
            "topology_id": topo_id,
            "method": "genetic_algorithm",
            "population_size": 10,
            "generations": 5,
            "random_seed": 42,
            "constraints": {"budget_multiplier": 1.8, "min_delivery_ratio": 0.9},
        },
    )
    assert opt_resp.status_code == 202
    job_id = opt_resp.json()["id"]

    # 7. Poll until optimization completes
    job_data = None
    for _ in range(40):
        poll = client.get(f"/api/optimization/{job_id}")
        assert poll.status_code == 200
        job_data = poll.json()
        if job_data["status"] in {"completed", "failed", "cancelled"}:
            break
        time.sleep(0.15)

    assert job_data is not None
    assert job_data["status"] == "completed", f"Unexpected job status: {job_data}"
    assert job_data["result"] is not None
    assert job_data["result"]["final_score"] >= job_data["result"]["initial_score"]

    # 8. Compare methods endpoint
    cmp_resp = client.post(
        "/api/optimization/compare",
        json={
            "topology_id": topo_id,
            "evaluation_budget": 30,
            "repeats": 1,
            "constraints": {"budget_multiplier": 1.8, "min_delivery_ratio": 0.9},
        },
    )
    assert cmp_resp.status_code == 200
    assert len(cmp_resp.json()["methods"]) == 3

    # 9. Save experiment
    exp_resp = client.post(
        "/api/experiments",
        json={
            "name": "Campus GA Run 1",
            "description": "Integration test verification",
            "job_id": job_id,
        },
    )
    assert exp_resp.status_code == 201
    exp_id = exp_resp.json()["id"]

    # 10. Reload experiment
    reload_resp = client.get(f"/api/experiments/{exp_id}")
    assert reload_resp.status_code == 200
    reloaded = reload_resp.json()
    assert reloaded["name"] == "Campus GA Run 1"
    assert len(reloaded["metrics"]) == 6


def test_import_export_validation_and_job_cancel(client):
    sample_payload = load_sample_payloads()[1].model_dump(mode="json")
    imp_resp = client.post("/api/topology/import", json=sample_payload)
    assert imp_resp.status_code == 201
    topo_id = imp_resp.json()["id"]

    exp_resp = client.get(f"/api/topology/{topo_id}/export")
    assert exp_resp.status_code == 200
    exported = exp_resp.json()
    assert len(exported["nodes"]) == 12

    # Invalid node / 404 checks
    assert client.get("/api/topology/missing-id").status_code == 404
    bad_link = client.post(
        f"/api/topology/{topo_id}/links",
        json={
            "link_id": "BAD1",
            "source": "GW1",
            "target": "UNKNOWN",
            "bandwidth_mbps": 1000,
            "latency_ms": 2.0,
            "cost": 100,
        },
    )
    assert bad_link.status_code == 400

    # Start a larger optimization and cancel it cleanly
    opt_resp = client.post(
        "/api/optimization",
        json={
            "topology_id": topo_id,
            "method": "genetic_algorithm",
            "population_size": 12,
            "generations": 20,
        },
    )
    assert opt_resp.status_code == 202
    job_id = opt_resp.json()["id"]

    cancel_resp = client.post(f"/api/optimization/{job_id}/cancel")
    assert cancel_resp.status_code == 200
    # Wait briefly for worker thread to settle
    for _ in range(25):
        st = client.get(f"/api/optimization/{job_id}").json()["status"]
        if st in {"cancelled", "completed"}:
            break
        time.sleep(0.1)
    assert st in {"cancelled", "completed"}

