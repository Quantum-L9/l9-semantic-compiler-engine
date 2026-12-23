"""A born dependency repository runs its own phases (docs/adr/0014).

The emitted package build and birth package are laid over the product source, Core stamps its own
files as the factory does (``tools.l9_repo stamp``), and ``make setup``, ``validate``, ``check`` and
``test`` run through the emitted ``Repo.mk`` in a fresh virtual environment.

Prerequisites, declared as the State acceptance declares its own:

* ``L9_CI_CORE_SOURCE`` -- an l9-ci-core checkout; its ``stamp`` provides the Makefile, the tool
  configuration and ``requirements-ci.txt``;
* network access to a Python package index, for the ``setup`` phase.

Without the checkout the test skips and names the variable; ``L9_CI_CORE_REQUIRED=1`` makes that a
failure. No Core file is imitated here.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path

import pytest
import synthetic_dependency_product as sdp
from test_dependency_closure import _build
from test_product import _canonical_authority_store

from l9_semantic_compiler.cli import main

# Nothing else in the environment requires this distribution, so only the dev extra brings it.
DEV_ONLY = "tomli-w"
_TEST = '''"""Product-owned test of the synthetic tally package."""

import tomli_w

from synthetic_tally.api import tally


def test_tally_sums() -> None:
    assert tally({"entries": [1, 2]})["total"] == 3
    assert tomli_w.dumps({"total": 3}) == "total = 3\\n"
'''


@pytest.fixture(scope="module")
def core() -> Path:
    declared = os.environ.get("L9_CI_CORE_SOURCE")
    if not declared or not (Path(declared) / "tools/l9_repo/stamp.py").is_file():
        reason = "l9-ci-core checkout not provided: set L9_CI_CORE_SOURCE"
        if os.environ.get("L9_CI_CORE_REQUIRED") == "1":
            pytest.fail(reason)
        pytest.skip(reason)
    return Path(str(declared)).resolve()


def _env() -> dict[str, str]:
    # The test process's own interpreter environment must not reach the born repository.
    return {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}


def _run(argv: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        argv, cwd=cwd, env=_env(), capture_output=True, text=True, check=False
    )


def assert_phases_pass(born: Path, core: Path, environment: Path) -> None:
    """Stamp *born* as the factory does and run its four phases in a fresh *environment*."""
    # Core owns the execution contract: its stamp writes it from nothing, for the emitted leaves.
    contract = born / ".l9/repo-workflow.json"
    assert not contract.exists()
    stamped = _run(
        [
            sys.executable,
            "-m",
            "tools.l9_repo",
            "--workspace",
            str(born),
            "--profile",
            "python",
            "stamp",
        ],
        core,
    )
    assert stamped.returncode == 0, stamped.stdout + stamped.stderr
    assert json.loads(contract.read_text())["facade"] == "make-v1"
    venv.EnvBuilder(with_pip=True).create(environment)
    python = environment / "bin/python"
    failed = {}
    for phase in ("setup", "validate", "check", "test"):
        done = _run(["make", phase, f"PYTHON={python}"], born)
        if done.returncode != 0:
            failed[phase] = (done.stdout + done.stderr)[-3000:]
    assert not failed, "\n".join(f"{k}: {v}" for k, v in failed.items())


def test_every_phase_of_a_born_dependency_passes_from_its_emitted_repo_mk(
    tmp_path, core, capsys
):
    def source(root: Path) -> None:
        (root / "tests/test_tally.py").write_text(_TEST)

    def repository(document):
        document["packaging"]["optional_dependencies"] = {
            "dev": ["pytest>=8", DEV_ONLY]
        }

    store = _canonical_authority_store(tmp_path / "authority")
    product = sdp.write_product(tmp_path, store, source=source, repository=repository)
    out = tmp_path / "out"
    assert main(_build(product, store, out, "--source-revision", product.commit)) == 0

    born = tmp_path / "born"
    shutil.copytree(product.root, born)
    shutil.copytree(
        out / "conformance/package",
        born,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("evidence"),
    )
    shutil.copytree(out / "birth-package", born, dirs_exist_ok=True)
    assert_phases_pass(born, core, tmp_path / "venv")
