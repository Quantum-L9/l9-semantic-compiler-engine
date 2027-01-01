"""A synthetic service, compiled to a package and answering requests (docs/adr/0030)."""

from __future__ import annotations

import asyncio
import copy
import importlib
import os
import subprocess
import sys
import venv
import zipfile
from functools import partial
from pathlib import Path
from typing import Any, NamedTuple

import pytest
import synthetic_http_service as shs
import yaml
from test_http_service_runtime import _ask, _live, _read
from test_product import _canonical_authority_store

from l9_semantic_compiler.engine.errors import (
    AmbiguousSemantics,
    InvalidSpec,
    LoweringUnavailable,
    RevisionMismatch,
    SemanticCompilerError,
    UnresolvedReference,
    UnsatisfiedPrecondition,
)
from l9_semantic_compiler.passes.binding_selection import product_target_binding
from l9_semantic_compiler.passes.implementation import implementation_ir_violations
from l9_semantic_compiler.product import compiler as pc
from l9_semantic_compiler.product.birth_closure import check_target_binding

JSON = [b"application/json"]
SURFACE = ("interfaces", "public_programmatic_surfaces")


class Built(NamedTuple):
    product: Any
    implementation: Any
    package: Any
    root: Path


def _paths(root: Path) -> dict[str, Path]:
    return {
        "topology_path": root / "product-topology.yaml",
        "repository_path": root / "repository-spec.yaml",
        "workflow_path": root / "workflow-spec.yaml",
        "authority_lock_path": root / "semantics.lock.yaml",
    }


def _build(root: Path) -> Built:
    paths = _paths(root)
    given = {k: paths[k] for k in ("authority_lock_path", "repository_path")}
    product = pc.compile_product(**paths)
    implementation = pc.compile_implementation(
        product, target_binding=shs.BINDING, **given
    )
    package = pc.compile_package(product, implementation, **given)
    return Built(product, implementation, package, root)


@pytest.fixture(scope="module")
def store(tmp_path_factory) -> Path:
    return _canonical_authority_store(tmp_path_factory.mktemp("authority") / "a")


@pytest.fixture(scope="module")
def built(store, tmp_path_factory) -> Built:
    root = tmp_path_factory.mktemp("service") / "product"
    return _build(shs.write_service(root, store))


@pytest.fixture
def refused(store, tmp_path):
    """The typed refusal of the service with some edits."""

    def attempt(**edits: Any) -> SemanticCompilerError:
        with pytest.raises(SemanticCompilerError) as error:
            _build(shs.write_service(tmp_path / "product", store, **edits))
        return error.value

    return attempt


def _content(built: Built) -> dict[str, bytes]:
    return {a.relative_path: a.content for a in built.package.plan.artifacts}


# ── ImplementationIR v4 ──────────────────────────────────────────────────────


def test_the_implementation_ir_carries_the_sign_in_contract_and_the_runtime(built):
    ir = built.implementation.implementation_ir
    assert ir["schema"] == "l9.implementation-ir/v4"
    assert ir["interfaces"]["authentication_contract_refs"] == [shs.ACCESS]
    assert ir["subject"]["runtime_identity_ref"] == shs.RUNTIME
    assert ir["composition"]["root"]["disposition"] == "generable"
    assert ir["unresolved"] == []


@pytest.mark.parametrize(
    ("section", "field"),
    [
        ("interfaces", "authentication_contract_refs"),
        ("subject", "runtime_identity_ref"),
    ],
)
def test_an_ir_that_drops_either_is_invalid(built, section, field):
    ir = copy.deepcopy(built.implementation.implementation_ir)
    del ir[section][field]
    paths = _paths(built.root)
    authority = pc.implementation_authority(
        paths["authority_lock_path"], target_binding=shs.BINDING
    )
    authority = pc._with_product_behavior(
        authority, built.product, target_binding=shs.BINDING, repo_root=built.root
    )
    (violation,) = implementation_ir_violations(
        ir,
        manifest=built.product.product_manifest,
        resolved=built.product.resolved,
        authority=authority,
        repo_root=built.root,
    )
    assert field in violation["rule"]


def test_a_manifest_without_the_topology_s_security_is_refused(built):
    product = copy.deepcopy(built.product)
    manifest = product.product_manifest
    del manifest["security"]
    with pytest.raises(RevisionMismatch, match="security|digest"):
        pc.compile_implementation(
            product,
            target_binding=shs.BINDING,
            authority_lock_path=built.root / "semantics.lock.yaml",
            repository_path=built.root / "repository-spec.yaml",
        )


def test_the_binding_is_chosen_only_by_its_name(built):
    authority = pc.implementation_authority(built.root / "semantics.lock.yaml")
    chosen = product_target_binding(authority, "service", [shs.BINDING])
    assert (chosen["binding"], chosen["selection"]) == (
        shs.BINDING,
        "named_by_the_product",
    )
    with pytest.raises(UnresolvedReference) as error:
        product_target_binding(authority, "service", [])
    assert error.value.diagnostics["chosen_only_by_name"] == [shs.BINDING]
    with pytest.raises(UnresolvedReference):
        product_target_binding(
            authority, "service", [shs.BINDING, "l9.binding/python-gate-node@2"]
        )


# ── the package ──────────────────────────────────────────────────────────────


def test_the_package_is_the_behavior_the_http_side_and_nothing_else(built):
    source = f"src/{shs.PACKAGE}"
    assert set(_content(built)) == {
        "evidence/artifact-manifest.yaml",
        "evidence/behavior-contracts/behavior_order.yaml",
        "evidence/compilation-receipt.yaml",
        "pyproject.toml",
        f"{source}/py.typed",
        *(
            f"{source}/{name}.py"
            for name in (
                "__init__",
                "asgi",
                "behavior_order",
                "http_service",
                "http_service_runtime",
            )
        ),
    }
    python = b"\n".join(c for p, c in _content(built).items() if p.endswith(".py"))
    for foreign in (b"constellation", b"fastapi", b"gate_sdk"):
        assert foreign not in python.lower()


def _assert_strict(path: Path) -> None:
    """One generated module under ``mypy --strict``; what it imports is not judged with it."""
    command = [sys.executable, "-m", "mypy", "--strict", "--config-file", os.devnull]
    command += ["--follow-imports=skip", "--ignore-missing-imports", "--no-incremental"]
    # A skipped import is Any, and a call of it is then untyped: neither is this module's fault.
    command += ["--allow-untyped-calls", "--no-warn-return-any", str(path)]
    found = subprocess.run(command, capture_output=True, text=True, check=False)
    assert found.returncode == 0, found.stdout + found.stderr


def test_the_adapter_table_passes_a_strict_type_check(built, tmp_path):
    """An empty table has no type of its own, so it states one; a filled one is inferred."""
    source = _content(built)[f"src/{shs.PACKAGE}/http_service.py"].decode()
    (line,) = [x for x in source.splitlines() if x.startswith("GENERATED_ADAPTERS")]
    assert line == "GENERATED_ADAPTERS: dict[str, Any] = {}"
    path = tmp_path / "http_service.py"
    path.write_text(source)
    _assert_strict(path)


def test_an_installed_package_is_typed_for_its_consumer(built, tmp_path):
    """The wheel in a real environment, read by mypy with no ignore and no override."""
    source = tmp_path / "package"
    for path, content in _content(built).items():
        (source / path).parent.mkdir(parents=True, exist_ok=True)
        (source / path).write_bytes(content)
    # The product's own module of the package; a consumer never needs its types here.
    (source / shs.ADAPTERS).write_text(shs.SOURCE)
    run = partial(subprocess.run, capture_output=True, text=True, cwd=tmp_path)
    built_wheel = run(
        [sys.executable, "-m", "pip", "wheel", "--no-build-isolation", "--no-deps"]
        + ["--no-index", "--quiet", "--wheel-dir", "dist", str(source)]
    )
    assert built_wheel.returncode == 0, built_wheel.stderr
    (wheel,) = (tmp_path / "dist").glob("*.whl")
    venv.create(tmp_path / "env", with_pip=False)
    (site,) = (tmp_path / "env").glob("lib/python*/site-packages")
    zipfile.ZipFile(wheel).extractall(site)
    consumer = tmp_path / "consumer.py"
    consumer.write_text(
        f"from {shs.PACKAGE}.http_service import create_app\n\nreveal_type(create_app)\n"
    )
    command = [sys.executable, "-m", "mypy", "--strict", "--config-file", os.devnull]
    command += ["--no-incremental", "--python-executable"]
    command += [str(tmp_path / "env/bin/python"), str(consumer)]
    seen = run(command)
    assert seen.returncode == 0, seen.stdout
    assert "-> " in seen.stdout and "http_service_runtime.Application" in seen.stdout
    (site / shs.PACKAGE / "py.typed").unlink()
    assert "py.typed marker" in run(command).stdout


def test_a_marker_of_the_product_is_left_to_it(store, tmp_path):
    root = shs.write_service(tmp_path / "s", store)
    (root / f"src/{shs.PACKAGE}/py.typed").write_text("partial\n")
    content = _content(_build(root))
    assert f"src/{shs.PACKAGE}/py.typed" not in content
    assert b"package-data" in content["pyproject.toml"]


def test_the_record_says_what_is_open(built):
    emission = built.package.manifest["emission"]
    assert built.package.manifest["realized"] is False
    (entry,) = emission["generated_behavior"]
    assert entry["route"] == "POST /order"
    assert "exported_as" not in entry
    assert {p["supplied_by"] for p in entry["ports"]} == {"composition_root"}
    assert [u["realization"] for u in emission["unresolved_realizations"]] == [
        "open_paths",
        "authentication_port",
        "health",
    ]
    assert {r["path"] for r in emission["residual"]} == {shs.ADAPTERS}


def test_the_same_input_gives_the_same_bytes(built):
    assert _content(_build(built.root)) == _content(built)


@pytest.fixture
def running(built, tmp_path, monkeypatch):
    """The installed package's modules, by name."""
    for path, content in _content(built).items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_bytes(content)
    (tmp_path / shs.ADAPTERS).write_text(shs.SOURCE)
    info = tmp_path / "src/example_order_service-0.3.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text("Name: example-order-service\nVersion: 0.3.0\n")
    monkeypatch.syspath_prepend(str(tmp_path / "src"))
    monkeypatch.setenv("EXAMPLE_SESSION", "open sesame")
    yield lambda name: importlib.import_module(f"{shs.PACKAGE}.{name}")
    for name in [m for m in sys.modules if m.split(".")[0] == shs.PACKAGE]:
        del sys.modules[name]


@pytest.mark.parametrize(
    ("body", "status", "value"),
    [
        (
            b'{"session": "open sesame", "region": "north", "units": 2}',
            200,
            {"minor": 200},
        ),
        (
            b'{"session": "guess", "region": "north", "units": 2}',
            422,
            {"reason": "closed"},
        ),
        (b'{"region": "north", "units": 2}', 422, {"reason": "malformed"}),
        (
            b'{"session": "open sesame", "region": "north", "units": 13}',
            503,
            {"reason": "no_answer"},
        ),
    ],
)
def test_the_entrypoint_serves_the_generated_behavior(running, body, status, value):
    app = running("asgi").build_app()
    observed = _read(asyncio.run(_ask(app, "POST", "/order", [body], JSON)))
    assert (observed[0], observed[2]) == (status, value)


def test_the_entrypoint_runs_the_declared_startup_object(running):
    adapters = running("adapters")
    app = running("asgi").build_app()
    assert asyncio.run(_live(app, "startup", "shutdown"))[::2] == [503, 200, 503]
    assert adapters.EVENTS == ["up", "down"]
    health = _read(asyncio.run(_ask(app, "GET", "/health", [b""], [])))
    assert health[2] == {
        "product_ref": shs.PRODUCT,
        "runtime_identity_ref": shs.RUNTIME,
        "version": "0.3.0",
    }


def test_the_entrypoint_refuses_to_start_without_a_required_variable(
    running, monkeypatch
):
    monkeypatch.delenv("EXAMPLE_SESSION")
    with pytest.raises(RuntimeError, match="EXAMPLE_SESSION"):
        running("asgi").build_app()


def test_the_composition_root_takes_exactly_the_called_ports(running):
    with pytest.raises(TypeError, match="example.port/pricing"):
        running("http_service").create_app({shs.ACCESS_PORT: object()})


# ── what is refused ──────────────────────────────────────────────────────────


def _surface(topology: dict[str, Any]) -> dict[str, Any]:
    return topology[SURFACE[0]][SURFACE[1]][0]


@pytest.mark.parametrize(
    "name", ["health", "ready", "a b", "a/b", "..", ".", "ü", "a%20b"]
)
def test_an_id_that_is_no_usable_path_segment_is_refused(refused, name):
    def topology(t: dict[str, Any]) -> None:
        _surface(t)["id"] = name
        t["effects"]["consequential_operations"] = []

    error = refused(
        edit_topology=topology,
        edit_behavior=lambda d: d["operation"].update(ref=name),
    )
    assert isinstance(error, LoweringUnavailable)
    assert error.diagnostics["surfaces"] == [name]


def test_an_id_that_is_no_python_name_is_routed_as_it_is(store, tmp_path):
    def topology(t: dict[str, Any]) -> None:
        _surface(t)["id"] = "order-now.v1"
        t["effects"]["consequential_operations"] = []

    build = _build(
        shs.write_service(
            tmp_path / "product",
            store,
            edit_topology=topology,
            edit_behavior=lambda d: d["operation"].update(ref="order-now.v1"),
        )
    )
    (entry,) = build.package.manifest["emission"]["generated_behavior"]
    assert entry["route"] == "POST /order-now.v1"


def test_a_behavior_that_asks_for_a_price_first_is_not_routed(refused):
    def swap(document: dict[str, Any]) -> None:
        who, active, price, accepted = document["steps"]
        document["steps"] = [price, accepted, who, active]

    error = refused(edit_behavior=swap)
    assert isinstance(error, UnsatisfiedPrecondition)
    assert error.diagnostics["surfaces"] == {"order": ["authentication_read_missing"]}


def test_a_service_without_a_runtime_identity_is_refused(refused):
    def topology(t: dict[str, Any]) -> None:
        del t["identity"]["dimensions"]["runtime"]["identity_ref"]

    assert isinstance(refused(edit_topology=topology), SemanticCompilerError)


def test_a_consequential_operation_that_is_offered_nowhere_is_refused(refused):
    def topology(t: dict[str, Any]) -> None:
        t["effects"]["consequential_operations"] = ["ship"]

    assert isinstance(refused(edit_topology=topology), InvalidSpec)


def test_a_called_port_without_an_implementation_leaves_the_surface_open(refused):
    def topology(t: dict[str, Any]) -> None:
        del t["adapters"]["outbound"][1]["implementation_ref"]

    error = refused(edit_topology=topology)
    assert isinstance(error, UnsatisfiedPrecondition)
    assert "order" in error.diagnostics["blockers"]


def test_product_code_at_the_place_of_a_generated_module_is_refused(store, tmp_path):
    root = shs.write_service(tmp_path / "product", store)
    (root / f"src/{shs.PACKAGE}/http_service.py").write_text("mine = 1\n")
    with pytest.raises(AmbiguousSemantics):
        _build(root)


def test_without_a_construction_graph_the_entrypoint_stays_open(store, tmp_path):
    build = _build(
        shs.write_service(
            tmp_path / "product",
            store,
            edit_repository=lambda r: r.pop("node_runtime"),
        )
    )
    assert f"src/{shs.PACKAGE}/asgi.py" not in _content(build)
    emission = build.package.manifest["emission"]
    names = [u["realization"] for u in emission["unresolved_realizations"]]
    assert "process_entrypoint" in names


def test_a_closure_is_built_under_the_named_binding_of_the_kind_only(built):
    lock = built.root / "semantics.lock.yaml"
    check_target_binding(lock, "service", shs.BINDING)
    with pytest.raises(SemanticCompilerError):
        check_target_binding(lock, "service", "l9.binding/python-gate-node@2")
    with pytest.raises(SemanticCompilerError):
        check_target_binding(lock, "dependency", shs.BINDING)


def test_no_other_kind_carries_the_two_sections():
    kinds = yaml.safe_load(
        Path("authority/admitted/.github/product_kinds.yaml").read_text()
    )["kinds"]
    assert [
        name
        for name, kind in kinds.items()
        if pc._SIGN_IN_KIND_REQUIREMENT in kind.get("requires", [])
    ] == ["service"]
