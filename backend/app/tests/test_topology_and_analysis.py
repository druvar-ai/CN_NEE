"""Unit tests for TopologyManager and NetworkAnalyzer."""

import pytest

from app.schemas.topology import (
    DeviceType,
    LinkCreate,
    NodeCreate,
    TopologyCreate,
    TrafficDemandCreate,
)
from app.services.network_analyzer import NetworkAnalyzer
from app.services.topology_manager import (
    TopologyManager,
    TopologyNotFoundError,
    TopologyValidationError,
)


def _sample_topology_payload() -> TopologyCreate:
    # A-B-C-D chain + B-E-D high-latency path + D-F bridge stub
    return TopologyCreate(
        name="Test Graph",
        nodes=[
            NodeCreate(node_id="A", name="Node A", device_type=DeviceType.GATEWAY, cost=500),
            NodeCreate(node_id="B", name="Node B", device_type=DeviceType.ROUTER, cost=1000),
            NodeCreate(node_id="C", name="Node C", device_type=DeviceType.ROUTER, cost=1000),
            NodeCreate(node_id="D", name="Node D", device_type=DeviceType.SWITCH, cost=800),
            NodeCreate(node_id="E", name="Node E", device_type=DeviceType.ROUTER, cost=1000),
            NodeCreate(node_id="F", name="Node F", device_type=DeviceType.SERVER, cost=1200),
        ],
        links=[
            LinkCreate(link_id="L1", source="A", target="B", bandwidth_mbps=1000, latency_ms=2.0, cost=200),
            LinkCreate(link_id="L2", source="B", target="C", bandwidth_mbps=1000, latency_ms=2.0, cost=200),
            LinkCreate(link_id="L3", source="C", target="D", bandwidth_mbps=1000, latency_ms=2.0, cost=200),
            LinkCreate(link_id="L4", source="B", target="E", bandwidth_mbps=1000, latency_ms=20.0, cost=200),
            LinkCreate(link_id="L5", source="E", target="D", bandwidth_mbps=1000, latency_ms=20.0, cost=200),
            LinkCreate(link_id="L6", source="D", target="F", bandwidth_mbps=500, latency_ms=3.0, cost=150),
        ],
        demands=[
            TrafficDemandCreate(demand_id="D1", source="A", destination="F", bandwidth_mbps=200),
        ],
    )


def test_valid_topology_creation_and_node_link_removal(db_session):
    topo = TopologyManager.create_topology(db_session, _sample_topology_payload())
    assert len(topo.nodes) == 6
    assert len(topo.links) == 6

    # Remove link L6 -> F becomes disconnected
    TopologyManager.delete_link(db_session, topo.id, "L6")
    topo = TopologyManager.get_topology(db_session, topo.id)
    assert len(topo.links) == 5

    report = NetworkAnalyzer.analyze(TopologyManager.to_in_memory(topo))
    assert not report.is_connected
    assert report.connected_components == 2

    # Remove node C -> cascades connected links L2 and L3
    TopologyManager.delete_node(db_session, topo.id, "C")
    topo = TopologyManager.get_topology(db_session, topo.id)
    assert len(topo.nodes) == 5
    assert all(l.source != "C" and l.target != "C" for l in topo.links)

    with pytest.raises(TopologyNotFoundError):
        TopologyManager.delete_node(db_session, topo.id, "NON_EXISTENT")


def test_invalid_topology_and_duplicate_links_rejected(db_session):
    # Unknown endpoint
    bad_payload = TopologyCreate(
        name="Bad",
        nodes=[NodeCreate(node_id="A", name="A", device_type=DeviceType.ROUTER)],
        links=[LinkCreate(link_id="L1", source="A", target="Z", bandwidth_mbps=100, latency_ms=1, cost=10)],
    )
    with pytest.raises(TopologyValidationError):
        TopologyManager.create_topology(db_session, bad_payload)

    # Duplicate undirected link
    dup_payload = TopologyCreate(
        name="Dup",
        nodes=[
            NodeCreate(node_id="A", name="A", device_type=DeviceType.ROUTER),
            NodeCreate(node_id="B", name="B", device_type=DeviceType.ROUTER),
        ],
        links=[
            LinkCreate(link_id="L1", source="A", target="B", bandwidth_mbps=100, latency_ms=1, cost=10),
            LinkCreate(link_id="L2", source="B", target="A", bandwidth_mbps=200, latency_ms=2, cost=20),
        ],
    )
    with pytest.raises(TopologyValidationError, match="Duplicate link"):
        TopologyManager.create_topology(db_session, dup_payload)


def test_weighted_shortest_path_not_hop_count(db_session):
    # Path A-B-C-D is 3 hops (6 ms total), whereas A-B-E-D is 3 hops (42 ms);
    # make A-D direct link very high latency (50 ms, 1 hop) to verify latency beats hop count
    payload = _sample_topology_payload()
    payload.links.append(
        LinkCreate(link_id="L_SLOW_DIRECT", source="B", target="D", bandwidth_mbps=1000, latency_ms=50.0, cost=100)
    )
    topo = TopologyManager.create_topology(db_session, payload)
    report = NetworkAnalyzer.analyze(TopologyManager.to_in_memory(topo))

    af_summary = next(p for p in report.alternative_paths if p.source == "A" and p.destination == "F")
    # A->B(2)->C(2)->D(2)->F(3) = 9.0 ms (4 hops), beating A->B->D->F (55.0 ms, 3 hops)
    assert af_summary.shortest_latency_ms == pytest.approx(9.0)
    assert af_summary.hop_count_on_lowest_latency == 4


def test_articulation_points_bridges_and_centrality(db_session):
    topo = TopologyManager.create_topology(db_session, _sample_topology_payload())
    report = NetworkAnalyzer.analyze(TopologyManager.to_in_memory(topo))

    assert "B" in report.articulation_points
    assert "D" in report.articulation_points
    assert "L1" in report.bridge_links
    assert "L6" in report.bridge_links
    assert report.is_connected is True
    assert report.network_diameter_hops is not None
    assert report.average_shortest_path_latency_ms is not None

    node_map = {m.node_id: m for m in report.node_metrics}
    assert node_map["B"].betweenness_centrality > node_map["F"].betweenness_centrality
