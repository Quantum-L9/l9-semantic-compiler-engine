"""Stage 12 (``conformance``): reference-conformance/v1 over the F1 candidate corpus (data only)."""

from __future__ import annotations

import copy

import pytest
from test_fixture_ir import (
    CORPUS,
    SPECIMEN,
    _load,
    apply_mutation,
)
from test_fixture_ir import (
    POSITIVE as FIXTURE_IR,
)

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.passes.conformance_ir import (
    RULE_CHECKS,
    conformance_ir_violations,
    derive_conformance_ir,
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


def test_derived_conformance_ir_is_valid_and_matches_the_corpus_obligations():
    derived = derive_conformance_ir(
        FIXTURE_IR,
        authority_revision=POSITIVE["authority"]["authority_revision"],
        compiler_version="l9-semantic-compiler@0.0.0-example",
    )
    assert conformance_ir_violations(derived, SCHEMA, fixture_ir=FIXTURE_IR) == []
    fields = (
        "governing_refs",
        "subject_class",
        "observable_semantics",
        "verification_class",
        "witnessed_by",
        "disposition",
        "execution_plan",
    )
    assert [{k: o.get(k) for k in fields} for o in derived["obligations"]] == [
        {k: o.get(k) for k in fields} for o in POSITIVE["obligations"]
    ]
    assert [u["obligation_ref"] for u in derived["unresolved"]] == [
        o["id"] for o in derived["obligations"] if o["disposition"] == "unresolved"
    ]
    for key in ("subject", "provenance"):
        assert {
            k: derived[key][k] for k in ("closure_digest", "fixture_ir_digest")
        } == {k: POSITIVE[key][k] for k in ("closure_digest", "fixture_ir_digest")}
