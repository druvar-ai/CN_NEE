"""Phase 2 regression tests: mutation weights, progress invariants, bounded executor, and async comparison."""

from collections import Counter
import random
import threading
import time

from app.models.experiment import ComparisonJobModel, OptimizationJobModel
from app.schemas.optimization import (
    OptimizationConstraints,
    OptimizationMethod,
    OptimizationRequest,
)
from app.schemas.topology import (
    DeviceType,
    LinkCreate,
    NodeCreate,
    TopologyCreate,
    TrafficDemandCreate,
)
from app.services.evolution_engine import EvolutionEngine, TopologyMutator
from app.services.job_executor import (
    BoundedJobExecutor,
    JobExecutorShutdownError,
    JobQueueFullError,
    recover_interrupted_jobs,
)
from app.services.sample_data import load_sample_payloads
from app.services.topology_manager import TopologyManager


def _make_sample_mem(db_session):
    payload = TopologyCreate(
        name="Phase2 Test Net",
        nodes=[
            NodeCreate(node_id="GW", name="GW", device_type=DeviceType.GATEWAY, cost=1000, x=0, y=100),
            NodeCreate(node_id="R1", name="R1", device_type=DeviceType.ROUTER, cost=1500, x=150, y=100),
            NodeCreate(node_id="R2", name="R2", device_type=DeviceType.ROUTER, cost=1500, x=300, y=100),
            NodeCreate(node_id="S1", name="S1", device_type=DeviceType.SWITCH, cost=800, x=450, y=0),
            NodeCreate(node_id="S2", name="S2", device_type=DeviceType.SWITCH, cost=800, x=450, y=200),
        ],
        links=[
            LinkCreate(link_id="L1", source="GW", target="R1", bandwidth_mbps=500, latency_ms=4.0, cost=400),
            LinkCreate(link_id="L2", source="R1", target="R2", bandwidth_mbps=500, latency_ms=4.0, cost=400),
            LinkCreate(link_id="L3", source="R2", target="S1", bandwidth_mbps=500, latency_ms=4.0, cost=400),
            LinkCreate(link_id="L4", source="R2", target="S2", bandwidth_mbps=500, latency_ms=4.0, cost=400),
        ],
        demands=[
            TrafficDemandCreate(demand_id="D1", source="S1", destination="GW", bandwidth_mbps=250, priority="high"),
            TrafficDemandCreate(demand_id="D2", source="S2", destination="GW", bandwidth_mbps=250, priority="high"),
        ],
    )
    topo = TopologyManager.create_topology(db_session, payload)
    return TopologyManager.to_in_memory(topo)


def test_mutation_operator_weights_match_exact_mapping():
    expected = {
        "add_link": 0.22,
        "add_redundancy": 0.25,
        "increase_capacity": 0.22,
        "decrease_capacity": 0.11,
        "rewire_link": 0.12,
        "remove_link": 0.08,
    }
    actual = dict(TopologyMutator.MUTATION_OPERATORS)
    assert actual == expected
    assert abs(sum(actual.values()) - 1.0) < 1e-9

    # Deterministic check with identical seeds
    r1 = random.Random(2026)
    r2 = random.Random(2026)
    assert TopologyMutator.select_mutation_order(r1, k=20) == TopologyMutator.select_mutation_order(r2, k=20)

    # Fixed-seed frequency check verifies weights are not decoupled
    rng = random.Random(12345)
    counts = Counter()
    trials = 10000
    for _ in range(trials):
        counts[TopologyMutator.select_mutation_order(rng, k=1)[0]] += 1
    for op, target_p in expected.items():
        observed_p = counts[op] / trials
        assert abs(observed_p - target_p) < 0.025, f"{op}: expected ~{target_p}, got {observed_p}"


def test_mutate_random_preserves_invariants_and_handles_unavailable_ops(db_session):
    mem = _make_sample_mem(db_session)
    constraints = OptimizationConstraints(min_link_bandwidth_mbps=100.0)
    rng = random.Random(77)

    # On a tree topology (4 links for 5 nodes), remove_link and rewire_link return None
    assert TopologyMutator.mutate_remove_link(mem, rng) is None

    for _ in range(40):
        cand = TopologyMutator.mutate_random(mem, rng, constraints)
        assert len(cand.nodes) == len(mem.nodes)
        for lk in cand.links.values():
            assert lk.source != lk.target
            assert lk.source in cand.nodes and lk.target in cand.nodes
            assert lk.bandwidth_mbps >= constraints.min_link_bandwidth_mbps


def test_progress_callback_bounded_and_monotonic(db_session):
    mem = _make_sample_mem(db_session)
    seen = []

    def cb(gen, total, _history):
        assert total >= gen >= 1
        frac = gen / max(total, 1)
        assert 0.0 <= frac <= 1.0
        seen.append((gen, total, frac))

    req = OptimizationRequest(
        topology_id=mem.topology_id,
        method=OptimizationMethod.GENETIC_ALGORITHM,
        population_size=8,
        generations=4,
        random_seed=42,
        constraints=OptimizationConstraints(budget_multiplier=1.8, min_delivery_ratio=0.8),
    )
    out = EvolutionEngine.run_optimization(mem, req, progress_cb=cb, max_evaluations=60)
    assert len(seen) >= 1
    assert out["evaluated_candidates"] <= 60
    gens = [g for g, _, _ in seen]
    assert gens == sorted(gens)


def test_bounded_executor_concurrency_queue_rejection_and_cancel():
    ex = BoundedJobExecutor(max_workers=2, max_queue_size=1)
    started = {1: threading.Event(), 2: threading.Event(), 3: threading.Event()}
    release = threading.Event()
    active = 0
    max_active = 0
    lock = threading.Lock()
    cancelled_queued = []

    def make_task(idx):
        def _task(is_cancelled):
            nonlocal active, max_active
            with lock:
                active += 1
                max_active = max(max_active, active)
            started[idx].set()
            release.wait(timeout=3.0)
            with lock:
                active -= 1
            _ = is_cancelled()
        return _task

    assert ex.submit("j1", "test", make_task(1)) == "running"
    assert ex.submit("j2", "test", make_task(2)) == "running"
    assert started[1].wait(timeout=1.0)
    assert started[2].wait(timeout=1.0)

    # 3rd job enters bounded queue
    assert ex.submit("j3", "test", make_task(3), on_queued_cancel=lambda r: cancelled_queued.append(r)) == "queued"

    # 4th job rejected when queue is full
    try:
        ex.submit("j4", "test", make_task(3))
        assert False, "Expected JobQueueFullError"
    except JobQueueFullError:
        pass

    # Cancel queued job before running
    assert ex.cancel("j3", reason="user_cancel") == "cancelled_queued"
    assert cancelled_queued == ["user_cancel"]

    # Release running workers and verify max concurrency never exceeded 2
    release.set()
    ex.shutdown(timeout_seconds=2.0)
    assert max_active == 2

    # Submissions after shutdown must be rejected
    try:
        ex.submit("j5", "test", make_task(1))
        assert False, "Expected JobExecutorShutdownError"
    except JobExecutorShutdownError:
        pass


def test_bounded_executor_releases_capacity_after_exception():
    ex = BoundedJobExecutor(max_workers=1, max_queue_size=1)
    done = threading.Event()

    def failing_task(_is_cancelled):
        raise RuntimeError("boom")

    def healthy_task(_is_cancelled):
        done.set()

    ex.submit("fail1", "test", failing_task)
    ex.submit("ok1", "test", healthy_task)
    assert done.wait(timeout=2.0)
    ex.shutdown(timeout_seconds=2.0)


def test_recover_interrupted_jobs_marks_failed_never_completed(db_session):
    mem = _make_sample_mem(db_session)
    oj = OptimizationJobModel(topology_id=mem.topology_id, method="genetic_algorithm", status="running")
    cj = ComparisonJobModel(topology_id=mem.topology_id, status="pending")
    db_session.add_all([oj, cj])
    db_session.commit()

    rec = recover_interrupted_jobs(db_session)
    assert rec["optimization_jobs_recovered"] == 1
    assert rec["comparison_jobs_recovered"] == 1

    db_session.refresh(oj)
    db_session.refresh(cj)
    assert oj.status == "failed"
    assert "restart" in (oj.error_message or "").lower()
    assert cj.status == "failed"


def test_async_comparison_job_api_and_sync_guard(client):
    sample_payload = load_sample_payloads()[0].model_dump(mode="json")
    topo_id = client.post("/api/topology", json=sample_payload).json()["id"]

    # Oversized synchronous /compare must be rejected cleanly with HTTP 400
    over_sync = client.post(
        "/api/optimization/compare",
        json={
            "topology_id": topo_id,
            "evaluation_budget": 200,
            "repeats": 2,
        },
    )
    assert over_sync.status_code == 400

    # Non-blocking comparison job submission
    cmp_resp = client.post(
        "/api/optimization/compare/jobs",
        json={
            "topology_id": topo_id,
            "evaluation_budget": 30,
            "repeats": 1,
            "constraints": {"budget_multiplier": 1.8, "min_delivery_ratio": 0.9},
        },
    )
    assert cmp_resp.status_code == 202
    job_id = cmp_resp.json()["id"]

    data = None
    for _ in range(60):
        poll = client.get(f"/api/optimization/compare/jobs/{job_id}")
        assert poll.status_code == 200
        data = poll.json()
        assert 0.0 <= data["progress"] <= 1.0
        if data["status"] in {"completed", "failed", "cancelled"}:
            break
        time.sleep(0.1)

    assert data is not None and data["status"] == "completed"
    assert data["progress"] == 1.0
    assert data["result"] is not None
    assert len(data["result"]["methods"]) == 3

    # Executor status endpoint responds
    ex_status = client.get("/api/optimization/executor/status")
    assert ex_status.status_code == 200
    assert ex_status.json()["max_workers"] == 2
