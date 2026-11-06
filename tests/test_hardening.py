from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
import ast
import shutil

import pytest
import yaml

import l9_semantic_compiler.engine.compiler as compiler_module
from l9_semantic_compiler.engine.compiler import CompilationRequest, SemanticCompiler
from l9_semantic_compiler.engine.errors import RenderFailed
from l9_semantic_compiler.engine.loader import load_document
from l9_semantic_compiler.engine.models import CompilationFailure
from l9_semantic_compiler.engine.owned_regions import apply_region_bundle
from l9_semantic_compiler.engine.registry import SemanticRegistry
from l9_semantic_compiler.selfhost.reconcile import reconcile


def _request(tmp_path: Path, *, outputs=None, prior=None) -> CompilationRequest:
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
        prior,
    )


def _repo_copy(tmp_path: Path) -> None:
    for name in (
        "product-topology.yaml",
        "repository-spec.yaml",
        "workflow-spec.yaml",
        "README.md",
        "semantics.lock.yaml",
    ):
        shutil.copy(name, tmp_path / name)
    shutil.copytree("profiles", tmp_path / "profiles")
    shutil.copytree("authority", tmp_path / "authority")
    shutil.copytree("contracts", tmp_path / "contracts")
    shutil.copytree("src", tmp_path / "src")
    shutil.copytree("tests", tmp_path / "tests")


def test_duplicate_output_paths_fail_closed_at_artifact_planning(tmp_path):
    request = _request(
        tmp_path,
        outputs=[
            {
                "id": "a",
                "path": "same.yaml",
                "target_ir_contract": "l9.target-ir/yaml@1",
                "binding_chain": ["yaml/v1"],
            },
            {
                "id": "b",
                "path": "same.yaml",
                "target_ir_contract": "l9.target-ir/json@1",
                "binding_chain": ["json/v1"],
            },
        ],
    )
    result = SemanticCompiler().compile_outcome(request, registry=SemanticRegistry())
    assert isinstance(result, CompilationFailure)
    assert result.typed_failure == "l9.semantic-compiler.error/INVALID_REQUEST"
    assert result.failing_pass_ref == "P10.artifact_planning"
    assert not (tmp_path / "same.yaml").exists()


def test_duplicate_output_ids_fail_closed_at_artifact_planning(tmp_path):
    request = _request(
        tmp_path,
        outputs=[
            {
                "id": "same",
                "path": "a.yaml",
                "target_ir_contract": "l9.target-ir/yaml@1",
                "binding_chain": ["yaml/v1"],
            },
            {
                "id": "same",
                "path": "b.json",
                "target_ir_contract": "l9.target-ir/json@1",
                "binding_chain": ["json/v1"],
            },
        ],
    )
    result = SemanticCompiler().compile_outcome(request, registry=SemanticRegistry())
    assert isinstance(result, CompilationFailure)
    assert result.failing_pass_ref == "P10.artifact_planning"


def test_windows_style_escape_is_forbidden(tmp_path):
    request = _request(
        tmp_path,
        outputs=[
            {
                "id": "escape",
                "path": "..\\escape.yaml",
                "target_ir_contract": "l9.target-ir/yaml@1",
                "binding_chain": ["yaml/v1"],
            },
        ],
    )
    result = SemanticCompiler().compile_outcome(request, registry=SemanticRegistry())
    assert isinstance(result, CompilationFailure)
    assert result.typed_failure == "l9.semantic-compiler.error/OUTPUT_PATH_FORBIDDEN"


def test_binding_source_ir_mismatch_blocks_lowering(tmp_path):
    request = _request(
        tmp_path,
        outputs=[
            {
                "id": "schema",
                "path": "schema.json",
                "target_ir_contract": "l9.json-schema-ir/v1",
                "binding_chain": ["l9.binding/json-schema-2020-12@1"],
            },
        ],
    )
    result = SemanticCompiler().compile_outcome(request, registry=SemanticRegistry())
    assert isinstance(result, CompilationFailure)
    assert (
        result.typed_failure
        == "l9.semantic-compiler.error/TARGET_CAPABILITY_INSUFFICIENT"
    )
    assert result.failing_pass_ref == "P9.target_lowering"


def test_tampered_prior_receipt_is_rejected_before_incremental_use(tmp_path):
    compiler = SemanticCompiler()
    first = compiler.compile(_request(tmp_path), registry=SemanticRegistry())
    receipt_path = tmp_path / "receipt.yaml"
    receipt_doc = asdict(first.receipt)
    receipt_doc["governing_coordinates"]["authority_revision"] = "tampered"
    receipt_path.write_text(yaml.safe_dump(receipt_doc, sort_keys=True))
    result = compiler.compile_outcome(
        _request(tmp_path, prior=str(receipt_path)), registry=SemanticRegistry()
    )
    assert isinstance(result, CompilationFailure)
    assert result.typed_failure == "l9.semantic-compiler.error/INVALID_REQUEST"
    assert result.failing_pass_ref == "P10.5.effective_change_detection"


def test_render_transaction_rolls_back_previously_committed_artifacts(
    tmp_path, monkeypatch
):
    a = tmp_path / "a.yaml"
    b = tmp_path / "b.json"
    a.write_bytes(b"old-a\n")
    b.write_bytes(b"old-b\n")
    original_replace = compiler_module.os.replace
    calls = {"n": 0}

    def fail_second_commit(src, dst):
        calls["n"] += 1
        if calls["n"] == 2:
            raise OSError("injected second-artifact commit failure")
        return original_replace(src, dst)

    monkeypatch.setattr(compiler_module.os, "replace", fail_second_commit)
    result = SemanticCompiler().compile_outcome(
        _request(tmp_path), registry=SemanticRegistry()
    )
    assert isinstance(result, CompilationFailure)
    assert result.typed_failure == "l9.semantic-compiler.error/RENDER_FAILED"
    assert result.failing_pass_ref == "P11.rendering"
    assert a.read_bytes() == b"old-a\n"
    assert b.read_bytes() == b"old-b\n"
    assert not list(tmp_path.glob(".*.l9-*"))


def test_duplicate_owned_region_markers_are_rejected_without_mutation(tmp_path):
    path = tmp_path / "README.md"
    original = b"""prefix\n<!-- L9:BEGIN identity -->\none\n<!-- L9:END identity -->\n<!-- L9:BEGIN identity -->\ntwo\n<!-- L9:END identity -->\n"""
    path.write_bytes(original)
    bundle = yaml.safe_dump(
        {"regions": {"identity": {"Product": "x"}}}, sort_keys=True
    ).encode()
    with pytest.raises(ValueError):
        apply_region_bundle(path.read_bytes(), bundle)
    assert path.read_bytes() == original


def test_compilation_receipt_binds_effective_output_and_binding_inputs(tmp_path):
    result = SemanticCompiler().compile(_request(tmp_path), registry=SemanticRegistry())
    refs = {item["ref"] for item in result.receipt.inputs}
    assert "yaml/v1" in refs
    assert "json/v1" in refs
    assert "l9.requested-output/a" in refs
    assert "l9.requested-output/b" in refs
    for item in result.receipt.inputs:
        assert item.get("ref")
        assert item.get("digest", "").startswith("sha256:")


def test_self_host_projection_uses_runtime_target_observation(tmp_path):
    _repo_copy(tmp_path)
    reconcile(tmp_path)
    receipt = yaml.safe_load(
        (
            tmp_path
            / ".l9/compiler/receipts/selfhost/repository-projection.receipt.yaml"
        ).read_text()
    )
    observation = receipt["verification_basis"]["target_observation"]
    assert observation["runtime_observation_executed"] is True
    assert (
        observation["observer"]
        if "observer" in observation
        else observation["profile_ref"]
    )


def test_self_host_repairs_tampered_generated_surface_then_reaches_fixed_point(
    tmp_path,
):
    _repo_copy(tmp_path)
    reconcile(tmp_path)
    architecture = tmp_path / ".l9/architecture.yaml"
    architecture.write_text("schema: tampered\n")
    repaired = reconcile(tmp_path)
    stable = reconcile(tmp_path)
    assert ".l9/architecture.yaml" in repaired.changed
    assert stable.changed == ()
    assert (
        yaml.safe_load(architecture.read_text())["schema"]
        == "l9.generated-architecture-projection/v1"
    )


def test_core_has_no_network_llm_or_shell_execution_imports():
    forbidden_roots = {
        "requests",
        "httpx",
        "urllib",
        "openai",
        "anthropic",
        "subprocess",
    }
    found = []
    for path in Path("src/l9_semantic_compiler").rglob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots = {alias.name.split(".", 1)[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                roots = {node.module.split(".", 1)[0]}
            else:
                continue
            bad = roots & forbidden_roots
            if bad:
                found.append((str(path), sorted(bad)))
    assert found == []


def test_compilation_profile_requires_exact_revision(tmp_path):
    request = _request(tmp_path)
    request = request.__class__(
        **{
            **request.__dict__,
            "compilation_profile": {
                "ref": "l9.compilation/example@1",
                "digest": "sha256:" + "a" * 64,
            },
        }
    )
    result = SemanticCompiler().compile_outcome(request, registry=SemanticRegistry())
    assert isinstance(result, CompilationFailure)
    assert result.typed_failure == "l9.semantic-compiler.error/INVALID_PROFILE"
    assert result.failing_pass_ref == "P1.contract_validation"


def test_requested_target_ir_must_match_binding_chain(tmp_path):
    request = _request(
        tmp_path,
        outputs=[
            {
                "id": "a",
                "path": "a.yaml",
                "target_ir_contract": "l9.target-ir/json@1",
                "binding_chain": ["yaml/v1"],
            },
        ],
    )
    result = SemanticCompiler().compile_outcome(request, registry=SemanticRegistry())
    assert isinstance(result, CompilationFailure)
    assert result.typed_failure == "l9.semantic-compiler.error/INVALID_REQUEST"
    assert result.failing_pass_ref == "P8.target_binding_composition"


def test_semantic_input_requires_exact_revision_digest_and_owner(tmp_path):
    dep = tmp_path / "dep.yaml"
    dep.write_text("schema: l9.semantic-spec/v1\nid: l9.dep/a\nrevision: r1\n")
    loaded = load_document(dep)
    registry = SemanticRegistry()
    registry.add(
        "l9.dep/a",
        dep,
        revision="r1",
        semantic_owner="test-owner",
        expected_digest=loaded.digest,
    )
    request = _request(tmp_path / "out")
    request = request.__class__(
        **{
            **request.__dict__,
            "semantic_inputs": [{"ref": "l9.dep/a", "digest": loaded.digest}],
        }
    )
    result = SemanticCompiler().compile_outcome(request, registry=registry)
    assert isinstance(result, CompilationFailure)
    assert result.typed_failure == "l9.semantic-compiler.error/UNRESOLVED_REFERENCE"
    assert result.failing_pass_ref == "P2.exact_dependency_resolution"


def test_semantic_input_owner_mismatch_fails_closed(tmp_path):
    dep = tmp_path / "dep.yaml"
    dep.write_text("schema: l9.semantic-spec/v1\nid: l9.dep/a\nrevision: r1\n")
    loaded = load_document(dep)
    registry = SemanticRegistry()
    registry.add(
        "l9.dep/a",
        dep,
        revision="r1",
        semantic_owner="owner-a",
        expected_digest=loaded.digest,
    )
    request = _request(tmp_path / "out")
    request = request.__class__(
        **{
            **request.__dict__,
            "semantic_inputs": [
                {
                    "ref": "l9.dep/a",
                    "revision": "r1",
                    "digest": loaded.digest,
                    "semantic_owner": "owner-b",
                }
            ],
        }
    )
    result = SemanticCompiler().compile_outcome(request, registry=registry)
    assert isinstance(result, CompilationFailure)
    assert result.typed_failure == "l9.semantic-compiler.error/REVISION_MISMATCH"
    assert result.failing_pass_ref == "P2.exact_dependency_resolution"


def test_runtime_package_and_product_manifest_versions_share_one_runtime_source():
    import tomllib
    import l9_semantic_compiler
    from l9_semantic_compiler.product.compiler import compile_product

    package_version = tomllib.loads(Path("pyproject.toml").read_text())["project"][
        "version"
    ]
    assert (
        l9_semantic_compiler.__version__ == SemanticCompiler.version == package_version
    )
    assert (
        compile_product().product_manifest["compiler"]["compiler_version"]
        == SemanticCompiler.version
    )


def test_required_wildcard_selector_member_missing_fails_closed():
    from l9_semantic_compiler.engine.errors import InvalidProfile
    from l9_semantic_compiler.engine.selectors import select

    document = {"items": [{"id": "a"}, {"name": "missing-id"}]}
    with pytest.raises(InvalidProfile):
        select(document, "$.items[*].id")


def test_compile_request_missing_outputs_is_typed_invalid_request(tmp_path, capsys):
    from l9_semantic_compiler.cli import main

    request_path = tmp_path / "bad-request.yaml"
    request_path.write_text(
        yaml.safe_dump(
            {
                "schema": "l9.semantic-compile-request/v1",
                "semantic_spec": {
                    "path": "examples/semantic-spec.yaml",
                    "ref": "l9.example/hello",
                    "revision": "l9.revision/example-1",
                    "digest": load_document("examples/semantic-spec.yaml").digest,
                },
                "compilation_profile": {
                    "ref": "x",
                    "revision": "version:1",
                    "digest": "sha256:" + "a" * 64,
                },
                "authorized": True,
            },
            sort_keys=True,
        )
    )
    assert main(["compile", str(request_path)]) == 2
    out = yaml.safe_load(capsys.readouterr().out)
    assert out["typed_failure"] == "l9.semantic-compiler.error/INVALID_REQUEST"
    assert out["failing_pass_ref"] == "P0.parsing"
    assert out["status"] == "blocked"


def test_compile_request_semantic_input_missing_path_is_typed_invalid_request(
    tmp_path, capsys
):
    from l9_semantic_compiler.cli import main

    request_path = tmp_path / "bad-input-request.yaml"
    request_path.write_text(
        yaml.safe_dump(
            {
                "schema": "l9.semantic-compile-request/v1",
                "semantic_spec": {
                    "path": "examples/semantic-spec.yaml",
                    "ref": "l9.example/hello",
                    "revision": "l9.revision/example-1",
                    "digest": load_document("examples/semantic-spec.yaml").digest,
                },
                "compilation_profile": {
                    "ref": "x",
                    "revision": "version:1",
                    "digest": "sha256:" + "a" * 64,
                },
                "outputs": [
                    {
                        "id": "a",
                        "path": "a.yaml",
                        "target_ir_contract": "l9.target-ir/yaml@1",
                        "binding_chain": ["yaml/v1"],
                    }
                ],
                "semantic_inputs": [
                    {
                        "ref": "l9.dep/a",
                        "revision": "r1",
                        "digest": "sha256:" + "b" * 64,
                        "semantic_owner": "owner",
                    }
                ],
                "authorized": True,
            },
            sort_keys=True,
        )
    )
    assert main(["compile", str(request_path)]) == 2
    out = yaml.safe_load(capsys.readouterr().out)
    assert out["typed_failure"] == "l9.semantic-compiler.error/INVALID_REQUEST"
    assert out["status"] == "blocked"


def test_core_boundary_docs_do_not_claim_node_runtime():
    readme = Path("README.md").read_text()
    topo = yaml.safe_load(Path("product-topology.yaml").read_text())
    assert topo["product"]["kind"] == "dependency"
    assert "state-boundary/node-local@1" not in readme
    assert "Version 0.8.3" not in readme
    assert "deployable node body" in readme
    assert "compiler-core.yaml" in readme
