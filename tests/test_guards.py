import pytest

from l9_semantic_compiler.engine.compiler import CompilationRequest, SemanticCompiler
from l9_semantic_compiler.engine.errors import (
    OutputPathForbidden,
    RevisionMismatch,
    UnsatisfiedPrecondition,
)
from l9_semantic_compiler.engine.loader import load_document
from l9_semantic_compiler.engine.registry import SemanticRegistry


def req(tmp_path, *, authorized=True, path="x.yaml", digest=None):
    ld = load_document("examples/semantic-spec.yaml")
    return CompilationRequest(
        "examples/semantic-spec.yaml",
        "l9.example/hello",
        "l9.revision/example-1",
        digest or ld.digest,
        {"ref": "x", "revision": "version:1", "digest": "sha256:" + "a" * 64},
        [
            {
                "id": "guard",
                "path": path,
                "target_ir_contract": "l9.target-ir/yaml@1",
                "binding_chain": ["yaml/v1"],
            }
        ],
        authorized,
        [],
        output_root=str(tmp_path),
    )


def test_unauthorized_invocation_blocks(tmp_path):
    c = SemanticCompiler()
    with pytest.raises(UnsatisfiedPrecondition):
        c.compile(req(tmp_path, authorized=False), registry=SemanticRegistry())


def test_path_escape_blocks(tmp_path):
    c = SemanticCompiler()
    with pytest.raises(OutputPathForbidden):
        c.compile(req(tmp_path, path="../escape.yaml"), registry=SemanticRegistry())


def test_semantic_spec_digest_mismatch_blocks(tmp_path):
    c = SemanticCompiler()
    with pytest.raises(RevisionMismatch):
        c.compile(
            req(tmp_path, digest="sha256:" + "0" * 64), registry=SemanticRegistry()
        )
