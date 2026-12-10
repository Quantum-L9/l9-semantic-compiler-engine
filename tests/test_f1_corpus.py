"""The F1 candidate corpus document kinds beyond fixture_ir / conformance_ir / evaluation / verdict.

Product-file resolution, the harness surface, fixture-to-harness correspondence, the manifest closure
digest and given-step preconditions, each over the exact F1 candidate bytes (data only; nothing from
the specimen is executed). Every negative document kind must be consumed by some test: an unknown kind
fails the coverage check rather than passing unexamined.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
import yaml
from test_fixture_ir import (
    CORPUS,
    HARNESS_SURFACE,
    SPECIMEN,
    _evidence_for,
    _load,
    apply_mutation,
)
from test_fixture_ir import (
    POSITIVE as FIXTURE_IR,
)
from test_fixture_ir import (
    SCHEMA as FIXTURE_SCHEMA,
)

from l9_semantic_compiler.engine.errors import SemanticCompilerError
from l9_semantic_compiler.passes.closure import (
    closure_digest,
    manifest_closure_violations,
)
from l9_semantic_compiler.passes.declared_sources import resolve_declared_source
from l9_semantic_compiler.passes.fixture_ir import (
    evaluate_assertion,
    evaluate_precondition,
    fixture_ir_violations,
)
from l9_semantic_compiler.passes.harness_surface import (
    EVIDENCE_RULES,
    harness_surface_violations,
)
from l9_semantic_compiler.passes.harness_surface import (
    RULE_CHECKS as HARNESS_RULE_CHECKS,
)

HARNESS_SCHEMA = _load(SPECIMEN / "semantics" / "harness_surface.schema.yaml")
PRODUCT_FILES = _load(CORPUS / "positive" / "product_files.yaml")
MANIFEST = _load(CORPUS / "positive" / "product_manifest.yaml")
EVALUATIONS = _load(CORPUS / "positive" / "evaluations.yaml")["evaluations"]
DOCUMENT_RULES = [
    r for r in HARNESS_SCHEMA["semantic_rules"] if r not in EVIDENCE_RULES
]
ACTIONS = [a["action_ref"] for a in FIXTURE_IR["interface_surface"]["actions"]]

HANDLED = {
    "fixture_ir",
    "conformance_ir",
    "evaluation",
    "verdict",
    "precondition",
    "product_file",
    "harness_surface",
    "fixture_harness",
    "closure",
}


def _negatives(document: str) -> list:
    return [
        pytest.param(spec, id=path.stem)
        for path in sorted((CORPUS / "negative").glob("*.yaml"))
        if (spec := _load(path))["document"] == document
    ]


def test_every_negative_document_kind_is_consumed():
    kinds = {_load(p)["document"] for p in (CORPUS / "negative").glob("*.yaml")}
    assert kinds == HANDLED


# ── product-file resolution ──────────────────────────────────────────────────


def _product_repo(tmp_path: Path, slice_: dict) -> tuple[dict, Path]:
    for rel, text in slice_["files"].items():
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode())
    return slice_["repository_spec"], tmp_path


@pytest.mark.parametrize(
    "entry", PRODUCT_FILES["refs"], ids=lambda e: e["expected_path"]
)
def test_positive_product_file_refs_resolve_on_raw_bytes(tmp_path, entry):
    repository, root = _product_repo(tmp_path, PRODUCT_FILES)
    source = resolve_declared_source(
        repository,
        root,
        entry["ref"],
        expected_digest=entry["digest"],
        basis="raw_bytes",
    )
    assert source.path == entry["expected_path"]


@pytest.mark.parametrize("spec", _negatives("product_file"))
def test_negative_product_file_ref_is_a_typed_refusal(tmp_path, spec):
    slice_ = apply_mutation(PRODUCT_FILES, spec.get("mutation") or [])
    repository, root = _product_repo(tmp_path / "repo", slice_)
    with pytest.raises(SemanticCompilerError) as exc:
        resolve_declared_source(
            repository,
            root,
            spec["ref"],
            expected_digest=spec["digest"],
            basis="raw_bytes",
        )
    assert exc.value.diagnostics["refusal"] == spec["expected_refusal"]


# ── harness surface ──────────────────────────────────────────────────────────


def test_every_declared_harness_rule_is_implemented():
    # Every rule of every bound harness-surface version has exactly one check, and no check is
    # orphaned: v1 (this corpus) plus the candidate v2 pin (Quantum-L9/.github#306).
    from l9_semantic_compiler.product.birth_closure import bound_harness_surface_v2

    v1 = set(HARNESS_SCHEMA["semantic_rules"])
    v2 = set(bound_harness_surface_v2()[1]["semantic_rules"])
    assert v1 <= v2
    assert v1 <= set(HARNESS_RULE_CHECKS)
    assert v2 == set(HARNESS_RULE_CHECKS)


def test_positive_harness_surface_passes_every_document_rule():
    assert (
        harness_surface_violations(
            HARNESS_SURFACE,
            HARNESS_SCHEMA,
            repo_root=None,
            interface_actions=ACTIONS,
            rules=DOCUMENT_RULES,
        )
        == []
    )


@pytest.mark.parametrize("spec", _negatives("harness_surface"))
def test_negative_harness_surface_is_rejected_under_its_rule(spec):
    doc = apply_mutation(HARNESS_SURFACE, spec["mutation"])
    rules = {
        v["rule"]
        for v in harness_surface_violations(
            doc,
            HARNESS_SCHEMA,
            repo_root=None,
            interface_actions=ACTIONS,
            rules=DOCUMENT_RULES,
        )
    }
    assert spec["violates"] in rules


def test_evidence_rules_fail_closed_without_evidence():
    rules = {
        v["rule"]
        for v in harness_surface_violations(
            HARNESS_SURFACE, HARNESS_SCHEMA, repo_root=None, interface_actions=None
        )
    }
    # The evidence rules this (v1) schema declares; v2's data-file rule needs a v2 document.
    assert rules == set(EVIDENCE_RULES) & set(HARNESS_SCHEMA["semantic_rules"])
    assert rules


def _write(root: Path, rel: str, text: str) -> None:
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text(text)


def test_implementation_code_is_verified_in_the_product_repository(tmp_path):
    rule = "every_implementation_ref_names_existing_product_owned_code_and_is_verified_never_regenerated"
    sources = {
        "tests/harness/faults.py": "def inject_store_fault():\n    pass\n",
        "src/counter/retention.py": "def hard_erase():\n    pass\n",
        "tests/harness/authz.py": "class set_policy:\n    pass\n",
        "tests/harness/receipts.py": "count_receipts = None\n",
    }
    for rel, text in sources.items():
        _write(tmp_path, rel, text)
    found = harness_surface_violations(
        HARNESS_SURFACE, HARNESS_SCHEMA, repo_root=tmp_path, interface_actions=ACTIONS
    )
    assert found == []
    _write(tmp_path, "src/counter/retention.py", "def other():\n    pass\n")
    (tmp_path / "tests/harness/receipts.py").unlink()
    details = [
        v["detail"]
        for v in harness_surface_violations(
            HARNESS_SURFACE,
            HARNESS_SCHEMA,
            repo_root=tmp_path,
            interface_actions=ACTIONS,
        )
        if v["rule"] == rule
    ]
    assert len(details) == 2
    assert any("defines no top-level hard_erase" in d for d in details)
    assert any("receipts.py is not a file" in d for d in details)


def test_implementation_code_behind_a_symlinked_parent_is_refused(tmp_path):
    """T5-A: a symlinked parent directory (e.g. tests/harness -> outside) never satisfies the rule."""
    rule = "every_implementation_ref_names_existing_product_owned_code_and_is_verified_never_regenerated"
    repo = tmp_path / "repo"
    outside = tmp_path / "outside"
    for rel, text in {
        "src/counter/retention.py": "def hard_erase():\n    pass\n",
    }.items():
        _write(repo, rel, text)
    for rel, text in {
        "faults.py": "def inject_store_fault():\n    pass\n",
        "authz.py": "class set_policy:\n    pass\n",
        "receipts.py": "count_receipts = None\n",
    }.items():
        _write(outside, rel, text)
    (repo / "tests").mkdir()
    (repo / "tests/harness").symlink_to(outside, target_is_directory=True)
    details = [
        v["detail"]
        for v in harness_surface_violations(
            HARNESS_SURFACE, HARNESS_SCHEMA, repo_root=repo, interface_actions=ACTIONS
        )
        if v["rule"] == rule
    ]
    assert len(details) == 3
    assert all("is not a file in the product repository" in d for d in details)


def test_a_harness_ref_that_is_a_gate_action_is_refused():
    rule = (
        "no_harness_control_or_observation_is_a_gate_action_and_the_surface_grants_none"
    )
    doc = apply_mutation(
        HARNESS_SURFACE,
        [
            {
                "op": "set",
                "path": ["harness_observations", 0, "observation_ref"],
                "value": "counter.get",
            }
        ],
    )
    rules = {
        v["rule"]
        for v in harness_surface_violations(
            doc, HARNESS_SCHEMA, repo_root=None, interface_actions=ACTIONS, rules=[rule]
        )
    }
    assert rules == {rule}


# ── fixture IR against the harness surface ───────────────────────────────────


@pytest.mark.parametrize("spec", _negatives("fixture_harness"))
def test_fixture_ir_against_a_mutated_harness_surface_is_refused(spec):
    surface = apply_mutation(HARNESS_SURFACE, spec["harness_mutation"])
    rules = {
        v["rule"]
        for v in fixture_ir_violations(
            FIXTURE_IR,
            FIXTURE_SCHEMA,
            evidence=_evidence_for(FIXTURE_IR, harness_surface=surface),
        )
    }
    assert spec["violates"] in rules


# ── manifest closure digest ──────────────────────────────────────────────────


def test_positive_manifest_closure_digest_and_fixture_binding():
    assert manifest_closure_violations(MANIFEST) == []
    assert closure_digest(MANIFEST) == MANIFEST["closure_digest"]
    assert FIXTURE_IR["subject"]["closure_digest"] == closure_digest(MANIFEST)


@pytest.mark.parametrize("spec", _negatives("closure"))
def test_negative_closure_is_rejected_under_its_rule(spec):
    manifest = apply_mutation(MANIFEST, spec["manifest_mutation"])
    rules = {v["rule"] for v in manifest_closure_violations(manifest)}
    rules |= {
        v["rule"]
        for v in fixture_ir_violations(
            FIXTURE_IR,
            FIXTURE_SCHEMA,
            evidence=_evidence_for(FIXTURE_IR, closure_digest=closure_digest(manifest)),
        )
    }
    assert spec["violates"] in rules


# ── evaluation and preconditions ─────────────────────────────────────────────


@pytest.mark.parametrize("case", EVALUATIONS, ids=lambda c: c["id"])
def test_positive_evaluations_reach_their_outcome(case):
    if "precondition" in case:
        assert (
            evaluate_precondition(case["precondition"], case["result"])
            == case["expected_outcome"]
        )
    else:
        assert (
            evaluate_assertion(
                case["assertion"], case.get("recorded") or {}, case.get("group")
            )
            == case["expected_outcome"]
        )


@pytest.mark.parametrize("spec", _negatives("precondition"))
def test_a_precondition_that_does_not_hold_is_a_setup_error(spec):
    assert (
        evaluate_precondition(spec["precondition"], spec["result"])
        == spec["expected_outcome"]
    )


def test_corpus_bytes_are_the_specimen_record():
    record = yaml.safe_load((SPECIMEN / "SPECIMEN.yaml").read_text())
    blobs = record["provenance"]["git_blob_sha1"]
    for rel, sha in blobs.items():
        data = (SPECIMEN / rel).read_bytes()
        assert (
            hashlib.sha1(
                b"blob %d\0" % len(data) + data, usedforsecurity=False
            ).hexdigest()
            == sha
        ), rel


@pytest.mark.parametrize(
    "clause, count",
    [
        ({"path": "receipt_id", "predicate": "is_absent"}, 1),
        ({"path": "receipt_id", "predicate": "is_present"}, 2),
        ({"path": "prior", "predicate": "is_null"}, 1),
        ({"path": "missing", "predicate": "is_null"}, 0),
        ({"path": "seq", "predicate": "greater_than", "operand": 1}, 1),
        ({"path": "missing", "predicate": "less_than", "operand": 9}, 0),
    ],
)
def test_count_where_clause_predicates_count_exactly(clause, count):
    group = [
        {"receipt_id": "r1", "prior": None, "seq": 1},
        {"receipt_id": "r2", "seq": 2},
        {"seq": "x"},
    ]
    assertion = {
        "target": {"kind": "group"},
        "predicate": "count_where",
        "operand": {"where": [clause], "count": count},
    }
    assert evaluate_assertion(assertion, {}, group) == "pass"
    wrong = {**assertion, "operand": {"where": [clause], "count": count + 1}}
    assert evaluate_assertion(wrong, {}, group) == "fail"
