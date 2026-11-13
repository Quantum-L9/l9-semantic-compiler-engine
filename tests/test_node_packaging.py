"""Packaging boundary of the Python Gate Node: INCLUDE_VERIFIED_BOUND_SOURCE (operator decision D-PKG).

Moved out of test_python_node.py, unchanged, so this branch and PR #39 touch disjoint test scopes
(coordinator routing). Helpers are imported from test_python_node.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from test_python_node import (
    _assert_bound_source_included_unchanged,
    _cli,
    _ledger_node,
    _node,
    _node_from,
    _stages,
    _state_with_registration_symbol,
)

from l9_semantic_compiler.engine.errors import (
    RevisionMismatch,
    UnresolvedReference,
    UnsatisfiedPrecondition,
)
from l9_semantic_compiler.passes.packaging import INCLUDE_VERIFIED_BOUND_SOURCE
from l9_semantic_compiler.product import compiler as product_compiler
from l9_semantic_compiler.product.compiler import (
    compile_node,
    verify_node_build,
    write_node_build,
)


def test_cli_node_build_reports_included_bound_sources(tmp_path, capsys):
    args = _state_with_registration_symbol(tmp_path / "state")
    out = tmp_path / "build"
    assert _cli(args, out) == 0
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["included_bound_sources"] == [
        e["path"]
        for e in verify_node_build(out / "node")["packaging"]["included_bound_sources"]
    ]
    assert "src/l9_state/service.py" in report["included_bound_sources"]


# ─────────────────────────────────────────────────────────────────────────────
# Packaging boundary: INCLUDE_VERIFIED_BOUND_SOURCE (operator decision D-PKG, R5 campaign)
# ─────────────────────────────────────────────────────────────────────────────


def test_ledger_node_includes_its_static_import_closure_unchanged(tmp_path):
    args = _ledger_node(tmp_path)
    src = Path(args["repository_path"]).parent / "src" / "ledger"
    (src / "__pycache__").mkdir()
    (src / "__pycache__" / "gate.cpython-313.pyc").write_bytes(b"\0")
    (src / "unused.py").write_text("import pymongo\n")  # never imported: not included
    build = _node(args)
    included = _assert_bound_source_included_unchanged(args, build, "src/ledger/")
    assert included == {
        "src/ledger/__init__.py",
        "src/ledger/gate.py",
        "src/ledger/mongo.py",
        "src/ledger/policy.py",
        "src/ledger/ports.py",
        "src/ledger/service.py",
    }
    assert build.manifest["packaging"]["closure"] == "static_import"
    assert build.manifest["packaging"]["external_modules"] == ["constellation_node_sdk"]
    assert build.receipt["verification_basis"]["included_bound_sources"] == len(
        included
    )
    # Never "pass" without compiled conformance (D-NODE-NOCONF).
    assert build.receipt["verification_basis"]["conformance"] == "not_compiled"
    assert build.manifest["realized"] is False


def test_included_source_byte_drift_fails_verification(tmp_path):
    build = _node(_ledger_node(tmp_path / "ledger"))
    out = tmp_path / "node"
    write_node_build(build, out)
    assert verify_node_build(out)["packaging"]["mode"] == INCLUDE_VERIFIED_BOUND_SOURCE
    service = out / "src/ledger/service.py"
    service.write_bytes(service.read_bytes() + b"# drift\n")
    with pytest.raises(RevisionMismatch):
        verify_node_build(out)


def test_packaging_mode_is_required(tmp_path):
    args = _ledger_node(tmp_path)
    product, implementation = _stages(args)
    with pytest.raises(UnsatisfiedPrecondition):
        compile_node(
            product,
            implementation,
            authority_lock_path=args["authority_lock_path"],
            repository_path=args["repository_path"],
            packaging_mode=None,
        )


def test_state_node_static_import_closure_is_exact(tmp_path):
    args = _state_with_registration_symbol(tmp_path)
    build = _node(args)
    included = _assert_bound_source_included_unchanged(args, build, "src/l9_state/")
    assert included == {
        f"src/l9_state/{name}"
        for name in (
            "__init__.py",
            "adapters/__init__.py",
            "adapters/memory.py",
            "adapters/mongodb.py",
            "adapters/mongodb_contract.py",
            "bindings/__init__.py",
            "bindings/gate.py",
            "catalog.py",
            "cursor.py",
            "digests.py",
            "errors.py",
            "execution.py",
            "internal_models.py",
            "lifecycle.py",
            "models.py",
            "outcomes.py",
            "ports.py",
            "service.py",
        )
    }
    external = build.manifest["packaging"]["external_modules"]
    assert {
        "constellation_node_sdk",
        "fastapi",
        "pydantic",
        "pymongo",
        "rfc8785",
    } <= set(external)
    assert not any(m.startswith("l9_state") for m in external)


def test_state_node_missing_imported_module_is_refused(tmp_path):
    args = _state_with_registration_symbol(tmp_path)
    (Path(args["repository_path"]).parent / "src/l9_state/cursor.py").unlink()
    product, implementation = _stages(args)
    with pytest.raises(UnresolvedReference, match="no source file"):
        _node_from(args, product, implementation)


def test_node_build_never_reports_realized_from_its_own_run(
    tmp_path, capsys, monkeypatch
):
    """`realized` needs an l9-conformance final receipt; a node manifest claim is not one."""
    real = product_compiler.compile_node

    def claiming(*a, **k):
        build = real(*a, **k)
        build.manifest["realized"] = True
        return build

    monkeypatch.setattr("l9_semantic_compiler.cli.compile_node", claiming)
    monkeypatch.setattr("l9_semantic_compiler.cli.write_node_build", lambda *a, **k: [])
    args = _ledger_node(tmp_path / "ledger")
    assert _cli(args, tmp_path / "build") == 0
    assert yaml.safe_load(capsys.readouterr().out)["status"] == "built_unrealized"
