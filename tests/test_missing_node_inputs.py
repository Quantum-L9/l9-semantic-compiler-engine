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
