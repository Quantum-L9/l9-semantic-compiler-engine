from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from l9_semantic_compiler.engine.compiler import CompilationRequest, SemanticCompiler
from l9_semantic_compiler.engine.errors import TargetObservationFailed
from l9_semantic_compiler.engine.loader import load_document
from l9_semantic_compiler.engine.models import ArtifactPlan, ArtifactSpec
from l9_semantic_compiler.engine.registry import SemanticRegistry
from l9_semantic_compiler.passes.equivalence import compare_observations
from l9_semantic_compiler.passes.observe import (
    observation_profile_digest,
    observe_filesystem,
    project_artifact_plan,
)


def _profile(observer: str = "filesystem/v1") -> dict:
    profile = {
        "ref": "l9.semantic-compiler.observation-profile/filesystem@1",
        "observer": observer,
    }
    profile["digest"] = observation_profile_digest(profile)
    return profile


def _request(tmp_path: Path, *, profile=None, outputs=None):
    loaded = load_document("examples/semantic-spec.yaml")
    return CompilationRequest(
        "examples/semantic-spec.yaml",
        "l9.example/hello",
        "l9.revision/example-1",
        loaded.digest,
        {
            "ref": "l9.compilation/example@1",
            "revision": "version:1",
            "digest": "sha256:" + "a" * 64,
        },
        outputs
        or [
            {
                "id": "a",
                "path": "a.yaml",
                "target_ir_contract": "l9.target-ir/yaml@1",
                "binding_chain": ["yaml/v1"],
            },
            {
                "id": "b",
                "path": "b.json",
                "target_ir_contract": "l9.target-ir/json@1",
                "binding_chain": ["json/v1"],
            },
        ],
        True,
        [],
        "STRUCTURAL",
        str(tmp_path),
        None,
        profile,
    )


def test_runtime_filesystem_observation_is_used_for_equivalence(tmp_path):
    result = SemanticCompiler().compile(
        _request(tmp_path, profile=_profile()), registry=SemanticRegistry()
    )
    assert result.status == "succeeded"
    assert result.target_observation.runtime_observation_executed is True
    assert result.target_observation.mode == "runtime_observation"
    assert result.equivalence_report["runtime_observation_executed"] is True
    assert len(result.equivalence_report["evaluated_artifacts"]) == 2
    for observation in result.target_observation.observations:
        assert observation.observation_mode == "runtime"
        assert observation.planned_content_digest == observation.observed_content_digest
        assert observation.evidence["source"] == "filesystem"
        assert "relative_path" in observation.evidence
        assert "path" not in observation.evidence


def test_observer_profile_digest_mismatch_blocks_at_p14(tmp_path):
    profile = _profile()
    profile["digest"] = "sha256:" + "0" * 64
    outcome = SemanticCompiler().compile_outcome(
        _request(tmp_path, profile=profile), registry=SemanticRegistry()
    )
    assert outcome.status == "blocked"
    assert outcome.typed_failure == "l9.semantic-compiler.error/INVALID_PROFILE"
    assert outcome.failing_pass_ref == "P14.target_observation"


def test_unsupported_observer_fails_at_p14(tmp_path):
    outcome = SemanticCompiler().compile_outcome(
        _request(tmp_path, profile=_profile("network-probe/v1")),
        registry=SemanticRegistry(),
    )
    assert outcome.status == "failed"
    assert (
        outcome.typed_failure == "l9.semantic-compiler.error/TARGET_OBSERVATION_FAILED"
    )
    assert outcome.failing_pass_ref == "P14.target_observation"


def test_filesystem_observer_rejects_tampered_target_bytes(tmp_path):
    content = b'{"x":1}\n'
    plan = ArtifactPlan(
        "l9.artifact-plan/v1",
        (ArtifactSpec("x", "x.json", "json", "sha256:" + "0" * 64, content),),
    )
    (tmp_path / "x.json").write_bytes(b'{"x":2}\n')
    with pytest.raises(TargetObservationFailed) as caught:
        observe_filesystem(plan=plan, output_root=tmp_path, profile=_profile())
    assert caught.value.diagnostics["relative_path"] == "x.json"
    assert (
        caught.value.diagnostics["planned_content_digest"]
        != caught.value.diagnostics["observed_content_digest"]
    )


def test_noninvertible_markdown_is_observed_but_not_false_equivalence(tmp_path):
    result = SemanticCompiler().compile(
        _request(
            tmp_path,
            profile=_profile(),
            outputs=[
                {
                    "id": "doc",
                    "path": "doc.md",
                    "target_ir_contract": "l9.target-ir/markdown@1",
                    "binding_chain": ["markdown/v1"],
                }
            ],
        ),
        registry=SemanticRegistry(),
    )
    observation = result.target_observation.observations[0]
    assert observation.observed_content_digest.startswith("sha256:")
    assert observation.semantics_available is False
    assert (
        observation.semantic_projection_blocker
        == "no_admitted_inverse_semantic_interpreter"
    )
    assert result.equivalence_report["evaluated_artifacts"] == []
    assert (
        result.equivalence_report["skipped_artifacts"][0]["relative_path"] == "doc.md"
    )


def test_runtime_divergence_report_binds_observed_digest():
    plan = ArtifactPlan(
        "l9.artifact-plan/v1",
        (ArtifactSpec("x", "x.json", "json", "sha256:" + "0" * 64, b'{"x":2}\n'),),
    )
    observations = project_artifact_plan(plan)
    with pytest.raises(Exception) as caught:
        compare_observations({"x": 1}, observations, mode="STRUCTURAL")
    report = caught.value.first_divergence
    assert report["path"] == "$.x"
    assert report["observed_content_digest"].startswith("sha256:")


def test_observation_profile_change_reruns_verification_without_rewrite(tmp_path):
    from dataclasses import asdict

    import yaml

    compiler = SemanticCompiler()
    first = compiler.compile(_request(tmp_path), registry=SemanticRegistry())
    receipt_path = tmp_path / "receipt.yaml"
    receipt_path.write_text(yaml.safe_dump(asdict(first.receipt), sort_keys=True))
    before = {
        name: (tmp_path / name).stat().st_mtime_ns for name in ("a.yaml", "b.json")
    }

    request = _request(tmp_path, profile=_profile())
    request = replace(request, prior_receipt_path=str(receipt_path))
    second = compiler.compile(request, registry=SemanticRegistry())

    assert second.status == "succeeded"
    assert second.provenance["incremental"]["reason"] == "verification_profile_changed"
    assert second.provenance["incremental"]["affected_outputs"] == []
    assert second.provenance["incremental"]["rewritten_outputs"] == []
    assert second.target_observation.runtime_observation_executed is True
    assert {
        name: (tmp_path / name).stat().st_mtime_ns for name in ("a.yaml", "b.json")
    } == before


def test_runtime_observation_receipt_is_output_root_independent(tmp_path):
    compiler = SemanticCompiler()
    profile = _profile()
    left = compiler.compile(
        _request(tmp_path / "left", profile=profile), registry=SemanticRegistry()
    )
    right = compiler.compile(
        _request(tmp_path / "right", profile=profile), registry=SemanticRegistry()
    )
    assert left.receipt.receipt_digest == right.receipt.receipt_digest
