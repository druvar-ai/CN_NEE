"""Deterministic multi-topology generator (10 Campus, 10 Enterprise, 10 Data-Center)."""

from __future__ import annotations

import random
import sys
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.topology_manager import (  # noqa: E402
    InMemoryDemand,
    InMemoryLink,
    InMemoryNode,
    InMemoryTopology,
)


def _add_link(
    links: Dict[str, InMemoryLink],
    u: str,
    v: str,
    bw: float,
    lat: float,
    rel: float = 0.998,
) -> None:
    for lk in links.values():
        if {lk.source, lk.target} == {u, v}:
            return
    lid = f"L{len(links) + 1}"
    cost = round(140.0 + 0.55 * bw + 14.0 * lat, 2)
    links[lid] = InMemoryLink(
        link_id=lid,
        source=u,
        target=v,
        bandwidth_mbps=bw,
        latency_ms=round(lat, 2),
        cost=cost,
        reliability=rel,
        status="active",
    )


def generate_campus_topologies(count: int = 10) -> List[Tuple[str, InMemoryTopology]]:
    """Generate 10 diverse Campus topologies (7..14 nodes, varying densities & traffic)."""
    results: List[Tuple[str, InMemoryTopology]] = []
    for idx in range(count):
        rng = random.Random(1000 + idx)
        n_core = 2 if idx < 6 else 3
        n_switches = 3 + (idx % 4)  # 3..6 switches
        n_servers = 2 + (idx % 3)   # 2..4 servers
        n_gw = 1 if idx % 3 != 2 else 2

        nodes: Dict[str, InMemoryNode] = {}
        for g in range(n_gw):
            nid = f"GW{g + 1}"
            nodes[nid] = InMemoryNode(nid, f"Gateway {g + 1}", "Gateway", 12000.0, cost=2200.0, x=60.0, y=120.0 + g * 180.0)
        for c in range(n_core):
            nid = f"R{c + 1}"
            nodes[nid] = InMemoryNode(nid, f"Core Router {c + 1}", "Router", 15000.0, cost=2800.0, x=240.0, y=90.0 + c * 150.0)
        for s in range(n_switches):
            nid = f"SW{s + 1}"
            nodes[nid] = InMemoryNode(nid, f"Bldg Switch {s + 1}", "Switch", 6000.0, cost=1050.0, x=460.0, y=60.0 + s * 95.0)
        for v in range(n_servers):
            nid = f"SRV{v + 1}"
            nodes[nid] = InMemoryNode(nid, f"Campus Server {v + 1}", "Server", 8000.0, cost=1900.0, x=680.0, y=100.0 + v * 130.0)

        links: Dict[str, InMemoryLink] = {}
        # Core interconnect (line or ring)
        for c in range(n_core - 1):
            _add_link(links, f"R{c + 1}", f"R{c + 2}", rng.choice([1000.0, 2500.0]), rng.uniform(1.5, 3.0), 0.999)
        if n_core >= 3 and idx % 2 == 1:
            _add_link(links, "R1", f"R{n_core}", 1000.0, 2.5, 0.999)

        # Gateways to core
        for g in range(n_gw):
            target_r = f"R{(g % n_core) + 1}"
            _add_link(links, f"GW{g + 1}", target_r, rng.choice([1000.0, 2500.0]), rng.uniform(2.0, 4.0), 0.999)
            if idx >= 5 and n_core >= 2 and g == 0:
                _add_link(links, f"GW{g + 1}", "R2", 500.0, 3.5, 0.998)

        # Switches connected to core (some dual-homed on denser variants, some single-homed bridges)
        for s in range(n_switches):
            primary_r = f"R{(s % n_core) + 1}"
            _add_link(links, primary_r, f"SW{s + 1}", rng.choice([500.0, 1000.0]), rng.uniform(2.5, 5.5), 0.997)
            if (s + idx) % 3 == 0 and n_core >= 2:
                alt_r = f"R{((s + 1) % n_core) + 1}"
                _add_link(links, alt_r, f"SW{s + 1}", 500.0, rng.uniform(3.0, 6.0), 0.997)
            if idx >= 4 and s > 0 and s % 2 == 0:
                _add_link(links, f"SW{s}", f"SW{s + 1}", 500.0, rng.uniform(2.5, 4.5), 0.997)

        # Servers to switches or core
        for v in range(n_servers):
            anchor = f"SW{(v % n_switches) + 1}" if v % 2 == 0 else f"R{(v % n_core) + 1}"
            _add_link(links, anchor, f"SRV{v + 1}", rng.choice([500.0, 1000.0]), rng.uniform(1.8, 4.2), 0.998)

        # Traffic demands
        demands: List[InMemoryDemand] = []
        sw_ids = [f"SW{s + 1}" for s in range(n_switches)]
        srv_ids = [f"SRV{v + 1}" for v in range(n_servers)]
        for d_i in range(n_switches + 2):
            src = sw_ids[d_i % len(sw_ids)]
            dst = "GW1" if d_i % 3 == 0 else srv_ids[d_i % len(srv_ids)]
            if src == dst:
                dst = "R1"
            bw = rng.choice([220.0, 280.0, 340.0, 420.0])
            prio = rng.choice(["high", "medium", "low"])
            demands.append(InMemoryDemand(f"CD{d_i + 1}", src, dst, bw, prio))

        tid = f"campus_{idx + 1:02d}"
        results.append(
            (
                "campus",
                InMemoryTopology(
                    topology_id=tid,
                    name=f"Synthetic Campus {idx + 1:02d}",
                    is_directed=False,
                    nodes=nodes,
                    links=links,
                    demands=demands,
                ),
            )
        )
    return results


def generate_enterprise_topologies(count: int = 10) -> List[Tuple[str, InMemoryTopology]]:
    """Generate 10 diverse Enterprise topologies (10..18 nodes, WAN/core/dist/access/servers)."""
    results: List[Tuple[str, InMemoryTopology]] = []
    for idx in range(count):
        rng = random.Random(2000 + idx)
        n_gw = 1 if idx % 4 == 0 else 2
        n_core = 2 if idx < 7 else 3
        n_dist = 2 + (idx % 3)   # 2..4 dist switches
        n_acc = 2 + (idx % 4)    # 2..5 access switches
        n_srv = 2 + (idx % 3)    # 2..4 servers

        nodes: Dict[str, InMemoryNode] = {}
        for g in range(n_gw):
            nid = f"GW{g + 1}"
            nodes[nid] = InMemoryNode(nid, f"WAN Edge {g + 1}", "Gateway", 12000.0, cost=2500.0, x=60.0, y=100.0 + g * 200.0)
        for c in range(n_core):
            nid = f"CR{c + 1}"
            nodes[nid] = InMemoryNode(nid, f"Core Router {c + 1}", "Router", 20000.0, cost=3500.0, x=240.0, y=90.0 + c * 150.0)
        for d in range(n_dist):
            nid = f"DS{d + 1}"
            nodes[nid] = InMemoryNode(nid, f"Dist Switch {d + 1}", "Switch", 8000.0, cost=1400.0, x=430.0, y=60.0 + d * 110.0)
        for a in range(n_acc):
            nid = f"AS{a + 1}"
            nodes[nid] = InMemoryNode(nid, f"Access Switch {a + 1}", "Switch", 4000.0, cost=850.0, x=620.0, y=50.0 + a * 90.0)
        for v in range(n_srv):
            nid = f"SRV{v + 1}"
            nodes[nid] = InMemoryNode(nid, f"Enterprise Server {v + 1}", "Server", 10000.0, cost=2200.0, x=800.0, y=90.0 + v * 130.0)

        links: Dict[str, InMemoryLink] = {}
        for c in range(n_core - 1):
            _add_link(links, f"CR{c + 1}", f"CR{c + 2}", 2500.0, rng.uniform(1.2, 2.2), 0.9995)
        for g in range(n_gw):
            _add_link(links, f"GW{g + 1}", f"CR{(g % n_core) + 1}", rng.choice([1000.0, 2500.0]), rng.uniform(1.8, 3.0), 0.999)

        for d in range(n_dist):
            _add_link(links, f"CR{(d % n_core) + 1}", f"DS{d + 1}", rng.choice([500.0, 1000.0]), rng.uniform(2.5, 4.5), 0.998)
            if (d + idx) % 2 == 0 and n_core >= 2:
                _add_link(links, f"CR{((d + 1) % n_core) + 1}", f"DS{d + 1}", 1000.0, rng.uniform(2.8, 4.8), 0.998)

        for a in range(n_acc):
            _add_link(links, f"DS{(a % n_dist) + 1}", f"AS{a + 1}", rng.choice([250.0, 500.0, 1000.0]), rng.uniform(2.0, 4.5), 0.997)
            if idx % 3 == 2 and a > 0 and n_dist >= 2:
                _add_link(links, f"DS{((a + 1) % n_dist) + 1}", f"AS{a + 1}", 500.0, 3.5, 0.997)

        for v in range(n_srv):
            anchor = f"DS{(v % n_dist) + 1}" if v % 2 == 0 else "SRV1"
            if anchor == f"SRV{v + 1}":
                anchor = "DS1"
            _add_link(links, anchor, f"SRV{v + 1}", rng.choice([500.0, 1000.0]), rng.uniform(1.5, 3.0), 0.999)

        demands: List[InMemoryDemand] = []
        acc_ids = [f"AS{a + 1}" for a in range(n_acc)]
        srv_ids = [f"SRV{v + 1}" for v in range(n_srv)]
        for k in range(n_acc + 3):
            src = acc_ids[k % len(acc_ids)]
            dst = "GW1" if k % 3 == 0 else srv_ids[k % len(srv_ids)]
            bw = rng.choice([200.0, 260.0, 340.0, 400.0])
            demands.append(InMemoryDemand(f"ED{k + 1}", src, dst, bw, rng.choice(["high", "medium", "low"])))

        tid = f"enterprise_{idx + 1:02d}"
        results.append(
            (
                "enterprise",
                InMemoryTopology(
                    topology_id=tid,
                    name=f"Synthetic Enterprise {idx + 1:02d}",
                    is_directed=False,
                    nodes=nodes,
                    links=links,
                    demands=demands,
                ),
            )
        )
    return results


def generate_datacenter_topologies(count: int = 10) -> List[Tuple[str, InMemoryTopology]]:
    """Generate 10 diverse Data-Center spine-leaf topologies (12..22 nodes)."""
    results: List[Tuple[str, InMemoryTopology]] = []
    for idx in range(count):
        rng = random.Random(3000 + idx)
        n_edge = 2
        n_spine = 2 + (idx % 3)     # 2..4 spines
        n_leaf = 3 + (idx % 4)      # 3..6 leaves
        n_srv = 5 + (idx % 6)       # 5..10 servers

        nodes: Dict[str, InMemoryNode] = {}
        for e in range(n_edge):
            nid = f"EDGE{e + 1}"
            nodes[nid] = InMemoryNode(nid, f"Border GW {e + 1}", "Gateway", 30000.0, cost=3800.0, x=180.0 + e * 320.0, y=40.0)
        for sp in range(n_spine):
            nid = f"SP{sp + 1}"
            nodes[nid] = InMemoryNode(nid, f"Spine {sp + 1}", "Router", 45000.0, cost=4500.0, x=120.0 + sp * 180.0, y=160.0)
        for lf in range(n_leaf):
            nid = f"LF{lf + 1}"
            nodes[nid] = InMemoryNode(nid, f"Leaf {lf + 1}", "Switch", 25000.0, cost=1800.0, x=80.0 + lf * 130.0, y=300.0)
        for sv in range(n_srv):
            nid = f"SRV{sv + 1}"
            nodes[nid] = InMemoryNode(nid, f"Host/Storage {sv + 1}", "Server", 15000.0, cost=2600.0, x=60.0 + sv * 90.0, y=430.0)

        links: Dict[str, InMemoryLink] = {}
        # Ensure every spine connects to at least one border edge, and edge1-sp2 bridges edge1/edge2
        for sp in range(n_spine):
            _add_link(links, f"EDGE{sp % n_edge + 1}", f"SP{sp + 1}", rng.choice([2500.0, 5000.0]), rng.uniform(1.0, 1.8), 0.9995)
        if n_spine >= 2:
            _add_link(links, "EDGE1", "SP2", 2500.0, 1.4, 0.999)
            _add_link(links, "EDGE2", "SP1", 2500.0, 1.4, 0.999)

        # Partial spine-leaf uplinks (so failure/congestion creates real optimization opportunities)
        for lf in range(n_leaf):
            sp1 = f"SP{(lf % n_spine) + 1}"
            _add_link(links, sp1, f"LF{lf + 1}", rng.choice([1000.0, 2500.0]), rng.uniform(0.8, 1.6), 0.999)
            if (lf + idx) % 2 == 0 and n_spine >= 2:
                sp2 = f"SP{((lf + 1) % n_spine) + 1}"
                _add_link(links, sp2, f"LF{lf + 1}", 2500.0, rng.uniform(1.0, 1.8), 0.999)

        # Servers single-homed or dual-homed to leaves
        for sv in range(n_srv):
            lf1 = f"LF{(sv % n_leaf) + 1}"
            _add_link(links, lf1, f"SRV{sv + 1}", rng.choice([1000.0, 2500.0]), rng.uniform(0.5, 1.2), 0.999)
            if idx >= 6 and sv % 3 == 0 and n_leaf >= 2:
                lf2 = f"LF{((sv + 1) % n_leaf) + 1}"
                _add_link(links, lf2, f"SRV{sv + 1}", 1000.0, 0.9, 0.999)

        demands: List[InMemoryDemand] = []
        srv_ids = [f"SRV{sv + 1}" for sv in range(n_srv)]
        for k in range(max(5, n_srv // 2 + 2)):
            src = srv_ids[k % len(srv_ids)]
            dst = f"EDGE{(k % n_edge) + 1}" if k % 3 == 0 else srv_ids[(k + 2) % len(srv_ids)]
            if src == dst:
                dst = "EDGE1"
            bw = rng.choice([900.0, 1200.0, 1500.0, 1800.0])
            demands.append(InMemoryDemand(f"DD{k + 1}", src, dst, bw, rng.choice(["high", "medium"])))

        tid = f"datacenter_{idx + 1:02d}"
        results.append(
            (
                "datacenter",
                InMemoryTopology(
                    topology_id=tid,
                    name=f"Synthetic DataCenter {idx + 1:02d}",
                    is_directed=False,
                    nodes=nodes,
                    links=links,
                    demands=demands,
                ),
            )
        )
    return results


def generate_all_30_topologies() -> List[Tuple[str, InMemoryTopology]]:
    return (
        generate_campus_topologies(10)
        + generate_enterprise_topologies(10)
        + generate_datacenter_topologies(10)
    )
