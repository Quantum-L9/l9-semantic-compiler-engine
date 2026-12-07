"""D22W-MAP witnesses: a typed ``additional_properties`` value descriptor.

Spec: docs/campaigns/scu-2026-12/D22W-MAP.spec.md. A contract-local typed
mapping (free string keys, every value of one declared type) is realized as
``additional_properties: <descriptor>``. Boolean openness is unchanged and is
covered by the pre-existing tests in tests/test_schema_candidate_v2.py.
"""

from copy import deepcopy

import pytest

from l9_semantic_compiler.engine.errors import (
    StructuralValidationFailed,
    UnknownSemanticOperator,
)
from l9_semantic_compiler.passes import schema_candidate_v2 as v2
from l9_semantic_compiler.passes.schema_candidate_v2 import (
    validate_candidate_composition,
    validate_candidate_descriptor,
    validate_candidate_projection,
    validate_descriptor_payload,
)

DIALECT = {
    "ref": "l9.schema-dialect/candidate-v2@1",
    "path": "drafts/candidate-dialect.yaml",
    "revision": "a" * 40,
    "digest": "sha256:" + "b" * 64,
    "owner": "independent-fixture-owner",
    "approval_status": "candidate",
}

STRING_MAP = {
    "type": "object",
    "fields": {},
    "additional_properties": {"type": "string"},
}


def _projection(descriptor):
    return {
        "document_kind": "projection_schema_candidate",
        "canonical": False,
        "admission": "not_granted",
        "schema_id": "fixture-projection/v2",
        "dialect": deepcopy(DIALECT),
        "source_shapes": [
            {
                "source_class": "alpha",
                "source_ref": "fixture/alpha@1",
                "descriptor": descriptor,
            }
        ],
    }


def _project(descriptor, payload):
    return validate_candidate_projection(
        _projection(descriptor),
        payload,
        source_class="alpha",
        source_ref="fixture/alpha@1",
    )


def _unknown_reason(descriptor):
    with pytest.raises(UnknownSemanticOperator) as caught:
        validate_candidate_descriptor(descriptor)
    return caught.value.diagnostics


def _mismatch(descriptor, payload):
    with pytest.raises(StructuralValidationFailed) as caught:
        validate_descriptor_payload(descriptor, payload)
    return caught.value.diagnostics


# --------------------------------------------------------------------- positive


def test_string_to_string_map_is_accepted_and_is_not_unrestricted():
    assert validate_candidate_descriptor(STRING_MAP) is None
    payload = {"satisfied": "ok", "violated": "bad", "": "", "unresolved": "?"}
    assert validate_descriptor_payload(STRING_MAP, payload) is None
    assert _project(STRING_MAP, payload) is None


def test_empty_map_is_accepted():
    assert validate_descriptor_payload(STRING_MAP, {}) is None
    assert _project(STRING_MAP, {}) is None


def test_map_coexists_with_fields_and_required():
    descriptor = {
        "type": "object",
        "fields": {"count": {"type": "integer"}, "label": {"type": "string"}},
        "required": ["count"],
        "additional_properties": {"type": "string"},
    }
    assert validate_candidate_descriptor(descriptor) is None
    # Named fields keep their own descriptor; the value type governs only the rest.
    assert validate_descriptor_payload(descriptor, {"count": 3}) is None
    assert (
        validate_descriptor_payload(descriptor, {"count": 3, "label": "x", "k": "v"})
        is None
    )
    assert _mismatch(descriptor, {"count": "3"}) == {
        "reason": "type_mismatch",
        "path": "payload/count",
    }
    assert _mismatch(descriptor, {"label": "x"}) == {
        "reason": "required_field_missing",
        "path": "payload/count",
    }


def test_value_descriptor_constraints_apply_to_every_additional_value():
    descriptor = {
        "type": "object",
        "fields": {},
        "additional_properties": {"type": "string", "enum": ["a", "b"]},
    }
    assert validate_descriptor_payload(descriptor, {"x": "a", "y": "b"}) is None
    assert _mismatch(descriptor, {"x": "a", "y": "c"}) == {
        "reason": "enum_mismatch",
        "path": "payload/y",
    }


def test_nested_typed_maps_are_validated_recursively():
    descriptor = {
        "type": "object",
        "fields": {},
        "additional_properties": STRING_MAP,
    }
    assert validate_candidate_descriptor(descriptor) is None
    assert validate_descriptor_payload(descriptor, {"outer": {"inner": "v"}}) is None
    assert _mismatch(descriptor, {"outer": {"inner": 1}}) == {
        "reason": "type_mismatch",
        "path": "payload/outer/inner",
    }


def test_typed_map_is_usable_in_composition():
    candidate = _projection(STRING_MAP)
    candidate["document_kind"] = "composition_schema_candidate"
    candidate["schema_id"] = "fixture-composition/v2"
    candidate["required_namespaces"] = ["alpha"]
    assert validate_candidate_composition(candidate, {"alpha": {"k": "v"}}) is None
    with pytest.raises(StructuralValidationFailed) as caught:
        validate_candidate_composition(candidate, {"alpha": {"k": None}})
    assert caught.value.diagnostics == {
        "reason": "type_mismatch",
        "path": "payload/alpha/k",
    }


# --------------------------------------------------------------------- negative


@pytest.mark.parametrize(
    "openness", [None, 0, 1, "string", [], [{"type": "string"}], {}, {"fields": {}}]
)
def test_non_descriptor_openness_is_unknown(openness):
    descriptor = {"type": "object", "fields": {}, "additional_properties": openness}
    assert _unknown_reason(descriptor) == {
        "reason": "object_additional_properties_not_boolean",
        "path": "descriptor",
    }


@pytest.mark.parametrize("kind", ["any", "map", "String", "", None, 1, ["string"]])
def test_unsupported_value_type_is_unknown(kind):
    descriptor = {
        "type": "object",
        "fields": {},
        "additional_properties": {"type": kind},
    }
    assert _unknown_reason(descriptor) == {
        "reason": "missing_or_unsupported_type",
        "path": "descriptor/additional_properties",
    }


def test_value_descriptor_keywords_and_scalars_fail_closed():
    base = {"type": "object", "fields": {}}
    assert _unknown_reason(
        {**base, "additional_properties": {"type": "string", "pattern": ".*"}}
    ) == {
        "reason": "unsupported_descriptor_keyword",
        "path": "descriptor/additional_properties",
    }
    assert _unknown_reason(
        {**base, "additional_properties": {"type": "string", "const": 1}}
    ) == {"reason": "const_type_mismatch", "path": "descriptor/additional_properties"}
    # The value descriptor may not itself be an unrestricted open object.
    assert _unknown_reason(
        {
            **base,
            "additional_properties": {
                "type": "object",
                "fields": {},
                "additional_properties": True,
            },
        }
    ) == {
        "reason": "unrestricted_open_object",
        "path": "descriptor/additional_properties",
    }


def test_invalid_value_descriptor_is_unknown_before_any_payload_is_read():
    descriptor = {
        "type": "object",
        "fields": {},
        "additional_properties": {"type": "any"},
    }
    with pytest.raises(UnknownSemanticOperator) as caught:
        validate_descriptor_payload(descriptor, {"k": object()})
    assert caught.value.diagnostics["reason"] == "missing_or_unsupported_type"


@pytest.mark.parametrize("value", [1, 1.5, True, None, [], {}, ["a"]])
def test_mismatched_payload_value_is_refused(value):
    assert _mismatch(STRING_MAP, {"good": "ok", "bad": value}) == {
        "reason": "type_mismatch",
        "path": "payload/bad",
    }
    with pytest.raises(StructuralValidationFailed):
        _project(STRING_MAP, {"bad": value})


def test_true_with_empty_fields_stays_refused_and_false_stays_closed():
    assert _unknown_reason(
        {"type": "object", "fields": {}, "additional_properties": True}
    ) == {"reason": "unrestricted_open_object", "path": "descriptor"}
    closed = {"type": "object", "fields": {}, "additional_properties": False}
    assert _mismatch(closed, {"k": "v"}) == {
        "reason": "additional_property_not_allowed",
        "path": "payload/k",
    }


def test_required_key_still_needs_a_field_descriptor():
    descriptor = {**STRING_MAP, "required": ["satisfied"]}
    assert _unknown_reason(descriptor) == {
        "reason": "required_field_missing_descriptor",
        "path": "descriptor",
    }


def test_non_string_payload_key_is_refused():
    with pytest.raises(StructuralValidationFailed) as caught:
        validate_descriptor_payload(STRING_MAP, {1: "v"})
    assert caught.value.diagnostics["reason"] == "non_string_mapping_key"


# ------------------------------------------------------------- depth and budget


def _nested_maps(levels):
    descriptor = {"type": "string"}
    for _ in range(levels):
        descriptor = {
            "type": "object",
            "fields": {},
            "additional_properties": descriptor,
        }
    return descriptor


def test_nested_value_descriptor_depth_is_bounded(monkeypatch):
    monkeypatch.setattr(v2, "_MAX_PATH_DEPTH", 10)
    assert validate_candidate_descriptor(_nested_maps(9)) is None
    assert (
        _unknown_reason(_nested_maps(10))["reason"] == "json_path_depth_limit_exceeded"
    )


def test_deep_value_descriptor_hits_json_depth_limit():
    # Each map level is two JSON levels deep in the descriptor document.
    with pytest.raises(UnknownSemanticOperator) as caught:
        validate_candidate_descriptor(_nested_maps(v2._MAX_DEPTH))
    assert caught.value.diagnostics["reason"] == "json_depth_limit_exceeded"


def test_deep_payload_under_nested_maps_is_bounded(monkeypatch):
    monkeypatch.setattr(v2, "_MAX_PATH_DEPTH", 10)
    descriptor = _nested_maps(8)
    payload = "leaf"
    for _ in range(8):
        payload = {"k": payload}
    assert validate_descriptor_payload(descriptor, payload) is None
    deeper = {"k": {"k": payload}}
    with pytest.raises(UnknownSemanticOperator) as caught:
        validate_descriptor_payload(_nested_maps(10), deeper)
    assert caught.value.diagnostics["reason"] == "json_path_depth_limit_exceeded"


def test_wide_map_payload_hits_node_limit():
    payload = {str(index): "v" for index in range(v2._MAX_NODES // 2 + 1)}
    with pytest.raises(UnknownSemanticOperator) as caught:
        validate_descriptor_payload(STRING_MAP, payload)
    assert caught.value.diagnostics["reason"] == "json_node_limit_exceeded"


def test_typed_map_values_are_charged_to_the_work_budget(monkeypatch):
    payload = {str(index): "v" for index in range(200)}
    assert validate_descriptor_payload(STRING_MAP, payload) is None
    budget = v2._Budget()
    v2._descriptor(STRING_MAP, "descriptor", budget)
    before = budget.work
    v2._validate(payload, STRING_MAP, "payload", budget)
    # One unit for the object, then one per key and one per typed value.
    assert budget.work - before == 1 + 2 * len(payload)
    # The full call's work: traversal of descriptor and payload, then evaluation.
    full = v2._Budget()
    v2._check_json(STRING_MAP, candidate=True, budget=full, root="descriptor")
    v2._descriptor(STRING_MAP, "descriptor", full)
    v2._check_json(payload, candidate=False, budget=full)
    before_evaluation = full.work
    v2._validate(payload, STRING_MAP, "payload", full)
    # A limit reached only through the typed-value charges fails closed.
    monkeypatch.setattr(v2, "_MAX_WORK", before_evaluation + 2 * len(payload) - 1)
    with pytest.raises(UnknownSemanticOperator) as caught:
        validate_descriptor_payload(STRING_MAP, payload)
    assert caught.value.diagnostics["reason"] == "evaluation_work_limit_exceeded"
