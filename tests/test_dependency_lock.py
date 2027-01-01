"""uv.lock is the only source of this package's runtime and test dependencies.

``make setup`` installs them with ``uv sync --locked`` (Repo.mk ``repo-setup``), so an upstream
release cannot change what the gates run against. Core-owned tools are deliberately not locked
here: their versions are Quantum-L9/l9-ci-core's, mirrored in requirements-ci.txt
(docs/DEPENDENCY-LOCK.md). These checks need no network. They fail when

* a dependency in pyproject.toml is not what uv.lock was resolved from;
* a Core-owned tool, or anything requirements-ci.txt pins, is in uv.lock;
* a locked package has no wheel or no hash (an install could build from source, or skip
  verification);
* requirements.txt, the hashed export of the lock, disagrees with it;
* the rpds-py bound is missing, or requirements-ci.txt pins a locked package again;
* ``repo-setup`` stops installing from the lock.
"""

from __future__ import annotations

import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import Version

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "l9-semantic-compiler"
# The pip and uv names of l9-ci-core .github/actions/install-consumer-ci/core-owned-tools.json.
CORE_OWNED = {
    "bandit",
    "mypy",
    "pip",
    "pip-audit",
    "pre-commit",
    "pytest",
    "pytest-xdist",
    "ruff",
    "semgrep",
    "uv",
}
RPDS_BOUND = "<2026.12.2"
_PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==(\S+)")


def _pyproject() -> dict[str, Any]:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def _lock() -> dict[str, Any]:
    return tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))


def _packages() -> dict[str, dict[str, Any]]:
    return {canonicalize_name(p["name"]): p for p in _lock()["package"]}


def _ci_pins() -> dict[str, str]:
    text = (ROOT / "requirements-ci.txt").read_text(encoding="utf-8")
    return {
        canonicalize_name(m.group(1)): m.group(2)
        for line in text.splitlines()
        if (m := _PIN.match(line))
    }


def _clauses(specifier: str) -> list[str]:
    return sorted(clause.strip() for clause in specifier.split(",") if clause.strip())


def _setup_recipe() -> str:
    lines = (ROOT / "Repo.mk").read_text(encoding="utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("repo-setup:"))
    recipe = []
    for line in lines[start + 1 :]:
        if not line.startswith("\t"):
            break
        recipe.append(line)
    return "\n".join(recipe)


def test_lock_is_current_for_pyproject() -> None:
    # uv is installed by `make setup` from requirements-ci.txt. --offline: a current lock is
    # proven from the lock and pyproject.toml alone.
    result = subprocess.run(
        [sys.executable, "-m", "uv", "lock", "--check", "--offline"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, (
        "uv.lock is stale (or uv is not installed: run `make setup`); run `uv lock` "
        f"and commit uv.lock:\n{result.stderr}"
    )


def test_lock_records_the_declared_requirements() -> None:
    project = _pyproject()["project"]
    declared = [(spec, "") for spec in project["dependencies"]]
    declared += [
        (spec, f"extra == '{extra}'")
        for extra, specs in project["optional-dependencies"].items()
        for spec in specs
    ]
    want = sorted(
        (
            canonicalize_name(Requirement(spec).name),
            _clauses(str(Requirement(spec).specifier)),
            marker,
        )
        for spec, marker in declared
    )
    root = _packages()[PROJECT]
    have = sorted(
        (
            canonicalize_name(entry["name"]),
            _clauses(entry.get("specifier", "")),
            entry.get("marker", ""),
        )
        for entry in root["metadata"]["requires-dist"]
    )
    assert want == have, "uv.lock is stale: run `uv lock` after editing pyproject.toml"
    assert sorted(project["optional-dependencies"]) == sorted(
        root["metadata"]["provides-extras"]
    )
    assert root["version"] == project["version"], (
        "uv.lock records another package version: run `uv lock` after a version restamp"
    )
    assert SpecifierSet(_lock()["requires-python"]) == SpecifierSet(
        project["requires-python"]
    )


def test_no_core_owned_tool_is_locked() -> None:
    uv = _pyproject()["tool"]["uv"]
    excluded = {canonicalize_name(name) for name in uv["exclude-dependencies"]}
    assert excluded >= CORE_OWNED, sorted(CORE_OWNED - excluded)
    assert set(_lock()["manifest"]["excludes"]) == excluded
    locked = set(_packages())
    assert not locked & excluded, sorted(locked & excluded)
    # requirements-ci.txt and uv.lock never pin the same package: one owner per version.
    pins = _ci_pins()
    assert {"ruff", "mypy", "pytest", "pytest-xdist", "uv"} <= set(pins), sorted(pins)
    assert not locked & set(pins), sorted(locked & set(pins))


def test_every_locked_package_installs_from_a_hashed_wheel() -> None:
    registry = [p for p in _lock()["package"] if "registry" in p.get("source", {})]
    assert registry, "uv.lock lists no registry packages"
    assert len(registry) == len(_lock()["package"]) - 1, (
        "only this package itself may come from outside the registry"
    )
    no_wheel = sorted(p["name"] for p in registry if not p.get("wheels"))
    assert not no_wheel, f"would build from source (no wheel locked): {no_wheel}"
    unhashed = sorted(
        p["name"]
        for p in registry
        for dist in [*p["wheels"], *([p["sdist"]] if "sdist" in p else [])]
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", dist.get("hash", ""))
    )
    assert not unhashed, f"unhashed distributions in uv.lock: {unhashed}"


def test_rpds_py_is_held_below_the_release_mypy_refuses() -> None:
    constraints = _pyproject()["tool"]["uv"]["constraint-dependencies"]
    assert f"rpds-py{RPDS_BOUND}" in constraints, constraints
    assert {"name": "rpds-py", "specifier": RPDS_BOUND} in _lock()["manifest"][
        "constraints"
    ]
    assert Version(_packages()["rpds-py"]["version"]) in SpecifierSet(RPDS_BOUND)
    assert "rpds-py" not in _ci_pins(), "the hold lives in pyproject.toml and uv.lock"


def test_requirements_txt_is_the_export_of_the_lock() -> None:
    text = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    exported: dict[str, tuple[str, set[str]]] = {}
    name = ""
    for line in text.splitlines():
        if match := _PIN.match(line):
            name = canonicalize_name(match.group(1))
            exported[name] = (match.group(2), set())
        elif "--hash=" in line:
            exported[name][1].add(line.split("--hash=", 1)[1].rstrip(" \\"))
    packages = _packages()
    # Runtime and the solver extra; neither the dev extra nor a dependency group is exported.
    root = packages[PROJECT]
    pending = [
        *root["dependencies"],
        *root["optional-dependencies"]["solver"],
    ]
    reached: set[str] = set()
    while pending:
        edge = canonicalize_name(pending.pop()["name"])
        if edge not in reached:
            reached.add(edge)
            pending += packages[edge].get("dependencies", [])
    assert set(exported) == reached, sorted(exported)
    for name, (version, hashes) in exported.items():
        package = packages[name]
        locked = {dist["hash"] for dist in package["wheels"]}
        if "sdist" in package:
            locked.add(package["sdist"]["hash"])
        assert version == package["version"], (
            f"requirements.txt pins {name}=={version}, uv.lock {package['version']}: "
            "export it again (docs/DEPENDENCY-LOCK.md)"
        )
        assert hashes == locked, f"requirements.txt hashes of {name} are not uv.lock's"


def test_setup_installs_from_the_lock() -> None:
    recipe = _setup_recipe()
    assert "-m uv sync --locked " in recipe
    assert "--no-build" in recipe and "--no-install-project" in recipe
    assert "--extra dev" in recipe and "--extra solver" in recipe
    # The package itself is installed without resolving anything.
    assert "--no-deps --editable ." in recipe
    assert ".[" not in recipe, "an extra installed by pip resolves open ranges"
    # Without --no-config, uv pip applies exclude-dependencies and installs no tool.
    assert (
        "uv pip install --no-config" in recipe
        and "--only-binary :all: -r requirements-ci.txt" in recipe
    )
