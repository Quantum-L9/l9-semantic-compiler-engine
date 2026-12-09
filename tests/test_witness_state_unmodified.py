"""SCE-REL C-W1 witness: the unmodified l9-state@354a177 specimen builds birth-ready.

Witness finding W1: the compiler refused this specimen at Stage 1 because its WorkflowSpec omits
``workflow.calculus_ref``, which only the compiler's vendored schema required. Under the operator
ruling ("Compiler over-reaches") the field is optional. This module prepares the specimen offline
the same way ``tests/test_harness_data_files.py`` ``_prepared`` does, but applies NO
``calculus_ref`` overlay, and proves ``node-build --birth-ready`` accepts the untouched WorkflowSpec
twice, into fresh directories, byte-identically, and that the compiled WorkflowSpec IR reports the
absent ``calculus_ref`` as not declared rather than filling it in.

The authority revision is read from this repository's ``semantics.lock.yaml``, never typed here,
so the witness follows the compiler's current pin. Offline: no network, no State code executed,
nothing written under ``tests/specimens``.
"""

from __future__ import annotations

import hashlib
import shutil
import tarfile
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.cli import main

ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "tests/specimens/l9-state-354a177"
REVISION = "354a177e0fa7e3e50d7954df00ea9b5f796fccf7"


def _prepared(base: Path) -> Path:
    root = base / "l9-state-354a177"
    shutil.copytree(SPECIMEN, root)
    shutil.copytree(
        ROOT / "authority/admitted/.github", root / "authority/admitted/.github"
    )
    with tarfile.open(root / "source.tar.gz") as tar:
        tar.extractall(root, filter="data")
    (root / "tests").mkdir(exist_ok=True)
    lock = yaml.safe_load((ROOT / "semantics.lock.yaml").read_text())
    authority = {
        k: lock["authority"][k]
        for k in ("repository", "baseline_revision", "current_global_sources")
    }
    (revision,) = {
        s["source_revision"]
        for s in authority["current_global_sources"].values()
        if s.get("source_revision")
    }
    authority["effective_revision"] = f"Quantum-L9/.github@{revision}"
    (root / "semantics.lock.yaml").write_text(
        yaml.safe_dump(
            {"schema": lock["schema"], "authority": authority}, sort_keys=False
        )
    )
    return root


def _tree(root: Path) -> dict[str, str]:
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _node_build(root: Path, out: Path, capsys) -> tuple[int, dict]:
    capsys.readouterr()
    code = main(
        [
            "node-build",
            "--output-dir",
            str(out),
            "--source-root",
            str(root),
            "--birth-ready",
            "--source-revision",
            REVISION,
        ]
    )
    return code, yaml.safe_load(capsys.readouterr().out)


@pytest.fixture(scope="module")
def specimen(tmp_path_factory) -> Path:
    return _prepared(tmp_path_factory.mktemp("witness"))


def test_the_unmodified_specimen_builds_birth_ready_twice_byte_identically(
    specimen, tmp_path, capsys
):
    committed = (SPECIMEN / "workflow-spec.yaml").read_bytes()
    assert (specimen / "workflow-spec.yaml").read_bytes() == committed
    assert "calculus_ref" not in yaml.safe_load(committed)["workflow"]

    outputs = []
    for name in ("a", "b"):
        out = tmp_path / name
        code, report = _node_build(specimen, out, capsys)
        assert code == 0, report
        assert report["status"] == "birth_ready"
        assert report["birth_ready"]["ready"] is True
        outputs.append(out)

    out_a, out_b = outputs
    tree_a = _tree(out_a)
    assert tree_a and tree_a == _tree(out_b)

    ir = yaml.safe_load((out_a / "product" / "workflow-spec.ir.yaml").read_text())
    assert ir["calculus_ref"] == {"status": "not_declared", "value": None}
    assert "calculus_ref" not in ir["payload"]["workflow"]
    # The untouched specimen bytes were compiled, not an overlaid copy.
    assert (SPECIMEN / "workflow-spec.yaml").read_bytes() == committed
