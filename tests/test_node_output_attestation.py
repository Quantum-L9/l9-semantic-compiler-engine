"""F-NB-1 (coordinator ruling (a)+(c)): node-build never writes into, and verification never
attests, a node directory that holds anything outside the artifact plan. Nothing is deleted."""

from __future__ import annotations

import copy
import os
from pathlib import Path

import pytest
from test_node_distribution import STATE_PACKAGING, _state_node
from test_python_node import (
    _ledger_gate,
    _ledger_node,
    _node,
    _state_with_registration_symbol,
)

from l9_semantic_compiler.engine.errors import OutputPathForbidden, RevisionMismatch
from l9_semantic_compiler.passes.node_distribution import PYPROJECT_FILE
from l9_semantic_compiler.product.compiler import verify_node_build, write_node_build


def _refused_write(build, out) -> list[str]:
    with pytest.raises(OutputPathForbidden) as exc:
        write_node_build(build, out)
    return exc.value.diagnostics["stray"]


def _refused_verify(out) -> list[str]:
    with pytest.raises(RevisionMismatch) as exc:
        verify_node_build(out)
    return exc.value.diagnostics["stray"]


def test_stale_pyproject_after_packaging_removal_is_refused_and_not_attested(tmp_path):
    out = tmp_path / "node"
    write_node_build(_state_node(tmp_path / "declared"), out)
    assert (out / PYPROJECT_FILE).is_file()
    undeclared = _node(_state_with_registration_symbol(tmp_path / "undeclared"))
    before = {p: p.read_bytes() for p in out.rglob("*") if p.is_file()}
    # Repo.mk's repo-setup leaf installs the declared distribution, so it goes stale with it.
    assert _refused_write(undeclared, out) == ["Repo.mk", PYPROJECT_FILE]
    # The refusal wrote nothing and deleted nothing.
    assert {p: p.read_bytes() for p in out.rglob("*") if p.is_file()} == before

    fresh = tmp_path / "fresh"
    write_node_build(undeclared, fresh)
    (fresh / PYPROJECT_FILE).write_bytes((out / PYPROJECT_FILE).read_bytes())
    assert _refused_verify(fresh) == [PYPROJECT_FILE]


def _ledger_with_extra_module(tmp_path):
    args = _ledger_node(
        tmp_path, gate=_ledger_gate(extra_lines="    import ledger.extra\n")
    )
    (Path(args["repository_path"]).parent / "src" / "ledger" / "extra.py").write_text(
        "VALUE = 1\n"
    )
    return args


def test_module_dropped_from_the_closure_is_refused_and_not_attested(tmp_path):
    out = tmp_path / "node"
    with_extra = _node(_ledger_with_extra_module(tmp_path / "with"))
    assert "src/ledger/extra.py" in {
        e["path"] for e in with_extra.manifest["packaging"]["included_bound_sources"]
    }
    write_node_build(with_extra, out)
    without = _node(_ledger_node(tmp_path / "without"))
    assert _refused_write(without, out) == ["src/ledger/extra.py"]

    fresh = tmp_path / "fresh"
    write_node_build(without, fresh)
    (fresh / "src" / "ledger" / "extra.py").write_text("VALUE = 1\n")
    assert _refused_verify(fresh) == ["src/ledger/extra.py"]


def test_symlinks_are_strays_even_at_a_planned_path(tmp_path):
    build = _node(_ledger_node(tmp_path / "ledger"))
    out = tmp_path / "node"
    write_node_build(build, out)
    assert verify_node_build(out)
    generated = build.manifest["generated"][0]["path"]
    target = out / generated
    copy_path = tmp_path / "copy.py"
    copy_path.write_bytes(target.read_bytes())
    target.unlink()
    os.symlink(copy_path, target)
    # Same bytes through the link: the per-file digest would pass; the directory attestation does not.
    assert _refused_verify(out) == [generated]
    assert _refused_write(build, out) == [generated]


def test_an_unplanned_directory_is_a_stray(tmp_path):
    build = _node(_ledger_node(tmp_path / "ledger"))
    out = tmp_path / "node"
    write_node_build(build, out)
    (out / "build" / "lib").mkdir(parents=True)
    assert _refused_verify(out) == ["build"]
    assert _refused_write(build, out) == ["build"]


def test_rebuilding_the_same_plan_into_its_own_output_is_allowed(tmp_path):
    build = _state_node(tmp_path / "state", copy.deepcopy(STATE_PACKAGING))
    out = tmp_path / "node"
    write_node_build(build, out)
    assert write_node_build(build, out) == []
    assert verify_node_build(out)["distribution"]["pyproject"]["path"] == PYPROJECT_FILE
