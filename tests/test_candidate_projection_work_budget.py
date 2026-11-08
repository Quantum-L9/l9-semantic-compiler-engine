"""Adversarial bounds for the non-authoritative projection kernel."""

import sys

import pytest

from l9_semantic_compiler.engine import schema_grammar_projection as kernel
from l9_semantic_compiler.engine.errors import UnknownSemanticOperator


def test_many_optional_fields_and_empty_records_preserve_the_grammar():
    source = [{} for _ in range(6_000)]
    grammar = {
        "type": "array",
        "items": {
            "type": "object",
            "fields": {f"field{i}": {"type": "string"} for i in range(6_000)},
        },
    }
    budget = kernel.ProjectionWorkBudget()
    assert (
        kernel.project_selected_grammar(source, ["$"], grammar, work_budget=budget)
        == grammar
    )
    assert budget.work < kernel.PROJECTION_MAX_WORK


def test_large_enum_is_indexed_once_and_reused_for_all_selected_values(monkeypatch):
    source = [f"value{i}" for i in range(16_000)]
    grammar = {
        "type": "array",
        "items": {"type": "string", "enum": [f"value{i}" for i in range(16_000)]},
    }
    original = kernel._enum_index
    builds = []

    def count_builds(descriptor, path, budget, indexes):
        if id(descriptor) not in indexes:
            builds.append(id(descriptor))
        return original(descriptor, path, budget, indexes)

    monkeypatch.setattr(kernel, "_enum_index", count_builds)
    result = kernel.project_selected_grammar(source, ["$"], grammar)
    assert result == grammar
    assert result["items"]["enum"] is not grammar["items"]["enum"]
    assert len(builds) == 1


@pytest.mark.parametrize(
    ("source", "grammar", "valid"),
    [
        (True, {"type": "integer", "enum": [1]}, False),
        (1, {"type": "boolean", "enum": [True]}, False),
        (True, {"type": "number", "enum": [1]}, False),
        (1, {"type": "integer", "enum": [True]}, False),
        (True, {"type": "boolean", "enum": [1]}, False),
        (1, {"type": "number", "enum": [1.0]}, True),
        (1.0, {"type": "number", "enum": [1]}, True),
        (False, {"type": "boolean", "enum": [True]}, False),
        (None, {"type": "null", "enum": [None]}, True),
        (None, {"type": "null", "enum": []}, False),
    ],
)
def test_scalar_enum_index_keeps_strict_types_and_numeric_semantics(
    source, grammar, valid
):
    if valid:
        assert kernel.project_selected_grammar(source, ["$"], grammar) == grammar
    else:
        with pytest.raises(UnknownSemanticOperator):
            kernel.project_selected_grammar(source, ["$"], grammar)


def test_numeric_enum_index_is_not_vulnerable_to_integer_hash_collisions():
    # All of these distinct ints have the same Python hash. An unguarded set
    # would have quadratic insertion and lookup behavior.
    values = [sys.hash_info.modulus * i for i in range(1_000)]
    assert len({hash(value) for value in values}) == 1
    grammar = {"type": "array", "items": {"type": "integer", "enum": values.copy()}}
    assert kernel.project_selected_grammar(values, ["$"], grammar) == grammar


def test_present_fields_are_validated_and_unknown_fields_stay_open_when_unselected():
    grammar = {
        "type": "object",
        "fields": {"selected": {"type": "string"}, "known": {"type": "integer"}},
    }
    source = {"selected": "yes", "known": 3, "extra": False}
    assert kernel.project_selected_grammar(source, ["$.selected"], grammar) == {
        "type": "object",
        "fields": {"selected": {"type": "string"}},
    }
    source["known"] = "wrong even though unselected"
    with pytest.raises(UnknownSemanticOperator) as caught:
        kernel.project_selected_grammar(source, ["$.selected"], grammar)
    assert caught.value.diagnostics["reason"] == "source_type_mismatch"
    source["known"] = 3
    grammar["additional_properties"] = False
    with pytest.raises(UnknownSemanticOperator) as caught:
        kernel.project_selected_grammar(source, ["$.selected"], grammar)
    assert caught.value.diagnostics["reason"] == "source_additional_field_not_allowed"


def test_long_keys_fail_closed_before_path_expansion():
    key = "x" * 50_000
    with pytest.raises(UnknownSemanticOperator) as caught:
        kernel.project_selected_grammar(
            {key: 1}, ["$"], {"type": "object", "fields": {}}
        )
    assert caught.value.diagnostics["reason"] == "path_limit_exceeded"
    assert caught.value.diagnostics["path"] == "document"


def test_deep_trees_fail_closed_before_selector_evaluation(monkeypatch):
    source = None
    for _ in range(129):
        source = [source]

    def never_run(*args, **kwargs):
        pytest.fail("deep input must be rejected before selection")

    monkeypatch.setattr(kernel, "select_records", never_run)
    with pytest.raises(UnknownSemanticOperator) as caught:
        kernel.project_selected_grammar(source, ["$"], {"type": "null"})
    assert caught.value.diagnostics["reason"] == "json_depth_limit_exceeded"


def test_json_node_budget_is_global_across_all_three_inputs(monkeypatch):
    source = list(range(6))
    grammar = {"type": "array", "items": {"type": "integer"}}
    selectors = ["$"]
    assert kernel._require_json(source, "source") == 7
    assert kernel._require_json(grammar, "grammar") == 7
    assert kernel._require_json(selectors, "selectors") == 2
    monkeypatch.setattr(kernel, "PROJECTION_MAX_NODES", 15)
    with pytest.raises(UnknownSemanticOperator) as caught:
        kernel.project_selected_grammar(source, selectors, grammar)
    assert caught.value.diagnostics["reason"] == "json_node_limit_exceeded"
    assert caught.value.diagnostics["path"].startswith("selectors")


def test_byte_budget_rejects_long_values_before_selector_evaluation(monkeypatch):
    monkeypatch.setattr(kernel, "PROJECTION_MAX_BYTES", 200)

    def never_run(*args, **kwargs):
        pytest.fail("over-budget input reached selection")

    monkeypatch.setattr(kernel, "select_records", never_run)
    with pytest.raises(UnknownSemanticOperator) as caught:
        kernel.project_selected_grammar("x" * 500, ["$"], {"type": "string"})
    assert caught.value.diagnostics["reason"] == "byte_limit_exceeded"


def test_work_budget_reserves_selector_and_mask_cost_before_evaluation(monkeypatch):
    source = {"values": ["v"] * 100}
    grammar = {"type": "object", "fields": {"values": {"type": "string_list"}}}

    def never_run(*args, **kwargs):
        pytest.fail("selector engine must not run before its work is reserved")

    monkeypatch.setattr(kernel, "PROJECTION_MAX_WORK", 8_000)
    monkeypatch.setattr(kernel, "select_records", never_run)
    with pytest.raises(UnknownSemanticOperator) as caught:
        kernel.project_selected_grammar(source, ["$.values"] * 8, grammar)
    assert caught.value.diagnostics["reason"] == "work_limit_exceeded"


def test_many_plain_field_selectors_do_not_recharge_document_bytes():
    # Regression for the real 45-selector vocabulary input. A field-selector
    # lookup must still reserve traversals/masks, but not a whole-document
    # byte scan for each character of each selector.
    source = {"terms": ["definition-" + "x" * 40 for _ in range(2_000)]}
    source.update({f"field{i}": "ready" for i in range(45)})
    grammar = {
        "type": "object",
        "fields": {
            "terms": {"type": "string_list"},
            **{f"field{i}": {"type": "string"} for i in range(45)},
        },
    }
    selectors = [f"$.field{i}" for i in range(45)]
    meter = kernel.ProjectionWorkBudget()
    result = kernel.project_selected_grammar(
        source, selectors, grammar, work_budget=meter
    )
    assert set(result["fields"]) == {f"field{i}" for i in range(45)}
    assert meter.work < kernel.PROJECTION_MAX_WORK
    assert meter.bytes < kernel.PROJECTION_MAX_BYTES


def test_work_meter_may_bound_multiple_sources_cumulatively(monkeypatch):
    meter = kernel.ProjectionWorkBudget()
    grammar = {"type": "string"}
    assert (
        kernel.project_selected_grammar("yes", ["$"], grammar, work_budget=meter)
        == grammar
    )
    first = (meter.nodes, meter.bytes, meter.input_bytes, meter.work)
    assert all(value > 0 for value in first)
    assert (
        kernel.project_selected_grammar("yes", ["$"], grammar, work_budget=meter)
        == grammar
    )
    second = (meter.nodes, meter.bytes, meter.input_bytes, meter.work)
    assert second == tuple(2 * value for value in first)
    monkeypatch.setattr(kernel, "PROJECTION_MAX_NODES", second[0])
    with pytest.raises(UnknownSemanticOperator) as caught:
        kernel.project_selected_grammar("yes", ["$"], grammar, work_budget=meter)
    assert caught.value.diagnostics["reason"] == "json_node_limit_exceeded"


def test_user_defined_scalar_and_container_types_are_not_executed_as_json():
    class StrangeInt(int):
        def __eq__(self, other):
            pytest.fail("user-defined equality must never run")

    class StrangeList(list):
        def __iter__(self):
            pytest.fail("user-defined iteration must never run")

    for value in (StrangeInt(1), StrangeList([1])):
        with pytest.raises(UnknownSemanticOperator) as caught:
            kernel.project_selected_grammar(value, ["$"], {"type": "integer"})
        assert caught.value.diagnostics["reason"] == "non_json_value"


def test_partial_array_and_optional_object_do_not_infer_constraints():
    source = {
        "records": [{"selected": "one", "extra": 1}, {"selected": "two", "extra": 2}]
    }
    grammar = {
        "type": "object",
        "fields": {
            "records": {
                "type": "array",
                "min_items": 2,
                "items": {
                    "type": "object",
                    "fields": {
                        "selected": {"type": "string"},
                        "extra": {"type": "integer"},
                    },
                },
            }
        },
    }
    assert kernel.project_selected_grammar(
        source, ["$.records[*].selected"], grammar
    ) == {
        "type": "object",
        "fields": {
            "records": {
                "type": "array",
                "items": {"type": "object", "fields": {"selected": {"type": "string"}}},
            }
        },
    }
