"""``build.target_binding_refs``: a name the pinned catalog does not hold is refused (docs/adr/0020).

Before, such a name was ignored and the implied binding was used in its place. This changes the default path
of ``implementation-build``, ``node-build``, ``package-build`` and ``birth-closure``, only for a product whose
own topology names a binding that does not exist at its lock's revision. Every other product, and every older
refusal, stays as it was.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import synthetic_behavior_node as sbn
import synthetic_dependency_product as sdp
import yaml
from test_product import _canonical_authority_store

from l9_semantic_compiler import cli
from l9_semantic_compiler.engine.errors import (
    AmbiguousSemantics,
    TargetBindingMissing,
    UnresolvedReference,
)
from l9_semantic_compiler.passes.binding_selection import (
    named_target_bindings,
    product_target_binding,
    select_target_binding,
)
from l9_semantic_compiler.product import birth_closure
from l9_semantic_compiler.product.compiler import (
    ImplementationAuthority,
    implementation_authority,
)

ROOT = Path(__file__).resolve().parents[1]
DEPENDENCY = "l9.binding/python-dependency-package@1"
DEPENDENCY_2 = "l9.binding/python-dependency-package@2"
NODE = "l9.binding/python-gate-node@1"
UNKNOWN = "l9.binding/no-such-binding@1"
MISSING = "l9.semantic-compiler.error/TARGET_BINDING_MISSING"
FIELD = "build.target_binding_refs"
IMPLIED = "unique_applicable_catalog_entry"


@pytest.fixture(scope="module")
def store(tmp_path_factory) -> Path:
    return _canonical_authority_store(tmp_path_factory.mktemp("authority"))


@pytest.fixture(scope="module")
def admitted() -> ImplementationAuthority:
    return implementation_authority(ROOT / "semantics.lock.yaml")


@pytest.fixture(scope="module")
def older(admitted) -> ImplementationAuthority:
    """A lock at v3.48.0, whose catalog holds no dependency binding at all."""
    catalog = ROOT / "authority/replay/575ed15e/binding_catalog.yaml"
    return replace(
        admitted,
        binding_catalog=yaml.safe_load(catalog.read_text("utf-8")),
        revision="575ed15e534530ae9f94af3b50fbdd37a12535dc",
    )


@pytest.fixture(scope="module")
def candidate(admitted) -> ImplementationAuthority:
    """The carried candidate catalog, which holds the bindings chosen only by name."""
    catalog = sbn.CANDIDATE / "binding_catalog.yaml"
    return replace(admitted, binding_catalog=yaml.safe_load(catalog.read_text("utf-8")))


def _naming(*refs: str):
    def edit(topology: dict[str, Any]) -> None:
        topology.setdefault("build", {})["target_binding_refs"] = list(refs)

    return edit


def _run(capsys, command: str, product: sdp.Product, store: Path, out: Path, *extra):
    revision = (
        ("--source-revision", product.commit) if command == "birth-closure" else ()
    )
    capsys.readouterr()
    code = cli.main(
        [
            command,
            *product.inputs(),
            "--authority-lock",
            str(product.root / "semantics.lock.yaml"),
            "--contract-catalog",
            str(product.root / "contracts/compiler-core.yaml"),
            "--authority-root",
            str(store),
            "--output-dir",
            str(out),
            *revision,
            *extra,
        ]
    )
    return code, yaml.safe_load(capsys.readouterr().out)


COMMANDS = ("implementation-build", "package-build", "birth-closure")


@pytest.mark.parametrize("ref", [DEPENDENCY_2, UNKNOWN])
def test_a_dependency_naming_a_binding_the_lock_does_not_hold_is_refused(
    capsys, tmp_path, store, ref
):
    """(a) @2 without its gate and (b) an unknown name, implied or beside an explicit binding (d)."""
    product = sdp.write_product(tmp_path, store, topology=_naming(DEPENDENCY, ref))
    for command in COMMANDS:
        for extra in ((), ("--target-binding", DEPENDENCY)):
            code, report = _run(
                capsys, command, product, store, tmp_path / "out", *extra
            )
            assert (code, report["typed_failure"]) == (2, MISSING), (command, extra)
            assert report["diagnostics"]["field"] == FIELD
            assert report["diagnostics"]["binding_refs"] == [ref]
    assert not (tmp_path / "out/conformance").exists()


@pytest.mark.parametrize("ref", [sbn.BINDING, UNKNOWN])
def test_a_node_naming_a_binding_the_lock_does_not_hold_is_refused(
    capsys, tmp_path, ref
):
    paths = sbn.write_product(tmp_path / "p", "slots", topology=_naming(NODE, ref))
    for extra in ((), ("--target-binding", NODE)):
        capsys.readouterr()
        code = cli.main(
            [
                "node-build",
                "--topology",
                str(paths["topology_path"]),
                "--repository-spec",
                str(paths["repository_path"]),
                "--workflow-spec",
                str(paths["workflow_path"]),
                "--authority-lock",
                str(paths["authority_lock_path"]),
                "--contract-catalog",
                str(paths["contract_catalog_path"]),
                "--output-dir",
                str(tmp_path / "out"),
                *extra,
            ]
        )
        report = yaml.safe_load(capsys.readouterr().out)
        assert (code, report["typed_failure"]) == (2, MISSING), extra
        assert report["diagnostics"]["binding_refs"] == [ref]


def test_a_product_naming_what_is_implied_or_nothing_is_built_as_before(
    capsys, tmp_path, store
):
    reports = []
    for number, edit in enumerate((None, _naming(DEPENDENCY))):
        product = sdp.write_product(tmp_path / str(number), store, topology=edit)
        code, report = _run(
            capsys, "package-build", product, store, tmp_path / str(number) / "out"
        )
        assert code == 0, report
        assert report["target_binding"] == DEPENDENCY
        assert report["target_binding_selection"]["selection"] == IMPLIED
        reports.append(report["target_binding_selection"])
    assert reports[0] == reports[1]


@pytest.mark.parametrize(
    "named",
    [None, [], [DEPENDENCY], [DEPENDENCY, NODE], [UNKNOWN], [DEPENDENCY_2], "x", {}],
)
def test_a_lock_older_than_the_dependency_binding_keeps_its_own_refusal(older, named):
    """(c) What the product names never replaces the frozen answer about that lock's revision."""
    with pytest.raises(UnresolvedReference) as expected:
        select_target_binding(older, "dependency")
    topology = {
        "product": {"kind": "dependency"},
        "build": {"target_binding_refs": named},
    }
    with pytest.raises(UnresolvedReference) as refused:
        cli._target_binding(None, topology, older)
    assert refused.value.diagnostics == expected.value.diagnostics
    assert refused.value.diagnostics["admitted_since"]["release"] == "v3.55.0"
    assert str(refused.value) == str(expected.value)


def test_the_closure_keeps_its_refusals_and_then_judges_the_name(
    monkeypatch, admitted, older
):
    """The explicit binding is judged first; a name it does not hold is refused after that."""

    def check(authority, binding, named, kind="dependency"):
        monkeypatch.setattr(
            birth_closure._compiler, "implementation_authority", lambda lock: authority
        )
        birth_closure.check_target_binding(
            Path("lock"), kind, binding, None, named=named
        )

    for named in (None, [], [DEPENDENCY], "x"):
        check(admitted, DEPENDENCY, named)
    with pytest.raises(TargetBindingMissing) as refused:
        check(admitted, DEPENDENCY, [DEPENDENCY, UNKNOWN])
    assert refused.value.diagnostics["field"] == FIELD
    with pytest.raises(TargetBindingMissing) as explicit:
        check(admitted, UNKNOWN, [UNKNOWN])
    assert explicit.value.diagnostics["field"] == "--target-binding"
    with pytest.raises(UnresolvedReference) as frozen:
        check(older, DEPENDENCY, [UNKNOWN])
    assert "admitted_since" in frozen.value.diagnostics
    # A node naming an unknown explicit binding keeps its node-stage refusal.
    check(admitted, UNKNOWN, [UNKNOWN], kind="node")


def test_an_explicit_binding_is_the_callers_and_never_hides_a_missing_name(admitted):
    """(d) The names are judged beside it, and an unknown explicit binding keeps its own refusal."""

    def choose(explicit, *named):
        topology = {"build": {"target_binding_refs": list(named)}}
        return cli._target_binding(explicit, topology, admitted)

    explicit = {"selection": "explicit"}
    assert choose(DEPENDENCY) == (DEPENDENCY, explicit)
    assert choose(DEPENDENCY, DEPENDENCY) == (DEPENDENCY, explicit)
    # Two bindings the catalog holds: the binding's own predicate judges the pair at Stage 15.
    assert choose(DEPENDENCY, NODE) == (DEPENDENCY, explicit)
    assert choose(UNKNOWN, UNKNOWN) == (UNKNOWN, explicit)
    with pytest.raises(TargetBindingMissing) as refused:
        choose(DEPENDENCY, DEPENDENCY, UNKNOWN, DEPENDENCY_2)
    assert refused.value.diagnostics["binding_refs"] == [UNKNOWN, DEPENDENCY_2]


def test_an_explicit_binding_beside_another_held_name_is_refused_as_before(
    capsys, tmp_path, store
):
    """(d) The admitted binding's own predicate refuses the pair at Stage 15, implied or explicit."""
    product = sdp.write_product(tmp_path, store, topology=_naming(DEPENDENCY, NODE))
    for extra in ((), ("--target-binding", DEPENDENCY)):
        code, report = _run(
            capsys, "package-build", product, store, tmp_path / "out", *extra
        )
        assert code == 2
        assert report["typed_failure"].endswith("/UNSATISFIED_PRECONDITION")
        assert report["diagnostics"]["predicate"] == {
            "status": "unresolved",
            "reason": "incompatible_until_resolved",
        }


@pytest.mark.parametrize(
    "entries",
    [[[DEPENDENCY]], [{"ref": DEPENDENCY}], [DEPENDENCY, []], [[]], [{}], [None], 7],
    ids=repr,
)
def test_an_entry_that_is_no_text_is_a_typed_refusal(capsys, tmp_path, store, entries):
    """The resolved-manifest gate refuses the topology, as it did before the names were read."""

    def topology(t: dict[str, Any]) -> None:
        t["build"]["target_binding_refs"] = entries

    product = sdp.write_product(tmp_path, store, topology=topology)
    for command in COMMANDS:
        for extra in ((), ("--target-binding", DEPENDENCY)):
            code, report = _run(
                capsys, command, product, store, tmp_path / "out", *extra
            )
            assert code == 2, (command, extra)
            assert report["typed_failure"].endswith("/UNSATISFIED_PRECONDITION")


def test_a_binding_chosen_only_by_name_needs_the_name_and_only_that_name(candidate):
    for named in (None, [], [DEPENDENCY], "x"):
        chosen = product_target_binding(candidate, "dependency", named)
        assert (chosen["binding"], chosen["selection"]) == (DEPENDENCY, IMPLIED)
    chosen = product_target_binding(candidate, "dependency", [DEPENDENCY_2])
    assert chosen["binding"] == DEPENDENCY_2
    assert chosen["selection"] == "named_by_the_product"
    for named in ([DEPENDENCY, DEPENDENCY_2], [DEPENDENCY_2, sbn.BINDING]):
        with pytest.raises(AmbiguousSemantics) as refused:
            product_target_binding(candidate, "dependency", named)
        assert refused.value.diagnostics["candidates"] == sorted(named)
    # Only bindings that lower an ImplementationIR are candidates of the selection.
    behavior = "l9.binding/python-behavior@1"
    assert named_target_bindings(candidate, [behavior, NODE]) == [NODE]


@pytest.mark.parametrize("document", [None, [], "x", {"build": []}, {"product": "x"}])
def test_an_input_that_is_no_topology_is_a_typed_refusal(admitted, document):
    with pytest.raises(UnresolvedReference):
        cli._target_binding(None, document, admitted)
