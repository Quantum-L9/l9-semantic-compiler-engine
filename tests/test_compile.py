from dataclasses import asdict
from pathlib import Path

import yaml

from l9_semantic_compiler.engine.compiler import CompilationRequest, SemanticCompiler
from l9_semantic_compiler.engine.loader import load_document
from l9_semantic_compiler.engine.registry import SemanticRegistry


def _req(tmp_path, prior=None):
    ld = load_document("examples/semantic-spec.yaml")
    return CompilationRequest(
        "examples/semantic-spec.yaml",
        "l9.example/hello",
        "l9.revision/example-1",
        ld.digest,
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
        [],
        "STRUCTURAL",
        str(tmp_path),
        prior,
    )


def test_full_compile_pipeline(tmp_path):
    c = SemanticCompiler()
    r = c.compile(_req(tmp_path), registry=SemanticRegistry())
    assert r.status == "succeeded" and r.equivalence_result == "PASS"
    assert len(r.passes) == 18
    assert (tmp_path / "a.yaml").exists() and (tmp_path / "b.json").exists()
    assert r.receipt.schema == "l9.compiler-receipt/v1"
    assert r.receipt.receipt_digest.startswith("sha256:")


def test_same_inputs_same_receipt(tmp_path):
    c = SemanticCompiler()
    a = c.compile(_req(tmp_path / "one"), registry=SemanticRegistry())
    b = c.compile(_req(tmp_path / "two"), registry=SemanticRegistry())
    assert a.receipt.receipt_digest == b.receipt.receipt_digest


def test_prior_receipt_yields_no_change_without_rewrite(tmp_path):
    c = SemanticCompiler()
    first = c.compile(_req(tmp_path), registry=SemanticRegistry())
    receipt = tmp_path / "receipt.yaml"
    receipt.write_text(yaml.safe_dump(asdict(first.receipt), sort_keys=True))
    before = (tmp_path / "a.yaml").stat().st_mtime_ns
    second = c.compile(_req(tmp_path, str(receipt)), registry=SemanticRegistry())
    after = (tmp_path / "a.yaml").stat().st_mtime_ns
    assert second.status == "no_change"
    assert before == after


def _calculus_request(tmp_path, *, bind_authority: bool):
    spec_path = tmp_path / "calculus-spec.yaml"
    spec_path.write_text(
        yaml.safe_dump(
            {
                "schema": "l9.semantic-spec/v1",
                "id": "l9.example/calculus",
                "revision": "r1",
                "body": {"source": {"value": 7}},
                "dimensions": {},
                "calculi": [
                    {
                        "operator": "copy_path",
                        "source": "body.source",
                        "target": "body.copy",
                    }
                ],
            },
            sort_keys=False,
        )
    )
    spec = load_document(spec_path)
    registry = SemanticRegistry()
    algebra = None
    calculi = []
    if bind_authority:
        catalog_path = Path("contracts/compiler-core.yaml")
        catalog = load_document(catalog_path)
        algebra = {
            "ref": "l9.semantic-algebra/compiler-core@1",
            "path": str(catalog_path),
            "revision": "version:1",
            "digest": catalog.digest,
            "semantic_owner": "Quantum-L9/l9-semantic-compiler",
        }
        calculus = {
            "ref": "l9.domain-calculus/compiler-core-projection@1",
            "path": str(catalog_path),
            "revision": "version:1",
            "digest": catalog.digest,
            "semantic_owner": "Quantum-L9/l9-semantic-compiler",
        }
        registry.add(
            algebra["ref"],
            catalog_path,
            revision=algebra["revision"],
            semantic_owner=algebra["semantic_owner"],
            expected_digest=catalog.digest,
        )
        registry.add(
            calculus["ref"],
            catalog_path,
            revision=calculus["revision"],
            semantic_owner=calculus["semantic_owner"],
            expected_digest=catalog.digest,
        )
        calculi = [calculus]
    req = CompilationRequest(
        str(spec_path),
        "l9.example/calculus",
        "r1",
        spec.digest,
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
        None,
        algebra,
        calculi,
    )
    return req, registry


def test_calculus_operator_requires_exact_p2_authority(tmp_path):
    from l9_semantic_compiler.engine.errors import UnresolvedReference

    req, registry = _calculus_request(tmp_path, bind_authority=False)
    try:
        SemanticCompiler().compile(req, registry=registry)
    except UnresolvedReference as exc:
        assert exc.pass_ref == "P2.exact_dependency_resolution"
    else:
        raise AssertionError(
            "inline calculus operator executed without P2-resolved authority"
        )


def test_calculus_operator_executes_only_with_resolved_algebra_and_calculus(tmp_path):
    req, registry = _calculus_request(tmp_path, bind_authority=True)
    result = SemanticCompiler().compile(req, registry=registry)
    assert result.status == "succeeded"
    assert result.semantic_ir.payload["body"]["copy"] == {"value": 7}
    assert {
        "l9.semantic-algebra/compiler-core@1",
        "l9.domain-calculus/compiler-core-projection@1",
    }.issubset({item["ref"] for item in result.receipt.inputs})


def test_registry_rejects_spoofed_source_declared_calculus_coordinates():
    import pytest

    from l9_semantic_compiler.engine.errors import RevisionMismatch

    catalog_path = Path("contracts/compiler-core.yaml")
    catalog = load_document(catalog_path)
    registry = SemanticRegistry()
    with pytest.raises(
        RevisionMismatch, match="revision disagrees with resolved source"
    ):
        registry.add(
            "l9.semantic-algebra/compiler-core@1",
            catalog_path,
            revision="version:999",
            semantic_owner="Mallory/Not-The-Owner",
            expected_digest=catalog.digest,
        )
    with pytest.raises(
        RevisionMismatch, match="semantic owner disagrees with resolved source"
    ):
        registry.add(
            "l9.domain-calculus/compiler-core-projection@1",
            catalog_path,
            revision="version:1",
            semantic_owner="Mallory/Not-The-Owner",
            expected_digest=catalog.digest,
        )


def test_effective_semantic_dependencies_include_algebra_and_calculi(tmp_path):
    req, _ = _calculus_request(tmp_path, bind_authority=True)
    refs = [item["ref"] for item in req.semantic_dependencies()]
    assert refs == [
        "l9.semantic-algebra/compiler-core@1",
        "l9.domain-calculus/compiler-core-projection@1",
    ]


def test_cli_hydrates_algebra_and_calculi_dependencies(tmp_path, capsys):
    from l9_semantic_compiler.cli import main

    spec_path = tmp_path / "calculus-spec.yaml"
    spec_path.write_text(
        yaml.safe_dump(
            {
                "schema": "l9.semantic-spec/v1",
                "id": "l9.example/cli-calculus",
                "revision": "r1",
                "body": {"source": {"value": 9}},
                "dimensions": {},
                "calculi": [
                    {
                        "operator": "copy_path",
                        "source": "body.source",
                        "target": "body.copy",
                    }
                ],
            },
            sort_keys=False,
        )
    )
    spec = load_document(spec_path)
    catalog_path = Path("contracts/compiler-core.yaml").resolve()
    catalog = load_document(catalog_path)
    request = {
        "schema": "l9.semantic-compile-request/v1",
        "semantic_spec": {
            "path": str(spec_path),
            "ref": "l9.example/cli-calculus",
            "revision": "r1",
            "digest": spec.digest,
        },
        "compilation_profile": {
            "ref": "l9.compilation/example@1",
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
        "authorized": True,
        "output_root": str(tmp_path / "out"),
        "semantic_algebra": {
            "ref": "l9.semantic-algebra/compiler-core@1",
            "path": str(catalog_path),
            "revision": "version:1",
            "digest": catalog.digest,
            "semantic_owner": "Quantum-L9/l9-semantic-compiler",
        },
        "domain_calculi": [
            {
                "ref": "l9.domain-calculus/compiler-core-projection@1",
                "path": str(catalog_path),
                "revision": "version:1",
                "digest": catalog.digest,
                "semantic_owner": "Quantum-L9/l9-semantic-compiler",
            }
        ],
    }
    request_path = tmp_path / "request.yaml"
    request_path.write_text(yaml.safe_dump(request, sort_keys=False))
    assert main(["compile", str(request_path)]) == 0
    output = capsys.readouterr().out
    assert "status: succeeded" in output
    rendered = yaml.safe_load((tmp_path / "out" / "a.yaml").read_text())
    assert rendered["body"]["copy"] == {"value": 9}


def test_core_calculus_cannot_be_impersonated_by_self_declared_file(tmp_path):
    import pytest

    from l9_semantic_compiler.engine.errors import RevisionMismatch

    spoof = {
        "schema": "l9.semantic-compiler-core-contracts/v2",
        "semantic_algebra": {
            "id": "l9.semantic-algebra/compiler-core@1",
            "revision": "version:1",
            "semantic_owner": "Quantum-L9/l9-semantic-compiler",
            "primitive_operators": [{"id": "copy_path"}],
        },
        "domain_calculi": [
            {
                "id": "l9.domain-calculus/compiler-core-projection@1",
                "revision": "version:1",
                "semantic_owner": "Quantum-L9/l9-semantic-compiler",
                "admitted_operators": ["copy_path"],
            }
        ],
    }
    path = tmp_path / "impostor.yaml"
    path.write_text(yaml.safe_dump(spoof, sort_keys=False))
    loaded = load_document(path)
    registry = SemanticRegistry()
    with pytest.raises(
        RevisionMismatch, match="admitted compiler-core contract catalog"
    ):
        registry.add(
            "l9.semantic-algebra/compiler-core@1",
            path,
            revision="version:1",
            semantic_owner="Quantum-L9/l9-semantic-compiler",
            expected_digest=loaded.digest,
        )


def test_core_calculus_cannot_use_unverified_in_memory_document():
    import pytest

    from l9_semantic_compiler.engine.errors import RevisionMismatch

    registry = SemanticRegistry()
    spoof = {
        "semantic_algebra": {
            "id": "l9.semantic-algebra/compiler-core@1",
            "revision": "version:1",
            "semantic_owner": "Quantum-L9/l9-semantic-compiler",
            "primitive_operators": [{"id": "copy_path"}],
        }
    }
    with pytest.raises(RevisionMismatch, match="requires file-backed resolution"):
        registry.add_document(
            "l9.semantic-algebra/compiler-core@1",
            spoof,
            "sha256:bf22bf976737bd132e94ac7344a60fa3c5156b6fe7914cc5d4805693062c60da",
            revision="version:1",
            semantic_owner="Quantum-L9/l9-semantic-compiler",
        )
