# External Network Topology Datasets — Provenance & Conversion Guide

NEE 2.0 **does not bundle or redistribute** third-party measured network topology files. Instead, all bundled fixtures in [`data/manual_test_topologies/`](../manual_test_topologies/README.md) are explicitly synthetic.

When you want to experiment with well-known research topologies, download them directly from their authoritative upstream sources and convert them to NEE's native JSON import format (`TopologyCreate`) using [`scripts/convert_topology_dataset.py`](../../scripts/convert_topology_dataset.py).

## Verified Upstream Sources

| Source | URLs | Formats | Typical Use & Notes |
| :--- | :--- | :--- | :--- |
| **Internet Topology Zoo** | [GitHub](https://github.com/mroughan/InternetTopologyZoo) · [Website](https://topology-zoo.org/dataset.html) | GraphML, GML | Historical ISP/research POP graphs (e.g., **Abilene**, **GEANT**). Always verify license terms and cite the Knight et al. (2011) paper. |
| **SNDlib** | [Networks Overview](https://sndlib.put.poznan.pl/networks.overview.action) | XML, native SNDlib | Survivable Network Design Library benchmark topologies (e.g., **Abilene**, **Atlanta**, **Nobel-US**, **India35**, **Germany50**). Some files include reference traffic demand matrices. |
| **TopoHub** | [www.topohub.org](https://www.topohub.org) | JSON, GML, GraphML | Curated academic backbone topology hub with standardized metadata. Check per-dataset licensing before redistribution. |
| **CAIDA** | [Dataset Catalog](https://www.caida.org/catalog/datasets/overview/) | AS-relationship / topology traces | Large-scale inferred Internet AS/router-level datasets. Typically far larger than NEE's interactive design scale (`MAX_NODES = 250`); require subgraph extraction and acceptable-use compliance. |

## Priority Research Topologies

- **Abilene** (US research backbone) — Internet Topology Zoo / SNDlib
- **Atlanta** (metro fiber design benchmark) — SNDlib
- **Nobel-US** (US backbone benchmark) — SNDlib
- **GEANT** (European research backbone) — Internet Topology Zoo / SNDlib
- **India35** (35-node regional backbone) — SNDlib
- **Germany50** (50-node backbone) — SNDlib

> **Measured vs. Inferred vs. Synthetic:** Public topology graphs typically capture **node/link existence** (often inferred or published from historical POP maps) but omit operational **link costs**, **real-time utilization**, and **proprietary traffic demands**. Never present converted graphs with default synthetic bandwidth/latency/cost/demand values as measured live ISP traffic.

## Converting GraphML / GML to NEE Native JSON

NEE's API (`POST /api/topology/import`) natively accepts **only JSON** matching `TopologyCreate`. GraphML, GML, XML, and CSV are **not** directly imported by the web UI.

```powershell
# Example: Convert a locally downloaded Abilene.graphml file
backend\.venv\Scripts\python.exe scripts\convert_topology_dataset.py `
  --input data\external_raw\Abilene.graphml `
  --output data\external_converted\abilene_nee.json `
  --name "Abilene (Converted, Synthetic Defaults)" `
  --default-bandwidth-mbps 1000 `
  --default-latency-ms 10 `
  --default-link-cost 800 `
  --default-node-cost 2000 `
  --attribution "Internet Topology Zoo (Knight et al., 2011)"
```

The converter:
1. Computes and embeds the source file's SHA-256 hash (`metadata_json.source_sha256`).
2. Rejects unsafe XML constructs (`<!DOCTYPE`, `<!ENTITY`).
3. Enforces strict size limits (`10 MiB`, `250` nodes, `1000` links).
4. Skips self-loops and duplicate parallel edges, recording counts in `metadata_json.conversion_notes`.
5. Explicitly records all synthetic default values in `metadata_json.synthetic_assumptions` and sets `is_synthetic: true`.
6. Leaves `demands: []` so you explicitly add synthetic or documented traffic demands inside NEE before running simulations.

## Licensing & Redistribution

- Do **not** commit large raw third-party datasets to Git (`data/external_raw/` should stay ignored).
- Retain original source attribution and download dates whenever sharing converted files for academic coursework.
