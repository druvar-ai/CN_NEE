"""Unit tests for the standalone GraphML/GML -> NEE JSON dataset converter."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from app.schemas.topology import TopologyCreate

SCRIPT_PATH = Path(__file__).resolve().parents[3] / "scripts" / "convert_topology_dataset.py"
SPEC = importlib.util.spec_from_file_location("convert_topology_dataset", SCRIPT_PATH)
assert SPEC and SPEC.loader
converter = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(converter)


def test_convert_graphml_produces_valid_nee_schema(tmp_path: Path):
    src = tmp_path / "mini.graphml"
    src.write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
<graphml xmlns="http://graphml.graphdrawing.org/xmlns">
  <key id="d0" for="node" attr.name="label" attr.type="string"/>
  <graph id="G" edgedefault="undirected">
    <node id="n0"><data key="d0">Node A</data></node>
    <node id="n1"><data key="d0">Node B</data></node>
    <edge source="n0" target="n1"/>
    <edge source="n0" target="n0"/>
    <edge source="n1" target="n0"/>
  </graph>
</graphml>
""",
        encoding="utf-8",
    )
    payload = converter.convert_file(src, name="Mini Test", source_attribution="Synthetic test")
    model = TopologyCreate.model_validate(payload)
    assert len(model.nodes) == 2
    assert len(model.links) == 1
    assert model.is_synthetic is True
    assert model.metadata_json["conversion_notes"]["skipped_self_loops"] == 1
    assert model.metadata_json["conversion_notes"]["skipped_duplicate_edges"] == 1
    assert len(model.metadata_json["source_sha256"]) == 64


def test_convert_graphml_rejects_doctype(tmp_path: Path):
    src = tmp_path / "evil.graphml"
    src.write_text('<!DOCTYPE foo [<!ENTITY xxe "bar">]><graphml/>', encoding="utf-8")
    with pytest.raises(ValueError, match="Unsafe XML"):
        converter.convert_file(src)


def test_convert_gml_produces_valid_nee_schema(tmp_path: Path):
    src = tmp_path / "mini.gml"
    src.write_text(
        """graph [
  directed 0
  node [ id 0 label "A" ]
  node [ id 1 label "B" ]
  edge [ source 0 target 1 ]
]
""",
        encoding="utf-8",
    )
    payload = converter.convert_file(src)
    model = TopologyCreate.model_validate(payload)
    assert len(model.nodes) == 2
    assert len(model.links) == 1
    assert model.metadata_json["source_format"] == "gml"
