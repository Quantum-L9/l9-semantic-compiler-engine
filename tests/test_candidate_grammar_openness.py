"""Object openness is governed explicitly, not inferred from a source snapshot."""

from copy import deepcopy

import pytest

from l9_semantic_compiler.engine.errors import (
    StructuralValidationFailed,
    UnknownSemanticOperator,
)
from l9_semantic_compiler.engine.schema_grammar_projection import (
    project_selected_grammar,
)
from l9_semantic_compiler.passes import schema_candidate_synthesis as synthesis_pass
from l9_semantic_compiler.passes.schema_candidate_synthesis import (
    _synthesize_candidate_pair,
    verify_candidate_pair,
)
from l9_semantic_compiler.passes.schema_candidate_v2 import (
    validate_candidate_projection,
)
from test_schema_candidate_synthesis import _repin_profile, _resolved


def _one_source(document, grammar, selectors=None):
    resolved = _resolved()
    source = resolved["sources"][1]
    resolved["sources"] = [source]
    resolved["source_order"] = [source["source_class"]]
    source["document"] = deepcopy(document)
    source["grammar"] = deepcopy(grammar)
    source["selectors"] = list(selectors or ["$"])
    source["applicability"] = source["selectors"].copy()
    resolved["projection"]["record"]["sources"] = {
        source["source_class"]: {"selectors": source["selectors"].copy()}
    }
    _repin_profile(resolved, "projection")
    return resolved


def _descriptor(result):
    return result["projection_schema"]["source_shapes"][0]["descriptor"]


def _validate(result, payload):
    shape = result["projection_schema"]["source_shapes"][0]
    validate_candidate_projection(
        result["projection_schema"],
        payload,
        source_class=shape["source_class"],
        source_ref=shape["source_ref"],
    )


@pytest.mark.parametrize("openness", [None, True, False])
def test_kernel_whole_empty_object_preserves_only_declared_openness(openness):
    grammar = {"type": "object", "fields": {}}
    if openness is not None:
        grammar["additional_properties"] = openness
    assert project_selected_grammar({}, ["$"], grammar) == grammar


@pytest.mark.parametrize("openness", [None, True, False])
def test_kernel_partial_projection_preserves_only_declared_openness(openness):
    grammar = {
        "type": "object",
        "fields": {"selected": {"type": "string"}, "omitted": {"type": "integer"}},
    }
    if openness is not None:
        grammar["additional_properties"] = openness
    result = project_selected_grammar(
        {"selected": "example", "omitted": 4}, ["$.selected"], grammar
    )
    expected = {"type": "object", "fields": {"selected": {"type": "string"}}}
    if openness is not None:
        expected["additional_properties"] = openness
    assert result == expected


@pytest.mark.parametrize("invalid", [None, 0, 1, "true", [], {}])
def test_kernel_and_assembler_reject_nonboolean_openness(invalid):
    grammar = {"type": "object", "fields": {}, "additional_properties": invalid}
    with pytest.raises(UnknownSemanticOperator) as kernel_error:
        project_selected_grammar({}, ["$"], grammar)
    assert kernel_error.value.diagnostics["reason"] == "invalid_additional_properties"
    with pytest.raises(UnknownSemanticOperator) as assembly_error:
        _synthesize_candidate_pair(_one_source({}, grammar))
    assert assembly_error.value.diagnostics["reason"] == "invalid_additional_properties"


def test_undeclared_source_fields_are_allowed_only_when_not_explicitly_closed():
    document = {"selected": "example", "uncovered": 4}
    grammar = {"type": "object", "fields": {"selected": {"type": "string"}}}
    # The old kernel API still permits unselected, undeclared fields when omitted.
    assert project_selected_grammar(document, ["$.selected"], grammar) == grammar
    grammar["additional_properties"] = True
    assert project_selected_grammar(document, ["$.selected"], grammar) == grammar
    result = _synthesize_candidate_pair(_one_source(document, grammar, ["$.selected"]))
    assert _descriptor(result) == grammar
    # Explicit open shape is allowed, but it is not an exact-selection check.
    _validate(result, {"selected": "example", "uncovered": 4})
    grammar["additional_properties"] = False
    with pytest.raises(UnknownSemanticOperator) as error:
        project_selected_grammar(document, ["$.selected"], grammar)
    assert error.value.diagnostics == {
        "reason": "source_additional_field_not_allowed",
        "path": "document/uncovered",
    }
    with pytest.raises(UnknownSemanticOperator):
        _synthesize_candidate_pair(_one_source(document, grammar, ["$.selected"]))


def test_closed_unselected_nested_source_is_still_validated():
    document = {"selected": "x", "other": {"declared": True, "extra": 1}}
    grammar = {
        "type": "object",
        "additional_properties": False,
        "fields": {
            "selected": {"type": "string"},
            "other": {
                "type": "object",
                "additional_properties": False,
                "fields": {"declared": {"type": "boolean"}},
            },
        },
    }
    with pytest.raises(UnknownSemanticOperator) as error:
        project_selected_grammar(document, ["$.selected"], grammar)
    assert error.value.diagnostics == {
        "reason": "source_additional_field_not_allowed",
        "path": "document/other/extra",
    }


@pytest.mark.parametrize(
    ("document", "grammar"),
    [
        ("x", {"type": "string", "additional_properties": False}),
        (
            [],
            {
                "type": "array",
                "items": {"type": "string"},
                "additional_properties": True,
            },
        ),
        ([], {"type": "string_list", "additional_properties": False}),
    ],
)
def test_openness_keyword_is_not_supported_on_non_objects(document, grammar):
    with pytest.raises(UnknownSemanticOperator) as error:
        project_selected_grammar(document, ["$"], grammar)
    assert error.value.diagnostics["reason"] == "unknown_grammar_keyword"


@pytest.mark.parametrize("selector", ["$", "$.uncovered"])
def test_explicit_open_does_not_excuse_missing_grammar_for_selected_fields(selector):
    document = {"selected": "example", "uncovered": 4}
    grammar = {
        "type": "object",
        "additional_properties": True,
        "fields": {"selected": {"type": "string"}},
    }
    with pytest.raises(UnknownSemanticOperator) as error:
        _synthesize_candidate_pair(_one_source(document, grammar, [selector]))
    assert error.value.diagnostics["reason"] == "selected_field_missing_grammar"


@pytest.mark.parametrize(
    ("grammar", "reason"),
    [
        ({"type": "object", "fields": {}}, "object_openness_not_explicit"),
        (
            {"type": "object", "fields": {}, "additional_properties": True},
            "unrestricted_object_descriptor",
        ),
    ],
)
def test_whole_empty_object_missing_openness_or_open_catchall_is_unknown(
    grammar, reason
):
    # Generic kernel calls remain backward-compatible; assembling a candidate is stricter.
    assert project_selected_grammar({}, ["$"], grammar) == grammar
    with pytest.raises(UnknownSemanticOperator) as error:
        _synthesize_candidate_pair(_one_source({}, grammar))
    assert error.value.diagnostics["reason"] == reason


def test_whole_closed_empty_object_is_valid_and_forbids_extras():
    grammar = {"type": "object", "fields": {}, "additional_properties": False}
    result = _synthesize_candidate_pair(_one_source({}, grammar))
    assert _descriptor(result) == grammar
    _validate(result, {})
    with pytest.raises(StructuralValidationFailed):
        _validate(result, {"extra": "not governed"})
    assert verify_candidate_pair(result) is None


def test_empty_source_does_not_imply_a_closed_shape_or_requiredness():
    grammar = {
        "type": "object",
        "additional_properties": True,
        "fields": {"optional": {"type": "string"}},
    }
    result = _synthesize_candidate_pair(_one_source({}, grammar))
    assert _descriptor(result) == grammar
    _validate(result, {})
    _validate(result, {"unobserved": True})
    assert "required" not in _descriptor(result)


@pytest.mark.parametrize("location", ["root", "nested", "array_item"])
def test_assembler_rejects_missing_openness_recursively(location):
    item = {
        "type": "object",
        "fields": {"value": {"type": "string"}},
        "additional_properties": False,
    }
    grammar = {
        "type": "object",
        "additional_properties": False,
        "fields": {
            "child": deepcopy(item),
            "items": {"type": "array", "items": deepcopy(item)},
        },
    }
    document = {"child": {"value": "one"}, "items": [{"value": "two"}]}
    if location == "root":
        del grammar["additional_properties"]
    elif location == "nested":
        del grammar["fields"]["child"]["additional_properties"]
    else:
        del grammar["fields"]["items"]["items"]["additional_properties"]
    with pytest.raises(UnknownSemanticOperator) as error:
        _synthesize_candidate_pair(_one_source(document, grammar))
    assert error.value.diagnostics["reason"] == "object_openness_not_explicit"


def test_unemitted_object_openness_is_not_invented_or_required():
    grammar = {
        "type": "object",
        "additional_properties": False,
        "fields": {
            "selected": {"type": "string"},
            "unselected": {"type": "object", "fields": {}},
        },
    }
    result = _synthesize_candidate_pair(
        _one_source({"selected": "x", "unselected": {}}, grammar, ["$.selected"])
    )
    assert _descriptor(result) == {
        "type": "object",
        "additional_properties": False,
        "fields": {"selected": {"type": "string"}},
    }


def test_partial_nested_projection_copies_true_and_false_with_provenance():
    grammar = {
        "type": "object",
        "additional_properties": False,
        "fields": {
            "container": {
                "type": "object",
                "additional_properties": True,
                "fields": {
                    "selected": {"type": "string"},
                    "omitted": {"type": "integer"},
                },
            },
            "elsewhere": {"type": "boolean"},
        },
    }
    document = {
        "container": {"selected": "x", "omitted": 3, "unknown": "unselected"},
        "elsewhere": True,
    }
    result = _synthesize_candidate_pair(
        _one_source(document, grammar, ["$.container.selected"])
    )
    assert _descriptor(result) == {
        "type": "object",
        "additional_properties": False,
        "fields": {
            "container": {
                "type": "object",
                "additional_properties": True,
                "fields": {"selected": {"type": "string"}},
            }
        },
    }
    traces = [
        trace
        for trace in result["provenance"]["constraint_traces"]
        if trace["constraint"] == "additional_properties"
    ]
    assert {
        (candidate, trace["grammar_constraint_path"], trace["derivation"])
        for trace in traces
        for candidate in trace["candidates"]
    } == {
        (candidate, path, "copied_from_grammar")
        for candidate in ("projection_schema", "composition_schema")
        for path in (
            "/grammar/additional_properties",
            "/grammar/fields/container/additional_properties",
        )
    }
    assert len(traces) == 2
    for trace in traces:
        assert trace["candidates"] == ["projection_schema", "composition_schema"]
        assert trace["candidate_constraint_path"].endswith("/additional_properties")
    _validate(result, {"container": {"selected": "x", "anything": 99}})
    with pytest.raises(StructuralValidationFailed):
        _validate(result, {"container": {"selected": "x"}, "elsewhere": True})


@pytest.mark.parametrize("required", [None, ["omitted"]])
def test_closed_partial_selection_does_not_infer_required_fields(required):
    grammar = {
        "type": "object",
        "additional_properties": False,
        "fields": {
            "observed": {"type": "string"},
            "omitted": {"type": "integer"},
        },
    }
    if required is not None:
        grammar["required"] = required
    result = _synthesize_candidate_pair(
        _one_source({"observed": "x", "omitted": 3}, grammar, ["$.observed"])
    )
    expected = {
        "type": "object",
        "additional_properties": False,
        "fields": {"observed": {"type": "string"}},
    }
    if required is not None:
        expected["required"] = []
    assert _descriptor(result) == expected
    # Schema conformance is not exact selection: no observed field becomes required.
    _validate(result, {})
    _validate(result, {"observed": "x"})
    with pytest.raises(StructuralValidationFailed):
        _validate(result, {"observed": "x", "omitted": 3})


def test_assembler_checks_projected_openness_even_if_kernel_is_faulty(monkeypatch):
    grammar = {
        "type": "object",
        "additional_properties": False,
        "fields": {"value": {"type": "string"}},
    }

    def faulty_project(document, selectors, source_grammar):
        result = deepcopy(source_grammar)
        del result["additional_properties"]
        return result

    monkeypatch.setattr(synthesis_pass, "project_selected_grammar", faulty_project)
    with pytest.raises(UnknownSemanticOperator) as error:
        _synthesize_candidate_pair(_one_source({"value": "x"}, grammar))
    assert error.value.diagnostics["reason"] == "object_openness_not_explicit"
