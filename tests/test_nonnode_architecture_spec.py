"""W2-RG0405, RG-04: ``.l9/architecture.yaml`` for a non-node product.

No admitted record determines a repository role for a non-node ProductKind: the admitted
``product_kinds.yaml`` (``Quantum-L9/.github@95015fcb``) declares none, and
``repository_classes.yaml`` forbids inferring a repository class from a product kind. So a kind the
manifest resolved against the admitted catalog keeps its architecture file, with the role omitted
and named as an Unknown, never defaulted (ADR-0004: "the dependent key is omitted, never
defaulted"). A kind that did not resolve still withholds the file. Node keeps
``l9-product-node`` and is byte-identical (``tests/test_node_repo_contracts.py`` and its golden).

The Dependency witness is the compiler's own ``product-topology.yaml`` (kind ``dependency``), on a
temporary copy whose RepositorySpec ``product_binding.product_ref`` names the compiled product
(``l9.semantic-compiler``). The committed RepositorySpec names ``l9.product/l9-semantic-compiler``,
which ``repo-contracts`` refuses as ambiguous; that coordinate is not this lane's subject.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import yaml

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.passes.node_birth import (
    ARCHITECTURE_FILE,
    PRODUCT_KIND_GATE,
    REPOSITORY_ROLE_BY_KIND,
    architecture_spec,
)

ROOT = Path(__file__).resolve().parents[1]
COMMITTED_REF = "  product_ref: l9.product/l9-semantic-compiler\n"
COMPILED_REF = "  product_ref: l9.semantic-compiler\n"
ROLE_UNKNOWN = {
    "field": "repository.role",
    "reason": "no admitted record determines a repository role for product kind 'dependency'",
    "blocks": f"{ARCHITECTURE_FILE} metadata.role, identity.role",
}


def _dependency_root(tmp_path: Path) -> Path:
    root = tmp_path / "dependency"
    root.mkdir()
    for name in (
        "product-topology.yaml",
        "workflow-spec.yaml",
        "semantics.lock.yaml",
    ):
        shutil.copy2(ROOT / name, root / name)
    for name in ("authority", "contracts"):
        shutil.copytree(ROOT / name, root / name)
    spec = (ROOT / "repository-spec.yaml").read_text()
    assert spec.count(COMMITTED_REF) == 1
    (root / "repository-spec.yaml").write_text(
        spec.replace(COMMITTED_REF, COMPILED_REF)
    )
    return root


def _repo_contracts(root: Path, out: Path, capsys) -> dict:
    code = main(
        [
            "repo-contracts",
            "--topology",
            str(root / "product-topology.yaml"),
            "--repository-spec",
            str(root / "repository-spec.yaml"),
            "--workflow-spec",
            str(root / "workflow-spec.yaml"),
            "--authority-lock",
            str(root / "semantics.lock.yaml"),
            "--output-dir",
            str(out),
        ]
    )
    report = yaml.safe_load(capsys.readouterr().out)
    assert code == 0, report
    return report


def _tree(out: Path) -> dict[str, bytes]:
    return {
        p.relative_to(out).as_posix(): p.read_bytes()
        for p in sorted(out.rglob("*"))
        if p.is_file()
    }


def test_no_role_is_listed_for_a_non_node_kind():
    assert REPOSITORY_ROLE_BY_KIND == {"node": "l9-product-node"}


def test_a_dependency_product_gets_an_architecture_file_without_a_role(
    tmp_path, capsys
):
    root = _dependency_root(tmp_path)
    out = tmp_path / "out"
    report = _repo_contracts(root, out, capsys)
    assert ARCHITECTURE_FILE in report["files"]
    # The CLI report names each Unknown by field and blocked output (no reason text).
    assert {k: ROLE_UNKNOWN[k] for k in ("field", "blocks")} in report["unknowns"]
    assert not any(u["field"] == "product.kind" for u in report["unknowns"])
    architecture = yaml.safe_load((out / ARCHITECTURE_FILE).read_text())
    assert architecture["schema"] == "l9.architecture-spec/v1"
    assert "role" not in architecture["metadata"]
    assert "role" not in architecture["identity"]
    assert architecture["metadata"]["repository"] == "Quantum-L9/l9-semantic-compiler"
    assert architecture["product_semantics"]["product_ref"] == "l9.semantic-compiler"
    contracts = yaml.safe_load((out / ".l9/repo-contracts.json").read_text())
    assert {"path": ARCHITECTURE_FILE, "schema": "l9.architecture-spec/v1"} in (
        contracts["contracts"]
    )


def test_two_runs_are_byte_identical(tmp_path, capsys):
    root = _dependency_root(tmp_path)
    _repo_contracts(root, tmp_path / "a", capsys)
    _repo_contracts(root, tmp_path / "b", capsys)
    first, second = _tree(tmp_path / "a"), _tree(tmp_path / "b")
    assert first == second
    assert ARCHITECTURE_FILE in first


def _manifest(kind, gate):
    return {
        "product": {"kind": kind, "id": "l9.example"},
        "identity": {"semantic_owner": "Quantum-L9/l9-example"},
        "resolved_manifest_gate": gate,
    }


_REPOSITORY = {
    "repository": {"id": "Quantum-L9/l9-example", "status": "candidate"},
    "product_binding": {"product_ref": "l9.example"},
    "mission": {"summary": "Example."},
    "ownership": {"owns": ["example_source"], "does_not_own": ["global_semantics"]},
}


def _spec(kind, gate):
    return architecture_spec(
        _REPOSITORY,
        _manifest(kind, gate),
        coordinate="Quantum-L9/l9-example",
        sources={},
        upstream="Quantum-L9/.github",
    )


def test_an_unresolved_kind_still_withholds_the_file():
    for kind, gate in (
        ("dependency", {PRODUCT_KIND_GATE: False}),
        ("dependency", {}),
        ("unknown-kind", {PRODUCT_KIND_GATE: False}),
        (None, {PRODUCT_KIND_GATE: True}),
        ("", {PRODUCT_KIND_GATE: True}),
    ):
        document, unknowns = _spec(kind, gate)
        assert document is None, kind
        assert unknowns == [
            {
                "field": "product.kind",
                "reason": f"no repository role is defined for product kind {kind!r}",
                "blocks": ARCHITECTURE_FILE,
            }
        ]


def test_a_resolved_non_node_kind_names_the_role_unknown_and_omits_the_role():
    document, unknowns = _spec("dependency", {PRODUCT_KIND_GATE: True})
    assert document is not None
    assert unknowns == [ROLE_UNKNOWN]
    assert document["metadata"] == {
        "repository": "Quantum-L9/l9-example",
        "status": "candidate",
    }
    assert document["identity"] == {"description": "Example."}


def test_node_keeps_its_role_whatever_the_gate_says():
    for gate in ({PRODUCT_KIND_GATE: True}, {}):
        document, unknowns = _spec("node", gate)
        assert document is not None
        assert document["metadata"]["role"] == "l9-product-node"
        assert document["identity"]["role"] == "l9-product-node"
        assert unknowns == []
