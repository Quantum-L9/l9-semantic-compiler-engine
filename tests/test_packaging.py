"""Packaging boundary primitives (candidate plumbing; packaging mode is an operator decision)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from l9_semantic_compiler.engine.canonical import digest_bytes
from l9_semantic_compiler.engine.errors import (
    InvalidRequest,
    LoweringUnavailable,
    OutputPathForbidden,
    RevisionMismatch,
    UnresolvedReference,
    UnsatisfiedPrecondition,
)
from l9_semantic_compiler.passes.packaging import (
    DEPEND_ON_PRODUCT_WHEEL,
    INCLUDE_VERIFIED_BOUND_SOURCE,
    bound_import_closure,
    bound_source_artifacts,
    collect_bound_sources,
    included_manifest_entries,
    require_packaging_mode,
    verify_included_sources,
)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    pkg = tmp_path / "src" / "ledger"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_bytes(b"")
    (pkg / "service.py").write_bytes(b"class Ledger:\n    pass\n")
    return tmp_path


def test_mode_has_no_default():
    for mode in (None, "", "include"):
        with pytest.raises(UnsatisfiedPrecondition):
            require_packaging_mode(mode)
    assert (
        require_packaging_mode(INCLUDE_VERIFIED_BOUND_SOURCE)
        == INCLUDE_VERIFIED_BOUND_SOURCE
    )
    with pytest.raises(LoweringUnavailable):
        require_packaging_mode(DEPEND_ON_PRODUCT_WHEEL)


def test_included_bytes_are_unchanged_and_digested(repo, tmp_path):
    paths = ["src/ledger/service.py", "src/ledger/__init__.py"]
    included = collect_bound_sources(
        repo, paths, generated_paths=["src/ledger_node/__init__.py"]
    )
    assert [s.path for s in included] == sorted(paths)
    assert included[1].content == (repo / "src/ledger/service.py").read_bytes()
    out = tmp_path / "out"
    for spec in bound_source_artifacts(included, "b"):
        target = out / spec.relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(spec.content)
    entries = included_manifest_entries(included)
    verify_included_sources(out, entries)
    (out / "src/ledger/service.py").write_bytes(b"class Ledger:\n    x = 1\n")
    with pytest.raises(RevisionMismatch):
        verify_included_sources(out, entries)


def test_expected_digest_drift_is_refused(repo):
    with pytest.raises(RevisionMismatch):
        collect_bound_sources(
            repo,
            ["src/ledger/service.py"],
            generated_paths=[],
            expected_digests={"src/ledger/service.py": digest_bytes(b"other")},
        )


@pytest.mark.parametrize(
    "generated", ["src/ledger/service.py", "src/ledger", "src/ledger/service.py/x"]
)
def test_generated_included_collision_is_refused(repo, generated):
    with pytest.raises(InvalidRequest):
        collect_bound_sources(
            repo, ["src/ledger/service.py"], generated_paths=[generated]
        )


@pytest.mark.parametrize(
    "path", ["/etc/passwd", "../x.py", "src/./ledger/service.py", "src\\a.py", ""]
)
def test_non_relative_paths_are_refused(repo, path):
    with pytest.raises(OutputPathForbidden):
        collect_bound_sources(repo, [path], generated_paths=[])


def test_missing_and_symlinked_sources_are_refused(repo, tmp_path):
    with pytest.raises(UnresolvedReference):
        collect_bound_sources(repo, ["src/ledger/absent.py"], generated_paths=[])
    outside = tmp_path.parent / f"{tmp_path.name}-outside.py"
    outside.write_bytes(b"x = 1\n")
    os.symlink(outside, repo / "src/ledger/link.py")
    with pytest.raises(UnresolvedReference):
        collect_bound_sources(repo, ["src/ledger/link.py"], generated_paths=[])


def _tree(root: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


def test_import_closure_follows_static_imports_only(tmp_path):
    _tree(
        tmp_path,
        {
            "src/app/__init__.py": "from .version import VERSION\n",
            "src/app/version.py": "VERSION = 1\n",
            "src/app/service.py": (
                "import json\nimport yaml\nfrom app.ports import Port\n"
                "from . import util\nfrom .sub.deep import thing\n"
                "import importlib\nimportlib.import_module('app.lazy')\n"
            ),
            "src/app/ports.py": "from typing import Protocol\nclass Port(Protocol): ...\n",
            "src/app/util.py": "",
            "src/app/sub/__init__.py": "",
            "src/app/sub/deep.py": "thing = 1\n",
            "src/app/lazy.py": "",
            "src/app/unused.py": "import pymongo\n",
            "src/other/__init__.py": "",
        },
    )
    closure = bound_import_closure(
        tmp_path, ["src/app/service.py::Service"], implementation_roots=["src/"]
    )
    assert closure.files == (
        "src/app/__init__.py",
        "src/app/lazy.py",
        "src/app/ports.py",
        "src/app/service.py",
        "src/app/sub/__init__.py",
        "src/app/sub/deep.py",
        "src/app/util.py",
        "src/app/version.py",
    )
    assert closure.external_modules == ("importlib", "json", "typing", "yaml")


@pytest.mark.parametrize(
    "source, message",
    [
        ("import importlib\nimportlib.import_module(name)\n", "dynamic import"),
        (
            "from importlib import import_module\nimport_module(f'app.{x}')\n",
            "dynamic import",
        ),
        ("__import__(name)\n", "dynamic import"),
        (
            "import importlib\nimportlib.import_module('.plugin', package=__package__)\n",
            "relative name",
        ),
        ("import importlib\nimportlib.import_module('.plugin')\n", "relative name"),
        ("__import__('app.x', level=1)\n", "relative name"),
        ("__import__('app.x', None, None, (), 1)\n", "relative name"),
        (
            "from importlib import import_module\nimport_module('app.x', 'pkg')\n",
            "relative name",
        ),
        ("from ... import x\n", "escapes"),
        ("import app.absent\n", "no source file"),
        ("from app.absent import x\n", "no source file"),
    ],
)
def test_import_closure_refusals(tmp_path, source, message):
    _tree(tmp_path, {"src/app/__init__.py": "", "src/app/service.py": source})
    with pytest.raises(UnresolvedReference, match=message):
        bound_import_closure(
            tmp_path, ["src/app/service.py::S"], implementation_roots=["src/"]
        )


def test_import_closure_root_refusals(tmp_path):
    _tree(
        tmp_path, {"src/app/__init__.py": "", "src/app/service.py": "", "lib/x.py": ""}
    )
    with pytest.raises(UnresolvedReference):  # outside every implementation root
        bound_import_closure(tmp_path, ["lib/x.py::y"], implementation_roots=["src/"])
    with pytest.raises(UnresolvedReference):  # ambiguous root
        bound_import_closure(
            tmp_path, ["src/app/service.py::S"], implementation_roots=["src", "src/app"]
        )
    with pytest.raises(UnresolvedReference):  # bound file missing
        bound_import_closure(
            tmp_path, ["src/app/absent.py::S"], implementation_roots=["src/"]
        )


_HARNESS_TREE = {
    "src/app/__init__.py": "",
    "src/app/service.py": "",
    "src/app/retention.py": "from .util import x\n",
    "src/app/util.py": "x = 1\n",
    "src/app_harness/__init__.py": "",
    "src/app_harness/controls.py": "import yaml\nfrom app.retention import x\n",
    "src/app_harness/driver.py": "from .controls import x\n\ndef create_driver():\n    return x\n",
}


def test_harness_seed_closure_carries_product_modules_only(tmp_path):
    _tree(tmp_path, _HARNESS_TREE)
    closure = bound_import_closure(
        tmp_path,
        ["src/app/service.py::S"],
        implementation_roots=["src/"],
        excluded_roots=(("src", "app_harness"),),
        harness_seeds=["src/app_harness/driver.py"],
    )
    # retention.py is reached only through the harness, util.py only through retention.py.
    assert closure.files == (
        "src/app/__init__.py",
        "src/app/retention.py",
        "src/app/service.py",
        "src/app/util.py",
    )
    assert "yaml" not in closure.external_modules  # harness-only dependency


def test_harness_seed_refusals(tmp_path):
    _tree(
        tmp_path, {**_HARNESS_TREE, "src/app/retention.py": "from .absent import y\n"}
    )
    with pytest.raises(UnresolvedReference) as exc:  # product module without source
        bound_import_closure(
            tmp_path,
            ["src/app/service.py::S"],
            implementation_roots=["src/"],
            excluded_roots=(("src", "app_harness"),),
            harness_seeds=["src/app_harness/driver.py"],
        )
    assert exc.value.diagnostics == {
        "module": "app.absent",
        "importer": "app.retention",
    }
    with pytest.raises(UnresolvedReference, match="not under a declared"):
        bound_import_closure(
            tmp_path,
            ["src/app/service.py::S"],
            implementation_roots=["src/"],
            excluded_roots=(("src", "app_harness"),),
            harness_seeds=["src/app/util.py"],
        )
