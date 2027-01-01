"""A consumed package is judged by the relation the product declares, and the output says what was consumed.

``invoke`` is a remote call and ``provide_to`` points the other way: neither is a local use, so a package of a
product that is named with nothing else is refused. ``integrate``, no relation and a word nobody admitted are
open questions to the Foundation, not refusals. Synthetic layers only (``tests/synthetic_layers.py``).
"""

from __future__ import annotations

import contextlib
import io
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import synthetic_behavior_node as sbn
import synthetic_dependency_product as sdp
import synthetic_http_service as shs
import synthetic_layers as sl
import yaml
from test_consumed_package_commands import _locked
from test_recursive_composition import ALPHA, BETA, Graph, _files, _run

from l9_semantic_compiler.cli import _composition, main
from l9_semantic_compiler.product.consumed_packages import consumed_products

# Every command that consumes a package; repo-contracts takes the argument only to refuse it.
COMMANDS = (
    "product-build",
    "package-build",
    "birth-closure",
    "implementation-build",
    "node-build",
)
DEPENDENCY = "l9.binding/python-dependency-package@2"
SERVICE = "l9.binding/python-http-service@1"


@pytest.fixture(scope="module")
def graph(tmp_path_factory) -> Graph:
    return Graph(tmp_path_factory.mktemp("relations"))


def _related(*relations: str | None) -> Callable[[dict[str, Any]], None]:
    """One entry of ``relationships.products`` for each relation, all of alpha; None states none."""

    def edit(topology: dict[str, Any]) -> None:
        topology["relationships"]["products"] = [
            {"product_ref": ALPHA.product, **({"relation": r} if r else {})}
            for r in relations
        ]

    return edit


def _product(
    graph: Graph, command: str, relations: tuple[str | None, ...]
) -> sdp.Product:
    """A product that needs alpha and names it with *relations*, of a kind *command* builds."""
    related = _related(*relations)
    if command != "node-build":
        return graph.write(BETA, topology=related)

    def needs(topology: dict[str, Any]) -> None:
        related(topology)
        topology["capabilities"]["requires"] = [
            {"capability_ref": ALPHA.capability, "contract_refs": [ALPHA.contract]}
        ]

    def pins(repository: dict[str, Any]) -> None:
        repository["packaging"]["runtime_dependencies"].append(sl.pin(ALPHA))

    root = graph.fresh("node")
    with contextlib.redirect_stdout(io.StringIO()):
        paths = sbn.write_product(root, "orders", topology=needs, repository=pins)
        _locked(paths, root, graph.authority)
    return sdp.Product(root, "", "example/orders", None)


def _command(
    graph: Graph, command: str, product: sdp.Product, *given: Path
) -> tuple[int, dict[str, Any], Path]:
    if command != "node-build":
        return graph.command(command, product, list(given))
    out = graph.fresh(command)
    argv = [command, "--source-root", str(product.root), "--output-dir", str(out)]
    # The catalog holds more than one binding for a node.
    argv += ["--target-binding", sbn.BINDING]
    for package in given:
        argv += ["--consumed-package", str(package)]
    return (*_run(argv), out)


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize(
    "relations",
    [("invoke",), ("provide_to",), ("invoke", "provide_to")],
    ids="+".join,
)
def test_a_product_named_for_no_local_use_gives_no_package(graph, relations, command):
    product = _product(graph, command, relations)
    code, report, out = _command(graph, command, product, graph.package(ALPHA))
    assert code == 2, report
    assert report["typed_failure"].endswith("/UNSATISFIED_PRECONDITION")
    assert report["diagnostics"] == {
        "problem": "relation_is_no_local_use_of_the_product",
        "product_ref": ALPHA.product,
        "relations": list(relations),
    }
    assert not out.exists() or _files(out) == {}
    # The relation itself is sound: without the package the product builds.
    code, report, _ = _command(graph, command, product)
    assert code == 0, report


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize(
    ("relations", "told"),
    [
        (("compose",), ["compose"]),
        (("integrate",), ["integrate"]),
        ((None,), ["not_stated"]),
        (("a_word_nobody_admitted",), ["a_word_nobody_admitted"]),
        (("invoke", "compose"), ["invoke", "compose"]),
        (("integrate", "provide_to"), ["integrate", "provide_to"]),
    ],
    ids=lambda value: "+".join(map(str, value)),
)
def test_every_other_relation_builds_and_the_output_names_it(
    graph, relations, told, command
):
    product = _product(graph, command, relations)
    code, report, out = _command(graph, command, product, graph.package(ALPHA))
    assert code == 0, report
    assert report["consumed_products"] == [
        {
            "product_ref": ALPHA.product,
            "relations": told,
            "target_binding": DEPENDENCY,
            "kind": "dependency",
            "kind_from": "target_binding",
        }
    ]
    # It stands in the output alone.
    assert not [n for n, raw in _files(out).items() if b"kind_from" in raw]


@pytest.mark.parametrize("command", COMMANDS)
def test_an_output_without_a_consumed_package_has_its_old_shape(graph, command):
    product = _product(graph, command, ("compose",))
    code, report, _ = _command(graph, command, product)
    assert code == 0, report
    assert not {"consumed_products", "consumed_packages"} & set(report)


def test_the_package_of_a_service_is_told_apart(graph):
    root = graph.fresh("service")
    with contextlib.redirect_stdout(io.StringIO()):
        shs.write_service(root, graph.authority)
    code, report, out = graph.command(
        "package-build", sdp.Product(root, "", "example/o", None), []
    )
    assert code == 0, report

    def needs(topology: dict[str, Any]) -> None:
        topology["relationships"]["products"].append(
            {"product_ref": shs.PRODUCT, "relation": "compose"}
        )
        topology["capabilities"]["requires"].append(
            {"capability_ref": shs.CAPABILITY, "contract_refs": [shs.ORDER]}
        )

    product = graph.write(
        BETA,
        topology=needs,
        repository=lambda r: r["packaging"]["runtime_dependencies"].append(
            "example-order-service==0.3.0"
        ),
    )
    given = [graph.package(ALPHA), out / "package"]
    for order in (given, given[::-1]):
        code, report, _ = graph.command("package-build", product, order)
        assert code == 0, report
        assert {
            e["product_ref"]: (e["kind"], e["target_binding"])
            for e in report["consumed_products"]
        } == {
            ALPHA.product: ("dependency", DEPENDENCY),
            shs.PRODUCT: ("service", SERVICE),
        }


@pytest.mark.parametrize(
    ("entry", "kind"),
    [
        ({"applies_to": {"product_kind": "website"}}, "website"),
        ({"applies_to": {"product_kind": ["website"]}}, "website"),
        ({"applies_to": {"product_kind": ["website", "service"]}}, None),
        ({"applies_to": {"product_kind": []}}, None),
        ({"applies_to": {}}, None),
        ({"applies_to": "website"}, None),
        ({}, None),
        # Not in the catalog. The name of the binding says "dependency" and decides nothing.
        (None, None),
    ],
)
def test_the_kind_is_the_one_the_catalog_states_and_never_the_name(graph, entry, kind):
    package = graph.package(ALPHA)
    record = {"product_ref": ALPHA.product, "manifest_digest": graph.digest(ALPHA)}
    asked = []

    def binding(ref: Any) -> dict[str, Any] | None:
        asked.append(ref)
        return entry

    (told,) = consumed_products({}, [record], [package], binding)
    assert asked == [DEPENDENCY]
    assert told["target_binding"] == DEPENDENCY
    assert (told["kind"], told["kind_from"]) == (
        (kind, "target_binding") if kind else ("not_stated", "not_stated")
    )


CATALOGS = (
    "binding_catalog.yaml",
    "implementation_ir.schema.yaml",
    "technology_capabilities.yaml",
)


DAMAGES = ("gone", "edited", "not_yaml", "not_pinned")


def _damage(root: Path, catalog: str, damage: str) -> None:
    path, lock = root / "authority" / catalog, root / "semantics.lock.yaml"
    if damage == "gone":
        path.unlink()
    elif damage == "edited":
        path.write_bytes(path.read_bytes() + b"# edited\n")
    elif damage == "not_yaml":
        path.write_text("a: [")
    else:
        pinned = yaml.safe_load(lock.read_text())
        del pinned["authority"]["current_global_sources"][catalog]
        lock.write_text(yaml.safe_dump(pinned))


@pytest.mark.parametrize("damage", DAMAGES)
def test_node_build_tells_of_a_catalog_damaged_from_the_start_and_then_refuses_it(
    graph, damage
):
    """It reports what it consumes before it asks for a binding, so its refusal stands beside the report."""
    product = _product(graph, "node-build", ("compose",))
    _damage(product.root, "binding_catalog.yaml", damage)
    code, report, _ = _command(graph, "node-build", product, graph.package(ALPHA))
    assert (code, report["status"]) == (2, "refused")
    (told,) = report["consumed_products"]
    assert (told["product_ref"], told["relations"]) == (ALPHA.product, ["compose"])
    assert (told["kind"], told["kind_from"]) == ("not_readable", "not_readable")
    assert report["typed_failure"].endswith("/UNRESOLVED_REFERENCE")
    assert "binding_catalog.yaml" in report["message"] + str(report["diagnostics"])


@pytest.mark.parametrize("catalog", CATALOGS)
@pytest.mark.parametrize("damage", DAMAGES)
def test_a_catalog_that_changed_since_the_build_is_told_and_refuses_nothing(
    graph, catalog, damage
):
    """Three commands refuse the package when the catalog was damaged from the start; node-build is the next test."""
    product, given = graph.write(BETA), [graph.package(ALPHA)]
    lock = product.root / "semantics.lock.yaml"
    topology = yaml.safe_load((product.root / "product-topology.yaml").read_text())
    code, report, out = graph.command("product-build", product, given)
    assert code == 0, report
    manifest = yaml.safe_load((out / "product-manifest.yaml").read_text())
    _damage(product.root, catalog, damage)
    (told,) = _composition(manifest["provenance"], topology, given, lock)[
        "consumed_products"
    ]
    readable = report["consumed_products"][0]
    assert told == {**readable, "kind": "not_readable", "kind_from": "not_readable"}
    # These three do not get that far: each refuses the package under such a lock.
    for command in ("product-build", "package-build", "implementation-build"):
        code, refused, _ = graph.command(command, product, given)
        assert code == 2 and "consumed_products" not in refused, refused


def _any_kind(_: Any) -> dict[str, Any]:
    return {"applies_to": {"product_kind": "dependency"}}


def test_what_no_package_states_is_said_and_not_guessed(graph, tmp_path):
    record = {"product_ref": ALPHA.product, "manifest_digest": "sha256:" + "0" * 64}
    topology = {"relationships": {"products": [{"product_ref": ALPHA.product}]}}
    for packages in ([], [tmp_path], [graph.package(ALPHA)]):
        assert consumed_products(topology, [record], packages, _any_kind) == [
            {
                "product_ref": ALPHA.product,
                "relations": ["not_stated"],
                "target_binding": "not_stated",
                "kind": "not_stated",
                "kind_from": "not_stated",
            }
        ]


@pytest.mark.parametrize("command", COMMANDS)
def test_the_help_says_what_is_checked_and_what_is_not(command, capsys):
    with pytest.raises(SystemExit) as left:
        main([command, "--help"])
    assert left.value.code == 0
    told = " ".join(capsys.readouterr().out.split())
    assert "Every byte is checked against the package's own evidence" in told
    assert "not who made it: its origin is not checked" in told
    assert "verified" not in told.rpartition("--consumed-package DIR")[2]
