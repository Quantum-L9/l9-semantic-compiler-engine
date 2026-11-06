from pathlib import Path

import pytest

from l9_semantic_compiler.engine.compiler import CompilationRequest, SemanticCompiler
from l9_semantic_compiler.engine.loader import load_document
from l9_semantic_compiler.engine.models import (
    ArtifactPlan,
    ArtifactSpec,
    CompilationFailure,
)
from l9_semantic_compiler.engine.registry import SemanticRegistry
from l9_semantic_compiler.engine.errors import SemanticDivergence
from l9_semantic_compiler.passes.equivalence import compare


def _req(
    tmp_path, *, authorized=True, digest=None, semantic_inputs=None, path="a.yaml"
):
    loaded = load_document("examples/semantic-spec.yaml")
    return CompilationRequest(
        "examples/semantic-spec.yaml",
        "l9.example/hello",
        "l9.revision/example-1",
        digest or loaded.digest,
        {
            "ref": "l9.compilation/example@1",
            "revision": "version:1",
            "digest": "sha256:" + "a" * 64,
        },
        [
            {
                "id": "a",
                "path": path,
                "target_ir_contract": "l9.target-ir/yaml@1",
                "binding_chain": ["yaml/v1"],
            }
        ],
        authorized,
        semantic_inputs or [],
        "STRUCTURAL",
        str(tmp_path),
    )


def test_compile_outcome_returns_typed_blocked_precondition(tmp_path):
    outcome = SemanticCompiler().compile_outcome(
        _req(tmp_path, authorized=False), registry=SemanticRegistry()
    )
    assert isinstance(outcome, CompilationFailure)
    assert outcome.status == "blocked"
    assert (
        outcome.typed_failure == "l9.semantic-compiler.error/UNSATISFIED_PRECONDITION"
    )
    assert outcome.failing_pass_ref == "P0.parsing"
    assert outcome.exact_subject_coordinates["ref"] == "l9.example/hello"
    assert outcome.required_resolution
    assert outcome.passes == ()


def test_compile_outcome_localizes_digest_mismatch(tmp_path):
    bad = "sha256:" + "0" * 64
    outcome = SemanticCompiler().compile_outcome(
        _req(tmp_path, digest=bad), registry=SemanticRegistry()
    )
    assert isinstance(outcome, CompilationFailure)
    assert outcome.status == "blocked"
    assert outcome.typed_failure == "l9.semantic-compiler.error/REVISION_MISMATCH"
    assert outcome.failing_pass_ref == "P0.parsing"
    assert outcome.diagnostic_coordinates["expected_digest"] == bad
    assert outcome.diagnostic_coordinates["observed_digest"].startswith("sha256:")


def test_compile_outcome_localizes_unresolved_dependency_to_p2(tmp_path):
    outcome = SemanticCompiler().compile_outcome(
        _req(
            tmp_path,
            semantic_inputs=[
                {
                    "ref": "l9.dep/missing",
                    "revision": "r1",
                    "digest": "sha256:" + "1" * 64,
                    "semantic_owner": "test-owner",
                }
            ],
        ),
        registry=SemanticRegistry(),
    )
    assert isinstance(outcome, CompilationFailure)
    assert outcome.status == "blocked"
    assert outcome.typed_failure == "l9.semantic-compiler.error/UNRESOLVED_REFERENCE"
    assert outcome.failing_pass_ref == "P2.exact_dependency_resolution"
    assert [p.pass_id for p in outcome.passes] == ["P0.parse", "P1.contract_validation"]


def test_semantic_divergence_reports_first_reliable_path():
    content = b'{"a":{"b":[1,9,3]}}\n'
    plan = ArtifactPlan(
        "l9.artifact-plan/v1",
        (ArtifactSpec("x", "x.json", "json", "sha256:" + "0" * 64, content),),
    )
    with pytest.raises(SemanticDivergence) as caught:
        compare({"a": {"b": [1, 2, 3]}}, plan, mode="STRUCTURAL")
    report = caught.value.first_divergence
    assert report["path"] == "$.a.b[1]"
    assert report["kind"] == "value_mismatch"
    assert report["expected"] == 2
    assert report["observed"] == 9


def test_set_equivalence_ignores_order():
    plan = ArtifactPlan(
        "l9.artifact-plan/v1",
        (ArtifactSpec("x", "x.json", "json", "sha256:" + "0" * 64, b"[3,1,2]\n"),),
    )
    assert compare([1, 2, 3], plan, mode="SET") == "PASS"


def test_workflow_legacy_structurll_spelling_is_normalized():
    plan = ArtifactPlan(
        "l9.artifact-plan/v1",
        (ArtifactSpec("x", "x.json", "json", "sha256:" + "0" * 64, b'{"x":1}\n'),),
    )
    assert compare({"x": 1}, plan, mode="STRUCTURLL") == "PASS"
