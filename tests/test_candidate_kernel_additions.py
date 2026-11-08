"""Focused tests for the promoted, non-authoritative grammar projection kernel."""

import pytest

from l9_semantic_compiler.engine import schema_grammar_projection as kernel
from l9_semantic_compiler.engine.errors import UnknownSemanticOperator


def test_explicit_string_list_minimum_survives_whole_selection():
    source = {"values": ["", "second"]}
    grammar = {
        "type": "object",
        "fields": {"values": {"type": "string_list", "min_items": 2}},
    }
    assert kernel.project_selected_grammar(source, ["$.values"], grammar) == grammar


def test_partial_string_list_never_inherits_source_minimum():
    source = {"values": ["first", "second"]}
    grammar = {
        "type": "object",
        "fields": {"values": {"type": "string_list", "min_items": 2}},
    }
    result = kernel.project_selected_grammar(source, ["$.values[*]"], grammar)
    assert result == {"type": "object", "fields": {"values": {"type": "string_list"}}}


def test_string_list_source_minimum_and_item_type_are_enforced():
    grammar = {"type": "string_list", "min_items": 2}
    for invalid in (["one"], ["one", False]):
        with pytest.raises(UnknownSemanticOperator):
            kernel.project_selected_grammar(invalid, ["$"], grammar)


def test_literal_schema_key_is_source_data():
    source = {"schema": "ordinary source value", "flag": True}
    grammar = {
        "type": "object",
        "fields": {"schema": {"type": "string"}, "flag": {"type": "boolean"}},
    }
    assert kernel.project_selected_grammar(source, ["$"], grammar) == grammar


def test_selected_optional_field_is_not_promoted_to_required():
    source = {"required_field": "known", "optional_field": "present"}
    grammar = {
        "type": "object",
        "fields": {
            "required_field": {"type": "string"},
            "optional_field": {"type": "string"},
        },
        "required": ["required_field"],
    }
    result = kernel.project_selected_grammar(source, ["$.optional_field"], grammar)
    assert result["fields"] == {"optional_field": {"type": "string"}}
    assert result.get("required", []) == []


def test_aggregate_selector_work_bound_fails_before_evaluation(monkeypatch):
    source = {"values": [str(i) for i in range(6_000)]}
    grammar = {"type": "object", "fields": {"values": {"type": "string_list"}}}
    selectors = ["$.values"] * 200

    def never_run(*args, **kwargs):
        pytest.fail("selector must not execute above the aggregate work budget")

    monkeypatch.setattr(kernel, "select_records", never_run)
    with pytest.raises(UnknownSemanticOperator) as caught:
        kernel.project_selected_grammar(source, selectors, grammar)
    assert caught.value.diagnostics["reason"] == "selector_work_limit_exceeded"
