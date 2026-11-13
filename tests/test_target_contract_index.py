"""T5-B: the target-contract index merge of JSON-Schema $ids and declared coordinates (gap 1)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from l9_semantic_compiler.engine.canonical import digest, digest_bytes
from l9_semantic_compiler.passes.declared_sources import coordinate_contract_index
from l9_semantic_compiler.product.compiler import _target_contract_index

ID = "urn:example:contract:Thing:1.0"
SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": ID,
    "type": "object",
}


def _write(root: Path, rel: str, data: bytes) -> None:
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_bytes(data)


def _spec(*entries: dict) -> dict:
    return {"source_surfaces": {"authoritative": {"contracts": list(entries)}}}


def test_an_entrys_own_id_keeps_its_semantic_digest_under_its_coordinate(tmp_path):
    """(1) coordinate X on a file carrying $id X: indexed once, by the semantic digest."""
    _write(tmp_path, "contracts/thing.json", json.dumps(SCHEMA).encode())
    index = _target_contract_index(
        _spec({"path": "contracts/thing.json", "coordinate": ID}), tmp_path
    )
    assert index == {ID: digest(SCHEMA)}


def test_one_identity_claimed_by_two_entries_fails_closed(tmp_path):
    raw = b"kind: notes\n"
    _write(tmp_path, "contracts/thing.json", json.dumps(SCHEMA).encode())
    _write(tmp_path, "contracts/other.yaml", raw)
    spec = _spec(
        {"path": "contracts/thing.json"},
        {"path": "contracts/other.yaml", "coordinate": ID},
    )
    assert _target_contract_index(spec, tmp_path) is None


def test_a_directory_coordinate_is_left_out_and_never_fails_the_index(tmp_path):
    """(2) raw-byte indexing is for single-file surfaces only."""
    _write(tmp_path, "contracts/thing.json", json.dumps(SCHEMA).encode())
    _write(tmp_path, "notes/a.yaml", b"a: 1\n")
    spec = _spec(
        {"path": "contracts/thing.json"},
        {"path": "notes/", "coordinate": "urn:example:notes:Dir:1.0"},
    )
    assert _target_contract_index(spec, tmp_path) == {ID: digest(SCHEMA)}
    assert coordinate_contract_index(spec, tmp_path) == ({}, [])


@pytest.mark.parametrize("coordinate", [123, None, "", "   "])
def test_a_non_string_or_empty_coordinate_is_a_typed_refusal(tmp_path, coordinate):
    """(3) never indexed as str(value)."""
    _write(tmp_path, "notes/a.yaml", b"a: 1\n")
    spec = _spec({"path": "notes/a.yaml", "coordinate": coordinate})
    index, refusals = coordinate_contract_index(spec, tmp_path)
    assert index == {}
    assert [r["refusal"] for r in refusals] == ["product_file_ref_unresolved"]
    assert _target_contract_index(spec, tmp_path) is None


def test_a_plain_coordinate_file_is_still_bound_by_raw_bytes(tmp_path):
    raw = b"kind: notes\n"
    _write(tmp_path, "notes/a.yaml", raw)
    spec = _spec({"path": "notes/a.yaml", "coordinate": "urn:example:notes:A:1.0"})
    assert _target_contract_index(spec, tmp_path) == {
        "urn:example:notes:A:1.0": digest_bytes(raw)
    }
