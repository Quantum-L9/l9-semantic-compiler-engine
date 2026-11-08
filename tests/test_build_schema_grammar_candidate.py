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
