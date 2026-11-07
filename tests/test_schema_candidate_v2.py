"""Independent synthetic tests of the non-admitted candidate-only interpreter."""

from copy import deepcopy
import inspect
import tracemalloc

import pytest

from l9_semantic_compiler.passes import schema_candidate_v2 as v2
from l9_semantic_compiler.engine.errors import (
    StructuralValidationFailed,
    UnknownSemanticOperator,
)
from l9_semantic_compiler.passes.schema_candidate_v2 import (
    CANDIDATE_DIALECT_REF,
    validate_candidate_composition,
    validate_candidate_descriptor,
    validate_candidate_projection,
)
from l9_semantic_compiler.passes.validate import schema_violations


DIALECT = {
    "ref": "l9.schema-dialect/candidate-v2@1",
    "path": "drafts/candidate-dialect.yaml",
    "revision": "a" * 40,
    "digest": "sha256:" + "b" * 64,
    "owner": "independent-fixture-owner",
    "approval_status": "candidate",
}


def _shape(source_class, source_ref, descriptor):
    return {
        "source_class": source_class,
        "source_ref": source_ref,
        "descriptor": descriptor,
    }


def _projection(*shapes):
    return {
        "document_kind": "projection_schema_candidate",
        "canonical": False,
        "admission": "not_granted",
        "schema_id": "fixture-projection/v2",
        "dialect": deepcopy(DIALECT),
        "source_shapes": list(shapes),
    }


def _composition(*shapes):
    candidate = _projection(*shapes)
    candidate["document_kind"] = "composition_schema_candidate"
    candidate["schema_id"] = "fixture-composition/v2"
    candidate["required_namespaces"] = [shape["source_class"] for shape in shapes]
    return candidate


def _one(descriptor):
    return _projection(_shape("alpha", "fixture/alpha@1", descriptor))


def _validate(candidate, payload, source_class="alpha", source_ref="fixture/alpha@1"):
    return validate_candidate_projection(
        candidate, payload, source_class=source_class, source_ref=source_ref
    )


def _colliding_shapes():
    return (
        _shape(
            "alpha",
            "fixture/alpha@1",
            {
                "type": "object",
                "required": ["same"],
                "fields": {"same": {"type": "string", "const": "alpha"}},
                "additional_properties": True,
            },
        ),
        _shape(
            "beta",
            "fixture/beta@1",
            {
                "type": "object",
                "required": ["same"],
                "fields": {"same": {"type": "integer", "const": 7}},
                "additional_properties": True,
            },
        ),
    )


def test_dispatch_collision_uses_only_explicit_envelope_identity():
    candidate = _projection(*_colliding_shapes())
    # Misleading identity and schema fields in an open payload cannot select a branch.
    payload = {
        "same": "alpha",
        "source_class": "beta",
        "source_ref": "fixture/beta@1",
        "schema": "fixture/alpha@1",
    }
    assert _validate(candidate, payload) is None
    with pytest.raises(StructuralValidationFailed):
        _validate(candidate, payload, "beta", "fixture/beta@1")
    assert _validate(candidate, {"same": 7}, "beta", "fixture/beta@1") is None
    with pytest.raises(StructuralValidationFailed):
        _validate(candidate, {"same": 7}, "beta", "fixture/alpha@1")
    with pytest.raises(StructuralValidationFailed):
        _validate(candidate, payload, "unknown", "fixture/alpha@1")


@pytest.mark.parametrize("identity", [(None, "r"), ("alpha", ""), (" ", "r"), (0, "r")])
def test_missing_dispatch_identity_is_unknown(identity):
    with pytest.raises(UnknownSemanticOperator, match="candidate schema"):
        _validate(_one({"type": "null"}), None, *identity)


def test_dispatch_arguments_are_keyword_only():
    parameters = inspect.signature(validate_candidate_projection).parameters
    assert [
        name
        for name, parameter in parameters.items()
        if parameter.kind is inspect.Parameter.KEYWORD_ONLY
    ] == ["source_class", "source_ref"]
    positional = (_one({"type": "null"}), None, "alpha", "ref")
    with pytest.raises(TypeError):
        validate_candidate_projection(*positional)


@pytest.mark.parametrize(
    ("descriptor", "good", "bad"),
    [
        ({"type": "object", "fields": {}, "additional_properties": False}, {}, []),
        ({"type": "array", "items": {"type": "string"}}, ["a"], [1]),
        ({"type": "string_list"}, ["", " "], ["a", None]),
        ({"type": "string"}, "", 1),
        ({"type": "boolean"}, False, 0),
        ({"type": "integer"}, 1, True),
        ({"type": "integer"}, 1, 1.0),
        ({"type": "number"}, 1.25, True),
        ({"type": "number"}, 1, "1"),
        ({"type": "null"}, None, False),
    ],
)
def test_supported_type_checks_are_strict(descriptor, good, bad):
    assert _validate(_one(descriptor), good) is None
    with pytest.raises(StructuralValidationFailed) as caught:
        _validate(_one(descriptor), bad)
    assert caught.value.diagnostics["reason"] == "type_mismatch"


def test_optional_field_is_optional_but_present_null_is_not_skipped():
    candidate = _one(
        {
            "type": "object",
            "fields": {"optional": {"type": "string"}, "nil": {"type": "null"}},
            "additional_properties": False,
        }
    )
    assert _validate(candidate, {}) is None
    assert _validate(candidate, {"optional": "", "nil": None}) is None
    with pytest.raises(StructuralValidationFailed) as caught:
        _validate(candidate, {"optional": None})
    assert caught.value.diagnostics == {
        "reason": "type_mismatch",
        "path": "payload/optional",
    }


def test_only_explicit_requiredness_and_const_are_enforced():
    candidate = _one(
        {
            "type": "object",
            "fields": {
                "switch": {"type": "boolean"},
                "must": {"type": "string"},
            },
            "required": ["must"],
            "additional_properties": True,
        }
    )
    for value in (True, False):
        assert _validate(candidate, {"must": "", "switch": value, "extra": 5}) is None
    assert _validate(candidate, {"must": "present"}) is None
    with pytest.raises(StructuralValidationFailed) as caught:
        _validate(candidate, {"switch": True})
    assert caught.value.diagnostics["reason"] == "required_field_missing"


@pytest.mark.parametrize("kind", ["string_list", "array"])
def test_list_minimum_is_enforced_without_inferred_nonempty(kind):
    descriptor = {"type": kind, "min_items": 2}
    if kind == "array":
        descriptor["items"] = {"type": "string"}
    candidate = _one(descriptor)
    with pytest.raises(StructuralValidationFailed) as caught:
        _validate(candidate, ["one"])
    assert caught.value.diagnostics["reason"] == "min_items_mismatch"
    assert _validate(candidate, ["", "two"]) is None
    assert _validate(_one({**descriptor, "min_items": 0}), []) is None
    del descriptor["min_items"]
    assert _validate(_one(descriptor), []) is None


@pytest.mark.parametrize("minimum", [-1, True, 1.0, "1", None])
@pytest.mark.parametrize("kind", ["string_list", "array"])
def test_malformed_minimum_is_unknown(minimum, kind):
    descriptor = {"type": kind, "min_items": minimum}
    if kind == "array":
        descriptor["items"] = {"type": "string"}
    with pytest.raises(UnknownSemanticOperator):
        _validate(_one(descriptor), [])


@pytest.mark.parametrize(
    ("descriptor", "good", "bad"),
    [
        ({"type": "string", "const": "a", "enum": ["a", "b"]}, "a", "b"),
        ({"type": "string", "enum": ["a", "b"]}, "b", "c"),
        ({"type": "boolean", "const": False}, False, True),
        ({"type": "integer", "enum": [0, 3]}, 3, 2),
        ({"type": "number", "const": 1}, 1.0, 2),
        ({"type": "number", "enum": [1, 1.5]}, 1.5, 2.5),
        ({"type": "null", "const": None, "enum": [None]}, None, "null"),
    ],
)
def test_scalar_const_and_enum_are_enforced(descriptor, good, bad):
    assert _validate(_one(descriptor), good) is None
    with pytest.raises(StructuralValidationFailed):
        _validate(_one(descriptor), bad)


def test_empty_enum_is_a_valid_explicit_constraint_accepting_no_values():
    with pytest.raises(StructuralValidationFailed) as caught:
        _validate(_one({"type": "string", "enum": []}), "anything")
    assert caught.value.diagnostics["reason"] == "enum_mismatch"


@pytest.mark.parametrize("keyword", ["const", "enum"])
@pytest.mark.parametrize(
    ("kind", "declared", "wrong_value"),
    [
        ("number", 1, True),
        ("number", 0, False),
        ("integer", 1, True),
        ("integer", 0, False),
        ("boolean", True, 1),
        ("boolean", False, 0),
    ],
)
def test_bool_and_number_never_cross_match_in_const_or_enum(
    keyword, kind, declared, wrong_value
):
    constraint = [declared] if keyword == "enum" else declared
    descriptor = {"type": kind, keyword: constraint}
    assert _validate(_one(descriptor), declared) is None
    with pytest.raises(StructuralValidationFailed):
        _validate(_one(descriptor), wrong_value)
    malformed = [wrong_value] if keyword == "enum" else wrong_value
    with pytest.raises(UnknownSemanticOperator):
        validate_candidate_descriptor({"type": kind, keyword: malformed})


@pytest.mark.parametrize(
    "descriptor",
    [
        {"type": "string", "enum": ["x", "x"]},
        {"type": "number", "enum": [1, 1.0]},
        {"type": "number", "enum": [0, -0.0]},
        {"type": "null", "enum": [None, None]},
        {"type": "boolean", "enum": [True, True]},
    ],
)
def test_duplicate_enum_semantics_are_unknown(descriptor):
    with pytest.raises(UnknownSemanticOperator) as caught:
        validate_candidate_descriptor(descriptor)
    assert caught.value.diagnostics["reason"] == "duplicate_enum_value"


def test_public_descriptor_preflight_requires_no_payload_or_identity():
    descriptor = {
        "type": "object",
        "fields": {"tags": {"type": "string_list", "min_items": 1}},
        "additional_properties": False,
    }
    before = deepcopy(descriptor)
    assert validate_candidate_descriptor(descriptor) is None
    assert descriptor == before
    with pytest.raises(UnknownSemanticOperator):
        validate_candidate_descriptor({"type": "array", "items": {"type": "any"}})


@pytest.mark.parametrize(
    "descriptor",
    [
        {},
        {"type": "any"},
        {"type": "never"},
        "string",
        {"type": "string", "pattern": ".*"},
        {
            "type": "object",
            "fields": {},
            "additional_properties": False,
            "closed": False,
        },
        {"type": "object", "fields": {}, "additional_properties": True},
        {"type": "object"},
        {
            "type": "object",
            "fields": [],
            "required": [],
            "additional_properties": False,
        },
        {
            "type": "object",
            "fields": {},
            "required": ["missing"],
            "additional_properties": False,
        },
        {
            "type": "object",
            "fields": {"a": {"type": "null"}},
            "required": ["a", "a"],
            "additional_properties": False,
        },
        {
            "type": "object",
            "fields": {},
            "required": "a",
            "additional_properties": False,
        },
        {"type": "array"},
        {"type": "array", "items": "string"},
        {"type": "array", "items": {"type": "string"}, "const": []},
        {"type": "string_list", "items": {"type": "string"}},
        {"type": "string_list", "enum": [[]]},
        {"type": "boolean", "const": 1},
        {"type": "integer", "enum": [True]},
        {"type": "number", "const": True},
        {"type": "number", "enum": [float("nan")]},
        {"type": "string", "enum": "yes"},
    ],
)
def test_malformed_or_unsupported_descriptor_is_typed_unknown(descriptor):
    with pytest.raises(UnknownSemanticOperator):
        _validate(_one(descriptor), None)


def test_unselected_branch_and_missing_optional_field_still_check_entire_dialect():
    bad_shape = _shape("beta", "fixture/beta@1", {"type": "string", "future": True})
    with pytest.raises(UnknownSemanticOperator):
        _validate(_projection(_colliding_shapes()[0], bad_shape), {"same": "alpha"})
    candidate = _one(
        {
            "type": "object",
            "fields": {"optional": {"type": "string", "future": 1}},
            "additional_properties": False,
        }
    )
    with pytest.raises(UnknownSemanticOperator):
        _validate(candidate, {})


def test_exact_composition_namespaces_and_each_source_shape():
    candidate = _composition(*_colliding_shapes())
    assert (
        validate_candidate_composition(
            candidate, {"alpha": {"same": "alpha"}, "beta": {"same": 7}}
        )
        is None
    )
    for payload in (
        {"alpha": {"same": "alpha"}},
        {"alpha": {"same": "alpha"}, "beta": {"same": 7}, "extra": {}},
        {"alpha": {"same": 7}, "beta": {"same": "alpha"}},
        [],
    ):
        with pytest.raises(StructuralValidationFailed):
            validate_candidate_composition(candidate, payload)


@pytest.mark.parametrize(
    "namespaces",
    [
        ["alpha"],
        ["alpha", "beta", "extra"],
        ["alpha", "beta", "alpha"],
        ["alpha", None],
    ],
)
def test_invalid_declared_namespace_coverage_is_unknown(namespaces):
    candidate = _composition(*_colliding_shapes())
    candidate["required_namespaces"] = namespaces
    with pytest.raises(UnknownSemanticOperator):
        validate_candidate_composition(
            candidate, {"alpha": {"same": "alpha"}, "beta": {"same": 7}}
        )


@pytest.mark.parametrize(
    "shapes",
    [
        [],
        [
            _shape("alpha", "r1", {"type": "null"}),
            _shape("alpha", "r2", {"type": "null"}),
        ],
        [
            _shape("alpha", "r1", {"type": "null"}),
            _shape("beta", "r1", {"type": "null"}),
        ],
        [_shape("", "r1", {"type": "null"})],
        [_shape("alpha", "", {"type": "null"})],
        [{"source_class": "alpha", "descriptor": {"type": "null"}}],
        [
            {
                "source_class": "alpha",
                "source_ref": "r1",
                "descriptor": {"type": "null"},
                "extra": True,
            }
        ],
    ],
)
def test_missing_or_duplicate_source_classes_and_refs_are_unknown(shapes):
    with pytest.raises(UnknownSemanticOperator):
        _validate(_projection(*shapes), None)


def test_whole_source_schema_document_is_ordinary_data():
    document = {
        "schema": "source-schema/v1",
        "type": "object",
        "properties": {"schema": {"type": "string"}},
    }
    descriptor = {
        "type": "object",
        "required": ["schema", "properties"],
        "additional_properties": False,
        "fields": {
            "schema": {"type": "string"},
            "type": {"type": "string"},
            "properties": {
                "type": "object",
                "additional_properties": False,
                "fields": {
                    "schema": {
                        "type": "object",
                        "fields": {"type": {"type": "string"}},
                        "additional_properties": False,
                    }
                },
            },
        },
    }
    candidate = _one(descriptor)
    original = deepcopy((candidate, document))
    assert _validate(candidate, document) is None
    assert (candidate, document) == original
    document["schema"] = 10
    with pytest.raises(StructuralValidationFailed):
        _validate(candidate, document)


def test_legacy_v1_behavior_remains_unchanged_without_claiming_compatibility():
    # These are direct, local v1 interpreter observations, not binary interop proof.
    assert schema_violations([], {"type": "string_list", "min_items": 1}) == []
    assert (
        schema_violations(
            {"optional": None},
            {"type": "object", "fields": {"optional": {"type": "string"}}},
        )
        == []
    )
    assert schema_violations("yes", {"type": "string", "unknown_keyword": True}) == []
    with pytest.raises(StructuralValidationFailed):
        _validate(_one({"type": "string_list", "min_items": 1}), [])
    with pytest.raises(UnknownSemanticOperator):
        _validate(_one({"type": "string", "unknown_keyword": True}), "yes")


def test_prototype_dialect_identifier_is_not_an_admission_claim():
    assert CANDIDATE_DIALECT_REF == DIALECT["ref"]
    assert _validate(_one({"type": "boolean"}), True) is None


def test_optional_dialect_basis_fields_preserve_unverified_provenance():
    candidate = _one({"type": "boolean"})
    candidate["dialect"].update(
        owner_identity_basis="caller_asserted_not_independently_verified",
        approval_status_basis="document_declared_not_authenticated",
    )
    original = deepcopy(candidate)
    assert _validate(candidate, False) is None
    assert candidate == original
    del candidate["dialect"]["owner_identity_basis"]
    assert _validate(candidate, True) is None


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("owner_identity_basis", "independently_verified"),
        ("approval_status_basis", "authenticated"),
        ("unknown_basis", "anything"),
    ],
)
def test_dialect_rejects_unknown_or_overstated_assurance(key, value):
    candidate = _one({"type": "null"})
    candidate["dialect"][key] = value
    with pytest.raises(UnknownSemanticOperator):
        _validate(candidate, None)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("ref", "other-dialect@1"),
        ("ref", "l9.schema-definition/v1"),
        ("path", "../draft.yaml"),
        ("path", "drafts/./dialect.yaml"),
        ("path", "drafts/.."),
        ("path", "drafts//dialect.yaml"),
        ("path", "drafts/"),
        ("path", "/absolute.yaml"),
        ("path", "drafts/dialect\n.yaml"),
        ("revision", "a" * 39),
        ("digest", "sha256:" + "b" * 63),
        ("owner", " "),
        ("approval_status", "approved"),
    ],
)
def test_malformed_or_unsupported_dialect_is_unknown(key, value):
    candidate = _one({"type": "null"})
    candidate["dialect"][key] = value
    with pytest.raises(UnknownSemanticOperator):
        _validate(candidate, None)


def test_dialect_path_allows_non_special_dot_segments():
    candidate = _one({"type": "null"})
    candidate["dialect"]["path"] = "drafts/.../.hidden/dialect.v2.yaml"
    assert _validate(candidate, None) is None


@pytest.mark.parametrize(
    "change", ["missing", "extra", "wrong_kind", "canonical", "admitted"]
)
def test_candidate_wrapper_is_strictly_non_admitted(change):
    candidate = _one({"type": "null"})
    if change == "missing":
        del candidate["schema_id"]
    elif change == "extra":
        candidate["unknown"] = True
    elif change == "wrong_kind":
        candidate["document_kind"] = "composition_schema_candidate"
    elif change == "canonical":
        candidate["canonical"] = 0  # equality to False is not sufficient
    else:
        candidate["admission"] = "granted"
    with pytest.raises(UnknownSemanticOperator):
        _validate(candidate, None)


def test_candidate_and_payload_reject_non_json_and_cycles():
    with pytest.raises(UnknownSemanticOperator):
        _validate(_one({"type": "string", "enum": [float("nan")]}), "x")
    candidate = _one({"type": "object", "fields": {}, "additional_properties": False})
    for payload in ({"untyped_extra": float("nan")}, {3: "bad key"}, {"x": (1, 2)}):
        with pytest.raises(StructuralValidationFailed):
            _validate(candidate, payload)
    cycle = {}
    cycle["loop"] = cycle
    with pytest.raises(StructuralValidationFailed):
        _validate(candidate, cycle)
    candidate["source_shapes"][0]["descriptor"]["fields"]["cycle"] = candidate
    with pytest.raises(UnknownSemanticOperator):
        _validate(candidate, {})


def test_shared_json_subtrees_are_safe_and_bounded():
    value = {"name": "same"}
    assert (
        _validate(
            _one(
                {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "fields": {"name": {"type": "string"}},
                        "additional_properties": False,
                    },
                }
            ),
            [value, value],
        )
        is None
    )
    nested = None
    for _ in range(130):
        nested = [nested]
    with pytest.raises(UnknownSemanticOperator) as caught:
        _validate(_one({"type": "null"}), nested)
    assert caught.value.diagnostics["reason"] == "json_depth_limit_exceeded"


def test_wide_inputs_hit_node_limit_before_fanout():
    with pytest.raises(UnknownSemanticOperator) as caught:
        _validate(_one({"type": "array", "items": {"type": "null"}}), [None] * 100_000)
    assert caught.value.diagnostics["reason"] == "json_node_limit_exceeded"
    with pytest.raises(UnknownSemanticOperator) as caught:
        validate_candidate_descriptor({"type": "string", "enum": ["x"] * 100_000})
    assert caught.value.diagnostics["reason"] == "json_node_limit_exceeded"


def test_explicit_open_and_closed_objects_and_escaped_diagnostics():
    fields = {"known": {"type": "string"}}
    closed = _one({"type": "object", "fields": fields, "additional_properties": False})
    opened = _one({"type": "object", "fields": fields, "additional_properties": True})
    assert _validate(closed, {"known": "yes"}) is None
    assert _validate(opened, {"known": "yes", "~/extra": {"any": [False]}}) is None
    with pytest.raises(StructuralValidationFailed) as caught:
        _validate(closed, {"known": "yes", "~/extra": 1})
    assert caught.value.diagnostics == {
        "reason": "additional_property_not_allowed",
        "path": "payload/~0~1extra",
    }
    with pytest.raises(StructuralValidationFailed) as caught:
        _validate(opened, {"known": None, "extra": True})
    assert caught.value.diagnostics["reason"] == "type_mismatch"


def test_closed_empty_object_is_not_an_unrestricted_open_object():
    descriptor = {"type": "object", "fields": {}, "additional_properties": False}
    assert validate_candidate_descriptor(descriptor) is None
    assert _validate(_one(descriptor), {}) is None
    with pytest.raises(StructuralValidationFailed) as caught:
        _validate(_one(descriptor), {"x": None})
    assert caught.value.diagnostics["reason"] == "additional_property_not_allowed"
    with pytest.raises(UnknownSemanticOperator) as caught:
        validate_candidate_descriptor({**descriptor, "additional_properties": True})
    assert caught.value.diagnostics["reason"] == "unrestricted_open_object"


@pytest.mark.parametrize("openness", [None, 0, 1, "false", [], {}])
def test_non_boolean_openness_is_unknown(openness):
    descriptor = {
        "type": "object",
        "fields": {"a": {"type": "null"}},
        "additional_properties": openness,
    }
    with pytest.raises(UnknownSemanticOperator) as caught:
        validate_candidate_descriptor(descriptor)
    assert (
        caught.value.diagnostics["reason"] == "object_additional_properties_not_boolean"
    )


def test_omitted_openness_is_unknown_even_in_unselected_or_optional_branches():
    omitted = {"type": "object", "fields": {"x": {"type": "string"}}}
    with pytest.raises(UnknownSemanticOperator):
        _validate(_one(omitted), {"x": "ok"})
    outer = {
        "type": "object",
        "fields": {"optional": omitted},
        "additional_properties": False,
    }
    with pytest.raises(UnknownSemanticOperator):
        _validate(_one(outer), {})
    with pytest.raises(UnknownSemanticOperator):
        _validate(_projection(_colliding_shapes()[0], _shape("beta", "b", omitted)), {})


def test_nested_closed_and_open_policies_apply_in_composition():
    nested = {
        "type": "object",
        "fields": {
            "inner": {
                "type": "object",
                "fields": {"declared": {"type": "boolean"}},
                "additional_properties": False,
            }
        },
        "additional_properties": True,
    }
    candidate = _composition(_shape("alpha", "r", nested))
    assert (
        validate_candidate_composition(
            candidate, {"alpha": {"inner": {"declared": False}, "extra": 1}}
        )
        is None
    )
    with pytest.raises(StructuralValidationFailed) as caught:
        validate_candidate_composition(
            candidate, {"alpha": {"inner": {"declared": False, "extra": 1}}}
        )
    assert caught.value.diagnostics == {
        "reason": "additional_property_not_allowed",
        "path": "payload/alpha/inner/extra",
    }


@pytest.mark.parametrize("key", ["x" * 1025, "é" * 513])
def test_key_limit_counts_utf8_bytes_in_candidate_and_payload(key):
    with pytest.raises(UnknownSemanticOperator) as caught:
        validate_candidate_descriptor(
            {
                "type": "object",
                "fields": {key: {"type": "null"}},
                "additional_properties": False,
            }
        )
    assert caught.value.diagnostics["reason"] == "json_key_bytes_limit_exceeded"
    descriptor = {
        "type": "object",
        "fields": {"known": {"type": "null"}},
        "additional_properties": True,
    }
    with pytest.raises(UnknownSemanticOperator) as caught:
        _validate(_one(descriptor), {key: None})
    assert caught.value.diagnostics == {
        "reason": "json_key_bytes_limit_exceeded",
        "path": "payload",
    }


def test_aggregate_utf8_limit_counts_shared_aliases_and_candidate_plus_payload(
    monkeypatch,
):
    monkeypatch.setattr(v2, "_MAX_UTF8_BYTES", 1200)
    value = "é" * 150
    candidate = _one({"type": "array", "items": {"type": "string"}})
    assert _validate(candidate, [value]) is None
    with pytest.raises(UnknownSemanticOperator) as caught:
        _validate(candidate, [value] * 4)
    assert caught.value.diagnostics["reason"] == "json_utf8_bytes_limit_exceeded"
    # Either half fits; their combined strings and wrapper metadata exceed the cap.
    descriptor = {"type": "string", "const": "é" * 300}
    assert validate_candidate_descriptor(descriptor) is None
    with pytest.raises(UnknownSemanticOperator) as caught:
        _validate(_one(descriptor), descriptor["const"])
    assert caught.value.diagnostics["reason"] == "json_utf8_bytes_limit_exceeded"


def test_path_byte_limit_is_bounded_and_reports_the_safe_parent(monkeypatch):
    monkeypatch.setattr(v2, "_MAX_PATH_BYTES", 128)
    descriptor = {
        "type": "object",
        "fields": {"known": {"type": "null"}},
        "additional_properties": True,
    }
    first = "~" * 60  # Escaping doubles this segment's diagnostic bytes.
    with pytest.raises(UnknownSemanticOperator) as caught:
        _validate(_one(descriptor), {first: {"nested": None}})
    assert caught.value.diagnostics["reason"] == "json_path_bytes_limit_exceeded"
    assert len(caught.value.diagnostics["path"].encode("utf-8")) <= 128


def test_independent_path_depth_and_integer_bounds_are_unknown(monkeypatch):
    descriptor = {
        "type": "object",
        "fields": {"known": {"type": "null"}},
        "additional_properties": True,
    }
    nested = None
    for _ in range(12):
        nested = [nested]
    monkeypatch.setattr(v2, "_MAX_PATH_DEPTH", 10)
    with pytest.raises(UnknownSemanticOperator) as caught:
        _validate(_one(descriptor), {"extra": nested})
    assert caught.value.diagnostics["reason"] == "json_path_depth_limit_exceeded"
    with pytest.raises(UnknownSemanticOperator) as caught:
        _validate(_one({"type": "integer"}), 1 << 12_001)
    assert caught.value.diagnostics["reason"] == "json_integer_limit_exceeded"


def test_long_paths_with_wide_fanout_do_not_render_or_copy_per_sibling(monkeypatch):
    descriptor = {
        "type": "object",
        "fields": {"known": {"type": "null"}},
        "additional_properties": True,
    }
    long_key = "x" * 900
    payload = {long_key: {long_key: {long_key: [None] * 10_000}}}
    candidate = _one(descriptor)

    def unexpected_render(_path):
        raise AssertionError(
            "successful traversal must not construct diagnostic strings"
        )

    monkeypatch.setattr(v2, "_render_path", unexpected_render)
    tracemalloc.start()
    try:
        assert _validate(candidate, payload) is None
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 3_000_000


def test_many_optional_fields_and_array_items_do_not_multiply_work(monkeypatch):
    monkeypatch.setattr(v2, "_MAX_WORK", 30_000)
    fields = {f"field-{index}": {"type": "null"} for index in range(3_000)}
    descriptor = {
        "type": "array",
        "items": {"type": "object", "fields": fields, "additional_properties": False},
    }
    assert _validate(_one(descriptor), [{} for _ in range(3_000)]) is None


def test_large_colliding_numeric_enum_is_indexed_once_for_many_items(monkeypatch):
    monkeypatch.setattr(v2, "_MAX_WORK", 150_000)
    # All these integers have the same Python hash; set-based construction can
    # become quadratic even before the old linear membership scan is repeated.
    enum = [index * (2**61 - 1) for index in range(2_000)]
    descriptor = {"type": "array", "items": {"type": "integer", "enum": enum}}
    assert _validate(_one(descriptor), [enum[-1]] * 4_000) is None
    with pytest.raises(StructuralValidationFailed) as caught:
        _validate(_one(descriptor), [enum[-1] + 1])
    assert caught.value.diagnostics["reason"] == "enum_mismatch"


def test_shared_evaluation_work_budget_fails_closed(monkeypatch):
    monkeypatch.setattr(v2, "_MAX_WORK", 400)
    candidate = _one({"type": "string_list"})
    assert _validate(candidate, [""] * 20) is None
    with pytest.raises(UnknownSemanticOperator) as caught:
        _validate(candidate, [""] * 200)
    assert caught.value.diagnostics["reason"] == "evaluation_work_limit_exceeded"


def test_work_budget_is_shared_across_composition_namespaces(monkeypatch):
    monkeypatch.setattr(v2, "_MAX_WORK", 400)
    descriptor = {"type": "string_list"}
    values = [""] * 90
    assert _validate(_one(descriptor), values) is None
    candidate = _composition(
        _shape("alpha", "r1", descriptor), _shape("beta", "r2", descriptor)
    )
    with pytest.raises(UnknownSemanticOperator) as caught:
        validate_candidate_composition(candidate, {"alpha": values, "beta": values})
    assert caught.value.diagnostics["reason"] == "evaluation_work_limit_exceeded"


def test_scalar_enum_index_preserves_exact_numeric_equality():
    descriptor = {"type": "number", "enum": [2**53 + 1, 1.0, -1]}
    assert _validate(_one(descriptor), 1) is None
    assert _validate(_one(descriptor), 2**53 + 1) is None
    with pytest.raises(StructuralValidationFailed):
        _validate(_one(descriptor), float(2**53 + 1))
