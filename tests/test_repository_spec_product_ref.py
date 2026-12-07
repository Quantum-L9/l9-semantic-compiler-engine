"""W2-U01: a RepositorySpec's ``product_binding.product_ref`` equals its bound topology's ``product.id``.

Foundation ruling U-01, following the admitted precedent ``product_kinds.yaml:163``
(``subject_product_ref_equals_declared_product_id``, ``Quantum-L9/.github@95015fcb``). The refusal
of a mismatch is the existing machinery: ``passes/node_birth.py`` ``_product_ref`` raises
``AmbiguousSemantics`` ("RepositorySpec product_binding.product_ref does not name the compiled
product"), which ``repo-contracts`` reports as a typed refusal. No parallel check is added.

Captured evidence is never rewritten (CTO ANSWER U01-1 = (b)). The Cog W2 RepositorySpec and
WorkflowSpec copies under ``W2/run1/product`` and ``pack-v0.4/semantic-source`` stay byte-identical;
``docs/evidence/cog-rebirth-01/W2/u01-corrected`` is the corrected, separately pinned input set, and
its ``SUPERSESSION.yaml`` names every superseded copy with its digest.
"""

from __future__ import annotations

import hashlib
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
CORRECTED = ROOT / "docs/evidence/cog-rebirth-01/W2/u01-corrected"
SUPERSESSION = yaml.safe_load((CORRECTED / "SUPERSESSION.yaml").read_text("utf-8"))
SUPERSEDED = {item["path"]: item for item in SUPERSESSION["supersedes"]}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_the_compiler_and_cog_repository_specs_are_enumerated():
    names = {p.relative_to(ROOT).as_posix() for p in SPECS}
    assert "repository-spec.yaml" in names
    assert "docs/evidence/cog-rebirth-01/W2/run1/product/repository-spec.yaml" in names


@pytest.mark.parametrize("spec", SPECS, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_product_ref_equals_the_bound_topology_product_id(spec):
    name = spec.relative_to(ROOT).as_posix()
    if name in SUPERSEDED:
        # Captured evidence: byte-identical at its recorded digest, with a conforming superseder.
        entry = SUPERSEDED[name]
        assert _sha256(spec) == entry["sha256"]
        assert (CORRECTED / entry["superseded_by"]).is_file()
        return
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


def test_every_superseded_copy_is_captured_evidence_left_byte_identical():
    assert set(SUPERSEDED) == {
        "docs/evidence/cog-rebirth-01/W2/run1/product/repository-spec.yaml",
        "docs/evidence/cog-rebirth-01/pack-v0.4/semantic-source/repository-spec.yaml",
        "docs/evidence/cog-rebirth-01/W2/run1/product/workflow-spec.yaml",
        "docs/evidence/cog-rebirth-01/pack-v0.4/semantic-source/workflow-spec.yaml",
    }
    for name, entry in SUPERSEDED.items():
        assert _sha256(ROOT / name) == entry["sha256"], name


def test_the_corrected_cog_set_is_pinned_and_names_its_product():
    pins = {}
    for line in (CORRECTED / "SHA256SUMS").read_text("utf-8").splitlines():
        digest, name = line.split("  ", 1)
        pins[name] = digest
    files = {
        p.relative_to(CORRECTED).as_posix()
        for p in CORRECTED.rglob("*")
        if p.is_file() and p.name != "SHA256SUMS"
    }
    assert set(pins) == files
    for name, digest in pins.items():
        assert _sha256(CORRECTED / name) == digest, name
    product_id = yaml.safe_load((CORRECTED / "product-topology.yaml").read_text())[
        "product"
    ]["id"]
    repository = yaml.safe_load((CORRECTED / "repository-spec.yaml").read_text())
    workflow = yaml.safe_load((CORRECTED / "workflow-spec.yaml").read_text())
    assert repository["product_binding"]["product_ref"] == product_id
    assert workflow["workflow"]["product_ref"] == product_id
    assert SUPERSESSION["corrected"] == {
        "product_ref": product_id,
        "topology_product_id": product_id,
    }
    # Only the product_ref line differs from each captured copy.
    for kind in ("repository-spec.yaml", "workflow-spec.yaml"):
        captured = (
            ROOT / "docs/evidence/cog-rebirth-01/W2/run1/product" / kind
        ).read_text()
        corrected = (CORRECTED / kind).read_text()
        changed = [
            (a, b)
            for a, b in zip(captured.splitlines(), corrected.splitlines(), strict=True)
            if a != b
        ]
        assert changed == [
            (
                "  product_ref: l9.product/l9-cognitive-runtime",
                f"  product_ref: {product_id}",
            )
        ]


def test_repo_contracts_accepts_the_corrected_cog_set(tmp_path, capsys):
    code, report = _repo_contracts(CORRECTED, tmp_path / "out", capsys)
    assert code == 0, report
    assert report["status"] == "emitted"


def test_repo_contracts_still_refuses_the_captured_cog_set(tmp_path, capsys):
    captured = ROOT / "docs/evidence/cog-rebirth-01/W2/run1/product"
    code, report = _repo_contracts(captured, tmp_path / "out", capsys)
    assert code == 2
    assert report["typed_failure"] == AMBIGUOUS
    assert not (tmp_path / "out").exists()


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
