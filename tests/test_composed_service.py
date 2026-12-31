"""A synthetic service whose pricing adapter is generated from a composition (docs/adr/0031)."""

from __future__ import annotations

import asyncio
import copy
import importlib
import importlib.util
import sys
from pathlib import Path
from typing import Any, NamedTuple

import pytest
import synthetic_http_service as shs
from test_http_service_package import _content, _paths
from test_http_service_runtime import _ask, _read
from test_product import _canonical_authority_store

from l9_semantic_compiler.engine.errors import (
    InvalidSpec,
    SemanticCompilerError,
    UnsatisfiedPrecondition,
)
from l9_semantic_compiler.passes.implementation import implementation_ir_violations
from l9_semantic_compiler.product import compiler as pc

JSON = [b"application/json"]
DEPENDENCY = "l9.binding/python-dependency-package@2"
ADAPTER = f"src/{shs.PACKAGE}/adapter_1.py"


class Built(NamedTuple):
    product: Any
    implementation: Any
    package: Any
    root: Path


def _build(root: Path, binding: str, *consumed: Path) -> Built:
    paths = _paths(root)
    given = {k: paths[k] for k in ("authority_lock_path", "repository_path")}
    product = pc.compile_product(**paths, consumed_packages=consumed)
    implementation = pc.compile_implementation(product, target_binding=binding, **given)
    package = (
        None
        if implementation.blockers
        else pc.compile_package(product, implementation, **given)
    )
    return Built(product, implementation, package, root)


@pytest.fixture(scope="module")
def store(tmp_path_factory) -> Path:
    return _canonical_authority_store(tmp_path_factory.mktemp("authority") / "a")


@pytest.fixture(scope="module")
def provider(store, tmp_path_factory) -> Path:
    base = tmp_path_factory.mktemp("provider")
    built = _build(shs.write_provider(base / "product", store), DEPENDENCY)
    pc.write_package_build(built.package, base / "package")
    return base / "package"


def _service(root: Path, store: Path, **edits: Any) -> Path:
    topology = edits.pop("edit_topology", None)

    def composes(t: dict[str, Any]) -> None:
        shs.composes(t)
        if topology is not None:
            topology(t)

    return shs.write_service(
        root, store, edit_topology=composes, edit_repository=shs.pins, **edits
    )


@pytest.fixture(scope="module")
def built(store, provider, tmp_path_factory) -> Built:
    root = _service(tmp_path_factory.mktemp("service") / "product", store)
    return _build(root, shs.BINDING, provider)


def _adapter(ir: dict[str, Any]) -> dict[str, Any]:
    (entry,) = [a for a in ir["adapters"] if "composition" in a]
    return entry


# ── ImplementationIR v4 ──────────────────────────────────────────────────────


def test_the_adapter_and_its_port_are_generable_and_carry_the_composition(built):
    ir = built.implementation.implementation_ir
    entry = _adapter(ir)
    assert entry["disposition"] == "generable"
    (consumed,) = built.product.product_manifest["provenance"]["consumed_packages"]
    composition = entry["composition"]
    assert composition["package_manifest_digest"] == consumed["manifest_digest"]
    (declared,) = shs.composition()["operations"]
    (operation,) = composition["operations"]
    assert {k: operation[k] for k in declared} == declared
    port = next(p for p in ir["ports"] if p["port_ref"] == shs.PRICING_PORT)
    assert port["disposition"] == "generable"
    listed = [e["ref"] for e in ir["provenance"]["behavior_contracts"]]
    assert operation["behavior_contract_ref"] not in listed


def _violations(built: Built, edit: Any) -> set[str]:
    ir = copy.deepcopy(built.implementation.implementation_ir)
    edit(ir)
    authority = pc.implementation_authority(
        built.root / "semantics.lock.yaml", target_binding=shs.BINDING
    )
    authority = pc._with_product_behavior(
        authority, built.product, target_binding=shs.BINDING, repo_root=built.root
    )
    found = implementation_ir_violations(
        ir,
        manifest=built.product.product_manifest,
        resolved=built.product.resolved,
        authority=authority,
        repo_root=built.root,
    )
    return {v["rule"].split("_that_")[0] for v in found}


OTHER = "sha256:" + "0" * 64


def _stale(ir: dict[str, Any]) -> None:
    _adapter(ir)["composition"]["package_manifest_digest"] = OTHER


def _other_answer(ir: dict[str, Any]) -> None:
    operation = _adapter(ir)["composition"]["operations"][0]
    operation["outcomes"][1]["fields"]["accepted"] = {"const": True}


def _other_behavior(ir: dict[str, Any]) -> None:
    operation = _adapter(ir)["composition"]["operations"][0]
    operation["behavior_contract_digest"] = OTHER


def _dropped(ir: dict[str, Any]) -> None:
    del _adapter(ir)["composition"]


def _listed(ir: dict[str, Any]) -> None:
    operation = _adapter(ir)["composition"]["operations"][0]
    ir["provenance"]["behavior_contracts"].append(
        {
            "ref": operation["behavior_contract_ref"],
            "digest": operation["behavior_contract_digest"],
        }
    )


@pytest.mark.parametrize(
    ("edit", "rule"),
    [
        (_stale, "a_changed_package_manifest_digest"),
        (_other_answer, "adapter_composition_is_the_manifest_declaration"),
        (_other_behavior, "adapter_composition_is_the_manifest_declaration"),
        (_dropped, "adapter_composition_is_the_manifest_declaration"),
        (_listed, "a_behavior_contract_of_a_consumed_package"),
    ],
)
def test_a_composition_that_is_not_the_package_s_is_invalid(built, edit, rule):
    assert any(found.startswith(rule) for found in _violations(built, edit))


# ── the package ──────────────────────────────────────────────────────────────


def test_the_record_names_the_generated_adapter(built):
    emission = built.package.manifest["emission"]
    (entry,) = emission["generated_outbound_adapters"]
    assert (entry["path"], entry["port_ref"]) == (ADAPTER, shs.PRICING_PORT)
    (behavior,) = emission["generated_behavior"]
    assert {p["port_ref"]: p["supplied_by"] for p in behavior["ports"]} == {
        shs.ACCESS_PORT: "composition_root",
        shs.PRICING_PORT: "generated_adapter",
    }
    assert emission["generated_inbound_ports"] == ["example.port/operations"]


@pytest.fixture
def running(built, provider, tmp_path, monkeypatch):
    for path, content in _content(built).items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_bytes(content)
    (tmp_path / shs.ADAPTERS).write_text(shs.SOURCE)
    info = tmp_path / "src/example_order_service-0.3.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text("Name: example-order-service\nVersion: 0.3.0\n")
    monkeypatch.syspath_prepend(str(provider / "src"))
    monkeypatch.syspath_prepend(str(tmp_path / "src"))
    monkeypatch.setenv("EXAMPLE_SESSION", "open sesame")
    yield lambda name: importlib.import_module(f"{shs.PACKAGE}.{name}")
    for name in list(sys.modules):
        if name.split(".")[0] in (shs.PACKAGE, "example_pricing"):
            del sys.modules[name]


@pytest.mark.parametrize(
    ("units", "status", "value"),
    [(2, 200, {"minor": 3}), (0, 422, {"reason": "nothing_to_price"})],
)
def test_the_service_answers_through_the_consumed_package(
    running, units, status, value
):
    body = b'{"session": "open sesame", "region": "north", "units": %d}' % units
    app = running("asgi").build_app()
    observed = _read(asyncio.run(_ask(app, "POST", "/order", [body], JSON)))
    assert (observed[0], observed[2]) == (status, value)


def test_a_member_the_result_lacks_leaves_its_field_out(running):
    adapter = running("adapter_1").Adapter()
    judged = asyncio.run(adapter.price_of(region="north", units=2))
    assert judged == (
        "judged",
        {
            "accepted": True,
            "region": "north",
            "minor": 3,
            "detail": {"code": "standard", "units": 2},
            "code": "standard",
        },
    )
    refused = asyncio.run(adapter.price_of(region="nowhere", units=2))
    assert refused == ("judged", {"accepted": False, "reason": "malformed"})


def test_an_outcome_the_composition_does_not_name_is_no_answer(running, monkeypatch):
    module = running("adapter_1")

    class Unknown:
        outcome, value = "new", {}

    monkeypatch.setattr(module, "_provided_0", lambda request: Unknown())
    with pytest.raises(LookupError, match="new"):
        asyncio.run(module.Adapter().price_of(region="north", units=2))


# ── open and refused ─────────────────────────────────────────────────────────


def test_without_the_package_the_adapter_stays_open(built):
    alone = _build(built.root, shs.BINDING)
    reasons = {
        u["obligation_ref"]: u["reason"]
        for u in alone.implementation.implementation_ir["unresolved"]
    }
    assert "composition_package_unresolved" in reasons["example.adapter/pricing"]
    assert "order" in reasons
    assert alone.package is None


def _refused(
    root: Path, store: Path, provider: Path, **edits: Any
) -> SemanticCompilerError:
    with pytest.raises(SemanticCompilerError) as error:
        _build(_service(root, store, **edits), shs.BINDING, provider)
    return error.value


def test_a_refused_composition_stops_the_product_build(store, provider, tmp_path):
    def promoted(t: dict[str, Any]) -> None:
        operation = t["adapters"]["outbound"][1]["composition"]["operations"][0]
        operation["outcomes"][1]["provider_outcomes"].remove("malformed")

    error = _refused(tmp_path / "p", store, provider, edit_topology=promoted)
    assert isinstance(error, InvalidSpec)
    assert error.diagnostics["adapters"] == {
        "example.adapter/pricing": [
            {
                "code": "composition_outcome_unmapped",
                "at": "price_of: malformed",
            }
        ]
    }


def test_a_composition_is_not_judged_over_a_refused_behavior(store, provider, tmp_path):
    error = _refused(
        tmp_path / "p",
        store,
        provider,
        edit_behavior=lambda d: d.update(unresolved=["who approves an order"]),
    )
    assert isinstance(error, UnsatisfiedPrecondition)
    assert "example.behavior/order@1" in error.diagnostics["refused"]


def test_a_parameter_that_was_not_passed_leaves_its_member_out(
    store, provider, tmp_path
):
    def notes(document: dict[str, Any]) -> None:
        note = {"sort": "string", "optional": True, "nullable": False}
        document["inputs"].append(
            {"name": "note", "from": "request", "path": ["note"], **note}
        )
        (operation,) = document["ports"][1]["operations"]
        operation["parameters"].append({"name": "note", "role": "value", **note})
        document["steps"][2]["read"]["arguments"]["note"] = {"var": "input.note"}

    def passed(t: dict[str, Any]) -> None:
        operation = t["adapters"]["outbound"][1]["composition"]["operations"][0]
        operation["request"]["record"]["note"] = {"parameter": "note"}

    root = _service(tmp_path / "p", store, edit_topology=passed, edit_behavior=notes)
    built = _build(root, shs.BINDING, provider)
    seen: list[Any] = []
    source = _content(built)[ADAPTER].decode()
    source = source.replace(
        "from example_pricing import quote", "from operator import neg"
    )
    path = tmp_path / "adapter_under_test.py"
    path.write_text(source)
    spec = importlib.util.spec_from_file_location("adapter_under_test", path)
    assert spec and spec.loader
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)

    class Priced:
        outcome, value = "priced", {}

    loaded._provided_0 = lambda request: seen.append(request) or Priced()
    asyncio.run(loaded.Adapter().price_of(region="north", units=1))
    asyncio.run(loaded.Adapter().price_of(region="north", units=1, note="soon"))
    assert seen == [
        {"region": "north", "units": 1},
        {"region": "north", "units": 1, "note": "soon"},
    ]


def test_a_refused_behavior_under_a_composition_says_what_to_correct(
    store, provider, tmp_path
):
    """CG-2, service attempt 8: the outcome is stated for a digest that covers only text."""

    def superfluous(document: dict[str, Any]) -> None:
        text = next(i for i in document["inputs"] if i["sort"] == "string")
        document["steps"].insert(
            0,
            {
                "derive": {
                    "name": "bound_id",
                    "sort": "digest",
                    "value": {
                        "op": "digest",
                        "canonicalization": "rfc8785",
                        "encoding": "prefixed",
                        "of": {"record": {"t": {"var": f"input.{text['name']}"}}},
                    },
                    "undigestible": {"outcome": document["invalid_input"]},
                }
            },
        )

    error = _refused(tmp_path / "p", store, provider, edit_behavior=superfluous)
    assert isinstance(error, UnsatisfiedPrecondition)
    ref = "example.behavior/order@1"
    record = error.diagnostics["behavior_contracts"][ref]
    assert record["reason"] == error.diagnostics["refused"][ref]
    (violation,) = record["violations"]
    assert violation["path"] == "$.steps[0].derive.undigestible"
    assert violation["failure_branch"]["state"] == "superfluous"
    assert violation["failure_branch"]["step"] == "bound_id"
    text = (tmp_path / "p" / record["source"]).read_text().splitlines()
    assert "undigestible" in text[violation["line"] - 1]
