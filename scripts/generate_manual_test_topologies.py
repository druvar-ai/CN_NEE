"""Generate and validate the 15-case synthetic topology test library for NEE 2.0.

All generated networks are explicitly synthetic (`is_synthetic: true`).
Output: data/manual_test_topologies/
Does NOT modify data/nee.db.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data" / "manual_test_topologies"
sys.path.insert(0, str(ROOT / "backend"))

from app.schemas.simulation import RoutingStrategy, SimulationRequest  # noqa: E402
from app.schemas.topology import TopologyCreate  # noqa: E402
from app.services.network_analyzer import NetworkAnalyzer  # noqa: E402
from app.services.simulation_engine import SimulationEngine  # noqa: E402
from app.services.topology_manager import (  # noqa: E402
    InMemoryDemand,
    InMemoryLink,
    InMemoryNode,
    InMemoryTopology,
    TopologyManager,
)


def node(nid, name, dtype, x, y, cap=10000, cost=1500, loc="Synthetic"):
    return {
        "node_id": nid,
        "name": name,
        "device_type": dtype,
        "processing_capacity_mbps": float(cap),
        "status": "active",
        "location": loc,
        "cost": float(cost),
        "x": float(x),
        "y": float(y),
        "metadata_json": {"synthetic": True},
    }


def link(lid, src, dst, bw=1000, lat=3.0, cost=500, rel=0.998):
    return {
        "link_id": lid,
        "source": src,
        "target": dst,
        "bandwidth_mbps": float(bw),
        "latency_ms": float(lat),
        "cost": float(cost),
        "reliability": float(rel),
        "status": "active",
    }


def demand(did, src, dst, bw=200, prio="medium", pkt=1500, vol=10.0):
    return {
        "demand_id": did,
        "source": src,
        "destination": dst,
        "bandwidth_mbps": float(bw),
        "priority": prio,
        "packet_size_bytes": int(pkt),
        "volume_gb": float(vol),
    }


def scenario(sid, name, stype, config):
    return {
        "scenario_id": sid,
        "name": name,
        "scenario_type": stype,
        "config_json": config,
    }


def base_topo(slug, name, desc, nodes, links, demands, scenarios, category, purpose, expected, opt_settings, limitations=""):
    return {
        "slug": slug,
        "payload": {
            "name": name,
            "description": desc,
            "is_directed": False,
            "is_synthetic": True,
            "metadata_json": {
                "data_origin": "synthetic_manual_test_library",
                "fixture_id": slug,
                "category": category,
                "units": {
                    "bandwidth": "Mbps",
                    "latency": "ms",
                    "cost": "abstract cost units (USD-like)",
                    "reliability": "probability (0, 1]",
                    "packet_size": "bytes",
                    "volume": "GB",
                },
            },
            "nodes": nodes,
            "links": links,
            "demands": demands,
            "failure_scenarios": scenarios,
        },
        "purpose": purpose,
        "expected": expected,
        "opt_settings": opt_settings,
        "limitations": limitations or "Synthetic test fixture; not a measured real-world network.",
    }


def build_fixtures():
    fixtures = []

    # 01 Linear Bus
    fixtures.append(base_topo(
        "01_linear_bus",
        "01 Linear Bus (Synthetic)",
        "5-node daisy-chain bus where every internal node is an articulation point and every link is a bridge.",
        [node(f"N{i}", f"Bus Node {i}", "Switch" if i in (2, 3, 4) else "Host", 80 + i * 160, 220, 4000, 900) for i in range(1, 6)],
        [link(f"L{i}", f"N{i}", f"N{i+1}", 500, 2.5, 350, 0.996) for i in range(1, 5)],
        [demand("D1", "N1", "N5", 250, "high"), demand("D2", "N2", "N4", 180, "medium")],
        [scenario("bus_mid_fail", "Middle Link L2 Failure", "single_link", {"failed_links": ["L2"]})],
        "bus",
        "Demonstrate maximum structural fragility (all links are bridges; all interior nodes are SPOFs).",
        "4 bridges, 3 articulation points (N2, N3, N4), 0 redundant paths; failing L2 splits the network.",
        "Goal: Maximum Resilience; Budget: 1.4x baseline cost; Min Delivery: 0.95; Evaluations: 100.",
    ))

    # 02 Star
    fixtures.append(base_topo(
        "02_star",
        "02 Star Topology (Synthetic)",
        "Central core switch connected to 5 edge hosts. Single point of failure at HUB.",
        [node("HUB", "Central Hub Switch", "Switch", 420, 220, 10000, 1600)]
        + [node(f"H{i}", f"Edge Host {i}", "Host", x, y, 2000, 600) for i, (x, y) in enumerate([(160, 90), (680, 90), (740, 220), (680, 350), (160, 350)], 1)],
        [link(f"L{i}", "HUB", f"H{i}", 1000, 2.0, 400, 0.998) for i in range(1, 6)],
        [demand("D1", "H1", "H3", 300, "high"), demand("D2", "H2", "H5", 250, "medium"), demand("D3", "H4", "H1", 200, "low")],
        [scenario("star_hub_fail", "Central Hub Failure", "single_node", {"failed_nodes": ["HUB"]})],
        "star",
        "Verify single-node SPOF detection and hub failure collapse.",
        "1 articulation point (HUB), 5 bridges; failing HUB isolates all 5 hosts (delivery drops to 0%).",
        "Goal: Reliability Improvement; Budget: 1.5x baseline cost; Evaluations: 100.",
    ))

    # 03 Ring
    ring_coords = [(420, 70), (650, 160), (600, 360), (240, 360), (190, 160)]
    fixtures.append(base_topo(
        "03_ring",
        "03 Ring Topology (Synthetic)",
        "5-node bidirectional ring providing 2-edge connectivity with zero bridges or SPOFs.",
        [node(f"R{i}", f"Ring Router {i}", "Router", x, y, 8000, 1800) for i, (x, y) in enumerate(ring_coords, 1)],
        [link(f"L{i}", f"R{i}", f"R{(i % 5) + 1}", 800, 3.0, 520, 0.998) for i in range(1, 6)],
        [demand("D1", "R1", "R3", 320, "high"), demand("D2", "R2", "R5", 280, "medium"), demand("D3", "R4", "R1", 220, "low")],
        [scenario("ring_l1_fail", "Single Link L1 Failure", "single_link", {"failed_links": ["L1"]}),
         scenario("ring_dual_fail", "Dual Link Failure (Partition)", "multi_link", {"failed_links": ["L1", "L3"]})],
        "ring",
        "Show resilience to any single-link failure and vulnerability to simultaneous dual-link cuts.",
        "0 articulation points, 0 bridges, min edge cut = 2; survives single link failure, partitions on dual cut.",
        "Goal: Performance Optimization; Budget: 1.25x baseline cost; Evaluations: 100.",
    ))

    # 04 Full Mesh
    fm_coords = [(420, 60), (660, 170), (580, 380), (260, 380), (180, 170)]
    fm_links = []
    lid = 1
    for i in range(1, 6):
        for j in range(i + 1, 6):
            fm_links.append(link(f"L{lid}", f"M{i}", f"M{j}", 1000, 2.0 + 0.5 * ((i + j) % 3), 650, 0.999))
            lid += 1
    fixtures.append(base_topo(
        "04_full_mesh",
        "04 Full Mesh (Synthetic)",
        "5-node complete graph K5 (10 links). Maximum resilience, highest link cost baseline.",
        [node(f"M{i}", f"Mesh Router {i}", "Router", x, y, 12000, 2200) for i, (x, y) in enumerate(fm_coords, 1)],
        fm_links,
        [demand("D1", "M1", "M4", 400, "high"), demand("D2", "M2", "M5", 350, "high"), demand("D3", "M3", "M1", 300, "medium")],
        [scenario("fm_node_fail", "Core Node M1 Failure", "single_node", {"failed_nodes": ["M1"]})],
        "full_mesh",
        "Test cost-efficiency optimization when resilience is already saturated.",
        "0 articulation points, 0 bridges, min edge cut = 4, density = 1.0.",
        "Goal: Cost-Efficient Optimization; Budget: 1.0x baseline cost; Evaluations: 100.",
    ))

    # 05 Tree
    fixtures.append(base_topo(
        "05_tree",
        "05 Hierarchical Tree (Synthetic)",
        "7-node 3-tier binary tree (Root -> Agg -> Access). Every link is a bridge.",
        [
            node("ROOT", "Root Gateway", "Gateway", 420, 60, 10000, 2200),
            node("A1", "Aggregation Left", "Router", 240, 190, 8000, 1600),
            node("A2", "Aggregation Right", "Router", 600, 190, 8000, 1600),
            node("SW1", "Access Switch 1", "Switch", 120, 340, 4000, 900),
            node("SW2", "Access Switch 2", "Switch", 320, 340, 4000, 900),
            node("SW3", "Access Switch 3", "Switch", 520, 340, 4000, 900),
            node("SW4", "Access Switch 4", "Switch", 720, 340, 4000, 900),
        ],
        [
            link("L1", "ROOT", "A1", 1000, 2.5, 550),
            link("L2", "ROOT", "A2", 1000, 2.5, 550),
            link("L3", "A1", "SW1", 500, 3.0, 380),
            link("L4", "A1", "SW2", 500, 3.0, 380),
            link("L5", "A2", "SW3", 500, 3.0, 380),
            link("L6", "A2", "SW4", 500, 3.0, 380),
        ],
        [
            demand("D1", "SW1", "SW4", 260, "high"),
            demand("D2", "SW2", "ROOT", 220, "medium"),
            demand("D3", "SW3", "SW1", 200, "medium"),
        ],
        [scenario("tree_agg_fail", "Aggregation A1 Failure", "single_node", {"failed_nodes": ["A1"]})],
        "tree",
        "Demonstrate classic hierarchical single-parent vulnerability.",
        "6 bridges, 3 articulation points (ROOT, A1, A2); losing A1 isolates SW1 and SW2.",
        "Goal: Maximum Resilience; Budget: 1.35x baseline cost; Evaluations: 100.",
    ))

    # 06 Hybrid
    fixtures.append(base_topo(
        "06_hybrid",
        "06 Hybrid Ring-Star (Synthetic)",
        "4-node core ring combined with a star branch and dual-homed server.",
        [
            node("R1", "Core R1", "Router", 260, 120, 10000, 2000),
            node("R2", "Core R2", "Router", 480, 120, 10000, 2000),
            node("R3", "Core R3", "Router", 480, 280, 10000, 2000),
            node("R4", "Core R4", "Router", 260, 280, 10000, 2000),
            node("SW1", "Branch Switch", "Switch", 700, 160, 4000, 950),
            node("H1", "Branch Host 1", "Host", 860, 90, 2000, 500),
            node("H2", "Branch Host 2", "Host", 860, 240, 2000, 500),
            node("SRV1", "App Server", "Server", 100, 200, 8000, 1900),
        ],
        [
            link("L1", "R1", "R2", 1000, 2.0, 600),
            link("L2", "R2", "R3", 1000, 2.0, 600),
            link("L3", "R3", "R4", 1000, 2.0, 600),
            link("L4", "R4", "R1", 1000, 2.0, 600),
            link("L5", "R2", "SW1", 500, 3.5, 420),
            link("L6", "SW1", "H1", 500, 2.0, 300),
            link("L7", "SW1", "H2", 500, 2.0, 300),
            link("L8", "R1", "SRV1", 1000, 1.5, 500),
            link("L9", "R4", "SRV1", 1000, 1.5, 500),
        ],
        [
            demand("D1", "H1", "SRV1", 260, "high"),
            demand("D2", "H2", "SRV1", 240, "medium"),
            demand("D3", "R3", "SRV1", 300, "high"),
        ],
        [scenario("hyb_bridge_fail", "Branch Uplink L5 Failure", "single_link", {"failed_links": ["L5"]})],
        "hybrid",
        "Contrast resilient ring core + dual-homed server against fragile star branch.",
        "Bridges only on branch side (L5, L6, L7); ring core has zero bridges.",
        "Goal: Balanced Optimization; Budget: 1.25x baseline cost; Evaluations: 100.",
    ))

    # 07 Partial Mesh
    fixtures.append(base_topo(
        "07_partial_mesh",
        "07 Partial Mesh (Synthetic)",
        "6-node regional partial mesh with asymmetric link capacities.",
        [
            node("R1", "North Hub", "Router", 220, 100, 12000, 2400),
            node("R2", "East Hub", "Router", 520, 90, 12000, 2400),
            node("R3", "South-East", "Router", 640, 270, 8000, 1800),
            node("R4", "South", "Router", 420, 360, 8000, 1800),
            node("R5", "West", "Router", 160, 270, 8000, 1800),
            node("GW1", "Internet Gateway", "Gateway", 360, 210, 15000, 2800),
        ],
        [
            link("L1", "R1", "R2", 1000, 4.0, 680),
            link("L2", "R2", "R3", 800, 3.5, 560),
            link("L3", "R3", "R4", 600, 4.5, 480),
            link("L4", "R4", "R5", 600, 4.0, 470),
            link("L5", "R5", "R1", 800, 3.0, 550),
            link("L6", "R1", "GW1", 1200, 2.0, 740),
            link("L7", "R2", "GW1", 1000, 2.5, 690),
            link("L8", "R4", "GW1", 600, 3.0, 500),
        ],
        [
            demand("D1", "R3", "GW1", 450, "high"),
            demand("D2", "R5", "R2", 380, "high"),
            demand("D3", "R4", "R1", 300, "medium"),
            demand("D4", "R5", "GW1", 320, "medium"),
        ],
        [scenario("pm_gw_link", "Gateway Link L6 Failure", "single_link", {"failed_links": ["L6"]})],
        "partial_mesh",
        "Baseline optimization test on a realistic partial-mesh WAN topology.",
        "0 articulation points, 0 bridges, 2-connected; good candidate for capacity/latency tuning.",
        "Goal: Balanced Optimization; Budget: 1.2x baseline cost; Evaluations: 100.",
    ))

    # 08 Disconnected Network (Negative Validation Fixture)
    fixtures.append(base_topo(
        "08_disconnected_network",
        "08 Disconnected Network (Negative Fixture)",
        "Two isolated islands with cross-island demand. Tests disconnected graph detection and validation warnings.",
        [
            node("A1", "Island A Router 1", "Router", 160, 160, 6000, 1400),
            node("A2", "Island A Switch", "Switch", 160, 320, 4000, 900),
            node("B1", "Island B Router 1", "Router", 580, 160, 6000, 1400),
            node("B2", "Island B Server", "Server", 580, 320, 6000, 1800),
        ],
        [
            link("L1", "A1", "A2", 1000, 2.0, 450),
            link("L2", "B1", "B2", 1000, 2.0, 450),
        ],
        [
            demand("D1", "A2", "B2", 300, "high"),
            demand("D2", "A1", "A2", 150, "low"),
        ],
        [scenario("disc_l1", "Island A Link Failure", "single_link", {"failed_links": ["L1"]})],
        "negative_validation",
        "Negative validation test: verify disconnected components and unreachable cross-island demand (D1).",
        "2 connected components; D1 cannot be delivered (delivery ratio < 1.0); flagged invalid/infeasible.",
        "Expect validation warning on import/validate and repair or infeasibility during optimization.",
        "Negative validation fixture: intentionally disconnected. Do not treat as a healthy baseline.",
    ))

    # 09 Single Bridge Bottleneck
    fixtures.append(base_topo(
        "09_single_bridge_bottleneck",
        "09 Single Bridge Bottleneck (Synthetic)",
        "Two resilient triangles joined by a single 300 Mbps bridge link L7 carrying 500 Mbps of demand.",
        [
            node("L_R1", "West Core 1", "Router", 160, 120, 8000, 1800),
            node("L_R2", "West Core 2", "Router", 160, 320, 8000, 1800),
            node("L_GW", "West Gateway", "Gateway", 320, 220, 10000, 2200),
            node("R_GW", "East Gateway", "Gateway", 560, 220, 10000, 2200),
            node("R_R1", "East Core 1", "Router", 720, 120, 8000, 1800),
            node("R_R2", "East Core 2", "Router", 720, 320, 8000, 1800),
        ],
        [
            link("L1", "L_R1", "L_R2", 1000, 2.0, 500),
            link("L2", "L_R1", "L_GW", 1000, 2.0, 500),
            link("L3", "L_R2", "L_GW", 1000, 2.0, 500),
            link("L4", "R_GW", "R_R1", 1000, 2.0, 500),
            link("L5", "R_GW", "R_R2", 1000, 2.0, 500),
            link("L6", "R_R1", "R_R2", 1000, 2.0, 500),
            link("L7", "L_GW", "R_GW", 300, 8.0, 420, 0.992),
        ],
        [
            demand("D1", "L_R1", "R_R1", 280, "high"),
            demand("D2", "L_R2", "R_R2", 220, "high"),
        ],
        [scenario("bridge_cut", "Cut Inter-Site Bridge L7", "single_link", {"failed_links": ["L7"]})],
        "bottleneck",
        "Verify bridge detection, congestion saturation on L7, and optimization adding parallel bypass links.",
        "1 bridge (L7), 2 articulation points (L_GW, R_GW), max utilization = 100%, delivery < 100%.",
        "Goal: Congestion Reduction or Maximum Resilience; Budget: 1.3x baseline; Min Delivery: 0.95.",
    ))

    # 10 Overloaded Network
    fixtures.append(base_topo(
        "10_overloaded_network",
        "10 Overloaded Network (Synthetic)",
        "4-node diamond where total demand far exceeds available link bandwidth (severe congestion).",
        [
            node("S1", "Source Router", "Router", 140, 220, 10000, 2000),
            node("U1", "Upper Transit", "Router", 420, 100, 6000, 1500),
            node("U2", "Lower Transit", "Router", 420, 340, 6000, 1500),
            node("D1", "Destination Server", "Server", 700, 220, 10000, 2200),
        ],
        [
            link("L1", "S1", "U1", 200, 3.0, 350),
            link("L2", "U1", "D1", 200, 3.0, 350),
            link("L3", "S1", "U2", 200, 4.0, 350),
            link("L4", "U2", "D1", 200, 4.0, 350),
        ],
        [
            demand("DM1", "S1", "D1", 400, "high"),
            demand("DM2", "S1", "D1", 350, "medium"),
            demand("DM3", "U1", "U2", 200, "low"),
        ],
        [scenario("ovl_surge", "1.5x Surge on Overloaded Diamond", "traffic_surge", {"traffic_multiplier": 1.5})],
        "congestion",
        "Contrast shortest_latency vs ecmp vs capacity_aware under heavy oversubscription.",
        "Severe congestion (100% util on active paths); capacity_aware delivers more traffic than shortest_latency.",
        "Goal: Congestion Reduction; Budget: 1.8x baseline cost (capacity upgrades needed); Evaluations: 100.",
    ))

    # 11 Campus Network
    fixtures.append(base_topo(
        "11_campus_network",
        "11 Campus Network (Synthetic)",
        "8-node university campus with gateway, dual core routers, 3 building switches, and 2 servers.",
        [
            node("GW1", "ISP Edge Gateway", "Gateway", 80, 220, 10000, 2200, "NOC"),
            node("R1", "Core North", "Router", 280, 120, 12000, 2800, "Core-A"),
            node("R2", "Core South", "Router", 280, 320, 12000, 2800, "Core-B"),
            node("SW1", "Engineering Switch", "Switch", 500, 80, 5000, 1100, "Eng"),
            node("SW2", "Science Switch", "Switch", 500, 220, 5000, 1100, "Sci"),
            node("SW3", "Library Switch", "Switch", 500, 360, 4000, 950, "Lib"),
            node("SRV1", "LMS Server", "Server", 720, 140, 6000, 1800, "DC-1"),
            node("SRV2", "DB Server", "Server", 720, 300, 6000, 2000, "DC-2"),
        ],
        [
            link("L1", "GW1", "R1", 1000, 2.5, 720, 0.999),
            link("L2", "R1", "R2", 1000, 2.0, 700, 0.999),
            link("L3", "R1", "SW1", 500, 3.5, 460, 0.997),
            link("L4", "R1", "SW2", 1000, 4.0, 750, 0.998),
            link("L5", "R2", "SW2", 500, 3.5, 460, 0.997),
            link("L6", "R2", "SW3", 500, 4.5, 490, 0.996),
            link("L7", "SW1", "SRV1", 1000, 2.0, 710, 0.999),
            link("L8", "SW2", "SRV1", 500, 3.0, 450, 0.998),
            link("L9", "R2", "SRV2", 500, 4.0, 480, 0.997),
        ],
        [
            demand("D1", "SW1", "GW1", 380, "high", 1500, 45.0),
            demand("D2", "SW2", "SRV1", 420, "high", 1400, 60.0),
            demand("D3", "SW3", "SRV2", 340, "medium", 1500, 30.0),
            demand("D4", "SW3", "GW1", 280, "medium", 1200, 22.0),
            demand("D5", "SRV1", "SRV2", 320, "high", 1500, 80.0),
        ],
        [
            scenario("c_r2_fail", "Core R2 Failure", "single_node", {"failed_nodes": ["R2"]}),
            scenario("c_l6_fail", "Library Bridge L6 Failure", "single_link", {"failed_links": ["L6"]}),
            scenario("c_surge", "Exam Week 1.5x Surge", "traffic_surge", {"traffic_multiplier": 1.5}),
        ],
        "campus",
        "Primary demonstration topology for viva & faculty walkthrough.",
        "Contains bridge links (L1, L6, L9) and articulation points; optimization adds redundancy cleanly.",
        "Goal: Balanced Optimization; Budget: 1.25x baseline cost; Min Delivery: 0.95; Evaluations: 100.",
    ))

    # 12 Enterprise Network
    fixtures.append(base_topo(
        "12_enterprise_network",
        "12 Enterprise Branch Network (Synthetic)",
        "10-node HQ + 2 branch offices connected via dual WAN gateways.",
        [
            node("HQ_GW1", "HQ Edge GW1", "Gateway", 160, 120, 15000, 2800, "HQ"),
            node("HQ_GW2", "HQ Edge GW2", "Gateway", 160, 320, 15000, 2800, "HQ"),
            node("HQ_R1", "HQ Core 1", "Router", 360, 120, 16000, 3000, "HQ"),
            node("HQ_R2", "HQ Core 2", "Router", 360, 320, 16000, 3000, "HQ"),
            node("HQ_SW1", "HQ Floor 1", "Switch", 560, 90, 8000, 1200, "HQ"),
            node("HQ_SW2", "HQ Floor 2", "Switch", 560, 220, 8000, 1200, "HQ"),
            node("HQ_SRV", "ERP Server", "Server", 760, 160, 12000, 2600, "HQ-DC"),
            node("BR1_R", "Branch 1 Router", "Router", 560, 370, 6000, 1600, "BR1"),
            node("BR2_R", "Branch 2 Router", "Router", 760, 370, 6000, 1600, "BR2"),
            node("BR2_H", "Branch 2 Host", "Host", 900, 300, 2000, 600, "BR2"),
        ],
        [
            link("L1", "HQ_GW1", "HQ_R1", 1500, 2.0, 820, 0.999),
            link("L2", "HQ_GW2", "HQ_R2", 1500, 2.0, 820, 0.999),
            link("L3", "HQ_GW1", "HQ_GW2", 1000, 1.5, 650, 0.999),
            link("L4", "HQ_R1", "HQ_R2", 1500, 1.5, 780, 0.999),
            link("L5", "HQ_R1", "HQ_SW1", 1000, 2.0, 560),
            link("L6", "HQ_R2", "HQ_SW2", 1000, 2.0, 560),
            link("L7", "HQ_R1", "HQ_SW2", 800, 2.5, 500),
            link("L8", "HQ_SW1", "HQ_SRV", 1000, 1.5, 600),
            link("L9", "HQ_SW2", "HQ_SRV", 1000, 1.5, 600),
            link("L10", "HQ_R2", "BR1_R", 500, 12.0, 620, 0.995),
            link("L11", "BR1_R", "BR2_R", 400, 8.0, 540, 0.995),
            link("L12", "BR2_R", "BR2_H", 500, 2.0, 320, 0.998),
        ],
        [
            demand("D1", "BR1_R", "HQ_SRV", 320, "high"),
            demand("D2", "BR2_H", "HQ_SRV", 280, "high"),
            demand("D3", "HQ_SW1", "HQ_GW1", 400, "medium"),
            demand("D4", "BR2_R", "HQ_GW2", 260, "medium"),
        ],
        [
            scenario("ent_wan_cut", "WAN Uplink L10 Failure", "single_link", {"failed_links": ["L10"]}),
            scenario("ent_lat_spike", "Branch Latency Spike", "latency_increase", {"failed_links": ["L10", "L11"], "latency_multiplier": 3.0}),
        ],
        "enterprise",
        "Test multi-site enterprise optimization where HQ is redundant but branches are daisy-chained.",
        "Branch tail (L10, L11, L12) forms bridges; HQ core is 2-connected.",
        "Goal: Balanced or Reliability; Budget: 1.3x baseline; Min Delivery: 0.95; Evaluations: 100.",
    ))

    # 13 Data Center Network (Leaf-Spine)
    fixtures.append(base_topo(
        "13_data_center_network",
        "13 Data Center Leaf-Spine (Synthetic)",
        "10-node 2-tier leaf-spine fabric (2 spines, 4 leaves, 4 servers).",
        [
            node("SP1", "Spine 1", "Router", 300, 90, 40000, 4200, "Row-A"),
            node("SP2", "Spine 2", "Router", 620, 90, 40000, 4200, "Row-B"),
            node("LF1", "Leaf 1", "Switch", 140, 240, 20000, 2200, "Rack-1"),
            node("LF2", "Leaf 2", "Switch", 360, 240, 20000, 2200, "Rack-2"),
            node("LF3", "Leaf 3", "Switch", 580, 240, 20000, 2200, "Rack-3"),
            node("LF4", "Leaf 4", "Switch", 800, 240, 20000, 2200, "Rack-4"),
            node("S1", "Compute 1", "Server", 140, 380, 10000, 1800, "Rack-1"),
            node("S2", "Compute 2", "Server", 360, 380, 10000, 1800, "Rack-2"),
            node("S3", "Storage 1", "Server", 580, 380, 10000, 2000, "Rack-3"),
            node("S4", "Storage 2", "Server", 800, 380, 10000, 2000, "Rack-4"),
        ],
        [
            link("L1", "SP1", "LF1", 2000, 0.5, 900, 0.9995),
            link("L2", "SP1", "LF2", 2000, 0.5, 900, 0.9995),
            link("L3", "SP1", "LF3", 2000, 0.5, 900, 0.9995),
            link("L4", "SP1", "LF4", 2000, 0.5, 900, 0.9995),
            link("L5", "SP2", "LF1", 2000, 0.5, 900, 0.9995),
            link("L6", "SP2", "LF2", 2000, 0.5, 900, 0.9995),
            link("L7", "SP2", "LF3", 2000, 0.5, 900, 0.9995),
            link("L8", "SP2", "LF4", 2000, 0.5, 900, 0.9995),
            link("L9", "LF1", "S1", 1000, 0.3, 450, 0.999),
            link("L10", "LF2", "S2", 1000, 0.3, 450, 0.999),
            link("L11", "LF3", "S3", 1000, 0.3, 450, 0.999),
            link("L12", "LF4", "S4", 1000, 0.3, 450, 0.999),
        ],
        [
            demand("D1", "S1", "S3", 800, "high"),
            demand("D2", "S2", "S4", 750, "high"),
            demand("D3", "S1", "S4", 600, "medium"),
            demand("D4", "S2", "S3", 550, "medium"),
        ],
        [
            scenario("dc_sp1_fail", "Spine SP1 Failure", "single_node", {"failed_nodes": ["SP1"]}),
            scenario("dc_bw_deg", "Spine Uplink 50% Degradation", "bandwidth_reduction", {"failed_links": ["L1", "L5"], "bandwidth_factor": 0.5}),
        ],
        "datacenter",
        "Test high-bandwidth low-latency fabric and tight-budget agent trade-offs.",
        "Spine-leaf core is 2-connected; server-to-leaf links are bridges.",
        "Goal: Performance or Cost-Efficient; Budget: 1.2x baseline; Evaluations: 100.",
    ))

    # 14 Redundant Backbone
    fixtures.append(base_topo(
        "14_redundant_backbone",
        "14 Redundant Backbone (Synthetic)",
        "6-node 3-connected backbone with dual paths between every pair of core POPs.",
        [
            node("POP1", "POP West", "Router", 140, 220, 20000, 3200),
            node("POP2", "POP North-West", "Router", 320, 90, 20000, 3200),
            node("POP3", "POP South-West", "Router", 320, 350, 20000, 3200),
            node("POP4", "POP North-East", "Router", 580, 90, 20000, 3200),
            node("POP5", "POP South-East", "Router", 580, 350, 20000, 3200),
            node("POP6", "POP East", "Router", 760, 220, 20000, 3200),
        ],
        [
            link("L1", "POP1", "POP2", 2000, 5.0, 900, 0.999),
            link("L2", "POP1", "POP3", 2000, 5.0, 900, 0.999),
            link("L3", "POP1", "POP4", 1500, 9.0, 1100, 0.998),
            link("L4", "POP2", "POP3", 1500, 4.0, 800, 0.999),
            link("L5", "POP2", "POP4", 2000, 6.0, 950, 0.999),
            link("L6", "POP3", "POP5", 2000, 6.0, 950, 0.999),
            link("L7", "POP4", "POP5", 1500, 4.0, 800, 0.999),
            link("L8", "POP4", "POP6", 2000, 5.0, 900, 0.999),
            link("L9", "POP5", "POP6", 2000, 5.0, 900, 0.999),
            link("L10", "POP3", "POP6", 1500, 9.0, 1100, 0.998),
        ],
        [
            demand("D1", "POP1", "POP6", 900, "high"),
            demand("D2", "POP2", "POP5", 700, "high"),
            demand("D3", "POP3", "POP4", 600, "medium"),
        ],
        [scenario("bb_dual_fail", "Dual Core Link Failure", "multi_link", {"failed_links": ["L1", "L5"]})],
        "backbone",
        "Verify 3-edge-connectivity resilience under dual link failure.",
        "0 bridges, 0 articulation points, min edge cut >= 3; full delivery retained under dual link cut.",
        "Goal: Cost-Efficient Optimization; Budget: 1.05x baseline cost; Evaluations: 100.",
    ))

    # 15 Infeasible Budget Scenario (Negative Validation Fixture)
    fixtures.append(base_topo(
        "15_infeasible_budget_scenario",
        "15 Infeasible Budget Scenario (Negative Fixture)",
        "Fragile 4-node chain with severe under-capacity and an intentionally tiny budget target.",
        [
            node("G1", "Edge GW", "Gateway", 120, 220, 8000, 2000),
            node("R1", "Router 1", "Router", 320, 220, 8000, 2000),
            node("R2", "Router 2", "Router", 520, 220, 8000, 2000),
            node("S1", "Target Server", "Server", 720, 220, 8000, 2000),
        ],
        [
            link("L1", "G1", "R1", 100, 5.0, 300, 0.995),
            link("L2", "R1", "R2", 100, 5.0, 300, 0.995),
            link("L3", "R2", "S1", 100, 5.0, 300, 0.995),
        ],
        [
            demand("D1", "G1", "S1", 500, "high"),
        ],
        [scenario("inf_l2", "Chain Link L2 Failure", "single_link", {"failed_links": ["L2"]})],
        "negative_validation",
        "Negative constraint test: verify infeasible candidate rejection under an impossible infrastructure budget (e.g. 500 total or 0.1x baseline) with min_delivery=0.95.",
        "Baseline delivery ratio is 20% (100/500 Mbps); with tight budget, no candidate can meet min_delivery=0.95 — engine/agent must return no_feasible_solution_found rather than accepting an invalid topology.",
        "Set max_cost = 1000 (below baseline 8900), min_delivery_ratio = 0.95, Evaluations = 60.",
        "Negative test fixture: intentionally infeasible when paired with a low infrastructure budget.",
    ))

    return fixtures


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fixtures = build_fixtures()
    summary_rows = []

    for fx in fixtures:
        slug = fx["slug"]
        payload = fx["payload"]

        # Validate strictly against TopologyCreate Pydantic schema
        model = TopologyCreate.model_validate(payload)
        val = TopologyManager.validate_components(
            model.nodes, model.links, model.demands, model.is_directed
        )

        # Build in-memory snapshot for deterministic analysis & simulation verification
        mem = InMemoryTopology(
            topology_id=slug,
            name=model.name,
            is_directed=model.is_directed,
            nodes={n.node_id: InMemoryNode(**n.model_dump()) for n in model.nodes},
            links={l.link_id: InMemoryLink(**l.model_dump()) for l in model.links},
            demands=[InMemoryDemand(**d.model_dump()) for d in model.demands],
        )
        rep = NetworkAnalyzer.analyze(mem, include_heavy_metrics=True)
        sim = SimulationEngine.run(
            mem, SimulationRequest(routing_strategy=RoutingStrategy.CAPACITY_AWARE, random_seed=42)
        )

        # Write native TopologyCreate JSON file
        out_file = OUT_DIR / f"{slug}.json"
        out_file.write_text(json.dumps(model.model_dump(mode="json"), indent=2) + "\n", encoding="utf-8")

        total_cost = sum(n.cost for n in model.nodes) + sum(l.cost for l in model.links)
        max_util_pct = sim.max_link_utilization * 100.0 if sim.max_link_utilization <= 1.5 else sim.max_link_utilization
        summary_rows.append({
            "slug": slug,
            "file": f"{slug}.json",
            "name": model.name,
            "category": model.metadata_json.get("category", ""),
            "nodes": len(model.nodes),
            "links": len(model.links),
            "demands": len(model.demands),
            "scenarios": len(model.failure_scenarios),
            "total_cost": round(total_cost, 2),
            "valid": val.valid,
            "components": val.connected_components,
            "bridges": len(rep.bridge_links),
            "articulation_points": len(rep.articulation_points),
            "delivery_ratio": round(sim.delivery_ratio, 4),
            "avg_latency_ms": round(sim.average_end_to_end_latency_ms, 2),
            "max_util_pct": round(max_util_pct, 1),
            "warnings": val.warnings,
            "errors": val.errors,
            "purpose": fx["purpose"],
            "expected": fx["expected"],
            "opt_settings": fx["opt_settings"],
            "limitations": fx["limitations"],
        })
        print(
            f"OK {slug:30s} N={len(model.nodes):2d} L={len(model.links):2d} "
            f"valid={str(val.valid):5s} comp={val.connected_components} "
            f"br={len(rep.bridge_links)} ap={len(rep.articulation_points)} "
            f"deliv={sim.delivery_ratio:.3f} util={max_util_pct:.1f}% "
            f"cost={total_cost:.0f}"
        )

    # Save catalog JSON (also consumed by offline HTML guide generator)
    (OUT_DIR / "catalog.json").write_text(json.dumps(summary_rows, indent=2) + "\n", encoding="utf-8")

    # Write README.md catalog
    lines = [
        "# NEE 2.0 Manual Test Topology Library",
        "",
        "All topologies in this directory are **explicitly synthetic** fixtures formatted in NEE's native JSON import schema (`TopologyCreate`, imported via **Topology Designer -> Import JSON** or `POST /api/topology/import`).",
        "",
        "Units: bandwidth in `Mbps`, latency in `ms`, cost in abstract cost units, reliability in `(0, 1]`, packet size in `bytes`, volume in `GB`.",
        "",
        "| Fixture | Nodes | Links | Demands | Cost | Valid | Comp | Bridges | APs | Delivery | Max Util | Category |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
    ]
    for r in summary_rows:
        lines.append(
            f"| [`{r['file']}`]({r['file']}) | {r['nodes']} | {r['links']} | {r['demands']} | {r['total_cost']:.0f} | "
            f"{'Yes' if r['valid'] else 'No (Negative)'} | {r['components']} | {r['bridges']} | {r['articulation_points']} | "
            f"{r['delivery_ratio']*100:.1f}% | {r['max_util_pct']:.1f}% | `{r['category']}` |"
        )
    lines.extend([
        "",
        "> **Negative Validation Fixtures:** `08_disconnected_network.json` is intentionally disconnected and `15_infeasible_budget_scenario.json` is intentionally under-provisioned to test rejection/infeasibility handling when paired with tight budgets.",
    ])
    (OUT_DIR / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"GENERATED {len(summary_rows)} FIXTURES IN {OUT_DIR}")


if __name__ == "__main__":
    main()
