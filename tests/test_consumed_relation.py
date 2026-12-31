"""A consumed package is judged by the relation the product declares, and the output says what was consumed.

``invoke`` is a remote call and ``provide_to`` points the other way: neither is a local use, so a package of a
product that is named with nothing else is refused. ``integrate``, no relation and a word nobody admitted are
open questions to the Foundation, not refusals. Synthetic layers only (``tests/synthetic_layers.py``).
"""

from __future__ import annotations

import contextlib
import io
from collections.abc import Callable
from typing import Any

import pytest
import synthetic_dependency_product as sdp
import synthetic_http_service as shs
from test_recursive_composition import ALPHA, BETA, Graph, _files

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.product.consumed_packages import consumed_products

COMMANDS = ("product-build", "package-build", "birth-closure")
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


@pytest.mark.parametrize(
    "relations",
    [("invoke",), ("provide_to",), ("invoke", "provide_to")],
    ids="+".join,
)
def test_a_product_named_for_no_local_use_gives_no_package(graph, relations):
    product = graph.write(BETA, topology=_related(*relations))
    for command in COMMANDS:
        code, report, out = graph.command(command, product, [graph.package(ALPHA)])
        assert code == 2, report
        assert report["typed_failure"].endswith("/UNSATISFIED_PRECONDITION")
        assert report["diagnostics"] == {
            "problem": "relation_is_no_local_use_of_the_product",
            "product_ref": ALPHA.product,
            "relations": list(relations),
        }
        assert not out.exists() or _files(out) == {}
        # The relation itself is sound: without the package the product builds.
        code, report, _ = graph.command(command, product, [])
        assert code == 0, report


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
def test_every_other_relation_builds_and_the_output_names_it(graph, relations, told):
    product = graph.write(BETA, topology=_related(*relations))
    for command in COMMANDS:
        code, report, out = graph.command(command, product, [graph.package(ALPHA)])
        assert code == 0, report
        assert report["consumed_products"] == [
            {
                "product_ref": ALPHA.product,
                "relations": told,
                "target_binding": DEPENDENCY,
            }
        ]
        # It stands in the output alone.
        assert not [n for n, raw in _files(out).items() if b"consumed_products" in raw]


def test_an_output_without_a_consumed_package_has_its_old_shape(graph):
    for command in COMMANDS:
        code, report, _ = graph.command(command, graph.product(BETA), [])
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
            e["product_ref"]: e["target_binding"] for e in report["consumed_products"]
        } == {ALPHA.product: DEPENDENCY, shs.PRODUCT: SERVICE}


def test_what_no_package_states_is_said_and_not_guessed(graph, tmp_path):
    record = {"product_ref": ALPHA.product, "manifest_digest": "sha256:" + "0" * 64}
    topology = {"relationships": {"products": [{"product_ref": ALPHA.product}]}}
    for packages in ([], [tmp_path], [graph.package(ALPHA)]):
        assert consumed_products(topology, [record], packages) == [
            {
                "product_ref": ALPHA.product,
                "relations": ["not_stated"],
                "target_binding": "not_stated",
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
