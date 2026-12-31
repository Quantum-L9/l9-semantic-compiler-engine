"""The emitted dependency package builds, installs and imports (``passes/python_dependency.py``).

The tree is exactly what a birth would hold: the compiler's emitted artifacts plus the product's
residual implementation (``tests/fixtures/synthetic_dependency_package/residual``). The wheel is
built by the declared backend (``setuptools.build_meta``) and installed with pip into a fresh
virtual environment, then imported there by a separate interpreter.

Offline by construction: the synthetic product declares no runtime dependency, the wheel is built
by the setuptools this interpreter already has (the ``dev`` extra) instead of an isolated build
environment that would download one, and pip installs with ``--no-index --no-deps``. So this proves
the emitted metadata and layout, not build isolation.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import venv
import zipfile
from pathlib import Path

import pytest
from test_python_dependency_package import (
    PACKAGE,
    PACKAGING,
    RESIDUAL,
    SURFACE_PATH,
    SURFACES,
    emit,
    product_repository,
)

_BUILD = (
    "import sys; from setuptools import build_meta; "
    "print(build_meta.build_wheel(sys.argv[1]))"
)
_PROBE = f"""
import json, sys
import {PACKAGE}
from {PACKAGE}.core.adapters import FixedClock
from {PACKAGE}.core.service import SyntheticService
print(json.dumps({{
    "file": {PACKAGE}.__file__,
    "all": list({PACKAGE}.__all__),
    "surfaces": [list(s) for s in {PACKAGE}.PUBLIC_PROGRAMMATIC_SURFACES],
    "result": SyntheticService(FixedClock(7)).evaluate(3),
    "modules": sorted(m for m in sys.modules if m.split(".")[0] in {{
        "constellation_node_sdk", "fastapi", "starlette", "uvicorn"}}),
}}))
"""


def _run(command: list[str], cwd: Path) -> str:
    done = subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


@pytest.fixture(scope="module")
def birth_tree(tmp_path_factory) -> Path:
    """The emitted artifacts laid over a copy of the residual implementation."""
    base = tmp_path_factory.mktemp("dependency-package")
    package = emit(product_repository(base / "source"))
    tree = base / "tree"
    shutil.copytree(RESIDUAL, tree)
    for artifact in package.artifacts:
        path = tree / artifact.relative_path
        assert not path.exists(), "a generated path collides with residual source"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(artifact.content)
    # Every residual seam the record names is supplied by the product. That nothing else is needed
    # is proved from the named files alone in tests/test_package_build.py.
    for residual in package.record["residual"]:
        assert (tree / residual["path"]).is_file(), residual
    return tree


@pytest.fixture(scope="module")
def wheel(birth_tree: Path) -> Path:
    import setuptools

    # The declared build requirement is the one this interpreter satisfies (no isolation).
    assert PACKAGING["build_system"]["requires"] == ["setuptools>=75"]
    assert int(setuptools.__version__.split(".")[0]) >= 75
    dist = birth_tree.parent / "dist"
    dist.mkdir()
    name = _run([sys.executable, "-c", _BUILD, str(dist)], birth_tree).split()[-1]
    return dist / name


def test_the_wheel_holds_the_generated_surface_and_the_residual_and_nothing_else(
    wheel: Path, birth_tree: Path
):
    assert wheel.name == "synthetic_dependency-0.1.0-py3-none-any.whl"
    with zipfile.ZipFile(wheel) as archive:
        names = sorted(archive.namelist())
        generated = archive.read(f"{PACKAGE}/__init__.py")
    assert generated == (birth_tree / SURFACE_PATH).read_bytes()
    assert [
        n for n in names if not n.startswith("synthetic_dependency-0.1.0.dist-")
    ] == [
        f"{PACKAGE}/__init__.py",
        f"{PACKAGE}/core/__init__.py",
        f"{PACKAGE}/core/adapters.py",
        f"{PACKAGE}/core/ports.py",
        f"{PACKAGE}/core/service.py",
        f"{PACKAGE}/py.typed",
    ]
    # No console script, no entry point: the consumer owns the process lifecycle.
    assert not [n for n in names if n.endswith("entry_points.txt")]


def test_the_wheel_installs_into_a_fresh_environment_and_imports(
    wheel: Path, tmp_path: Path
):
    environment = tmp_path / "venv"
    venv.EnvBuilder(with_pip=True, clear=True).create(environment)
    python = environment / "bin" / "python"
    _run(
        [
            str(python),
            "-m",
            "pip",
            "install",
            "--no-index",
            "--no-deps",
            "--disable-pip-version-check",
            str(wheel),
        ],
        tmp_path,
    )
    # -I: neither the source tree nor the working directory is importable, only the install.
    probe = json.loads(_run([str(python), "-I", "-c", _PROBE], tmp_path))
    assert Path(probe["file"]).is_relative_to(environment)
    assert probe["all"] == [
        "PUBLIC_PROGRAMMATIC_SURFACE_FIELDS",
        "PUBLIC_PROGRAMMATIC_SURFACES",
    ]
    assert probe["surfaces"] == [
        [s["id"], s["capability_ref"], s["contract_ref"]] for s in SURFACES
    ]
    # The residual implementation runs from the installed package; the consumer composed it.
    assert probe["result"] == {"value": 3, "at": 7}
    assert probe["modules"] == []
