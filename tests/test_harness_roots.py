"""Conformance harness roots (operator decision): conformance-only source never enters the node.

Rules (a)-(d) each have a falsifying test; the absent-field rule is the coordinator's ruling B1.
Against implementation_roots, (a) follows operator ruling Q1 (nesting allowed): a harness root may
sit inside an implementation root but never equal or contain one.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from test_implementation import _rewrite_topology
from test_python_node import _node, _state_with_registration_symbol

from l9_semantic_compiler.engine.errors import (
    InvalidSpec,
    OutputPathForbidden,
    RevisionMismatch,
    UnresolvedReference,
)
from l9_semantic_compiler.passes.harness_roots import (
    check_implementation_refs,
    declared_harness_roots,
)
from l9_semantic_compiler.product.compiler import verify_node_build, write_node_build

HARNESS = "src/l9_state_conformance_harness/"
GATE = "src/l9_state/bindings/gate.py"


def _repository(args) -> Path:
    return Path(args["repository_path"])


def _with_structure(args, **fields):
    path = _repository(args)
    repository = yaml.safe_load(path.read_text())
    repository["repository_structure"].update(fields)
    path.write_text(yaml.safe_dump(repository, sort_keys=False))
    return args


def _with_harness_package(args):
    package = _repository(args).parent / HARNESS
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("")
    (package / "controls.py").write_text(
        "from l9_state.service import StateService\n\n\nclass FixtureClock:\n    pass\n"
    )
    return args


def _state_with_harness(tmp_path, roots=(HARNESS,)):
    args = _with_harness_package(_state_with_registration_symbol(tmp_path))
    return _with_structure(args, conformance_harness_roots=list(roots))


def test_declared_harness_is_excluded_and_recorded(tmp_path):
    build = _node(_state_with_harness(tmp_path / "state"))
    assert build.manifest["packaging"]["excluded_harness_roots"] == [HARNESS]
    assert not any(a.relative_path.startswith(HARNESS) for a in build.plan.artifacts)
    out = tmp_path / "node"
    write_node_build(build, out)
    assert verify_node_build(out)["packaging"]["excluded_harness_roots"] == [HARNESS]


# ── field shape ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "value",
    [
        [],
        "src/h/",
        ["/abs/"],
        ["../h/"],
        ["src/./h/"],
        ["src\\h"],
        [""],
        ["src/h/", "src/h/inner/"],
    ],
)
def test_malformed_or_self_overlapping_roots_are_refused(value):
    with pytest.raises(InvalidSpec) as exc:
        declared_harness_roots({"conformance_harness_roots": value})
    assert (
        exc.value.diagnostics["field"]
        == "repository_structure.conformance_harness_roots"
    )


def test_absent_field_declares_no_roots():
    assert declared_harness_roots({}) is None


# ── (a) disjoint from provider separation ────────────────────────────────────


@pytest.mark.parametrize(
    "root, field",
    [
        ("src/l9_state/bindings/", "gate_binding"),
        ("src/l9_state/bindings/harness/", "gate_binding"),
        ("src/l9_state/", "provider_neutral_core"),
        ("src/l9_state/adapters/", "provider_adapters"),
    ],
)
def test_a_root_overlapping_provider_separation_is_refused(tmp_path, root, field):
    args = _with_structure(
        _state_with_registration_symbol(tmp_path), conformance_harness_roots=[root]
    )
    with pytest.raises(InvalidSpec) as exc:
        _node(args)
    assert exc.value.diagnostics["root"] == root.rstrip("/")
    assert exc.value.diagnostics["overlaps"]["field"].endswith(field)


@pytest.mark.parametrize(
    "harness, implementation",
    [
        ("src/", ["src/"]),
        ("src", ["src/l9_state/"]),
        ("src/", ["contracts/", "src/l9_state/"]),
    ],
)
def test_a_root_equal_to_or_containing_an_implementation_root_is_refused(
    tmp_path, harness, implementation
):
    args = _with_structure(
        _state_with_registration_symbol(tmp_path),
        conformance_harness_roots=[harness],
        implementation_roots=implementation,
    )
    with pytest.raises(InvalidSpec) as exc:
        _node(args)
    assert exc.value.diagnostics["root"] == "src"
    assert exc.value.diagnostics["implementation_root"] in {
        r.rstrip("/") for r in implementation
    }


def test_a_root_nested_inside_an_implementation_root_is_allowed(tmp_path):
    # State's own declaration: implementation_roots [src/], harness inside it.
    args = _state_with_harness(tmp_path / "state")
    repository = yaml.safe_load(_repository(args).read_text())
    assert repository["repository_structure"]["implementation_roots"] == ["src/"]
    build = _node(args)
    assert build.manifest["packaging"]["excluded_harness_roots"] == [HARNESS]


# ── (b) never packaged; never attested ───────────────────────────────────────


def test_b_a_root_covering_a_node_artifact_refuses_node_build(tmp_path):
    # The generated package itself declared as harness: node-build must refuse, not package it.
    args = _with_structure(
        _state_with_registration_symbol(tmp_path),
        conformance_harness_roots=["src/l9_state_node/"],
    )
    with pytest.raises(OutputPathForbidden) as exc:
        _node(args)
    assert {h["root"] for h in exc.value.diagnostics["harness"]} == {
        "src/l9_state_node"
    }


def test_b_verify_refuses_harness_source_in_the_node_directory(tmp_path):
    out = tmp_path / "node"
    write_node_build(_node(_state_with_harness(tmp_path / "state")), out)
    smuggled = out / HARNESS / "controls.py"
    smuggled.parent.mkdir(parents=True)
    smuggled.write_text("class FixtureClock: ...\n")
    with pytest.raises(RevisionMismatch) as exc:
        verify_node_build(out)
    assert exc.value.diagnostics["harness"] == [
        {"path": f"{HARNESS}controls.py", "root": HARNESS.rstrip("/")}
    ]


# ── (c) the Gate closure never enters a harness root ─────────────────────────


@pytest.mark.parametrize(
    "importing_file, importer",
    [
        (GATE, "l9_state.bindings.gate"),
        ("src/l9_state/service.py", "l9_state.service"),
    ],
)
def test_c_closure_entering_a_harness_root_names_the_importer(
    tmp_path, importing_file, importer
):
    args = _state_with_harness(tmp_path)
    source = _repository(args).parent / importing_file
    source.write_text(
        source.read_text() + "\nimport l9_state_conformance_harness.controls  # noqa\n"
    )
    with pytest.raises(UnresolvedReference) as exc:
        _node(args)
    assert exc.value.diagnostics["importer"] == importer
    assert exc.value.diagnostics["module"].startswith("l9_state_conformance_harness")


# ── (d) implementation_ref under exactly one harness root ────────────────────

STATE_SURFACE = {
    "harness_controls": [
        {"implementation_ref": f"{HARNESS}controls.py::FixtureClock"},
        {"implementation_ref": f"{HARNESS}controls.py::trim_journal"},
    ],
    "harness_observations": [
        {"implementation_ref": f"{HARNESS}observations.py::gate_registration"},
    ],
}
ROOTS = declared_harness_roots({"conformance_harness_roots": [HARNESS]})


def test_d_every_implementation_ref_under_a_root_passes():
    assert ROOTS is not None
    check_implementation_refs(STATE_SURFACE, ROOTS)


@pytest.mark.parametrize(
    "ref",
    [
        "src/l9_state/service.py::StateService",
        "src/l9_state_conformance_harness_extra/x.py::y",
        f"{HARNESS}controls.py",
        None,
    ],
)
def test_d_implementation_ref_outside_every_root_is_refused(ref):
    assert ROOTS is not None
    surface = {"harness_controls": [{"implementation_ref": ref}]}
    with pytest.raises(UnresolvedReference):
        check_implementation_refs(surface, ROOTS)


# ── absent field with a declared harness surface (B1) ────────────────────────


def test_declared_harness_surface_without_roots_is_refused(tmp_path):
    args = _state_with_registration_symbol(tmp_path)
    _rewrite_topology(
        args,
        lambda t: t["conformance"].update(
            harness_surface_ref={
                "ref": "urn:l9:state:harness:Surface:1.0",
                "digest": "sha256:" + "0" * 64,
            }
        ),
    )
    with pytest.raises(InvalidSpec) as exc:
        _node(args)
    assert (
        exc.value.diagnostics["field"]
        == "repository_structure.conformance_harness_roots"
    )
