"""A RepositorySpec slice that declares no projection is reported ``not_declared``.

The State specimen (``tests/specimens/l9-state-354a177``) declares
``projection_compilation`` with only a ``status`` and no ``outputs`` or
``target_bindings``. ``projection_plan`` reports that as a ``not_declared`` plan with
empty ``outputs`` and ``target_bindings`` and the declared status preserved, without
consulting the pending-admission gate. A declared-but-malformed block is still refused,
and an explicitly empty block is planned exactly as before.
"""

from __future__ import annotations

import copy
import shutil
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.errors import InvalidSpec
from l9_semantic_compiler.passes.repository_projection import (
    PLAN_SCHEMA,
    projection_plan,
)
from l9_semantic_compiler.passes.repository_projection import (
    REPOSITORY_PROJECTION_PENDING_ADMISSION_GATE as GATE,
)

ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = yaml.safe_load(
    (
        ROOT / "tests" / "specimens" / "l9-state-354a177" / "repository-spec.yaml"
    ).read_text(encoding="utf-8")
)


def test_a_slice_without_outputs_or_target_bindings_is_not_declared():
    block = SPECIMEN["projection_compilation"]
    assert isinstance(block, dict)
    assert "outputs" not in block
    assert "target_bindings" not in block

    plan = projection_plan(SPECIMEN, gate=None)
    assert plan["calculus_ref"] is None
    assert plan["status"] == "not_declared"
    assert plan["declared_status"] == "not_declared_in_this_slice"
    assert plan["outputs"] == []
    assert plan["target_bindings"] == []


def test_a_not_declared_slice_does_not_consult_the_gate():
    plan = projection_plan(SPECIMEN, gate="l9.semantic-compiler.gate/other@1")
    assert plan["status"] == "not_declared"
    assert plan["declared_status"] == "not_declared_in_this_slice"
    assert plan["outputs"] == []
    assert plan["target_bindings"] == []


def test_a_string_outputs_is_still_refused():
    rs = copy.deepcopy(SPECIMEN)
    rs["projection_compilation"] = {"outputs": "x"}
    with pytest.raises(InvalidSpec) as caught:
        projection_plan(rs, gate=GATE)
    assert caught.value.diagnostics["field"] == "projection_compilation.outputs"


def test_an_explicitly_empty_block_behaves_exactly_as_before():
    rs = copy.deepcopy(SPECIMEN)
    rs["projection_compilation"] = {"outputs": [], "target_bindings": []}

    plan = projection_plan(rs, gate=None)
    assert plan == {
        "schema": PLAN_SCHEMA,
        "calculus_ref": None,
        "authority_status": "not_admitted",
        "outputs": [],
        "target_bindings": [],
    }

    plan = projection_plan(rs, gate=GATE)
    assert plan == {
        "schema": PLAN_SCHEMA,
        "calculus_ref": None,
        "authority_status": "candidate_pending_admission",
        "gate": GATE,
        "outputs": [],
        "target_bindings": [],
    }


@pytest.mark.parametrize("gate", [None, GATE])
@pytest.mark.parametrize(
    "block",
    [
        pytest.param({"status": "declared"}, id="status-alone"),
        pytest.param({"status": "declared", "outputs": []}, id="no-output"),
        pytest.param({"status": "declared", "outputs": None}, id="no-value"),
        pytest.param({"status": "declared", "outputs": {}}, id="empty-mapping"),
        pytest.param({"status": "declared", "outputs": ""}, id="empty-text"),
        pytest.param({"status": "declared", "outputs": "x"}, id="text"),
        pytest.param(
            {"status": "declared", "target_bindings": ["markdown/v1"]},
            id="only-a-target-binding",
        ),
        pytest.param(
            {"status": "declared", "outputs": [], "target_bindings": []},
            id="both-empty",
        ),
    ],
)
def test_a_declared_projection_without_an_output_is_refused(block, gate):
    """RC-7: the block says declared, and nothing is."""
    rs = {**copy.deepcopy(SPECIMEN), "projection_compilation": block}
    with pytest.raises(InvalidSpec) as caught:
        projection_plan(rs, gate=gate)
    assert caught.value.diagnostics == {
        "field": "projection_compilation.outputs",
        "reason": "declared_without_output",
    }
    assert "status declared and declares no output" in str(caught.value)


def test_a_declared_projection_with_an_output_is_planned():
    rs = copy.deepcopy(SPECIMEN)
    output = {"id": "readme", "target": "README.md", "mode": "fully_compiled"}
    rs["projection_compilation"] = {
        "status": "declared",
        "outputs": [output],
        "target_bindings": [],
    }
    (planned,) = projection_plan(rs, gate=None)["outputs"]
    assert planned["target"] == "README.md"


# The command: RC-7 refuses it, and what does not depend on the projection is still done.
W2 = ROOT / "docs" / "evidence" / "cog-rebirth-01" / "W2" / "run1" / "product"
REFUSAL = {
    "status": "refused",
    "typed_failure": InvalidSpec("x").typed_ref,
    "diagnostics": {
        "field": "projection_compilation.outputs",
        "reason": "declared_without_output",
    },
}


def _product(tmp_path: Path, block: dict) -> Path:
    root = tmp_path / "product"
    shutil.copytree(W2, root)
    spec = root / "repository-spec.yaml"
    document = yaml.safe_load(spec.read_text(encoding="utf-8"))
    document["product_binding"]["product_ref"] = "l9.cognitive-runtime"
    document["projection_compilation"] = block
    spec.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    return root


def _ask(root: Path, out: Path, capsys, *extra: str) -> tuple[int, dict]:
    code = main(
        ["repo-contracts", "--source-root", str(root), "--output-dir", str(out), *extra]
    )
    return code, yaml.safe_load(capsys.readouterr().out)


def _said(report: dict) -> dict:
    assert "status declared and declares no output" in report["message"]
    return {key: report[key] for key in REFUSAL}


@pytest.mark.parametrize(
    "block",
    [
        {"status": "declared"},
        {"status": "declared", "outputs": None},
        {"status": "declared", "outputs": {}},
        {"status": "declared", "outputs": ""},
        {"status": "declared", "outputs": "x"},
    ],
    ids=["no-key", "no-value", "empty-mapping", "empty-text", "text"],
)
def test_the_command_refuses_and_still_writes_and_compares_the_documents(
    tmp_path, capsys, block
):
    root, out = _product(tmp_path, block), tmp_path / "out"

    code, report = _ask(root, out, capsys, "--check")
    assert (code, _said(report), report["documents"]) == (2, REFUSAL, "drift")
    assert {entry["status"] for entry in report["drift"]} == {"missing"}
    assert not out.exists()

    code, report = _ask(root, out, capsys)
    assert (code, _said(report), report["documents"]) == (2, REFUSAL, "emitted")
    assert report["rewritten"] == report["files"]
    assert all((out / name).is_file() for name in report["files"])
    assert report["projection"]["status"] == "refused"

    code, report = _ask(root, out, capsys, "--check")
    assert (code, _said(report), report["documents"]) == (2, REFUSAL, "current")
    assert report["drift"] == []


@pytest.mark.parametrize(
    ("block", "projected"),
    [
        pytest.param({"status": "not_declared_in_this_slice"}, "not_declared", id="no"),
        pytest.param({"outputs": "x"}, "refused", id="otherwise-malformed"),
        pytest.param({"outputs": None}, "refused", id="no-value-not-declared"),
        pytest.param(
            {
                "status": "declared",
                "outputs": [
                    {"id": "r", "target": "README.md", "mode": "fully_compiled"}
                ],
                "target_bindings": [],
            },
            None,
            id="with-an-output",
        ),
    ],
)
def test_every_other_projection_keeps_exit_code_status_and_report(
    tmp_path, capsys, block, projected
):
    root, out = _product(tmp_path, block), tmp_path / "out"

    code, report = _ask(root, out, capsys)
    assert (code, report["status"]) == (0, "emitted")
    assert report["projection"].get("status") == projected
    assert set(report) == {
        "status",
        "product_resolved",
        "files",
        "rewritten",
        "unknowns",
        "projection",
    }

    code, report = _ask(root, out, capsys, "--check")
    assert (code, report["status"]) == (0, "current")
    assert set(report) == {"status", "files", "drift"}

    (out / report["files"][0]).unlink()
    code, report = _ask(root, out, capsys, "--check")
    assert (code, report["status"]) == (1, "drift")
