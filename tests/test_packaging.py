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
    bound_package_closure,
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


def test_package_closure_keeps_namespace_and_honors_exclusions(repo):
    pkg = repo / "src" / "ledger"
    (pkg / "sub").mkdir()
    (pkg / "sub" / "__init__.py").write_bytes(b"")
    (pkg / "build_state").mkdir()
    (pkg / "build_state" / "x.json").write_bytes(b"{}")
    (pkg / "__pycache__").mkdir()
    (pkg / "__pycache__" / "service.cpython-313.pyc").write_bytes(b"\0")
    (repo / "src" / "solo.py").write_bytes(b"x = 1\n")
    (repo / "src" / "other").mkdir()
    (repo / "src" / "other" / "__init__.py").write_bytes(b"")
    files = bound_package_closure(
        repo,
        ["src/ledger/service.py::Ledger", "src/solo.py::x"],
        implementation_roots=["src/"],
        excluded=["build_state/"],
    )
    assert files == (
        "src/ledger/__init__.py",
        "src/ledger/service.py",
        "src/ledger/sub/__init__.py",
        "src/solo.py",
    )


def test_package_closure_refusals(repo):
    with pytest.raises(UnresolvedReference):  # outside every implementation root
        bound_package_closure(repo, ["lib/x.py::y"], implementation_roots=["src/"])
    with pytest.raises(UnresolvedReference):  # ambiguous root
        bound_package_closure(
            repo,
            ["src/ledger/service.py::L"],
            implementation_roots=["src", "src/ledger"],
        )
    (repo / "src" / "nopkg").mkdir()
    (repo / "src" / "nopkg" / "m.py").write_bytes(b"")
    with pytest.raises(UnresolvedReference):  # not an importable package
        bound_package_closure(
            repo, ["src/nopkg/m.py::m"], implementation_roots=["src/"]
        )
