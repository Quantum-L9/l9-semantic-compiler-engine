"""Stage 12 (``conformance``): reference-conformance/v1 over the F1 candidate corpus (data only)."""

from __future__ import annotations

import copy

import pytest
from test_fixture_ir import (
    CORPUS,
    POSITIVE as FIXTURE_IR,
    SPECIMEN,
    _load,
    apply_mutation,
)

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.passes.conformance_ir import (
    RULE_CHECKS,
    conformance_ir_violations,
    obligation_verdict,
)

SCHEMA = _load(SPECIMEN / "semantics" / "conformance_ir.schema.yaml")
POSITIVE = _load(CORPUS / "positive" / "conformance_ir.yaml")


def _negatives(document: str) -> list:
    return [
        pytest.param(spec, id=path.stem)
        for path in sorted((CORPUS / "negative").glob("*.yaml"))
        if (spec := _load(path))["document"] == document
    ]


def test_every_declared_rule_is_implemented():
    assert set(SCHEMA["semantic_rules"]) == set(RULE_CHECKS)


def test_positive_consumes_the_positive_fixture_ir():
    assert POSITIVE["subject"]["fixture_ir_digest"] == digest(FIXTURE_IR)
    assert conformance_ir_violations(POSITIVE, SCHEMA, fixture_ir=FIXTURE_IR) == []


@pytest.mark.parametrize("spec", _negatives("conformance_ir"))
def test_negative_is_rejected_under_its_rule(spec):
    doc = apply_mutation(POSITIVE, spec["mutation"])
    consumed = apply_mutation(FIXTURE_IR, spec.get("fixture_ir_mutation") or [])
    rules = {
        v["rule"] for v in conformance_ir_violations(doc, SCHEMA, fixture_ir=consumed)
    }
    expected = "shape" if spec["violates"] == "structural" else spec["violates"]
    assert expected in rules


@pytest.mark.parametrize("spec", _negatives("verdict"))
def test_unresolved_obligation_never_aggregates_to_pass(spec):
    obligation = apply_mutation(
        POSITIVE["obligations"][spec["obligation_index"]],
        spec.get("obligation_mutation") or [],
    )
    assert (
        obligation_verdict(obligation, spec["case_outcomes"])
        == spec["expected_verdict"]
    )


@pytest.mark.parametrize(
    "outcomes, verdict",
    [
        (
            {
                "create_starts_at_zero": "pass",
                "erased_identity_not_reused": "pass",
            },
            "pass",
        ),
        (
            {
                "create_starts_at_zero": "pass",
                "erased_identity_not_reused": "fail",
            },
            "fail",
        ),
        (
            {
                "create_starts_at_zero": "fail",
                "erased_identity_not_reused": "error",
            },
            "error",
        ),
        ({"create_starts_at_zero": "pass"}, "error"),
        (
            {
                "create_starts_at_zero": "pass",
                "erased_identity_not_reused": "skipped",
            },
            "error",
        ),
    ],
)
def test_verdict_rule(outcomes, verdict):
    # obligations[0] is the fixture_replay obligation with two witnesses in the v3.40.0 corpus.
    assert POSITIVE["obligations"][0]["witnessed_by"] == [
        "create_starts_at_zero",
        "erased_identity_not_reused",
    ]
    assert obligation_verdict(POSITIVE["obligations"][0], outcomes) == verdict


def test_non_replay_obligation_is_unresolved_even_if_mis_dispositioned():
    static = dict(POSITIVE["obligations"][4], disposition="executable")
    assert static["verification_class"] == "static_inspection"
    assert obligation_verdict(static, {}) == "unresolved"


def test_conformance_ir_of_another_fixture_ir_is_stale():
    other = copy.deepcopy(FIXTURE_IR)
    other["fixture_cases"][0]["id"] = "renamed"
    rules = {
        v["rule"] for v in conformance_ir_violations(POSITIVE, SCHEMA, fixture_ir=other)
    }
    assert (
        "subject_and_provenance_fixture_ir_digest_are_the_semantic_digest_of_the_consumed_fixture_ir"
        in rules
    )
