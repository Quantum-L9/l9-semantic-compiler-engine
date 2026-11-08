"""DEFECT S5: selection never strengthens a constraint without proof.

Complements tests/test_experimental_grammar_projection.py (root selection,
exact-ID filters, uniform and heterogeneous wildcards, missing grammar). These
cases pin the remaining transformation rules on the shared selector semantics.
"""

from __future__ import annotations

import pytest

from l9_semantic_compiler.engine.errors import UnknownSemanticOperator
from l9_semantic_compiler.engine.schema_grammar_projection import (
    project_selected_grammar,
)
from l9_semantic_compiler.engine.selectors import select_records

DOCUMENT = {
    "records": [
        {"id": "c", "kind": "x", "note": "only here"},
        {"id": "a", "kind": "y"},
        {"id": "b", "kind": "x"},
    ],
    "meta": {"owner": "o", "detail": {"level": 1, "tag": "t"}},
}
RECORD = {
    "type": "object",
    "additional_properties": False,
    "required": ["id", "kind"],
    "fields": {
        "id": {"type": "string"},
        "kind": {"type": "string"},
        "note": {"type": "string"},
    },
}
GRAMMAR = {
    "type": "object",
    "additional_properties": False,
    "required": ["records", "meta"],
    "fields": {
        "records": {"type": "array", "min_items": 3, "items": RECORD},
        "meta": {
            "type": "object",
            "additional_properties": False,
            "required": ["owner", "detail"],
            "fields": {
                "owner": {"type": "string"},
                "detail": {
                    "type": "object",
                    "additional_properties": False,
                    "required": ["level", "tag"],
                    "fields": {"level": {"type": "integer"}, "tag": {"type": "string"}},
                },
            },
        },
    },
}


def test_whole_document_selection_keeps_constraints_exactly_as_governed():
    assert project_selected_grammar(DOCUMENT, ["$"], GRAMMAR) == GRAMMAR


def test_optional_fields_are_never_strengthened_into_required():
    descriptor = project_selected_grammar(DOCUMENT, ["$"], GRAMMAR)
    item = descriptor["fields"]["records"]["items"]
    assert "note" not in item["required"]


def test_required_is_filtered_to_selected_fields_never_kept_for_omitted_ones():
    descriptor = project_selected_grammar(DOCUMENT, ["$.meta.owner"], GRAMMAR)
    meta = descriptor["fields"]["meta"]
    assert meta.get("required", []) in ([], ["owner"])
    assert "detail" not in meta["fields"]
    assert "detail" not in meta.get("required", [])


def test_nested_partial_mask_projects_only_the_selected_branch():
    descriptor = project_selected_grammar(DOCUMENT, ["$.meta.detail.level"], GRAMMAR)
    detail = descriptor["fields"]["meta"]["fields"]["detail"]
    assert set(detail["fields"]) == {"level"}
    assert "tag" not in detail.get("required", [])


def test_record_filter_does_not_carry_collection_cardinality():
    descriptor = project_selected_grammar(
        DOCUMENT, ['$.records[?(@.kind=="x")]'], GRAMMAR
    )
    assert "min_items" not in descriptor["fields"]["records"]


def test_selected_record_order_is_source_order_and_no_field_is_manufactured():
    payload, _ = select_records(DOCUMENT, ['$.records[?(@.kind=="x")]'])
    assert [record["id"] for record in payload["records"]] == ["c", "b"]
    assert "note" not in payload["records"][1]


def test_partial_wildcard_keeps_the_selected_field_optional_and_unbounded():
    # Only one record carries note, so the wildcard selects one partial record.
    payload, _ = select_records(DOCUMENT, ["$.records[*].note"])
    assert payload == {"records": [{"note": "only here"}]}
    descriptor = project_selected_grammar(DOCUMENT, ["$.records[*].note"], GRAMMAR)
    records = descriptor["fields"]["records"]
    assert "min_items" not in records
    assert records["items"]["fields"] == {"note": {"type": "string"}}
    assert records["items"].get("required", []) == []


def test_unprovable_heterogeneous_wildcard_masks_are_unknown_not_invented():
    with pytest.raises(UnknownSemanticOperator):
        project_selected_grammar(
            DOCUMENT, ["$.records[*].id", "$.records[*].note"], GRAMMAR
        )
