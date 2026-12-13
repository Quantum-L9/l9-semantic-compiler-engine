"""Witness: the unmodified l9-state@354a177 specimen under the admitted WorkflowSpec schema.

Witness finding W1: the compiler refused this specimen at Stage 1 because its WorkflowSpec omits
``workflow.calculus_ref``. SCE-REL C-W1 made the field optional because no admitted
Quantum-L9/.github revision then carried a WorkflowSpec schema. SCE-REPIN binds the admitted
v3.55.0 bytes (Quantum-L9/.github@88f6f96c ``semantics/workflow_spec.schema.yaml``, ADR-046:81),
which require it; operator ruling SCEREL-D1: "an admitted .github schema outranks a compiler-side
relaxation", and State adds the ``calculus_ref`` line in its own lane.

This module prepares the specimen offline the same way ``tests/test_harness_data_files.py``
``_prepared`` does and proves two things. Applying NO overlay, ``node-build --birth-ready`` refuses
the untouched WorkflowSpec at Stage 1 with a typed ``INVALID_SPEC`` naming
``workflow.calculus_ref``, and writes nothing. With the one shared overlay on the temporary copy
only (``tests/workflow_calculus_overlay.py``), it builds birth-ready twice, into fresh
directories, byte-identically, and the compiled WorkflowSpec IR carries the declared value.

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
from locked_products import give_lock

from l9_semantic_compiler.cli import main

ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "tests/specimens/l9-state-354a177"
REVISION = "354a177e0fa7e3e50d7954df00ea9b5f796fccf7"


def _prepared(base: Path) -> Path:
    root = base / "l9-state-354a177"
    shutil.copytree(SPECIMEN, root)
    give_lock(root, "state-354a177")  # SCE-M2: State's own uv.lock at this revision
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


def test_the_unmodified_specimen_is_refused_at_stage_1_naming_calculus_ref(
    specimen, tmp_path, capsys
):
    committed = (SPECIMEN / "workflow-spec.yaml").read_bytes()
    assert (specimen / "workflow-spec.yaml").read_bytes() == committed
    assert "calculus_ref" not in yaml.safe_load(committed)["workflow"]

    out = tmp_path / "refused"
    code, report = _node_build(specimen, out, capsys)
    assert code == 2, report
    assert report["status"] == "refused"
    assert report["typed_failure"] == "l9.semantic-compiler.error/INVALID_SPEC"
    assert report["diagnostics"] == {
        "field": "workflow.calculus_ref",
        "rule": "required",
        "schema_ref": "l9.schema/workflow-spec@1",
    }
    assert not out.exists() or not any(out.rglob("*"))
    # The untouched specimen bytes were compiled, not an overlaid copy.
    assert (specimen / "workflow-spec.yaml").read_bytes() == committed
    assert (SPECIMEN / "workflow-spec.yaml").read_bytes() == committed


def test_the_overlaid_specimen_builds_birth_ready_twice_byte_identically(
    tmp_path_factory, tmp_path, capsys
):
    from workflow_calculus_overlay import CALCULUS_REF, overlay_calculus_ref

    root = _prepared(tmp_path_factory.mktemp("overlaid"))
    overlay_calculus_ref(root / "workflow-spec.yaml")
    committed = (SPECIMEN / "workflow-spec.yaml").read_bytes()

    outputs = []
    for name in ("a", "b"):
        out = tmp_path / name
        code, report = _node_build(root, out, capsys)
        assert code == 0, report
        assert report["status"] == "birth_ready"
        assert report["birth_ready"]["ready"] is True
        outputs.append(out)

    out_a, out_b = outputs
    tree_a = _tree(out_a)
    assert tree_a and tree_a == _tree(out_b)

    ir = yaml.safe_load((out_a / "product" / "workflow-spec.ir.yaml").read_text())
    assert ir["payload"]["workflow"]["calculus_ref"] == CALCULUS_REF
    assert (SPECIMEN / "workflow-spec.yaml").read_bytes() == committed
