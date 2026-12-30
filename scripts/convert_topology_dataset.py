#!/usr/bin/env python3
"""Standalone deterministic converter from GraphML/GML topology files to NEE 2.0 JSON.

NEE 2.0 natively imports only its JSON `TopologyCreate` schema (`POST /api/topology/import`).
Use this offline utility to convert external research datasets (e.g., Internet Topology Zoo
GraphML or GML files) into validated NEE JSON while preserving provenance and explicitly
marking any synthetic assumptions for missing bandwidth, latency, cost, or traffic demands.

Usage:
    python scripts/convert_topology_dataset.py --input path/to/Abilene.graphml --output abilene_nee.json --name "Abilene (Converted)"
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Tuple

MAX_FILE_BYTES = 10 * 1024 * 1024  # 10 MiB safety limit
MAX_NODES = 250
MAX_LINKS = 1000
SAFE_ID_RE = re.compile(r"[^A-Za-z0-9_\-]+")


def _sanitize_id(raw: str, prefix: str, index: int) -> str:
    cleaned = SAFE_ID_RE.sub("_", (raw or "").strip()).strip("_")
    if not cleaned:
        cleaned = f"{prefix}{index}"
    return cleaned[:64]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _parse_graphml(raw_bytes: bytes) -> Tuple[List[Dict[str, Any]], List[Tuple[str, str, Dict[str, str]]], bool]:
    """Parse GraphML safely (rejects DOCTYPE/ENTITY declarations to prevent XML bombs/XXE)."""
    head_text = raw_bytes[:4096].decode("utf-8", errors="ignore").upper()
    if "<!DOCTYPE" in head_text or "<!ENTITY" in head_text:
        raise ValueError("Unsafe XML construct (<!DOCTYPE or <!ENTITY) rejected for security.")

    root = ET.fromstring(raw_bytes)
    ns = ""
    if root.tag.startswith("{"):
        ns = root.tag.split("}", 1)[0] + "}"

    # Map GraphML <key id="..." attr.name="..." for="node|edge"/>
    node_keys: Dict[str, str] = {}
    edge_keys: Dict[str, str] = {}
    for key in root.findall(f"{ns}key"):
        kid = key.attrib.get("id", "")
        kname = key.attrib.get("attr.name") or kid
        kfor = key.attrib.get("for", "all")
        if kfor in ("node", "all"):
            node_keys[kid] = kname
        if kfor in ("edge", "all"):
            edge_keys[kid] = kname

    graph = root.find(f"{ns}graph")
    if graph is None:
        raise ValueError("GraphML file does not contain a <graph> element.")

    is_directed = graph.attrib.get("edgedefault", "undirected").lower() == "directed"

    nodes: List[Dict[str, Any]] = []
    for n_el in graph.findall(f"{ns}node"):
        nid = n_el.attrib.get("id", "")
        attrs: Dict[str, str] = {"id": nid}
        for d_el in n_el.findall(f"{ns}data"):
            k = node_keys.get(d_el.attrib.get("key", ""), d_el.attrib.get("key", ""))
            attrs[k] = (d_el.text or "").strip()
        nodes.append(attrs)
        if len(nodes) > MAX_NODES:
            raise ValueError(f"Graph exceeds maximum supported nodes ({MAX_NODES}).")

    edges: List[Tuple[str, str, Dict[str, str]]] = []
    for e_el in graph.findall(f"{ns}edge"):
        src = e_el.attrib.get("source", "")
        dst = e_el.attrib.get("target", "")
        attrs = {}
        for d_el in e_el.findall(f"{ns}data"):
            k = edge_keys.get(d_el.attrib.get("key", ""), d_el.attrib.get("key", ""))
            attrs[k] = (d_el.text or "").strip()
        edges.append((src, dst, attrs))
        if len(edges) > MAX_LINKS:
            raise ValueError(f"Graph exceeds maximum supported links ({MAX_LINKS}).")

    return nodes, edges, is_directed


def _parse_gml(text: str) -> Tuple[List[Dict[str, Any]], List[Tuple[str, str, Dict[str, str]]], bool]:
    """Minimal safe parser for standard flat GML node/edge blocks (no eval)."""
    is_directed = bool(re.search(r"\bdirected\s+1\b", text))
    nodes: List[Dict[str, Any]] = []
    edges: List[Tuple[str, str, Dict[str, str]]] = []

    for m in re.finditer(r"\bnode\s*\[(.*?)\]", text, flags=re.DOTALL):
        block = m.group(1)
        attrs: Dict[str, str] = {}
        for km in re.finditer(r'([A-Za-z_][A-Za-z0-9_]*)\s+("([^"]*)"|[^\s\]]+)', block):
            attrs[km.group(1)] = km.group(3) if km.group(3) is not None else km.group(2)
        nodes.append(attrs)
        if len(nodes) > MAX_NODES:
            raise ValueError(f"Graph exceeds maximum supported nodes ({MAX_NODES}).")

    for m in re.finditer(r"\bedge\s*\[(.*?)\]", text, flags=re.DOTALL):
        block = m.group(1)
        attrs = {}
        for km in re.finditer(r'([A-Za-z_][A-Za-z0-9_]*)\s+("([^"]*)"|[^\s\]]+)', block):
            attrs[km.group(1)] = km.group(3) if km.group(3) is not None else km.group(2)
        src = attrs.pop("source", "")
        dst = attrs.pop("target", "")
        edges.append((src, dst, attrs))
        if len(edges) > MAX_LINKS:
            raise ValueError(f"Graph exceeds maximum supported links ({MAX_LINKS}).")

    if not nodes:
        raise ValueError("GML file does not contain any node [...] blocks.")
    return nodes, edges, is_directed


def _auto_layout(idx: int, total: int) -> Tuple[float, float]:
    angle = (2.0 * math.pi * idx) / max(total, 1)
    return round(460.0 + 320.0 * math.cos(angle), 1), round(280.0 + 210.0 * math.sin(angle), 1)


def convert_file(
    input_path: Path,
    name: str | None = None,
    default_bandwidth_mbps: float = 1000.0,
    default_latency_ms: float = 5.0,
    default_link_cost: float = 600.0,
    default_node_cost: float = 1800.0,
    source_attribution: str = "",
) -> Dict[str, Any]:
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")
    size = input_path.stat().st_size
    if size > MAX_FILE_BYTES:
        raise ValueError(f"Input file exceeds {MAX_FILE_BYTES} byte limit ({size} bytes).")
    if default_bandwidth_mbps <= 0 or default_latency_ms < 0.01 or default_link_cost < 0 or default_node_cost < 0:
        raise ValueError("Default numeric parameters must be positive (costs >= 0, latency >= 0.01).")

    raw = input_path.read_bytes()
    ext = input_path.suffix.lower()
    if ext == ".graphml":
        raw_nodes, raw_edges, is_directed = _parse_graphml(raw)
        fmt = "graphml"
    elif ext == ".gml":
        raw_nodes, raw_edges, is_directed = _parse_gml(raw.decode("utf-8", errors="replace"))
        fmt = "gml"
    else:
        raise ValueError(f"Unsupported input format '{ext}'. Supported: .graphml, .gml")

    if not raw_nodes:
        raise ValueError("Source graph contains zero nodes.")

    # Map original node ID -> sanitized unique NEE node_id
    id_map: Dict[str, str] = {}
    used_ids = set()
    nee_nodes: List[Dict[str, Any]] = []
    for idx, attrs in enumerate(raw_nodes, 1):
        orig_id = str(attrs.get("id", idx))
        nid = _sanitize_id(orig_id, "N", idx)
        if nid in used_ids:
            nid = f"{nid[:58]}_{idx}"
        used_ids.add(nid)
        id_map[orig_id] = nid

        label = str(attrs.get("label") or attrs.get("Label") or orig_id)[:120]
        x, y = _auto_layout(idx - 1, len(raw_nodes))
        nee_nodes.append({
            "node_id": nid,
            "name": label,
            "device_type": "Router",
            "processing_capacity_mbps": 10000.0,
            "status": "active",
            "location": str(attrs.get("Country") or attrs.get("country") or "")[:120],
            "cost": float(default_node_cost),
            "x": x,
            "y": y,
            "metadata_json": {"source_node_id": orig_id},
        })

    # Convert links deterministically; skip self-loops and duplicate undirected pairs
    seen_pairs = set()
    nee_links: List[Dict[str, Any]] = []
    skipped_self_loops = 0
    skipped_duplicates = 0
    for idx, (raw_src, raw_dst, attrs) in enumerate(raw_edges, 1):
        if raw_src not in id_map or raw_dst not in id_map:
            raise ValueError(f"Edge #{idx} references unknown node endpoint: ({raw_src!r}, {raw_dst!r}).")
        src, dst = id_map[raw_src], id_map[raw_dst]
        if src == dst:
            skipped_self_loops += 1
            continue
        pair = (src, dst) if is_directed else tuple(sorted((src, dst)))
        if pair in seen_pairs:
            skipped_duplicates += 1
            continue
        seen_pairs.add(pair)

        bw = default_bandwidth_mbps
        if "LinkSpeedRaw" in attrs:
            try:
                raw_bps = float(attrs["LinkSpeedRaw"])
                if raw_bps > 0:
                    bw = max(1.0, min(10_000_000.0, round(raw_bps / 1_000_000.0, 2)))
            except ValueError:
                pass

        nee_links.append({
            "link_id": f"L{len(nee_links) + 1}",
            "source": src,
            "target": dst,
            "bandwidth_mbps": float(bw),
            "latency_ms": float(default_latency_ms),
            "cost": float(default_link_cost),
            "reliability": 0.999,
            "status": "active",
        })

    return {
        "name": (name or f"{input_path.stem} (Converted)")[:160],
        "description": (
            f"Converted from {input_path.name} ({fmt.upper()}). "
            "Missing bandwidth/latency/cost/demands use explicit synthetic defaults."
        ),
        "is_directed": is_directed,
        "is_synthetic": True,
        "metadata_json": {
            "data_origin": "external_converted",
            "source_file": input_path.name,
            "source_format": fmt,
            "source_sha256": _sha256_file(input_path),
            "source_attribution": source_attribution or "Verify license/attribution of original source dataset.",
            "synthetic_assumptions": {
                "default_bandwidth_mbps": default_bandwidth_mbps,
                "default_latency_ms": default_latency_ms,
                "default_link_cost": default_link_cost,
                "default_node_cost": default_node_cost,
                "default_reliability": 0.999,
                "demands_generated": False,
            },
            "conversion_notes": {
                "skipped_self_loops": skipped_self_loops,
                "skipped_duplicate_edges": skipped_duplicates,
            },
        },
        "nodes": nee_nodes,
        "links": nee_links,
        "demands": [],
        "failure_scenarios": [],
    }


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Convert GraphML/GML topology files to NEE 2.0 native JSON.")
    parser.add_argument("--input", required=True, type=Path, help="Path to source .graphml or .gml file")
    parser.add_argument("--output", required=True, type=Path, help="Path to output NEE .json file")
    parser.add_argument("--name", default=None, help="Optional display name for the converted topology")
    parser.add_argument("--default-bandwidth-mbps", type=float, default=1000.0)
    parser.add_argument("--default-latency-ms", type=float, default=5.0)
    parser.add_argument("--default-link-cost", type=float, default=600.0)
    parser.add_argument("--default-node-cost", type=float, default=1800.0)
    parser.add_argument("--attribution", default="", help="Source attribution string stored in metadata_json")
    args = parser.parse_args(argv)

    try:
        payload = convert_file(
            args.input,
            name=args.name,
            default_bandwidth_mbps=args.default_bandwidth_mbps,
            default_latency_ms=args.default_latency_ms,
            default_link_cost=args.default_link_cost,
            default_node_cost=args.default_node_cost,
            source_attribution=args.attribution,
        )
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"OK converted {args.input.name} -> {args.output} ({len(payload['nodes'])} nodes, {len(payload['links'])} links)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
