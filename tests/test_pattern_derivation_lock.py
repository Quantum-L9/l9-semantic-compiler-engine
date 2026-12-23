"""The optional pattern-derivation group of a derived product lock (ADR-0017, on ADR-0015's rules).

A fresh ``product-lock`` carries the pattern catalog, the derivation profiles and the
port-obligation IR schema, whole or absent. An older lock stays valid, derives nothing and says so,
and every lock gives the same product: a Node (the l9-state specimen) and a Dependency (the
synthetic tally product), each under its own derived lock.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
import synthetic_dependency_product as sdp
import yaml
from test_product import _canonical_authority_store, _derived_state, _lock_failures

from l9_semantic_compiler.engine.errors import InvalidSpec
from l9_semantic_compiler.engine.solver_profile import SOLVER_PROFILE_CATALOG_PINS
from l9_semantic_compiler.passes.pattern_port_obligations import (
    IR_SCHEMA_CATALOG,
    PATTERN_CATALOG,
    PATTERN_DERIVATION_CATALOG_PINS,
    REPLAY_REVISIONS,
)
from l9_semantic_compiler.product.compiler import (
    _CANONICAL_AUTHORITY_REVISION,
    _HISTORICAL_REPLAY_CATALOG_PINS,
    _OPTIONAL_LOCK_CATALOG_GROUPS,
    _pinned_catalog,
    compile_implementation,
    compile_product,
)
from l9_semantic_compiler.product.topology_semantics import topology_semantics

GROUP = frozenset({*PATTERN_DERIVATION_CATALOG_PINS, IR_SCHEMA_CATALOG})
STAGE_GROUP = frozenset(SOLVER_PROFILE_CATALOG_PINS)
# What each earlier compiler wrote: with the stage profile only (ADR-0015), and with neither group.
EARLIER = {"stage_group_only": GROUP, "no_optional_group": GROUP | STAGE_GROUP}
BINDINGS = {
    "node": "l9.binding/python-gate-node@1",
    "dependency": "l9.binding/python-dependency-package@1",
}


@pytest.fixture(scope="module")
def products(tmp_path_factory) -> dict[str, dict[str, Any]]:
    base = tmp_path_factory.mktemp("products")
    (base / "node").mkdir()
    (base / "store").mkdir()
    store = _canonical_authority_store(base / "store")
    root = sdp.write_product(base / "dependency", store).root
    return {
        "node": _derived_state(base / "node"),
        "dependency": {
            "topology_path": root / "product-topology.yaml",
            "repository_path": root / "repository-spec.yaml",
            "workflow_path": root / "workflow-spec.yaml",
            "authority_lock_path": root / "semantics.lock.yaml",
            "contract_catalog_path": root / "contracts/compiler-core.yaml",
            "authority_root": store,
        },
    }


@contextmanager
def _edited(args: dict[str, Any], edit: Callable[[dict[str, Any]], Any]) -> Iterator:
    """The product with its lock's sources edited, and its exact lock restored afterwards."""
    path = Path(args["authority_lock_path"])
    before = path.read_bytes()
    lock = yaml.safe_load(before)
    edit(lock["authority"]["current_global_sources"])
    path.write_text(yaml.safe_dump(lock, sort_keys=True))
    try:
        yield args
    finally:
        path.write_bytes(before)


def _drop(names: frozenset[str]) -> Callable[[dict[str, Any]], None]:
    def edit(sources: dict[str, Any]) -> None:
        for name in names:
            del sources[name]

    return edit


def _implementation(args: dict[str, Any], build: Any, kind: str) -> Any:
    return compile_implementation(
        build,
        authority_lock_path=args["authority_lock_path"],
        repository_path=args["repository_path"],
        target_binding=BINDINGS[kind],
        binding_declared_ir=True,
    )


@pytest.fixture(scope="module")
def fresh(products) -> dict[str, tuple[Any, Any]]:
    found = {}
    for kind, args in products.items():
        build = compile_product(**args)
        found[kind] = (build, _implementation(args, build, kind))
    return found


def test_the_group_is_whole_and_apart_from_the_stage_group():
    assert _OPTIONAL_LOCK_CATALOG_GROUPS == (STAGE_GROUP, GROUP)
    assert STAGE_GROUP.isdisjoint(GROUP)


@pytest.mark.parametrize("kind", BINDINGS)
def test_a_fresh_lock_verifies_and_derives_the_products_obligations(
    products, fresh, kind
):
    args = products[kind]
    sources = yaml.safe_load(Path(args["authority_lock_path"]).read_text())[
        "authority"
    ]["current_global_sources"]
    assert GROUP <= set(sources)
    assert _lock_failures(args) == []
    build, built = fresh[kind]
    record = build.pattern_obligations
    assert record["derivation"]["status"] == "derived"
    assert record["derivation"]["schema_validation"] == "pass"
    ir = record["port_obligation_ir"]
    declared = build.product_topology_ir["payload"]["architecture"]
    assert ir["selection"]["selected_pattern_refs"] == sorted(
        declared["required_pattern_refs"]
    )
    assert record["summary"] == {"placed": 0, "residual": len(ir["obligations"])}
    assert ir["obligations"]
    # Evidence beside the build: nothing derived reaches the residuals document or the IR.
    assert "l9.pattern/" not in yaml.safe_dump(built.residuals)
    assert "l9.pattern/" not in yaml.safe_dump(built.implementation_ir)


@pytest.mark.parametrize("earlier", EARLIER)
@pytest.mark.parametrize("kind", BINDINGS)
def test_an_earlier_lock_stays_valid_says_so_and_gives_the_same_product(
    products, fresh, kind, earlier
):
    build, built = fresh[kind]
    with _edited(products[kind], _drop(EARLIER[earlier])) as args:
        assert _lock_failures(args) == []
        older = compile_product(**args)
        lowered = _implementation(args, older, kind)
    derivation = older.pattern_obligations["derivation"]
    assert derivation["status"] == "unresolved"
    assert derivation["diagnostics"] == {
        "catalog": PATTERN_CATALOG,
        "reason": "catalog_not_pinned_in_lock",
    }
    assert older.pattern_obligations["port_obligation_ir"] is None
    assert older.product_manifest == build.product_manifest
    assert (older.resolved, older.unresolved) == (build.resolved, build.unresolved)
    assert lowered.implementation_ir == built.implementation_ir
    assert lowered.receipt == built.receipt
    assert lowered.residuals == built.residuals


@pytest.mark.parametrize("name", sorted(GROUP))
def test_part_of_the_group_is_refused_by_name(products, name):
    with _edited(products["dependency"], _drop(frozenset({name}))) as args:
        failure = f"optional_source_group_incomplete:{name}"
        assert _lock_failures(args) == [failure]
        build = compile_product(**args)
    assert build.resolved is False
    assert f"authority_lock:{failure}" in build.unresolved


@pytest.mark.parametrize(
    ("edit", "failure"),
    [
        ({"blob_sha": "0" * 40}, f"source_coordinates:{PATTERN_CATALOG}"),
        ({"sha256": "0" * 64}, f"source_shape:{PATTERN_CATALOG}"),
    ],
)
def test_an_altered_coordinate_is_refused_on_both_lock_paths(products, edit, failure):
    with _edited(
        products["dependency"], lambda sources: sources[PATTERN_CATALOG].update(edit)
    ) as args:
        assert failure in _lock_failures(args)
        assert compile_product(**args).resolved is False
        # Consumed without the authority store, the lock derives nothing and names why.
        direct = {k: v for k, v in args.items() if k != "authority_root"}
        derivation = compile_product(**direct).pattern_obligations["derivation"]
    assert derivation["status"] == "unresolved"
    assert derivation["diagnostics"]["reason"] == (
        "catalog_coordinates_differ_from_the_compiler_pin"
    )


# ── A named catalog that does not load (F-235-4, ruling A6) ──────────────────


def _altered_bytes(sources, name, root: Path) -> None:
    copied = root / f"altered-{name}"
    copied.write_bytes((root / sources[name]["path"]).read_bytes() + b"\n")
    sources[name]["path"] = copied.name


def _no_file(sources, name, root: Path) -> None:
    sources[name]["path"] = f"absent-{name}"


def _wrong_blob(sources, name, root: Path) -> None:
    sources[name]["blob_sha"] = "0" * 40


def _no_path(sources, name, root: Path) -> None:
    sources[name]["path"] = 7


@pytest.mark.parametrize("name", sorted(GROUP))
@pytest.mark.parametrize(
    ("damage", "problem"),
    [
        (_altered_bytes, "catalog_bytes_differ_from_the_pin"),
        (_no_file, "catalog_bytes_unreadable"),
        (_wrong_blob, "catalog_coordinates_differ_from_the_compiler_pin"),
        (_no_path, "catalog_path_missing"),
    ],
)
def test_a_named_derivation_catalog_that_does_not_load_leaves_the_build_unresolved(
    products, name, damage, problem
):
    """The dependency declares no role and no gate is used; the lock is read without its store."""
    root = Path(products["dependency"]["authority_lock_path"]).parent
    with _edited(products["dependency"], lambda s: damage(s, name, root)) as args:
        direct = {k: v for k, v in args.items() if k != "authority_root"}
        build = compile_product(**direct)
    assert build.resolved is False
    assert build.unresolved == (f"pattern_derivation:{name}:{problem}",)
    derivation = build.pattern_obligations["derivation"]
    assert derivation["status"] == "unresolved"
    assert derivation["diagnostics"] == {"catalog": name, "reason": problem}
    assert "pending_admission" not in build.product_manifest


@pytest.mark.parametrize("name", sorted(GROUP))
def test_a_derivation_entry_that_is_no_mapping_makes_the_lock_invalid(products, name):
    def no_mapping(sources):
        sources[name] = f"authority/{name}"

    with _edited(products["dependency"], no_mapping) as args:
        direct = {k: v for k, v in args.items() if k != "authority_root"}
        with pytest.raises(InvalidSpec) as refused:
            compile_product(**direct)
    assert refused.value.diagnostics["fields"] == [
        f"authority.current_global_sources.{name}"
    ]


@pytest.mark.parametrize("name", sorted(PATTERN_DERIVATION_CATALOG_PINS))
def test_half_of_the_group_leaves_the_build_unresolved_without_the_store_too(
    products, name
):
    with _edited(products["dependency"], _drop(frozenset({name}))) as args:
        direct = {k: v for k, v in args.items() if k != "authority_root"}
        build = compile_product(**direct)
    assert build.unresolved == (
        f"pattern_derivation:{name}:catalog_not_pinned_in_lock",
    )


def test_every_member_that_does_not_load_is_named(products):
    def damage(sources):
        for name in GROUP:
            _wrong_blob(sources, name, Path())

    with _edited(products["dependency"], damage) as args:
        direct = {k: v for k, v in args.items() if k != "authority_root"}
        build = compile_product(**direct)
    problem = "catalog_coordinates_differ_from_the_compiler_pin"
    assert build.unresolved == tuple(
        f"pattern_derivation:{name}:{problem}" for name in sorted(GROUP)
    )


@pytest.mark.parametrize("absent", [GROUP, frozenset({IR_SCHEMA_CATALOG})])
def test_what_the_lock_does_not_name_is_no_failure(products, absent):
    with _edited(products["dependency"], _drop(absent)) as args:
        direct = {k: v for k, v in args.items() if k != "authority_root"}
        build = compile_product(**direct)
    assert (build.resolved, build.unresolved) == (True, ())
    derivation = build.pattern_obligations["derivation"]
    if absent != GROUP:
        assert derivation["schema_validation"] == "not_pinned_in_lock"


@pytest.mark.parametrize("revision", sorted(_HISTORICAL_REPLAY_CATALOG_PINS))
def test_a_coherent_older_lock_that_names_the_two_catalogs_replays_as_it_did(revision):
    """The compiler's own locks at two older pins name both; the derivation came later there."""
    root = Path.cwd()
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    sources = lock["authority"]["current_global_sources"]
    del sources[IR_SCHEMA_CATALOG]
    for source in sources.values():
        source["source_revision"] = revision

    def facts():
        return topology_semantics(
            yaml.safe_load(Path("product-topology.yaml").read_text()),
            topology_digest="sha256:" + "0" * 64,
            lock=lock,
            lock_root=root,
            catalog=lambda name: _pinned_catalog(lock, root, name),
            resolved_contracts=set(),
            candidate=None,
        )

    assert facts().unresolved == ()
    status = facts().pattern_obligations["derivation"]["status"]
    assert status == ("derived" if revision in REPLAY_REVISIONS else "unresolved")
    # One source at another revision makes it no replay, and the catalogs do not load.
    sources["product_kinds.yaml"]["source_revision"] = _CANONICAL_AUTHORITY_REVISION
    assert len(facts().unresolved) == 2
