from __future__ import annotations

from pathlib import Path
import pytest
import yaml

from l9_semantic_compiler.engine.compiler import CompilationRequest, SemanticCompiler
from l9_semantic_compiler.engine.errors import InternalFailure
from l9_semantic_compiler.engine.canonical import atomic_write_immutable_text, digest
from l9_semantic_compiler.engine.loader import load_document
from l9_semantic_compiler.engine.models import CompilationFailure
from l9_semantic_compiler.engine.registry import SemanticRegistry
from l9_semantic_compiler.engine.stages import (
    CHECKPOINT_SCHEMA,
    REUSABLE_STAGE_REFS,
    STAGE_RECEIPT_SCHEMA,
    STAGE_RECEIPT_TYPE,
)


def _request(
    tmp_path: Path, *, cache: Path, semantic_inputs=None, mode="record_only"
) -> CompilationRequest:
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
        [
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
        semantic_inputs or [],
        "STRUCTURAL",
        str(tmp_path),
        None,
        None,
        {"enabled": True, "mode": mode, "store_root": str(cache)},
    )


def _dependency_registry(root: Path, value: str):
    root.mkdir(parents=True, exist_ok=True)
    child_path = root / "child.yaml"
    child_path.write_text(
        f"schema: l9.semantic-spec/v1\nid: l9.dep/child\nrevision: r1\nvalue: {value}\n"
    )
    child = load_document(child_path)
    parent_path = root / "parent.yaml"
    parent_path.write_text(
        yaml.safe_dump(
            {
                "schema": "l9.semantic-spec/v1",
                "id": "l9.dep/parent",
                "revision": "r1",
                "semantic_inputs": [
                    {
                        "ref": "l9.dep/child",
                        "revision": "r1",
                        "digest": child.digest,
                        "semantic_owner": "test-owner",
                    }
                ],
            },
            sort_keys=True,
        )
    )
    parent = load_document(parent_path)
    registry = SemanticRegistry()
    registry.add(
        "l9.dep/parent",
        parent_path,
        revision="r1",
        semantic_owner="test-owner",
        expected_digest=parent.digest,
    )
    registry.add(
        "l9.dep/child",
        child_path,
        revision="r1",
        semantic_owner="test-owner",
        expected_digest=child.digest,
    )
    return registry, parent.digest


def _objects(cache: Path) -> list[Path]:
    return sorted((cache / "objects").glob("*.yaml"))


def _docs(cache: Path) -> list[dict]:
    return [yaml.safe_load(p.read_text()) for p in _objects(cache)]


def _by_stage(result) -> dict[str, str]:
    return {
        item["stage_ref"]: item["checkpoint_digest"]
        for item in result.provenance["recovery"]["candidate_status"]
        if item["status"]
        in {"current_receipted", "current_nonreusable", "reused_current"}
    }


def test_record_only_emits_receipted_content_addressed_stage_checkpoints(tmp_path):
    cache = tmp_path / "cache"
    result = SemanticCompiler().compile(
        _request(tmp_path / "out", cache=cache), registry=SemanticRegistry()
    )
    report = result.provenance["recovery"]
    assert report["enabled"] is True
    assert report["mode"] == "record_only"
    assert report["stage_reuse"] is False
    assert report["stage_reuse_count"] == 0
    assert report["cache_grants_authority"] is False
    assert len(report["recorded_checkpoint_digests"]) == len(result.passes) == 18
    docs = _docs(cache)
    assert len(docs) == 18
    assert all(item["schema"] == CHECKPOINT_SCHEMA for item in docs)
    receipted = [item for item in docs if item.get("stage_receipt")]
    assert receipted
    assert all(
        item["stage_receipt"]["schema"] == STAGE_RECEIPT_SCHEMA for item in receipted
    )
    assert all(
        item["stage_receipt"]["receipt_type"] == STAGE_RECEIPT_TYPE
        for item in receipted
    )
    assert all(item["grants_authority"] is False for item in docs)
    reusable = {item["stage_ref"] for item in docs if item.get("reusable")}
    assert reusable == REUSABLE_STAGE_REFS
    assert (
        report["recovery_frontier"]["deepest_reusable_stage_ref"]
        == "P10.artifact_planning"
    )


def test_identical_reuse_run_consumes_p3_through_p10_receipts(tmp_path):
    cache = tmp_path / "cache"
    first = SemanticCompiler().compile(
        _request(tmp_path / "out", cache=cache), registry=SemanticRegistry()
    )
    before = {p.name: p.read_bytes() for p in _objects(cache)}
    second = SemanticCompiler().compile(
        _request(tmp_path / "out", cache=cache, mode="reuse"),
        registry=SemanticRegistry(),
    )
    report = second.provenance["recovery"]
    assert report["stage_reuse"] is True
    assert report["stage_reuse_count"] == len(REUSABLE_STAGE_REFS)
    assert set(report["reused_stage_refs"]) == REUSABLE_STAGE_REFS
    assert set(report["reused_checkpoint_digests"])
    for name, payload in before.items():
        assert (cache / "objects" / name).read_bytes() == payload
    first_stage = _by_stage(first)
    second_stage = _by_stage(second)
    for stage in REUSABLE_STAGE_REFS:
        assert first_stage[stage] == second_stage[stage]


def test_dependency_change_invalidates_reuse_and_preserves_history(tmp_path):
    cache = tmp_path / "cache"
    deps = tmp_path / "deps"
    reg1, parent1 = _dependency_registry(deps, "one")
    SemanticCompiler().compile(
        _request(
            tmp_path / "out",
            cache=cache,
            semantic_inputs=[
                {
                    "ref": "l9.dep/parent",
                    "revision": "r1",
                    "digest": parent1,
                    "semantic_owner": "test-owner",
                }
            ],
        ),
        registry=reg1,
    )
    historical = {p.name: p.read_bytes() for p in _objects(cache)}

    reg2, parent2 = _dependency_registry(deps, "two")
    second = SemanticCompiler().compile(
        _request(
            tmp_path / "out",
            cache=cache,
            semantic_inputs=[
                {
                    "ref": "l9.dep/parent",
                    "revision": "r1",
                    "digest": parent2,
                    "semantic_owner": "test-owner",
                }
            ],
            mode="reuse",
        ),
        registry=reg2,
    )
    report = second.provenance["recovery"]
    assert report["stage_reuse"] is False
    assert report["stage_reuse_count"] == 0
    for name, payload in historical.items():
        assert (cache / "objects" / name).read_bytes() == payload
    assert len(_objects(cache)) > len(historical)


def test_checkpoint_chain_binds_predecessor_checkpoint_and_stage_receipt(tmp_path):
    cache = tmp_path / "cache"
    result = SemanticCompiler().compile(
        _request(tmp_path / "out", cache=cache), registry=SemanticRegistry()
    )
    digests = result.provenance["recovery"]["recorded_checkpoint_digests"]
    docs = {item["checkpoint_digest"]: item for item in _docs(cache)}
    assert docs[digests[0]]["upstream_checkpoint_digest"] is None
    prior_receipt = None
    for previous, current in zip(digests, digests[1:], strict=False):
        assert docs[current]["upstream_checkpoint_digest"] == previous
    for current in digests:
        doc = docs[current]
        receipt = doc.get("stage_receipt")
        if receipt:
            pred = receipt["predecessor"]
            assert pred["receipt_digest"] == prior_receipt
            assert pred["required"] is (prior_receipt is not None)
            prior_receipt = receipt["receipt_digest"]


def test_tampered_stage_checkpoint_fails_closed(tmp_path):
    cache = tmp_path / "cache"
    request = _request(tmp_path / "out", cache=cache)
    SemanticCompiler().compile(request, registry=SemanticRegistry())
    path = next(
        p for p in _objects(cache) if yaml.safe_load(p.read_text()).get("reusable")
    )
    document = yaml.safe_load(path.read_text())
    document["output_payload"] = {"tampered": True}
    path.write_text(yaml.safe_dump(document, sort_keys=True))
    try:
        SemanticCompiler().compile(
            _request(tmp_path / "out", cache=cache, mode="reuse"),
            registry=SemanticRegistry(),
        )
    except InternalFailure as exc:
        assert "checkpoint" in str(exc)
    else:
        raise AssertionError("tampered checkpoint was accepted")


def test_tampered_stage_receipt_fails_closed(tmp_path):
    cache = tmp_path / "cache"
    SemanticCompiler().compile(
        _request(tmp_path / "out", cache=cache), registry=SemanticRegistry()
    )
    path = next(
        p for p in _objects(cache) if yaml.safe_load(p.read_text()).get("reusable")
    )
    document = yaml.safe_load(path.read_text())
    document["stage_receipt"]["result"] = "unknown"
    outer = dict(document)
    outer.pop("checkpoint_digest", None)
    document["checkpoint_digest"] = digest(outer)
    path.write_text(yaml.safe_dump(document, sort_keys=True))
    try:
        SemanticCompiler().compile(
            _request(tmp_path / "out", cache=cache, mode="reuse"),
            registry=SemanticRegistry(),
        )
    except InternalFailure as exc:
        assert "receipt" in str(exc)
    else:
        raise AssertionError("tampered stage receipt was accepted")


def test_authority_revision_change_prevents_stage_reuse(tmp_path):
    cache = tmp_path / "cache"
    SemanticCompiler().compile(
        _request(tmp_path / "out", cache=cache), registry=SemanticRegistry()
    )
    other = SemanticCompiler(
        authority_revision="assumed-admitted-semantic-compiler-foundation@2"
    )
    result = other.compile(
        _request(tmp_path / "out", cache=cache, mode="reuse"),
        registry=SemanticRegistry(),
    )
    assert result.provenance["recovery"]["stage_reuse"] is False


def test_record_only_stage_store_never_changes_canonical_compilation_receipt(tmp_path):
    base = _request(tmp_path / "plain", cache=tmp_path / "unused")
    plain = SemanticCompiler().compile(
        base.__class__(**{**base.__dict__, "resume_profile": None}),
        registry=SemanticRegistry(),
    )
    recorded = SemanticCompiler().compile(
        _request(tmp_path / "recorded", cache=tmp_path / "cache"),
        registry=SemanticRegistry(),
    )
    assert plain.receipt.receipt_digest == recorded.receipt.receipt_digest


def test_failed_run_reports_deepest_authorized_reusable_frontier(tmp_path):
    cache = tmp_path / "cache"
    SemanticCompiler().compile(
        _request(tmp_path / "out", cache=cache), registry=SemanticRegistry()
    )

    failing = _request(tmp_path / "out", cache=cache, mode="reuse")
    failing = failing.__class__(
        **{
            **failing.__dict__,
            "target_observation_profile": {
                "schema": "l9.target-observation-profile/v1",
                "ref": "l9.observer/unsupported",
                "digest": "sha256:" + "b" * 64,
                "observer": "unsupported/v9",
            },
        }
    )
    result = SemanticCompiler().compile_outcome(failing, registry=SemanticRegistry())
    assert isinstance(result, CompilationFailure)
    assert result.failing_pass_ref == "P14.target_observation"
    recovery = result.diagnostic_coordinates["recovery"]
    assert (
        recovery["recovery_frontier"]["deepest_observed_stage_ref"]
        == "P13.reference_interpretation"
    )
    assert (
        recovery["recovery_frontier"]["deepest_reusable_stage_ref"]
        == "P10.artifact_planning"
    )
    assert recovery["recovery_frontier"]["authoritative_reuse_eligible"] is True
    assert recovery["attempt_identity"]


def test_resume_profile_defaults_to_canonical_repository_ledger(tmp_path, monkeypatch):
    repo_root = Path.cwd()
    spec_path = repo_root / "examples" / "semantic-spec.yaml"
    loaded = load_document(spec_path)
    monkeypatch.chdir(tmp_path)
    request = CompilationRequest(
        str(spec_path),
        "l9.example/hello",
        "l9.revision/example-1",
        loaded.digest,
        {
            "ref": "l9.compilation/example@1",
            "revision": "version:1",
            "digest": "sha256:" + "a" * 64,
        },
        [
            {
                "id": "a",
                "path": "a.yaml",
                "target_ir_contract": "l9.target-ir/yaml@1",
                "binding_chain": ["yaml/v1"],
            }
        ],
        True,
        [],
        "STRUCTURAL",
        str(tmp_path / "out"),
        None,
        None,
        {"enabled": True, "mode": "record_only"},
    )
    result = SemanticCompiler().compile(request, registry=SemanticRegistry())
    assert result.provenance["recovery"]["enabled"] is True
    assert (tmp_path / ".l9" / "compiler" / "stages" / "objects").is_dir()
    assert (tmp_path / ".l9" / "compiler" / "stages" / "attempts").is_dir()


def test_atomic_immutable_write_never_exposes_partial_target_on_publish_failure(
    tmp_path, monkeypatch
):
    import os

    target = tmp_path / "checkpoint.yaml"
    real_link = os.link

    def fail_link(src, dst, *args, **kwargs):
        raise OSError("simulated publish failure")

    monkeypatch.setattr(os, "link", fail_link)
    with pytest.raises(OSError, match="simulated publish failure"):
        atomic_write_immutable_text(target, "complete: true\n")
    assert not target.exists()
    assert not list(tmp_path.glob(".*.tmp"))
    monkeypatch.setattr(os, "link", real_link)


def test_atomic_immutable_write_is_idempotent_and_rejects_collision(tmp_path):
    target = tmp_path / "checkpoint.yaml"
    assert atomic_write_immutable_text(target, "value: one\n") is True
    assert atomic_write_immutable_text(target, "value: one\n") is False
    with pytest.raises(FileExistsError, match="immutable content collision"):
        atomic_write_immutable_text(target, "value: two\n")
    assert target.read_text() == "value: one\n"


def test_binding_definition_change_invalidates_p8_through_p10_reuse(tmp_path):
    from l9_semantic_compiler.passes.bind import DEFAULT_BINDINGS_PATH

    cache = tmp_path / "cache"
    out = tmp_path / "out"
    first = SemanticCompiler().compile(
        _request(out, cache=cache), registry=SemanticRegistry()
    )
    before = (out / "b.json").read_bytes()

    bindings = yaml.safe_load(DEFAULT_BINDINGS_PATH.read_text())
    for binding in bindings["bindings"]:
        if binding["id"] == "json/v1":
            binding["projection"] = {"shape": {"changed": {"$literal": True}}}
    changed_path = tmp_path / "bindings.yaml"
    changed_path.write_text(yaml.safe_dump(bindings, sort_keys=False))

    second = SemanticCompiler(bindings_path=changed_path).compile(
        _request(out, cache=cache, mode="reuse"),
        registry=SemanticRegistry(),
    )
    report = second.provenance["recovery"]
    assert set(report["reused_stage_refs"]) == {
        "P3.type_and_dimension_checking",
        "P4.canonical_normalization",
        "P5.domain_calculus_expansion",
        "P6.semantic_ir_construction",
        "P7.dependency_graph_construction",
    }
    assert "P8.target_binding_composition" not in report["reused_stage_refs"]
    assert "P9.target_lowering" not in report["reused_stage_refs"]
    assert "P10.artifact_planning" not in report["reused_stage_refs"]
    assert (out / "b.json").read_bytes() != before
