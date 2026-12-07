"""W2-U01: a RepositorySpec's ``product_binding.product_ref`` equals its bound topology's ``product.id``.

Foundation ruling U-01, following the admitted precedent ``product_kinds.yaml:163``
(``subject_product_ref_equals_declared_product_id``, ``Quantum-L9/.github@95015fcb``). The refusal
of a mismatch is the existing machinery: ``passes/node_birth.py`` ``_product_ref`` raises
``AmbiguousSemantics`` ("RepositorySpec product_binding.product_ref does not name the compiled
product"), which ``repo-contracts`` reports as a typed refusal. No parallel check is added.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.cli import main

ROOT = Path(__file__).resolve().parents[1]
AMBIGUOUS = "l9.semantic-compiler.error/AMBIGUOUS_SEMANTICS"


def _tracked_repository_specs() -> list[Path]:
    listed = subprocess.run(
        ["git", "ls-files", "*repository-spec.yaml"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    specs = []
    for name in listed:
        path = ROOT / name
        document = yaml.safe_load(path.read_text("utf-8"))
        if (
            isinstance(document, dict)
            and "product_binding" in document
            and (path.parent / "product-topology.yaml").exists()
        ):
            specs.append(path)
    return sorted(specs)


SPECS = _tracked_repository_specs()


def test_the_compiler_and_cog_repository_specs_are_enumerated():
    names = {p.relative_to(ROOT).as_posix() for p in SPECS}
    assert "repository-spec.yaml" in names
    assert "docs/evidence/cog-rebirth-01/W2/run1/product/repository-spec.yaml" in names


@pytest.mark.parametrize("spec", SPECS, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_product_ref_equals_the_bound_topology_product_id(spec):
    repository = yaml.safe_load(spec.read_text("utf-8"))
    topology = yaml.safe_load(
        (spec.parent / "product-topology.yaml").read_text("utf-8")
    )
    assert repository["product_binding"]["product_ref"] == topology["product"]["id"]


def _repo_contracts(root: Path, out: Path, capsys) -> tuple[int, dict]:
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
    return code, yaml.safe_load(capsys.readouterr().out)


def test_repo_contracts_accepts_the_compiler_repository(tmp_path, capsys):
    code, report = _repo_contracts(ROOT, tmp_path / "out", capsys)
    assert code == 0, report
    assert report["status"] == "emitted"


def test_a_mismatched_product_ref_is_refused_by_the_existing_check(tmp_path, capsys):
    root = tmp_path / "mismatch"
    root.mkdir()
    for name in ("product-topology.yaml", "workflow-spec.yaml", "semantics.lock.yaml"):
        shutil.copy2(ROOT / name, root / name)
    for name in ("authority", "contracts"):
        shutil.copytree(ROOT / name, root / name)
    spec = (ROOT / "repository-spec.yaml").read_text("utf-8")
    good = "  product_ref: l9.semantic-compiler\n"
    assert spec.count(good) == 1
    (root / "repository-spec.yaml").write_text(
        spec.replace(good, "  product_ref: l9.product/l9-semantic-compiler\n")
    )
    code, report = _repo_contracts(root, tmp_path / "out", capsys)
    assert code == 2
    assert report["status"] == "refused"
    assert report["typed_failure"] == AMBIGUOUS
    assert report["diagnostics"] == {
        "field": "product_binding.product_ref",
        "product_ref": "l9.semantic-compiler",
        "bound": "l9.product/l9-semantic-compiler",
    }
    assert not (tmp_path / "out").exists()
