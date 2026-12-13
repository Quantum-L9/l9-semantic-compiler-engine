"""Sprint S3: the stage commands are invocable against one product root, and say why they stop.

On the l9-state@354a177 specimen (prepared offline exactly as the C-W1 witness does, with the
shared ``calculus_ref`` overlay on the temporary copy since SCE-REPIN):

* ``product-build``, ``implementation-build`` and ``repo-contracts`` accept ``--source-root``
  (ADR-0010), resolving all five declaration inputs under it as ``node-build`` does, and refuse an
  input that escapes it. Their output is identical to the same command with every path spelled out.
* ``implementation-build`` selects the target binding the way ``node-build`` does when the pinned
  catalog leaves exactly one, and says so (``target_binding_selection``); an explicit
  ``--target-binding`` keeps its output unchanged.
* ``product-build`` names *why* ``repository_structure_realized`` failed (per declared root) in
  ``unresolved_detail``; the manifest itself is unchanged.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
import yaml
from test_witness_state_unmodified import _prepared
from workflow_calculus_overlay import overlay_calculus_ref

from l9_semantic_compiler.cli import main

_INPUTS = {
    "--topology": "product-topology.yaml",
    "--repository-spec": "repository-spec.yaml",
    "--workflow-spec": "workflow-spec.yaml",
    "--authority-lock": "semantics.lock.yaml",
}


@pytest.fixture(scope="module")
def specimen(tmp_path_factory) -> Path:
    # SCE-REPIN: under the admitted WorkflowSpec schema (88f6f96c, ADR-046:81) the untouched
    # specimen refuses at Stage 1 (test_witness_state_unmodified). These tests exercise the stages
    # after it, so the temporary copy gets the one shared overlay; committed bytes are untouched.
    root = _prepared(tmp_path_factory.mktemp("s3"))
    overlay_calculus_ref(root / "workflow-spec.yaml")
    return root


def _run(argv: list[str], capsys) -> tuple[int, dict]:
    capsys.readouterr()
    code = main(argv)
    return code, yaml.safe_load(capsys.readouterr().out)


def _explicit(root: Path) -> list[str]:
    argv: list[str] = []
    for flag, name in _INPUTS.items():
        argv += [flag, str(root / name)]
    return argv


def _tree(root: Path) -> dict[str, str]:
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def _without_files(report: dict) -> dict:
    return {k: v for k, v in report.items() if k != "files"}


@pytest.mark.parametrize("command", ["product-build", "implementation-build"])
def test_source_root_equals_spelled_out_inputs(command, specimen, tmp_path, capsys):
    rooted = tmp_path / "rooted"
    spelled = tmp_path / "spelled"
    code_a, report_a = _run(
        [command, "--source-root", str(specimen), "--output-dir", str(rooted)], capsys
    )
    code_b, report_b = _run(
        [command, *_explicit(specimen), "--output-dir", str(spelled)], capsys
    )
    assert code_a == code_b
    assert _without_files(report_a) == _without_files(report_b)
    assert _tree(rooted) and _tree(rooted) == _tree(spelled)


def test_repo_contracts_source_root_equals_spelled_out_inputs(
    specimen, tmp_path, capsys
):
    rooted = tmp_path / "rooted"
    spelled = tmp_path / "spelled"
    code_a, report_a = _run(
        ["repo-contracts", "--source-root", str(specimen), "--output-dir", str(rooted)],
        capsys,
    )
    code_b, report_b = _run(
        ["repo-contracts", *_explicit(specimen), "--output-dir", str(spelled)], capsys
    )
    assert code_a == code_b == 0, report_a
    assert report_a["status"] == report_b["status"] == "emitted"
    assert _tree(rooted) and _tree(rooted) == _tree(spelled)


@pytest.mark.parametrize(
    "command", ["product-build", "implementation-build", "repo-contracts"]
)
def test_an_input_outside_the_source_root_is_refused(
    command, specimen, tmp_path, capsys
):
    outside = tmp_path / "elsewhere" / "repository-spec.yaml"
    outside.parent.mkdir()
    outside.write_bytes((specimen / "repository-spec.yaml").read_bytes())
    code, report = _run(
        [
            command,
            "--source-root",
            str(specimen),
            "--repository-spec",
            str(outside),
            "--output-dir",
            str(tmp_path / "out"),
        ],
        capsys,
    )
    assert code == 2
    assert report["status"] == "refused"
    assert report["typed_failure"] == "l9.semantic-compiler.error/INVALID_SPEC"
    assert report["diagnostics"]["field"] == "--repository-spec"
    assert not (tmp_path / "out" / "implementation-ir.yaml").exists()


def test_implementation_build_selects_the_unique_binding_and_says_so(
    specimen, tmp_path, capsys
):
    code, selected = _run(
        [
            "implementation-build",
            "--source-root",
            str(specimen),
            "--output-dir",
            str(tmp_path / "selected"),
        ],
        capsys,
    )
    assert code == 0, selected
    assert selected["status"] == "realizable"
    binding = selected["target_binding"]
    assert binding == "l9.binding/python-gate-node@1"
    selection = selected["target_binding_selection"]
    assert selection["selection"] == "unique_applicable_catalog_entry"
    assert selection["candidates"] == [binding]
    assert selection["product_kind"] == "node"

    code, explicit = _run(
        [
            "implementation-build",
            "--source-root",
            str(specimen),
            "--target-binding",
            binding,
            "--output-dir",
            str(tmp_path / "explicit"),
        ],
        capsys,
    )
    assert code == 0
    # An explicit binding keeps the pre-existing output shape: no selection evidence.
    assert (
        "target_binding" not in explicit and "target_binding_selection" not in explicit
    )
    assert _tree(tmp_path / "selected") == _tree(tmp_path / "explicit")


def test_implementation_build_still_refuses_an_unknown_explicit_binding(
    specimen, tmp_path, capsys
):
    code, report = _run(
        [
            "implementation-build",
            "--source-root",
            str(specimen),
            "--target-binding",
            "l9.binding/not-a-binding@1",
            "--output-dir",
            str(tmp_path / "out"),
        ],
        capsys,
    )
    assert code == 2
    assert report["status"] == "refused"


def test_product_build_names_the_unrealized_roots(specimen, tmp_path, capsys):
    out = tmp_path / "product"
    code, report = _run(
        ["product-build", "--source-root", str(specimen), "--output-dir", str(out)],
        capsys,
    )
    assert code == 2
    assert report["resolved"] is False
    assert (
        "resolved_manifest_gate:repository_structure_realized" in report["unresolved"]
    )
    failures = report["unresolved_detail"]["repository_structure_realized"]
    declared = yaml.safe_load((specimen / "repository-spec.yaml").read_text())[
        "repository_structure"
    ]
    roots = {
        str(r)
        for group in ("semantic_roots", "implementation_roots", "validation_roots")
        for r in declared.get(group, []) or []
    }
    assert failures, "a failed structure check must name at least one root"
    for failure in failures:
        reason, _, root = failure.partition(":")
        assert reason in {
            "missing_root",
            "root_escapes_repository",
            "not_a_directory",
            "empty_root",
            "placeholder_only_root",
            "unprovenanced_root",
        }
        assert root in roots
    # The detail is report-only: the manifest still records the bare boolean.
    manifest = yaml.safe_load((out / "product-manifest.yaml").read_text())
    assert manifest["resolved_manifest_gate"]["repository_structure_realized"] is False
    assert "unresolved_detail" not in manifest


def test_detail_is_added_only_for_a_failed_structure_check(specimen):
    from types import SimpleNamespace

    from l9_semantic_compiler.cli import _unresolved_detail

    spec = str(specimen / "repository-spec.yaml")
    assert _unresolved_detail(SimpleNamespace(unresolved=()), spec) == {}
    assert (
        _unresolved_detail(
            SimpleNamespace(unresolved=("resolved_manifest_gate:other_check",)), spec
        )
        == {}
    )
    detail = _unresolved_detail(
        SimpleNamespace(
            unresolved=("resolved_manifest_gate:repository_structure_realized",)
        ),
        spec,
    )
    assert set(detail) == {"repository_structure_realized"}
