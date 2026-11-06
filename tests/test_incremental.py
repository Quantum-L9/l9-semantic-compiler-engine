from dataclasses import asdict
from pathlib import Path
import shutil
import yaml

from l9_semantic_compiler.engine.compiler import SemanticCompiler, CompilationRequest
from l9_semantic_compiler.engine.loader import load_document
from l9_semantic_compiler.engine.registry import SemanticRegistry
from l9_semantic_compiler.passes.bind import DEFAULT_BINDINGS_PATH
from l9_semantic_compiler.passes.resolve import resolve_dependency_set


def _request(tmp_path, *, prior=None, semantic_inputs=None):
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
        prior,
    )


def _write_receipt(path: Path, result) -> Path:
    path.write_text(yaml.safe_dump(asdict(result.receipt), sort_keys=True))
    return path


def test_recursive_dependency_set_is_resolved_once(tmp_path):
    dep_b = tmp_path / "b.yaml"
    dep_b.write_text("schema: l9.semantic-spec/v1\nid: l9.dep/b\nrevision: r1\n")
    b = load_document(dep_b)
    dep_a = tmp_path / "a.yaml"
    dep_a.write_text(
        yaml.safe_dump(
            {
                "schema": "l9.semantic-spec/v1",
                "id": "l9.dep/a",
                "revision": "r1",
                "semantic_inputs": [
                    {
                        "ref": "l9.dep/b",
                        "revision": "r1",
                        "digest": b.digest,
                        "semantic_owner": "test-owner",
                    }
                ],
            },
            sort_keys=True,
        )
    )
    a = load_document(dep_a)
    registry = SemanticRegistry()
    registry.add(
        "l9.dep/a",
        dep_a,
        revision="r1",
        semantic_owner="test-owner",
        expected_digest=a.digest,
    )
    registry.add(
        "l9.dep/b",
        dep_b,
        revision="r1",
        semantic_owner="test-owner",
        expected_digest=b.digest,
    )
    resolved = resolve_dependency_set(
        {
            "semantic_inputs": [
                {
                    "ref": "l9.dep/a",
                    "revision": "r1",
                    "digest": a.digest,
                    "semantic_owner": "test-owner",
                }
            ]
        },
        registry,
    )
    assert tuple(c.ref for c in resolved.coordinates) == ("l9.dep/a", "l9.dep/b")
    assert resolved.root_dependencies == ("l9.dep/a",)
    assert resolved.edges == (("l9.dep/a", "l9.dep/b"),)


def test_binding_change_invalidates_only_output_using_binding(tmp_path):
    first = SemanticCompiler().compile(_request(tmp_path), registry=SemanticRegistry())
    receipt = _write_receipt(tmp_path / "receipt.yaml", first)
    a_before = (tmp_path / "a.yaml").stat().st_mtime_ns
    b_before = (tmp_path / "b.json").read_bytes()

    bindings = yaml.safe_load(DEFAULT_BINDINGS_PATH.read_text())
    for binding in bindings["bindings"]:
        if binding["id"] == "json/v1":
            binding["projection"] = {"shape": {"changed": {"$literal": True}}}
    changed_bindings = tmp_path / "bindings.yaml"
    changed_bindings.write_text(yaml.safe_dump(bindings, sort_keys=True))

    second = SemanticCompiler(bindings_path=changed_bindings).compile(
        _request(tmp_path, prior=str(receipt)),
        registry=SemanticRegistry(),
    )
    assert second.status == "succeeded"
    assert (
        second.provenance["incremental"]["reason"] == "output_binding_or_plan_changed"
    )
    assert second.provenance["incremental"]["affected_outputs"] == ["b.json"]
    assert second.provenance["incremental"]["rewritten_outputs"] == ["b.json"]
    assert (tmp_path / "a.yaml").stat().st_mtime_ns == a_before
    assert (tmp_path / "b.json").read_bytes() != b_before


def test_missing_output_recompiles_only_missing_artifact(tmp_path):
    first = SemanticCompiler().compile(_request(tmp_path), registry=SemanticRegistry())
    receipt = _write_receipt(tmp_path / "receipt.yaml", first)
    a_before = (tmp_path / "a.yaml").stat().st_mtime_ns
    (tmp_path / "b.json").unlink()
    second = SemanticCompiler().compile(
        _request(tmp_path, prior=str(receipt)), registry=SemanticRegistry()
    )
    assert second.status == "succeeded"
    assert (
        second.provenance["incremental"]["reason"] == "compiled_output_missing_or_stale"
    )
    assert second.provenance["incremental"]["affected_outputs"] == ["b.json"]
    assert second.provenance["incremental"]["rewritten_outputs"] == ["b.json"]
    assert (tmp_path / "a.yaml").stat().st_mtime_ns == a_before
    assert (tmp_path / "b.json").exists()


def _dependency_registry(tmp_path: Path, payload: str):
    b_path = tmp_path / "dep-b.yaml"
    b_path.write_text(
        f"schema: l9.semantic-spec/v1\nid: l9.dep/b\nrevision: r1\nvalue: {payload}\n"
    )
    b = load_document(b_path)
    a_path = tmp_path / "dep-a.yaml"
    a_path.write_text(
        yaml.safe_dump(
            {
                "schema": "l9.semantic-spec/v1",
                "id": "l9.dep/a",
                "revision": "r1",
                "semantic_inputs": [
                    {
                        "ref": "l9.dep/b",
                        "revision": "r1",
                        "digest": b.digest,
                        "semantic_owner": "test-owner",
                    }
                ],
            },
            sort_keys=True,
        )
    )
    a = load_document(a_path)
    registry = SemanticRegistry()
    registry.add(
        "l9.dep/a",
        a_path,
        revision="r1",
        semantic_owner="test-owner",
        expected_digest=a.digest,
    )
    registry.add(
        "l9.dep/b",
        b_path,
        revision="r1",
        semantic_owner="test-owner",
        expected_digest=b.digest,
    )
    return registry, a.digest


def test_changed_transitive_dependency_invalidates_subject_outputs(tmp_path):
    dep_root = tmp_path / "deps"
    dep_root.mkdir()
    reg1, a1 = _dependency_registry(dep_root, "one")
    outputs = tmp_path / "out"
    first = SemanticCompiler().compile(
        _request(
            outputs,
            semantic_inputs=[
                {
                    "ref": "l9.dep/a",
                    "revision": "r1",
                    "digest": a1,
                    "semantic_owner": "test-owner",
                }
            ],
        ),
        registry=reg1,
    )
    receipt = _write_receipt(outputs / "receipt.yaml", first)

    reg2, a2 = _dependency_registry(dep_root, "two")
    second = SemanticCompiler().compile(
        _request(
            outputs,
            prior=str(receipt),
            semantic_inputs=[
                {
                    "ref": "l9.dep/a",
                    "revision": "r1",
                    "digest": a2,
                    "semantic_owner": "test-owner",
                }
            ],
        ),
        registry=reg2,
    )
    assert second.status == "succeeded"
    inc = second.provenance["incremental"]
    assert inc["reason"] == "semantic_inputs_changed"
    assert inc["affected_outputs"] == ["a.yaml", "b.json"]
    assert set(inc["changed_dependency_refs"]) == {"l9.dep/a", "l9.dep/b"}
    assert set(x["ref"] for x in second.receipt.inputs) >= {"l9.dep/a", "l9.dep/b"}


def test_stage_reuse_is_disabled_without_resume_profile(tmp_path):
    result = SemanticCompiler().compile(_request(tmp_path), registry=SemanticRegistry())
    inc = result.provenance["incremental"]
    assert inc["stage_reuse"] is False
    assert inc["stage_reuse_count"] == 0
    assert inc["reused_stage_refs"] == []
