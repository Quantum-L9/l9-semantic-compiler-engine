"""Stage 8 (``fixtures``): fixture-derivation-validator/v1 over the F1 candidate corpus.

The schema and the positive/negative fixtures are the exact F1 candidate bytes carried in
``tests/specimens/<F1_SPECIMEN>`` (Semantic Foundation v3.40.0, Quantum-L9/.github#247 44e02a0;
schemas unchanged since 821c477; candidate, not admitted). Every negative must be
rejected under the rule it names; the positive must pass every document rule. The fixtures are data:
nothing from the specimen is executed.
"""

from __future__ import annotations

import copy
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.passes.fixture_ir import (
    CORRESPONDENCE_RULES,
    RULE_CHECKS,
    FixtureEvidence,
    evaluate_assertion,
    fixture_ir_violations,
)

# The one place the F1 candidate is named; a re-lock changes only this line and the specimen.
F1_SPECIMEN = "github-semantics-f1-v3.40.0"
SPECIMEN = Path(__file__).parent / "specimens" / F1_SPECIMEN
CORPUS = SPECIMEN / "ops" / "fixtures" / "fixture-conformance-ir"


def _load(path: Path):
    return yaml.safe_load(path.read_text())


SCHEMA = _load(SPECIMEN / "semantics" / "fixture_ir.schema.yaml")
POSITIVE = _load(CORPUS / "positive" / "fixture_ir.yaml")
HARNESS_SURFACE = _load(CORPUS / "positive" / "harness_surface.yaml")
DOCUMENT_RULES = [r for r in SCHEMA["semantic_rules"] if r not in CORRESPONDENCE_RULES]


def apply_mutation(base, mutations):
    doc = copy.deepcopy(base)
    for m in mutations:
        holder = doc
        for key in m["path"][:-1]:
            holder = holder[key]
        last = m["path"][-1]
        if m["op"] == "set":
            holder[last] = m["value"]
        elif m["op"] == "delete":
            del holder[last]
        elif m["op"] == "append":
            holder[last].append(m["value"])
        else:  # pragma: no cover - a new corpus op must be implemented, not ignored
            raise AssertionError(f"unknown mutation op {m['op']}")
    return doc


def _negatives(document: str) -> list:
    return [
        pytest.param(spec, id=path.stem)
        for path in sorted((CORPUS / "negative").glob("*.yaml"))
        if (spec := _load(path))["document"] == document
    ]


def _evidence_for(doc, **override) -> FixtureEvidence:
    surface = doc["interface_surface"]
    values = {
        "closure_digest": doc["subject"]["closure_digest"],
        "interface_surface": {
            k: surface[k]
            for k in (
                "actions",
                "problem_contract_refs",
                "setup_ports",
                "forbidden_actions",
            )
        },
        "law_closure": {
            e["law_ref"]: {"law_kind": e["law_kind"], "source": e["source"]}
            for e in doc["law_index"]
        },
        "harness_surface": HARNESS_SURFACE,
    }
    values.update(override)
    return FixtureEvidence(**values)


def test_every_declared_rule_is_implemented():
    assert set(SCHEMA["semantic_rules"]) == set(RULE_CHECKS)


def test_positive_passes_every_rule_with_corresponding_evidence():
    assert (
        fixture_ir_violations(POSITIVE, SCHEMA, evidence=_evidence_for(POSITIVE)) == []
    )


@pytest.mark.parametrize("spec", _negatives("fixture_ir"))
def test_negative_is_rejected_under_its_rule(spec):
    doc = apply_mutation(POSITIVE, spec["mutation"])
    rules = {
        v["rule"]
        for v in fixture_ir_violations(doc, SCHEMA, evidence=None, rules=DOCUMENT_RULES)
    }
    expected = "shape" if spec["violates"] == "structural" else spec["violates"]
    assert expected in rules


@pytest.mark.parametrize("spec", _negatives("evaluation"))
def test_absent_path_at_evaluation_is_an_error_never_a_pass(spec):
    assert (
        evaluate_assertion(
            spec["assertion"], spec.get("recorded") or {}, spec.get("group")
        )
        == spec["expected_outcome"]
    )


def test_correspondence_rules_fail_closed_without_evidence():
    rules = {v["rule"] for v in fixture_ir_violations(POSITIVE, SCHEMA, evidence=None)}
    assert rules == set(CORRESPONDENCE_RULES)


@pytest.mark.parametrize(
    "override, rule",
    [
        (
            {"law_closure": {}},
            "every_law_index_entry_resolves_in_the_consumed_manifest_resolved_closure_at_its_recorded_revision_and_digest",
        ),
        (
            {"closure_digest": "sha256:" + "0" * 64},
            "subject_closure_digest_is_the_closure_digest_of_the_consumed_product_manifest",
        ),
        (
            {"harness_surface": None},
            "harness_controls_and_harness_observations_equal_the_product_harness_surface_entries_without_implementation_ref_for_the_same_product",
        ),
    ],
)
def test_correspondence_mismatch_is_refused(override, rule):
    violations = fixture_ir_violations(
        POSITIVE, SCHEMA, evidence=_evidence_for(POSITIVE, **override)
    )
    assert {v["rule"] for v in violations} == {rule}


def test_surface_not_lowered_from_the_manifest_is_refused():
    evidence = _evidence_for(POSITIVE)
    evidence.interface_surface["forbidden_actions"] = []
    rules = {
        v["rule"] for v in fixture_ir_violations(POSITIVE, SCHEMA, evidence=evidence)
    }
    assert rules == {
        "interface_surface_actions_problem_contracts_and_setup_ports_are_exactly_lowered_from_the_consumed_manifest"
    }


def test_undeclared_field_adds_meaning_and_is_refused():
    doc = copy.deepcopy(POSITIVE)
    doc["fixture_cases"][0]["expected_by_sut"] = True
    rules = {
        v["rule"]
        for v in fixture_ir_violations(doc, SCHEMA, evidence=_evidence_for(doc))
    }
    assert rules == {"fixture_ir_adds_no_law_and_is_never_semantic_authority"}


def test_unimplemented_rule_is_itself_a_violation():
    schema = {**SCHEMA, "semantic_rules": [*SCHEMA["semantic_rules"], "a_new_rule"]}
    violations = fixture_ir_violations(
        POSITIVE, schema, evidence=_evidence_for(POSITIVE)
    )
    assert violations == [
        {"rule": "a_new_rule", "detail": "rule is not implemented by this validator"}
    ]


@pytest.mark.parametrize(
    "predicate, value, operand, outcome",
    [
        ("equals", 1, 1, "pass"),
        ("equals", 1, 2, "fail"),
        ("not_equals", 1, 2, "pass"),
        ("greater_than", 2, 1, "pass"),
        ("less_than", "a", 1, "error"),
        ("includes", [1, 2], 2, "pass"),
        ("excludes", [1, 2], 2, "fail"),
        ("is_null", None, None, "pass"),
    ],
)
def test_evaluate_scalar_predicates(predicate, value, operand, outcome):
    assertion = {
        "target": {"kind": "step", "ref": "when", "path": "v"},
        "predicate": predicate,
    }
    if predicate != "is_null":
        assertion["operand"] = operand
    assert evaluate_assertion(assertion, {"when": {"v": value}}) == outcome


def test_presence_predicates_and_absent_targets():
    target = {"kind": "step", "ref": "when", "path": "missing"}
    assert (
        evaluate_assertion({"target": target, "predicate": "is_absent"}, {"when": {}})
        == "pass"
    )
    assert (
        evaluate_assertion({"target": target, "predicate": "is_present"}, {"when": {}})
        == "fail"
    )
    assert (
        evaluate_assertion(
            {"target": target, "predicate": "equals", "operand": 1}, {"when": {}}
        )
        == "error"
    )
    assert (
        evaluate_assertion({"target": target, "predicate": "equals", "operand": 1}, {})
        == "error"
    )
    observed = {"$observed": {"step": "first", "path": "v"}}
    assertion = {
        "target": {"kind": "step", "ref": "when", "path": "v"},
        "predicate": "equals",
        "operand": observed,
    }
    assert (
        evaluate_assertion(assertion, {"when": {"v": 3}, "first": {"v": 3}}) == "pass"
    )
    assert evaluate_assertion(assertion, {"when": {"v": 3}}) == "error"
