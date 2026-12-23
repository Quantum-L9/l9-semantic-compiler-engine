"""A missing declaration input is a typed refusal, never a traceback.

``birth-closure`` and ``node-build`` read the inputs in ``cli.NODE_INPUT_FILES``. When a required one is
absent under ``--source-root`` the command must refuse deterministically: exit 2, ``status: refused``,
``UNSATISFIED_PRECONDITION``, naming every missing input. Before the fix the authority lock was read
outside the typed-refusal path and the process died with ``FileNotFoundError`` (exit 1).

``contracts/compiler-core.yaml`` is not required here: the compiler consumes it only when the
RepositorySpec declares a ``compiler_core_contract_catalog`` source surface.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.product.birth_closure import (
    CONFORMANCE_DIR,
    REQUIREMENTS_FILE,
)
from l9_semantic_compiler.product.compiler import (
    _IMPLEMENTATION_IR_FILE,
    _IMPLEMENTATION_RECEIPT_FILE,
    _NODE_MANIFEST_FILE,
    _NODE_RECEIPT_FILE,
)

REQUIRED = {
    "topology": "product-topology.yaml",
    "repository_spec": "repository-spec.yaml",
    "workflow_spec": "workflow-spec.yaml",
    "authority_lock": "semantics.lock.yaml",
}
REVISION = "0" * 40


def _cli(*argv: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "l9_semantic_compiler", *argv],
        capture_output=True,
        text=True,
        check=False,
        env={"PYTHONPATH": str(Path("src").resolve()), "PATH": "/usr/bin:/bin"},
    )


def _run(command: str, root: Path, out: Path) -> subprocess.CompletedProcess:
    argv = [command, "--output-dir", str(out), "--source-root", str(root)]
    if command == "birth-closure":
        argv += ["--source-revision", REVISION]
    return _cli(*argv)


def _assert_refused(result: subprocess.CompletedProcess, missing: list[str]) -> None:
    assert "Traceback" not in result.stderr, result.stderr
    assert result.returncode == 2, result.stdout + result.stderr
    report = yaml.safe_load(result.stdout)
    assert report["status"] == "refused"
    assert report["typed_failure"].endswith("UNSATISFIED_PRECONDITION")
    assert sorted(report["diagnostics"]["missing"]) == sorted(missing)


@pytest.mark.parametrize("command", ["birth-closure", "node-build"])
def test_empty_source_root_refuses_naming_every_required_input(tmp_path, command):
    root = tmp_path / "product"
    root.mkdir()
    result = _run(command, root, tmp_path / "out")
    _assert_refused(result, list(REQUIRED.values()))


@pytest.mark.parametrize("command", ["birth-closure", "node-build"])
@pytest.mark.parametrize("absent", sorted(REQUIRED))
def test_each_missing_required_input_is_named(tmp_path, command, absent):
    root = tmp_path / "product"
    root.mkdir()
    for name, filename in REQUIRED.items():
        if name != absent:
            (root / filename).write_text("{}\n")
    result = _run(command, root, tmp_path / "out")
    _assert_refused(result, [REQUIRED[absent]])


def test_birth_closure_refusal_clears_a_previous_successful_closure(tmp_path):
    """A missing input on a rerun must not leave the earlier run's closure beside the refusal."""
    from test_birth_closure import BINDING, _state  # the suite's State product fixture

    good = _state(tmp_path / "good")
    out = tmp_path / "out"
    argv = [
        "birth-closure",
        "--output-dir",
        str(out),
        "--topology",
        str(good["topology_path"]),
        "--repository-spec",
        str(good["repository_path"]),
        "--workflow-spec",
        str(good["workflow_path"]),
        "--authority-lock",
        str(good["authority_lock_path"]),
        "--target-binding",
        BINDING,
        "--source-revision",
        REVISION,
    ]
    ok = _cli(*argv)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert (out / CONFORMANCE_DIR / "closure.json").is_file()
    assert (out / REQUIREMENTS_FILE).is_file()
    Path(good["topology_path"]).unlink()
    refused = _cli(*argv)
    _assert_refused(refused, [str(good["topology_path"])])
    assert not (out / CONFORMANCE_DIR).exists()
    assert not (out / REQUIREMENTS_FILE).exists()


@pytest.mark.parametrize("escaping", [False, True])
def test_node_build_refusal_clears_previous_build_evidence(tmp_path, escaping):
    """Every evidence file node-build clears on a refusal is gone after a missing-input refusal."""
    root = tmp_path / "product"
    root.mkdir()
    out = tmp_path / "out"
    stale = [
        out / "implementation" / _IMPLEMENTATION_IR_FILE,
        out / "implementation" / _IMPLEMENTATION_RECEIPT_FILE,
        out / "node" / _NODE_MANIFEST_FILE,
        out / "node" / _NODE_RECEIPT_FILE,
        out / REQUIREMENTS_FILE,
        out / CONFORMANCE_DIR / "closure.json",
    ]
    for path in stale:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("stale\n")
    if escaping:
        # Refused while the inputs are resolved, before any of them is looked for.
        result = _cli(
            *("node-build", "--output-dir", str(out), "--source-root", str(root)),
            *("--workflow-spec", "../workflow-spec.yaml"),
        )
        assert result.returncode == 2 and "escapes --source-root" in result.stdout
    else:
        result = _run("node-build", root, out)
        _assert_refused(result, list(REQUIRED.values()))
    assert [p for p in stale if p.exists()] == []
