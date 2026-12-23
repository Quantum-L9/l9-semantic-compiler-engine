from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from l9_semantic_compiler.engine.canonical import digest_bytes
from l9_semantic_compiler.engine.compiler import CompilationRequest, SemanticCompiler
from l9_semantic_compiler.engine.errors import TargetObservationFailed
from l9_semantic_compiler.engine.loader import load_document
from l9_semantic_compiler.engine.models import (
    ArtifactPlan,
    ArtifactSpec,
    CompilationFailure,
    TargetIR,
)
from l9_semantic_compiler.engine.registry import SemanticRegistry
from l9_semantic_compiler.passes.equivalence import compare, compare_observations
from l9_semantic_compiler.passes.observe import (
    UNENFORCED_JSON_SCHEMA,
    observation_profile_digest,
    observe_filesystem,
    project_artifact_plan,
)
from l9_semantic_compiler.passes.render import render_target_ir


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


# --- l9.binding/json-schema-2020-12@1 enforces nothing (ADR-0018) -------------------------------

_V1_SOURCE = {"fields": {"amount": "integer"}, "required": ["amount"]}


def _v1_plan(content: bytes) -> ArtifactPlan:
    spec = ArtifactSpec("schema", "s.schema.json", "json-schema", "d", content)
    return ArtifactPlan("l9.artifact-plan/v1", (spec,))


def _v1_bytes() -> bytes:
    return render_target_ir(
        TargetIR("l9.json-schema-ir/v1", "urn:s", "d", (), "json-schema", _V1_SOURCE)
    )


def test_the_v1_rendering_keeps_its_bytes_and_accepts_any_object():
    content = _v1_bytes()
    assert digest_bytes(content) == (
        "sha256:936f0eda6bd0aba5e884cedb893a8993e25a96cfb943bf5e430ed66df805494f"
    )
    assert Draft202012Validator(json.loads(content)).is_valid({"amount": "no"})


@pytest.mark.parametrize("weaken", [False, True])
def test_a_v1_schema_never_passes_equivalence_on_its_source_copy(tmp_path, weaken):
    document = json.loads(_v1_bytes())
    if weaken:
        del document["type"]
    assert document["x-l9-source"] == _V1_SOURCE
    plan = _v1_plan(json.dumps(document).encode())
    (tmp_path / "s.schema.json").write_bytes(plan.artifacts[0].content)
    for observed in (
        project_artifact_plan(plan),
        observe_filesystem(plan=plan, output_root=tmp_path, profile=_profile()),
    ):
        assert observed.observations[0].semantics_available is False
        assert observed.observations[0].observed_semantics is None
        report = compare_observations(_V1_SOURCE, observed)
        assert report["result"] == "UNRESOLVED"
        assert report["evaluated_artifacts"] == []
        assert [a["reason"] for a in report["skipped_artifacts"]] == [
            UNENFORCED_JSON_SCHEMA
        ]
    assert compare(_V1_SOURCE, plan) == "UNRESOLVED"


def test_a_v1_schema_is_undecided_beside_an_artifact_that_passes():
    schema = _v1_plan(_v1_bytes()).artifacts[0]
    data = ArtifactSpec("data", "d.json", "json", "d", json.dumps(_V1_SOURCE).encode())
    plan = ArtifactPlan("l9.artifact-plan/v1", (data, schema))
    report = compare_observations(_V1_SOURCE, project_artifact_plan(plan))
    assert [a["artifact_ref"] for a in report["evaluated_artifacts"]] == ["data"]
    assert report["result"] == "UNRESOLVED"


def test_an_undecided_equivalence_ends_the_compilation_without_a_receipt(
    tmp_path, monkeypatch
):
    undecided = {"result": "UNRESOLVED", "skipped_artifacts": [{"reason": "r"}]}
    monkeypatch.setattr(
        "l9_semantic_compiler.engine.compiler.compare_observations",
        lambda *_, **__: dict(undecided),
    )
    outcome = SemanticCompiler().compile_outcome(
        _request(tmp_path), registry=SemanticRegistry()
    )
    assert isinstance(outcome, CompilationFailure)
    assert outcome.failing_pass_ref == "P15.semantic_equivalence"
    assert outcome.typed_failure == (
        "l9.semantic-compiler.error/MATERIAL_SEMANTIC_UNKNOWN"
    )
