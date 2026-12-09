"""Unit tests for SimulationEngine and FailureEngine."""

import pytest

from app.schemas.simulation import (
    FailureScenarioSpec,
    FailureScenarioType,
    FailureTestRequest,
    RoutingStrategy,
    SimulationRequest,
)
from app.schemas.topology import (
    DeviceType,
    LinkCreate,
    NodeCreate,
    TopologyCreate,
    TrafficDemandCreate,
)
from app.services.failure_engine import FailureEngine
from app.services.simulation_engine import SimulationEngine
from app.services.topology_manager import TopologyManager


def _bottleneck_topology(db_session):
    payload = TopologyCreate(
        name="Bottleneck Sim Topo",
        nodes=[
            NodeCreate(node_id="N1", name="Src", device_type=DeviceType.HOST),
            NodeCreate(node_id="N2", name="Mid1", device_type=DeviceType.ROUTER),
            NodeCreate(node_id="N3", name="Mid2", device_type=DeviceType.ROUTER),
            NodeCreate(node_id="N4", name="Dst", device_type=DeviceType.SERVER),
        ],
        links=[
            LinkCreate(link_id="L12", source="N1", target="N2", bandwidth_mbps=500, latency_ms=2.0, cost=200),
            LinkCreate(link_id="L24", source="N2", target="N4", bandwidth_mbps=500, latency_ms=2.0, cost=200),
            LinkCreate(link_id="L13", source="N1", target="N3", bandwidth_mbps=500, latency_ms=5.0, cost=200),
            LinkCreate(link_id="L34", source="N3", target="N4", bandwidth_mbps=500, latency_ms=5.0, cost=200),
        ],
        demands=[
            TrafficDemandCreate(demand_id="F1", source="N1", destination="N4", bandwidth_mbps=800, priority="high"),
            TrafficDemandCreate(demand_id="F2", source="N1", destination="N4", bandwidth_mbps=400, priority="low"),
        ],
    )
    topo = TopologyManager.create_topology(db_session, payload)
    return TopologyManager.to_in_memory(topo)


def test_capacity_enforcement_and_congestion_separation(db_session):
    mem = _bottleneck_topology(db_session)

    # Shortest latency without splitting caps at 500 Mbps (single path N1-N2-N4)
    res_single = SimulationEngine.run(
        mem, SimulationRequest(routing_strategy=RoutingStrategy.SHORTEST_LATENCY, allow_path_splitting=False)
    )
    assert res_single.total_delivered_mbps == pytest.approx(500.0)
    assert res_single.total_unmet_mbps == pytest.approx(700.0)
    assert "L12" in res_single.overloaded_links

    # Capacity-aware with splitting uses both paths up to 1000 Mbps total capacity, leaving 200 Mbps unmet
    res_split = SimulationEngine.run(
        mem, SimulationRequest(routing_strategy=RoutingStrategy.CAPACITY_AWARE, allow_path_splitting=True)
    )
    assert res_split.total_delivered_mbps == pytest.approx(1000.0)
    assert res_split.total_unmet_mbps == pytest.approx(200.0)
    assert res_split.average_base_latency_ms is not None
    assert res_split.average_congestion_delay_ms is not None
    assert res_split.average_congestion_delay_ms > 0.0
    assert res_split.average_end_to_end_latency_ms == pytest.approx(
        res_split.average_base_latency_ms + res_split.average_congestion_delay_ms, abs=1e-2
    )


def test_failure_injection_node_link_and_surge(db_session):
    mem = _bottleneck_topology(db_session)
    report = FailureEngine.run_failure_suite(
        mem,
        FailureTestRequest(
            include_systematic_single_link=True,
            custom_scenarios=[
                FailureScenarioSpec(
                    name="Node N2 Fail",
                    scenario_type=FailureScenarioType.SINGLE_NODE,
                    failed_nodes=["N2"],
                ),
                FailureScenarioSpec(
                    name="Half Bandwidth + Surge",
                    scenario_type=FailureScenarioType.COMBINED,
                    bandwidth_factor=0.5,
                    traffic_multiplier=1.5,
                    added_latency_ms=10.0,
                ),
            ],
        ),
    )

    assert report.scenarios_tested == 6  # 2 custom + 4 systematic single links
    n2_res = next(r for r in report.results if r.name == "Node N2 Fail")
    assert not n2_res.is_connected
    assert n2_res.total_delivered_mbps == pytest.approx(500.0)
    assert n2_res.performance_degradation_pct > 0

    comb_res = next(r for r in report.results if r.name == "Half Bandwidth + Surge")
    assert comb_res.total_delivered_mbps == pytest.approx(500.0)
    assert comb_res.average_latency_ms is not None
    assert comb_res.average_latency_ms > (report.baseline.average_end_to_end_latency_ms or 0.0)
