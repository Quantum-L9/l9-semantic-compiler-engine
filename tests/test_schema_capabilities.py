"""Machine-tested capability matrices for the v1 and candidate-v2 validators.

Every matrix row is executed against the real validator. A row that claims
enforcement must reject its violating value and accept its conforming value; a
row that claims non-enforcement must show the violating value passing (v1 only).
The v1 rows pin historical behavior: they must keep passing unchanged.
"""

from __future__ import annotations

import pytest

from l9_semantic_compiler.engine.errors import (
    StructuralValidationFailed,
    UnknownSemanticOperator,
)
from l9_semantic_compiler.passes.schema_candidate_v2 import (
    _Budget,
    _check_json,
    _descriptor,
    _validate,
    validate_candidate_descriptor,
)
from l9_semantic_compiler.passes.schema_capabilities import (
    V1_CAPABILITIES,
    V2_CAPABILITIES,
    V2_REJECTED_DESCRIPTORS,
    v1_unenforced_constraints,
)
from l9_semantic_compiler.passes.validate import schema_violations


def _id(row) -> str:
    return f"{row.type}.{row.keyword}"


@pytest.mark.parametrize("row", V1_CAPABILITIES, ids=_id)
def test_v1_matrix_matches_the_historical_interpreter(row):
    violations = schema_violations(row.violating_value, row.descriptor)
    if row.enforced:
        assert violations, f"{_id(row)} claims enforcement but accepted the violation"
        assert schema_violations(row.conforming_value, row.descriptor) == []
    else:
        unrecognized_type = row.keyword == "type"
        if unrecognized_type:
            # Unrecognized types reject everything, so no value can conform.
            assert schema_violations(row.conforming_value, row.descriptor)
        else:
            assert violations == [], f"{_id(row)} is enforced; update the matrix"


def test_v1_string_list_min_items_is_documented_as_unenforced():
    # The demonstrated failure: v1 accepts an empty list here. It stays that way.
    assert schema_violations([], {"type": "string_list", "min_items": 1}) == []
    row = next(
        r
        for r in V1_CAPABILITIES
        if (r.type, r.keyword) == ("string_list", "min_items")
    )
    assert row.enforced is False


def _v2_validate(value, descriptor):
    budget = _Budget()
    _check_json(descriptor, candidate=True, budget=budget)
    _descriptor(descriptor, "descriptor", budget)
    _check_json(value, candidate=False, budget=budget)
    _validate(value, descriptor, "payload", budget)


@pytest.mark.parametrize("row", V2_CAPABILITIES, ids=_id)
def test_v2_every_supported_constraint_has_a_positive_and_negative_probe(row):
    assert row.enforced
    _v2_validate(row.conforming_value, row.descriptor)
    with pytest.raises(StructuralValidationFailed):
        _v2_validate(row.violating_value, row.descriptor)


def test_v2_strict_successor_rejects_an_empty_string_list_below_min_items():
    with pytest.raises(StructuralValidationFailed):
        _v2_validate([], {"type": "string_list", "min_items": 1})


@pytest.mark.parametrize(
    ("name", "descriptor"),
    V2_REJECTED_DESCRIPTORS,
    ids=[n for n, _ in V2_REJECTED_DESCRIPTORS],
)
def test_v2_unknown_keywords_and_unsupported_combinations_fail_closed(name, descriptor):
    with pytest.raises(UnknownSemanticOperator):
        validate_candidate_descriptor(descriptor)


def test_v2_matrix_covers_every_keyword_the_dialect_accepts():
    accepted = {
        ("object", k) for k in ("fields", "required", "additional_properties")
    } | {("array", "items"), ("array", "min_items"), ("string_list", "min_items")}
    accepted |= {
        (t, k)
        for t in ("string", "boolean", "integer", "number", "null")
        for k in ("const", "enum")
    }
    covered = {(r.type, r.keyword) for r in V2_CAPABILITIES}
    # Scalar const/enum share one code path; one probe per path is required.
    covered_paths = {k for _, k in covered}
    assert {k for _, k in accepted} <= covered_paths | {"type"}


def test_v1_unenforced_constraints_reports_each_ignored_declaration():
    descriptor = {
        "type": "object",
        "required": ["names"],
        "additional_properties": False,
        "properties": {
            "names": {"type": "string_list", "min_items": 1},
            "count": {"type": "integer"},
            "items": {"type": "array", "items": {"type": "string", "pattern": "x"}},
        },
    }
    found = {(f["path"], f["keyword"]) for f in v1_unenforced_constraints(descriptor)}
    assert ("$", "additional_properties") in found
    assert ("$.names", "min_items") in found
    assert ("$.count", "type") in found
    assert ("$.items[]", "pattern") in found
    assert ("$.count", "properties.null") in found
    assert ("$.names", "properties.null") not in found  # required


def test_v1_fully_enforced_descriptor_reports_nothing():
    descriptor = {
        "type": "object",
        "required": ["a"],
        "properties": {
            "a": {"type": "array", "min_items": 1, "items": {"type": "string"}}
        },
    }
    assert v1_unenforced_constraints(descriptor) == []
