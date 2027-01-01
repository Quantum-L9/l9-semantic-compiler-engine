"""A compiler whose own package cannot be read says so before it writes anything (docs/adr/0045).

It is a copy of this one with a link that leads nowhere, run by its own interpreter.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
import synthetic_behavior_node as sbn
import yaml
from test_compiler_source import _by, _copy

from l9_semantic_compiler.engine.errors import UnsatisfiedPrecondition
from l9_semantic_compiler.engine.source_identity import PACKAGE_ROOT, digest_of_source

LINK = "schemas-gone.yaml"


@pytest.fixture(scope="module")
def damaged(tmp_path_factory) -> Path:
    package = _copy(tmp_path_factory.mktemp("damaged"))
    (package / LINK).symlink_to(package / "nowhere.yaml")
    return package.parent


# Written out, so that leaving one out of the list in cli.py fails here.
COMMANDS = (
    "product-build",
    "implementation-build",
    "node-build",
    "package-build",
    "birth-closure",
)


@pytest.mark.parametrize("command", COMMANDS)
def test_a_command_refuses_by_name_and_touches_nothing(damaged, tmp_path, command):
    root = tmp_path / "p"
    sbn.write_product(root, "orders")
    (tmp_path / "out").mkdir()
    (tmp_path / "out/product-manifest.yaml").write_text("an earlier run")
    given = [] if command == "product-build" else ["--source-root", root]
    code, said = _by(damaged, command, *given, "--output-dir", tmp_path / "out")
    report = yaml.safe_load(said)
    assert (code, report["status"]) == (2, "refused")
    assert report["typed_failure"].endswith("/UNSATISFIED_PRECONDITION")
    assert report["diagnostics"]["file"].endswith(f"{PACKAGE_ROOT.name}/{LINK}")
    (left,) = (tmp_path / "out").iterdir()
    assert left.read_text() == "an earlier run"


def test_the_version_option_says_it_without_a_traceback(damaged):
    done = subprocess.run(
        [sys.executable, "-m", "l9_semantic_compiler", "--version"],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "PYTHONPATH": str(damaged)},
    )
    assert done.returncode == 2 and not done.stdout
    assert LINK in done.stderr and "Traceback" not in done.stderr


def test_a_folder_that_cannot_be_listed_is_no_folder_without_files(
    tmp_path, monkeypatch
):
    package = _copy(tmp_path)
    plain = os.scandir

    def scandir(path: str) -> object:
        if str(path).endswith("/engine"):
            raise PermissionError(13, "denied", str(path))
        return plain(path)

    monkeypatch.setattr(os, "scandir", scandir)
    with pytest.raises(UnsatisfiedPrecondition) as refused:
        digest_of_source(package)
    assert refused.value.diagnostics["file"].endswith("/engine")
