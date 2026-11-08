"""Scaffolding rules of tools/build_schema_grammar_candidate.py.

The tool drafts candidate source-field grammars. These tests pin the rules
that keep a draft honest: no constraint is inferred from observed values,
every object declares its openness, every mixed-kind path is reported (not
only the first), and the drafted grammar is accepted by the projection
kernel that schema-synthesize uses.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from l9_semantic_compiler.engine.schema_grammar_projection import (
    project_selected_grammar,
)

_TOOL = Path(__file__).resolve().parents[1] / "tools/build_schema_grammar_candidate.py"
_SPEC = importlib.util.spec_from_file_location("build_schema_grammar_candidate", _TOOL)
assert _SPEC is not None and _SPEC.loader is not None
tool = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tool)

_INFERRED = {"required", "const", "enum", "min_items"}


def _keywords(descriptor: dict) -> set[str]:
    found = set(descriptor)
    for child in descriptor.get("fields", {}).values():
        found |= _keywords(child)
    if "items" in descriptor:
        found |= _keywords(descriptor["items"])
    return found


def _objects(descriptor: dict) -> list[dict]:
    found = [descriptor] if descriptor["type"] == "object" else []
    for child in descriptor.get("fields", {}).values():
        found += _objects(child)
    if "items" in descriptor:
        found += _objects(descriptor["items"])
    return found


DOCUMENT = {
    "rules": [
        {"id": "a", "weight": 1, "tags": ["x"], "meta": {"owner": "o"}},
        {"id": "b", "weight": 2.5, "tags": [], "enabled": True},
    ],
    "name": "n",
    "unselected": {"anything": [1, "two"]},
}


def test_structural_grammar_infers_no_constraint_from_values() -> None:
    grammar = tool._grammar_for(DOCUMENT, ["$.rules", "$.name"])
    assert not _keywords(grammar) & _INFERRED
    items = grammar["fields"]["rules"]["items"]
    # Integer and float occurrences merge to number; fields seen in only one
    # item are present but never required.
    assert items["fields"]["weight"] == {"type": "number"}
    assert set(items["fields"]) == {"id", "weight", "tags", "meta", "enabled"}
    # An empty list and a string list merge to string_list.
    assert items["fields"]["tags"] == {"type": "string_list"}
    # Unselected subtrees get no grammar.
    assert "unselected" not in grammar["fields"]


def test_every_object_declares_openness() -> None:
    grammar = tool._grammar_for(DOCUMENT, ["$.rules", "$.name"])
    objects = _objects(grammar)
    assert objects
    assert all(obj["additional_properties"] is True for obj in objects)


def test_every_mixed_kind_path_is_reported_not_only_the_first() -> None:
    document = {
        "patterns": [
            {"lifecycle": {"expression": "e"}, "edges": [{"to": "a"}]},
            {"lifecycle": ["s1", "s2"], "edges": [{"to": ["a", "b"]}]},
        ]
    }
    with pytest.raises(tool.Inexpressible) as caught:
        tool._grammar_for(document, ["$.patterns"])
    assert sorted(path for path, _ in caught.value.conflicts) == [
        "$.patterns[*].edges[*].to",
        "$.patterns[*].lifecycle",
    ]


def test_no_conflict_state_leaks_between_sources() -> None:
    with pytest.raises(tool.Inexpressible):
        tool._grammar_for({"x": [{"k": "s"}, {"k": 1}]}, ["$.x"])
    # A clean source drafted afterwards is not blamed for the earlier conflict.
    assert tool._grammar_for({"y": "s"}, ["$.y"])["fields"]["y"] == {"type": "string"}


def test_overlay_adds_only_cited_constraints() -> None:
    document = {
        "properties": {
            "interfaces": {"type": "object"},
            "effects": {"type": "object"},
        }
    }
    grammar = tool._grammar_for(document, ["$.properties"])
    applied = tool._apply_overlay(grammar, "product_manifest")
    assert [(a["descriptor_path"], a["keyword"]) for a in applied] == [
        ("$.properties", "required"),
        ("$.properties.interfaces.type", "const"),
        ("$.properties.effects.type", "const"),
    ]
    assert all(a["citation"] for a in applied)
    assert grammar["fields"]["properties"]["required"] == ["interfaces", "effects"]
    assert tool._apply_overlay(tool._grammar_for(document, ["$.properties"]), "x") == []


def test_drafted_grammar_is_accepted_by_the_projection_kernel() -> None:
    selectors = ["$.rules", "$.name"]
    grammar = tool._grammar_for(DOCUMENT, selectors)
    project_selected_grammar(DOCUMENT, selectors, grammar)


# -- named pairs and whole-document selection ------------------------------------------------

IA2 = "l9.projection/identity-assurance@2"


def test_default_pair_keeps_the_architecture_intelligence_identity() -> None:
    assert tool.DEFAULT_PAIR == tool.Pair(
        "l9.projection/architecture-intelligence@1",
        "l9.compose/architecture-intelligence@1",
        "docs/candidates/schema-grammar-architecture-intelligence",
    )
    assert tool.default_pack_dir(tool.PROJECTION) == tool.PACK_DIR
    assert tool.DEFAULT_PAIR.report == tool.REPORT
    assert tool.DEFAULT_PAIR.operation_ref == tool.OPERATION_REF
    assert tool.DEFAULT_PAIR.bindings_ref == tool.BINDINGS_REF
    assert tool._grammar_ref("product_manifest") == (
        "l9.candidate.schema-synthesis/architecture-intelligence"
        "/grammar/product-manifest@1"
    )
    assert tool._grammar_path("vocabulary") == (
        "docs/candidates/schema-grammar-architecture-intelligence/grammars/vocabulary.yaml"
    )


def test_named_pair_derives_its_own_pack_and_refs() -> None:
    pair = tool.Pair(IA2, "l9.compose/identity-assurance@2", tool.default_pack_dir(IA2))
    assert pair.pack_dir == "docs/candidates/schema-grammar-identity-assurance-v2"
    assert pair.ref_prefix == "l9.candidate.schema-synthesis/identity-assurance-v2"
    assert pair.operation_ref.endswith("identity-assurance-v2/operation@1")
    assert tool._grammar_ref("actor_registry", pair) == (
        "l9.candidate.schema-synthesis/identity-assurance-v2/grammar/actor-registry@1"
    )
    assert tool._grammar_path("actor_registry", pair).startswith(pair.pack_dir + "/")


@pytest.mark.parametrize(
    "projection", ["l9.compose/x@1", "l9.projection/X@1", "l9.projection/x", "x"]
)
def test_malformed_projection_ref_is_refused(projection: str) -> None:
    with pytest.raises(SystemExit):
        tool.default_pack_dir(projection)


def test_overlay_is_scoped_to_its_projection_profile() -> None:
    document = {
        "properties": {
            "interfaces": {"type": "object"},
            "effects": {"type": "object"},
        }
    }
    grammar = tool._grammar_for(document, ["$.properties"])
    assert tool._apply_overlay(grammar, "product_manifest", IA2) == []
    assert "required" not in grammar["fields"]["properties"]


SOURCE = {
    "schema": "l9.actor-registry/v1",
    "artifact_id": "l9.actor-registry/global@1",
    "actors": [{"id": "a", "status": "active", "aliases": []}],
    "meta": {"weight": 1},
}


def test_whole_document_selector_scaffolds_every_field_structurally() -> None:
    grammar = tool._grammar_for(SOURCE, ["$"])
    assert set(grammar["fields"]) == set(SOURCE)
    assert grammar["additional_properties"] is True
    # The source's own schema field is data: a string, never an identity const.
    assert grammar["fields"]["schema"] == {"type": "string"}
    assert not _keywords(grammar) & _INFERRED
    assert all(obj["additional_properties"] is True for obj in _objects(grammar))


def test_whole_document_grammar_is_accepted_by_the_projection_kernel() -> None:
    grammar = tool._grammar_for(SOURCE, ["$"])
    projected = project_selected_grammar(SOURCE, ["$"], grammar)
    assert projected["fields"]["schema"] == {"type": "string"}


def test_whole_document_selector_merges_with_field_selectors() -> None:
    assert tool._grammar_for(SOURCE, ["$", "$.actors"]) == tool._grammar_for(
        SOURCE, ["$"]
    )


def test_whole_document_mixed_kinds_are_reported() -> None:
    with pytest.raises(tool.Inexpressible) as caught:
        tool._grammar_for({"schema": "s", "x": [{"k": "a"}, {"k": 1}]}, ["$"])
    assert [path for path, _ in caught.value.conflicts] == ["$.x[*].k"]


def test_later_phases_refuse_a_report_from_another_pack(tmp_path: Path) -> None:
    pack = tool.default_pack_dir(IA2)
    (tmp_path / pack).mkdir(parents=True)
    (tmp_path / pack / "grammar-draft-report.yaml").write_text(
        "authority_revision: " + "a" * 40 + "\n"
        "projection_profile: " + IA2 + "\n"
        "composition_profile: l9.compose/identity-assurance@2\n"
        "pack_dir: docs/candidates/elsewhere\n"
        "written: []\ninexpressible: []\n"
    )
    with pytest.raises(SystemExit, match="written for pack"):
        tool._report(tmp_path, pack)


def test_later_phases_read_the_pair_from_the_report(tmp_path: Path) -> None:
    pack = tool.default_pack_dir(IA2)
    (tmp_path / pack).mkdir(parents=True)
    (tmp_path / pack / "grammar-draft-report.yaml").write_text(
        "authority_revision: " + "a" * 40 + "\n"
        "projection_profile: " + IA2 + "\n"
        "composition_profile: l9.compose/identity-assurance@2\n"
        "pack_dir: " + pack + "\n"
        "written: []\ninexpressible: []\n"
    )
    _, pair = tool._report(tmp_path, pack)
    assert pair == tool.Pair(IA2, "l9.compose/identity-assurance@2", pack)
