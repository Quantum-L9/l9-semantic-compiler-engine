"""Synthetic tests for experimental selector-backed grammar projection.

Purpose: check projection of explicitly declared grammar through selection masks.
Owning component: l9_semantic_compiler.experimental.grammar_projection.
Status: experimental and non-authoritative; these examples make no production,
admission, canonical-semantic, or schema-generation pass claims.
"""

import json
from copy import deepcopy

import pytest

from l9_semantic_compiler.engine.errors import (
    InvalidProfile,
    SemanticCompilerError,
    UnknownSemanticOperator,
)
from l9_semantic_compiler.experimental.grammar_projection import (
    project_selected_grammar,
)


# The compatibility module re-exports select_records, but the implementation
# resolves it in its own module; a guard must patch where the call is made.
_IMPLEMENTATION_SELECT_RECORDS = (
    "l9_semantic_compiler.engine.schema_grammar_projection.select_records"
)


def test_selection_guard_patches_the_live_call_site(monkeypatch):
    calls = []

    def recording(document, selectors):
        calls.append(list(selectors))
        raise UnknownSemanticOperator("guard reached")

    monkeypatch.setattr(_IMPLEMENTATION_SELECT_RECORDS, recording)
    with pytest.raises(UnknownSemanticOperator, match="guard reached"):
        project_selected_grammar(
            {"value": "x"}, ["$"], {"type": "object", "fields": {}}
        )
    assert calls == [["$"]]


def _sorted_json(value):
    """Render independently using the repository's sorted canonical JSON form."""
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def test_independent_sources_and_repeated_canonical_rendering():
    # Identical field names do not authorize sharing grammars between sources.
    sources = [
        (
            {"shared": "ready", "observed": True, "private": "hidden"},
            {
                "type": "object",
                "required": ["shared", "private"],
                "fields": {
                    "shared": {"type": "string", "enum": ["ready", "later"]},
                    "observed": {"type": "boolean"},
                    "private": {"type": "string", "const": "hidden"},
                },
            },
            {
                "type": "object",
                "required": ["shared"],
                "fields": {
                    "shared": {"type": "string", "enum": ["ready", "later"]},
                    "observed": {"type": "boolean"},
                },
            },
        ),
        (
            {"shared": 3, "observed": True, "private": "other"},
            {
                "type": "object",
                "fields": {
                    "shared": {"type": "integer", "enum": [3, 8]},
                    "observed": {"type": "boolean"},
                    "private": {"type": "string", "const": "other"},
                },
            },
            {
                "type": "object",
                "fields": {
                    "shared": {"type": "integer", "enum": [3, 8]},
                    "observed": {"type": "boolean"},
                },
            },
        ),
    ]
    selectors = ["$.shared", "$.observed"]
    rendered = [[], []]
    for _ in range(2):
        for index, (document, grammar, expected) in enumerate(sources):
            independent_document = deepcopy(document)
            independent_grammar = deepcopy(grammar)
            independent_selectors = list(selectors)
            descriptor = project_selected_grammar(
                independent_document, independent_selectors, independent_grammar
            )
            assert descriptor == expected
            assert independent_document == document
            assert independent_grammar == grammar
            assert independent_selectors == selectors
            rendered[index].append(_sorted_json(descriptor))
            assert rendered[index][-1] == _sorted_json(expected)
    assert rendered[0][0] == rendered[0][1]
    assert rendered[1][0] == rendered[1][1]
    assert rendered[0][0] != rendered[1][0]


def test_root_selection_preserves_nested_schema_as_ordinary_source_data():
    document = {
        "schema": "synthetic-schema-document/v1",
        "type": "object",
        "properties": {
            "schema": {"type": "string"},
            "status": {"type": "string"},
        },
    }
    grammar = {
        "type": "object",
        "required": ["schema"],
        "fields": {
            "schema": {"type": "string"},
            "type": {"type": "string"},
            "properties": {
                "type": "object",
                "fields": {
                    "schema": {
                        "type": "object",
                        "fields": {"type": {"type": "string"}},
                    },
                    "status": {
                        "type": "object",
                        "fields": {"type": {"type": "string"}},
                    },
                },
            },
        },
    }
    expected = {
        "type": "object",
        "required": ["schema"],
        "fields": {
            "schema": {"type": "string"},
            "type": {"type": "string"},
            "properties": {
                "type": "object",
                "fields": {
                    "schema": {
                        "type": "object",
                        "fields": {"type": {"type": "string"}},
                    },
                    "status": {
                        "type": "object",
                        "fields": {"type": {"type": "string"}},
                    },
                },
            },
        },
    }
    assert project_selected_grammar(document, ["$"], grammar) == expected


@pytest.mark.parametrize(
    ("value", "child_grammar", "expected_child"),
    [
        (
            "fixed",
            {"type": "string", "const": "fixed"},
            {"type": "string", "const": "fixed"},
        ),
        (
            False,
            {"type": "boolean", "const": False},
            {"type": "boolean", "const": False},
        ),
        (0, {"type": "integer", "enum": [0, 7]}, {"type": "integer", "enum": [0, 7]}),
        (
            1.5,
            {"type": "number", "enum": [1.5, 3.25]},
            {"type": "number", "enum": [1.5, 3.25]},
        ),
        (None, {"type": "null", "const": None}, {"type": "null", "const": None}),
        (True, {"type": "boolean"}, {"type": "boolean"}),
    ],
)
def test_direct_whole_scalar_preserves_only_explicit_constraints(
    value, child_grammar, expected_child
):
    document = {"value": value, "omitted": "outside selection"}
    grammar = {
        "type": "object",
        "fields": {"value": child_grammar, "omitted": {"type": "string"}},
    }
    assert project_selected_grammar(document, ["$.value"], grammar) == {
        "type": "object",
        "fields": {"value": expected_child},
    }


def _records_specimen():
    document = {
        "records": [
            {"id": "a", "class": "keep", "active": True},
            {"id": "b", "class": "drop", "active": False},
        ],
        "other": "not selected",
    }
    grammar = {
        "type": "object",
        "required": ["records", "other"],
        "fields": {
            "records": {
                "type": "array",
                "min_items": 2,
                "items": {
                    "type": "object",
                    "required": ["id", "class"],
                    "fields": {
                        "id": {"type": "string"},
                        "class": {"type": "string", "enum": ["keep", "drop"]},
                        "active": {"type": "boolean"},
                    },
                },
            },
            "other": {"type": "string"},
        },
    }
    item_descriptor = {
        "type": "object",
        "required": ["id", "class"],
        "fields": {
            "id": {"type": "string"},
            "class": {"type": "string", "enum": ["keep", "drop"]},
            "active": {"type": "boolean"},
        },
    }
    return document, grammar, item_descriptor


def test_direct_array_selection_keeps_explicit_minimum_and_whole_items():
    document, grammar, items = _records_specimen()
    assert project_selected_grammar(document, ["$.records"], grammar) == {
        "type": "object",
        "required": ["records"],
        "fields": {"records": {"type": "array", "min_items": 2, "items": items}},
    }


def test_equality_filter_preserves_record_grammar_but_not_array_minimum():
    document, grammar, items = _records_specimen()
    assert project_selected_grammar(
        document, ['$.records[?(@.class=="keep")]'], grammar
    ) == {
        "type": "object",
        "required": ["records"],
        "fields": {"records": {"type": "array", "items": items}},
    }


def test_equality_filter_without_matching_records_fails_closed():
    document, grammar, _ = _records_specimen()
    with pytest.raises(SemanticCompilerError):
        project_selected_grammar(
            document, ['$.records[?(@.class=="missing")]'], grammar
        )


def test_wildcard_with_uniform_item_masks_projects_record_fields():
    document, grammar, _ = _records_specimen()
    # This case concerns record masks rather than array cardinality.
    del grammar["fields"]["records"]["min_items"]
    assert project_selected_grammar(
        document, ["$.records[*].id", "$.records[*].active"], grammar
    ) == {
        "type": "object",
        "required": ["records"],
        "fields": {
            "records": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["id"],
                    "fields": {
                        "id": {"type": "string"},
                        "active": {"type": "boolean"},
                    },
                },
            }
        },
    }


def test_wildcard_heterogeneous_item_masks_are_unknown_not_a_common_law():
    document = {"records": [{"id": "a", "extra": "yes"}, {"id": "b"}]}
    grammar = {
        "type": "object",
        "fields": {
            "records": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["id"],
                    "fields": {
                        "id": {"type": "string"},
                        "extra": {"type": "string"},
                    },
                },
            }
        },
    }
    with pytest.raises(UnknownSemanticOperator):
        project_selected_grammar(
            document, ["$.records[*].id", "$.records[*].extra"], grammar
        )


def test_selected_child_missing_from_grammar_is_unknown():
    document = {"known": "yes", "selected": 4}
    grammar = {"type": "object", "fields": {"known": {"type": "string"}}}
    with pytest.raises(UnknownSemanticOperator):
        project_selected_grammar(document, ["$.selected"], grammar)


def test_source_grammar_need_not_cover_unselected_source_data():
    document = {"selected": "yes", "uncovered": 4}
    grammar = {"type": "object", "fields": {"selected": {"type": "string"}}}
    assert project_selected_grammar(document, ["$.selected"], grammar) == {
        "type": "object",
        "fields": {"selected": {"type": "string"}},
    }


@pytest.mark.parametrize(
    "child_grammar",
    [
        {"type": "mystery"},
        {"type": "string", "pattern": "^yes$"},
        {"type": "string", "oneOf": [{"type": "string"}]},
    ],
)
def test_unknown_grammar_operator_fails_closed(child_grammar):
    grammar = {"type": "object", "fields": {"selected": child_grammar}}
    with pytest.raises(UnknownSemanticOperator):
        project_selected_grammar({"selected": "yes"}, ["$.selected"], grammar)


def test_unknown_operator_on_unselected_source_branch_fails_closed():
    document = {"selected": "yes", "other": "no"}
    grammar = {
        "type": "object",
        "fields": {
            "selected": {"type": "string"},
            "other": {"type": "string", "pattern": "^no$"},
        },
    }
    with pytest.raises(UnknownSemanticOperator):
        project_selected_grammar(document, ["$.selected"], grammar)


@pytest.mark.parametrize(
    ("document", "grammar"),
    [
        ({"value": "yes"}, {}),
        ({"value": "yes"}, {"type": "object"}),
        ({"value": "yes"}, {"type": "object", "fields": []}),
        (["yes"], {"type": "array"}),
        ({"value": "yes"}, {"type": "object", "fields": {"value": {}}}),
        ({"value": "yes"}, {"type": "object", "fields": {"value": "string"}}),
    ],
)
def test_missing_or_malformed_grammar_syntax_fails_closed(document, grammar):
    with pytest.raises(SemanticCompilerError):
        project_selected_grammar(document, ["$"], grammar)


@pytest.mark.parametrize(
    ("value", "grammar"),
    [
        ("not an object", {"type": "object", "fields": {}}),
        ({}, {"type": "array", "items": {"type": "string"}}),
        (7, {"type": "string"}),
        (1, {"type": "boolean"}),
        (True, {"type": "integer"}),
        (True, {"type": "number"}),
        ("not null", {"type": "null"}),
    ],
)
def test_wrong_source_data_type_is_rejected(value, grammar):
    with pytest.raises(SemanticCompilerError):
        project_selected_grammar(value, ["$"], grammar)


def test_unsupported_selector_has_a_typed_failure():
    document = {"records": [{"id": "a"}]}
    grammar = {
        "type": "object",
        "fields": {
            "records": {
                "type": "array",
                "items": {"type": "object", "fields": {"id": {"type": "string"}}},
            }
        },
    }
    with pytest.raises(SemanticCompilerError):
        project_selected_grammar(document, ["$.records[0].id"], grammar)


@pytest.mark.parametrize("container_kind", ["dict", "list"])
@pytest.mark.parametrize("input_kind", ["document", "grammar"])
def test_shared_containers_are_unknown_before_selection(
    monkeypatch, container_kind, input_kind
):
    if input_kind == "document":
        if container_kind == "dict":
            shared = {"value": "yes"}
            child_grammar = {
                "type": "object",
                "fields": {"value": {"type": "string"}},
            }
        else:
            shared = ["yes"]
            child_grammar = {"type": "array", "items": {"type": "string"}}
        document = {"left": shared, "right": shared}
        grammar = {
            "type": "object",
            "fields": {
                "left": deepcopy(child_grammar),
                "right": deepcopy(child_grammar),
            },
        }
        expected_path = "document/right"
    else:
        document = {"left": "yes", "right": "yes"}
        if container_kind == "dict":
            shared = {"type": "string"}
            fields = {"left": shared, "right": shared}
            expected_path = "grammar/fields/right"
        else:
            shared = ["yes"]
            fields = {
                "left": {"type": "string", "enum": shared},
                "right": {"type": "string", "enum": shared},
            }
            expected_path = "grammar/fields/right/enum"
        grammar = {"type": "object", "fields": fields}

    def selection_must_not_run(*args, **kwargs):
        pytest.fail("shared input reached selector expansion")

    monkeypatch.setattr(_IMPLEMENTATION_SELECT_RECORDS, selection_must_not_run)
    with pytest.raises(UnknownSemanticOperator) as caught:
        project_selected_grammar(document, ["$"], grammar)
    assert caught.value.diagnostics == {
        "reason": "shared_container_not_supported",
        "path": expected_path,
    }


def test_shared_exponential_tree_is_rejected_without_expansion(monkeypatch):
    document = {"leaf": "value"}
    for _ in range(16):
        document = {"left": document, "right": document}

    def selection_must_not_run(*args, **kwargs):
        pytest.fail("shared input reached selector expansion")

    monkeypatch.setattr(_IMPLEMENTATION_SELECT_RECORDS, selection_must_not_run)
    with pytest.raises(UnknownSemanticOperator) as caught:
        project_selected_grammar(document, ["$"], {"type": "object", "fields": {}})
    assert caught.value.diagnostics["reason"] == "shared_container_not_supported"
    assert caught.value.diagnostics["path"].startswith("document/")


@pytest.mark.parametrize("container_kind", ["dict", "list"])
def test_cyclic_containers_are_typed_unknown(container_kind):
    if container_kind == "dict":
        document = {}
        document["self"] = document
        expected_path = "document/self"
    else:
        document = []
        document.append(document)
        expected_path = "document/0"

    with pytest.raises(UnknownSemanticOperator) as caught:
        project_selected_grammar(document, ["$"], {"type": "null"})
    assert caught.value.diagnostics == {
        "reason": "cyclic_container",
        "path": expected_path,
    }


@pytest.mark.parametrize("limit", ["depth", "size"])
def test_json_tree_limits_raise_explicit_typed_unknown(limit):
    if limit == "depth":
        document = None
        for _ in range(129):
            document = [document]
        expected_reason = "json_depth_limit_exceeded"
    else:
        document = [None] * 100_000
        expected_reason = "json_node_limit_exceeded"

    with pytest.raises(UnknownSemanticOperator) as caught:
        project_selected_grammar(
            document, ["$"], {"type": "array", "items": {"type": "null"}}
        )
    assert caught.value.typed_ref == (
        "l9.semantic-compiler.error/UNKNOWN_SEMANTIC_OPERATOR"
    )
    assert caught.value.diagnostics["reason"] == expected_reason
    assert caught.value.diagnostics["path"].startswith("document/")


def test_equal_but_distinct_json_containers_are_accepted():
    document = {
        "left": {"values": ["same", "same"]},
        "right": {"values": ["same", "same"]},
    }
    child_grammar = {
        "type": "object",
        "fields": {"values": {"type": "array", "items": {"type": "string"}}},
    }
    grammar = {
        "type": "object",
        "fields": {
            "left": deepcopy(child_grammar),
            "right": deepcopy(child_grammar),
        },
    }
    assert document["left"] == document["right"]
    assert document["left"] is not document["right"]
    assert document["left"]["values"] is not document["right"]["values"]
    assert project_selected_grammar(document, ["$"], grammar) == grammar


def _container_ids(value):
    if isinstance(value, dict):
        return {id(value)} | set().union(*(_container_ids(v) for v in value.values()))
    if isinstance(value, list):
        return {id(value)} | set().union(*(_container_ids(v) for v in value))
    return set()


@pytest.mark.parametrize("selector", ["$", "$.payload"])
def test_result_does_not_alias_caller_inputs(selector):
    document = {
        "payload": {"status": "ready", "flags": [True, False]},
        "outside": {"private": "not selected by the partial selector"},
    }
    grammar = {
        "type": "object",
        "required": ["payload"],
        "fields": {
            "payload": {
                "type": "object",
                "required": ["status"],
                "fields": {
                    "status": {"type": "string", "enum": ["ready", "waiting"]},
                    "flags": {"type": "array", "items": {"type": "boolean"}},
                },
            },
            "outside": {
                "type": "object",
                "fields": {"private": {"type": "string"}},
            },
        },
    }
    selectors = [selector]
    original_inputs = deepcopy((document, selectors, grammar))
    result = project_selected_grammar(document, selectors, grammar)
    expected = deepcopy(grammar)
    if selector != "$":
        del expected["fields"]["outside"]
    assert result == expected
    assert (document, selectors, grammar) == original_inputs
    assert _container_ids(result).isdisjoint(
        _container_ids(document) | _container_ids(selectors) | _container_ids(grammar)
    )

    result["fields"]["payload"]["fields"]["status"]["enum"].append("result-only")
    result["required"].append("result-only")
    assert (document, selectors, grammar) == original_inputs

    changed_result = deepcopy(result)
    document["payload"]["flags"].append(True)
    grammar["fields"]["payload"]["fields"]["status"]["enum"].append("input-only")
    selectors.append("$.outside")
    assert result == changed_result


def test_missing_wildcard_selection_sanitizes_private_record_ids():
    private_ids = [
        "private-record-alpha-812",
        "private-record-beta-393",
        "private-record-gamma-764",
    ]
    document = {"records": [{"id": value} for value in private_ids]}
    grammar = {
        "type": "object",
        "fields": {
            "records": {
                "type": "array",
                "items": {
                    "type": "object",
                    "fields": {
                        "id": {"type": "string"},
                        "missing": {"type": "string"},
                    },
                },
            },
        },
    }
    with pytest.raises(InvalidProfile) as caught:
        project_selected_grammar(document, ["$.records[*].missing"], grammar)
    diagnostics = caught.value.diagnostics
    assert diagnostics["selector"] == "$.records[*].missing"
    assert diagnostics["records_lacking_selection_count"] == len(private_ids)
    assert "records_lacking_selection" not in diagnostics
    rendered_error = f"{caught.value} {json.dumps(diagnostics, sort_keys=True)}"
    assert all(private_id not in rendered_error for private_id in private_ids)
    assert caught.value.__context__ is None


@pytest.mark.parametrize("selector", ["$.uncovered", "$"])
def test_same_source_requires_grammar_for_selected_but_not_unselected_values(selector):
    document = {"known": "yes", "uncovered": {"private": [1, 2]}}
    grammar = {"type": "object", "fields": {"known": {"type": "string"}}}
    assert project_selected_grammar(document, ["$.known"], grammar) == grammar

    with pytest.raises(UnknownSemanticOperator) as caught:
        project_selected_grammar(document, [selector], grammar)
    assert caught.value.diagnostics == {
        "reason": "selected_field_missing_grammar",
        "path": "document/uncovered",
    }
