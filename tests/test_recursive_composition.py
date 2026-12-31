"""Compiled packages in layers: a chain, a shared dependency, and what happens when one layer changes.

Every layer is a product of its own (``tests/synthetic_layers.py``), written, locked, committed and built through
the CLI. Its decision is generated and reads the layer below, so an answer is right only when every layer took
part. The answers are taken from the last closure alone: no source of a lower layer is on the path.

What the compiler does not refuse and might is no test here. It is written down, with the command that shows
it, in ``docs/campaigns/SCE-FULL-PRODUCT-REALIZATION-01/COMPOSITION-CENSUS.md``.
"""

from __future__ import annotations

import contextlib
import copy
import hashlib
import io
import itertools
import json
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import synthetic_dependency_product as sdp
import synthetic_http_service as shs
import synthetic_layers as sl
import yaml
from test_product import _canonical_authority_store

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import RevisionMismatch, SemanticCompilerError
from l9_semantic_compiler.product import consumed_packages
from l9_semantic_compiler.product.compiler import verify_package_build

ALPHA = sl.Layer("alpha", own=1, limit=30)
BETA = sl.Layer("beta", own=10, limit=15, upstream=(ALPHA,))
# alpha -> beta -> gamma
GAMMA = sl.Layer("gamma", own=100, limit=40, upstream=(BETA,), carried=(ALPHA,))
# alpha -> beta -> omega and alpha -> delta -> omega
DELTA = sl.Layer("delta", own=100, limit=20, upstream=(ALPHA,))
OMEGA = sl.Layer("omega", own=1000, limit=50, upstream=(BETA, DELTA), carried=(ALPHA,))

# Imports one closure as a consumer would and answers questions with it. Run on its own, with nothing else on the
# path: argv is the closure, the import package, its operation and a JSON list of units.
_ASK = """
import asyncio, importlib, json, sys
from pathlib import Path

closure, package, name, units = Path(sys.argv[1]), sys.argv[2], sys.argv[3], json.loads(sys.argv[4])
sys.path[:0] = [str(closure / "subject"), *(str(p) for p in sorted(closure.glob("consumed/*/src")))]
operation = getattr(importlib.import_module(f"{package}.calls"), name)
adapters = importlib.import_module(f"{package}.adapters")
ports = {k: v for k, v in vars(adapters).items() if k.endswith("Port")}


def lower(port, asked):
    outcome, fields = asyncio.run(port().answer(units=asked))
    return fields.get("amount", outcome)


said = []
for asked in units:
    answer = operation({"units": asked})
    said.append(
        {
            "own": answer["value"].get("amount", answer["value"].get("code")),
            **{k: lower(v, asked) for k, v in ports.items()},
        }
    )
loaded = {
    m.split(".")[0]: str(Path(v.__file__).resolve().relative_to(closure.resolve()).parts[:2])
    for m, v in list(sys.modules.items())
    if m.startswith("layer_") and "." not in m
}
print(json.dumps({"said": said, "loaded": loaded}))
"""


def _run(argv: list[str]) -> tuple[int, dict[str, Any]]:
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        code = main(argv)
    return code, yaml.safe_load(printed.getvalue())


class Graph:
    """Builds each layer once, over the packages of the layers it names, always the lowest first."""

    def __init__(self, base: Path) -> None:
        self.base = base
        self.authority = _canonical_authority_store(base / "authority")
        self.products: dict[sl.Layer, sdp.Product] = {}
        self.packages: dict[sl.Layer, Path] = {}
        self.closures: dict[sl.Layer, Path] = {}
        self.count = 0

    def fresh(self, name: str) -> Path:
        self.count += 1
        return self.base / f"{self.count}-{name}"

    def write(self, layer: sl.Layer, **edits: Any) -> sdp.Product:
        with contextlib.redirect_stdout(io.StringIO()):
            return sl.write(layer, self.fresh(layer.name), self.authority, **edits)

    def product(self, layer: sl.Layer) -> sdp.Product:
        if layer not in self.products:
            self.products[layer] = self.write(layer)
        return self.products[layer]

    def package(self, layer: sl.Layer) -> Path:
        if layer not in self.packages:
            consumed = [self.package(u) for u in layer.consumed]
            code, report, out = self.command(
                "package-build", self.product(layer), consumed
            )
            assert code == 0, report
            self.packages[layer] = out / "package"
        return self.packages[layer]

    def closure(self, layer: sl.Layer) -> Path:
        if layer not in self.closures:
            consumed = [self.package(u) for u in layer.consumed]
            code, report, out = self.command(
                "birth-closure", self.product(layer), consumed
            )
            assert code == 0, report
            self.closures[layer] = out / "conformance"
        return self.closures[layer]

    def command(
        self, name: str, product: sdp.Product, consumed: list[Path]
    ) -> tuple[int, dict[str, Any], Path]:
        out = self.fresh(name)
        return (
            *_run(sl.arguments(name, product, self.authority, out, consumed)),
            out,
        )

    def digest(self, layer: sl.Layer) -> str:
        return digest(sl.manifest(self.package(layer)))

    def ask(self, layer: sl.Layer, *units: int) -> tuple[list[dict], dict[str, str]]:
        script = self.base / "ask.py"
        script.write_text(_ASK)
        done = subprocess.run(
            [
                *(sys.executable, "-I", str(script), str(self.closure(layer))),
                *(layer.package, layer.name, json.dumps(units)),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert done.returncode == 0, done.stderr
        answer = json.loads(done.stdout)
        return answer["said"], answer["loaded"]


@pytest.fixture(scope="module")
def graph(tmp_path_factory) -> Graph:
    return Graph(tmp_path_factory.mktemp("layers"))


def _files(root: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()
    }


def _records(package: Path) -> dict[str, str]:
    consumed = sl.manifest(package).get("consumed_packages") or []
    return {c["product_ref"]: c["manifest_digest"] for c in consumed}


# ── three layers ─────────────────────────────────────────────────────────────


def test_a_chain_of_three_answers_with_every_layer(graph):
    said, loaded = graph.ask(GAMMA, 12, 17, 35, 45)
    assert said == [
        # 12 + 1, and 10 more, and 100 more.
        {"own": 123, "BetaPort": 23, "AlphaPort": 13},
        # Only the middle layer takes fewer than 17, and the top one says that it was declined.
        {"own": "UPSTREAM_DECLINED", "BetaPort": "declined", "AlphaPort": 18},
        {"own": "UPSTREAM_DECLINED", "BetaPort": "declined", "AlphaPort": "declined"},
        # The top layer's own rule, before it asks anybody.
        {
            "own": "GAMMA_TAKES_LESS",
            "BetaPort": "declined",
            "AlphaPort": "declined",
        },
    ]
    # Each lower layer ran from the package the closure carries for it.
    assert loaded == {
        "layer_gamma": "('subject', 'layer_gamma')",
        "layer_alpha": "('consumed', '0')",
        "layer_beta": "('consumed', '1')",
    }


def test_each_layer_binds_exactly_the_packages_below_it(graph):
    assert _records(graph.package(ALPHA)) == {}
    assert _records(graph.package(BETA)) == {"example/alpha": graph.digest(ALPHA)}
    bound = {"example/alpha": graph.digest(ALPHA), "example/beta": graph.digest(BETA)}
    assert _records(graph.package(GAMMA)) == bound
    closure = json.loads((graph.closure(GAMMA) / "closure.json").read_text())
    assert closure["schema"] == "l9.conformance-closure/v3"
    assert {
        c["product_ref"]: c["manifest_digest"] for c in closure["consumed_packages"]
    } == bound
    receipt = yaml.safe_load(
        (graph.package(GAMMA) / "evidence/compilation-receipt.yaml").read_text()
    )
    digests = {e["digest"] for e in receipt["inputs"]}
    assert set(bound.values()) <= digests


def test_six_layers_compose_when_each_is_given_all_below_it(graph):
    layers: list[sl.Layer] = []
    for depth, name in enumerate(("one", "two", "three", "four", "five", "six")):
        layers.append(
            sl.Layer(
                name, 10**depth, 60, tuple(layers[-1:]), carried=tuple(layers[:-1])
            )
        )
    (said,), loaded = graph.ask(layers[-1], 0)
    assert said["own"] == 111111
    assert len(loaded) == 6


# ── a shared dependency ──────────────────────────────────────────────────────


def test_a_shared_dependency_is_bound_once_and_both_paths_answer(graph):
    said, loaded = graph.ask(OMEGA, 12, 17)
    assert said == [
        {"own": 1136, "BetaPort": 23, "DeltaPort": 113, "AlphaPort": 13},
        # One path declines, the other would have answered.
        {
            "own": "UPSTREAM_DECLINED",
            "BetaPort": "declined",
            "DeltaPort": 118,
            "AlphaPort": 18,
        },
    ]
    assert len(loaded) == 4
    closure = json.loads((graph.closure(OMEGA) / "closure.json").read_text())
    bound = [c["product_ref"] for c in closure["consumed_packages"]]
    assert bound == ["example/alpha", "example/beta", "example/delta"]
    # The two branches were compiled against the one package the product itself names.
    shared = {"example/alpha": graph.digest(ALPHA)}
    assert _records(graph.package(BETA)) == _records(graph.package(DELTA)) == shared


@pytest.mark.parametrize(
    ("changed", "own", "beta", "delta"),
    [
        pytest.param(
            replace(OMEGA, upstream=(replace(BETA, own=20), DELTA)),
            1146,
            33,
            113,
            id="only-beta",
        ),
        pytest.param(
            replace(OMEGA, upstream=(BETA, replace(DELTA, limit=10))),
            "UPSTREAM_DECLINED",
            23,
            "declined",
            id="only-delta",
        ),
    ],
)
def test_a_change_on_one_path_leaves_the_other(graph, changed, own, beta, delta):
    ((said,), _) = graph.ask(changed, 12)
    assert said == {"own": own, "BetaPort": beta, "DeltaPort": delta, "AlphaPort": 13}


# ── a changed upstream rule ──────────────────────────────────────────────────

LOUDER = replace(ALPHA, own=3)


def _over(layer: sl.Layer, lowest: sl.Layer) -> sl.Layer:
    """*layer* with *lowest* in place of alpha, wherever it is used below."""
    if layer.name == lowest.name:
        return lowest
    return replace(
        layer,
        upstream=tuple(_over(u, lowest) for u in layer.upstream),
        carried=tuple(_over(u, lowest) for u in layer.carried),
    )


def test_a_changed_rule_makes_every_descendant_stale(graph):
    changed = graph.package(LOUDER)
    for layer in (BETA, DELTA, GAMMA, OMEGA):
        verify_package_build(
            graph.package(layer), consumed_packages=[graph.package(ALPHA)]
        )
        with pytest.raises(RevisionMismatch) as stale:
            verify_package_build(graph.package(layer), consumed_packages=[changed])
        assert stale.value.diagnostics == {
            "product_ref": "example/alpha",
            "compiled_against": graph.digest(ALPHA),
            "observed": graph.digest(LOUDER),
        }
    # The package a finished closure carries is stale in the same way.
    closed = graph.closure(OMEGA) / "package"
    with pytest.raises(RevisionMismatch):
        verify_package_build(closed, consumed_packages=[changed])


def test_a_rebuild_in_order_carries_the_change_along_both_paths(graph):
    ((said,), _) = graph.ask(_over(OMEGA, LOUDER), 12)
    # Two more from the lowest layer, once through each branch.
    assert said == {"own": 1140, "BetaPort": 25, "DeltaPort": 115, "AlphaPort": 15}
    ((said,), _) = graph.ask(_over(GAMMA, LOUDER), 12)
    assert said["own"] == 125


def test_only_what_names_the_changed_package_differs_after_the_rebuild(graph):
    before, after = (
        _files(graph.package(BETA)),
        _files(graph.package(_over(BETA, LOUDER))),
    )
    assert set(before) == set(after)
    assert {name for name in before if before[name] != after[name]} == {
        "evidence/artifact-manifest.yaml",
        "evidence/compilation-receipt.yaml",
        "src/layer_beta/__init__.py",  # its header names the ImplementationIR
    }


@pytest.mark.parametrize("layer", [ALPHA, OMEGA], ids=lambda layer: layer.name)
def test_the_same_inputs_give_the_same_bytes_elsewhere(graph, layer):
    """An unrelated change rebuilds nothing: another folder, another commit, the same package."""
    consumed = [graph.package(u) for u in layer.consumed]
    code, report, out = graph.command("package-build", graph.write(layer), consumed)
    assert code == 0, report
    assert _files(out / "package") == _files(graph.package(layer))


# ── what is refused, and where ───────────────────────────────────────────────


def _no_output(out: Path) -> bool:
    return not (out / "package").exists() and not (out / "conformance").exists()


@pytest.mark.parametrize(
    ("layer", "consumed", "needs"),
    [
        pytest.param(GAMMA, (BETA,), ALPHA, id="missing"),
        pytest.param(GAMMA, (BETA, LOUDER), ALPHA, id="changed-since"),
        pytest.param(
            OMEGA,
            (BETA, _over(DELTA, LOUDER), ALPHA),
            LOUDER,
            id="branches-that-disagree",
        ),
        pytest.param(
            OMEGA,
            (BETA, _over(DELTA, LOUDER), LOUDER),
            ALPHA,
            id="branches-that-disagree-the-other-way",
        ),
    ],
)
def test_a_closure_needs_the_very_package_a_consumed_one_was_built_against(
    graph, layer, consumed, needs
):
    given = [graph.package(u) for u in consumed]
    code, report, out = graph.command("birth-closure", graph.product(layer), given)
    assert code == 2 and _no_output(out)
    (refusal,) = report["diagnostics"]["refusals"]
    assert refusal["code"] == "consumed_package_needs_another_package"
    assert f"example/alpha at {graph.digest(needs)}" in refusal["detail"]


def test_a_missing_direct_package_is_reported_and_not_assumed(graph):
    """Recorded decision (docs/adr/0025, point 3): no refusal, and nobody is named as the provider."""
    given = [graph.package(ALPHA)]
    code, report, out = graph.command("birth-closure", graph.product(GAMMA), given)
    assert code == 0
    assert report["required_capabilities"] == [
        {"capability_ref": "example.capability/beta", "provided_by": None},
        {"capability_ref": "example.capability/alpha", "provided_by": "example/alpha"},
    ]
    closure = json.loads((out / "conformance/closure.json").read_text())
    assert [c["product_ref"] for c in closure["consumed_packages"]] == ["example/alpha"]


def _edited(package: Path) -> None:
    module = package / "src/layer_alpha/behavior_alpha.py"
    module.write_text(module.read_text() + "\n# edited\n")


def _without_a_module(package: Path) -> None:
    (package / "src/layer_alpha/behavior_alpha.py").unlink()


def _with_a_stray_file(package: Path) -> None:
    (package / "src/layer_alpha/extra.py").write_text("x = 1\n")


def _edited_manifest(package: Path) -> None:
    path = package / "evidence/artifact-manifest.yaml"
    path.write_text(path.read_text().replace(sl.VERSION, "0.1.1"))


@pytest.mark.parametrize(
    ("damage", "message"),
    [
        (_edited, "generated artifact does not match its recorded digest"),
        (_without_a_module, "generated artifact does not match its recorded digest"),
        (
            _with_a_stray_file,
            "package directory holds entries its manifest does not attest",
        ),
        (
            _edited_manifest,
            "package artifact manifest does not match its compilation receipt",
        ),
    ],
)
def test_a_damaged_package_stops_the_layer_above(
    graph, damage: Callable[[Path], None], message
):
    package = graph.fresh("damaged")
    shutil.copytree(graph.package(ALPHA), package)
    damage(package)
    code, report, out = graph.command("package-build", graph.product(BETA), [package])
    assert code == 2 and _no_output(out)
    assert report["message"] == message
    assert report["typed_failure"].endswith("/REVISION_MISMATCH")


def test_the_evidence_of_another_build_does_not_fit_a_package(graph):
    """A stale manifest: whole, sealed and true, of another build of the same product."""
    package = graph.fresh("stale")
    shutil.copytree(graph.package(ALPHA), package)
    shutil.copytree(
        graph.package(LOUDER) / "evidence", package / "evidence", dirs_exist_ok=True
    )
    code, report, out = graph.command("package-build", graph.product(BETA), [package])
    assert code == 2 and _no_output(out)
    assert report["typed_failure"].endswith("/REVISION_MISMATCH")


def _later_contract(topology: dict[str, Any]) -> None:
    (need,) = topology["capabilities"]["requires"]
    need["contract_refs"] = ["example.contract/alpha@2"]


@pytest.mark.parametrize(
    ("problem", "layer", "consumed", "edits"),
    [
        pytest.param(
            "runtime_dependencies_do_not_pin_the_package",
            BETA,
            (replace(ALPHA, version="0.2.0"),),
            {},
            id="another-version",
        ),
        pytest.param(
            "package_does_not_offer_a_required_contract",
            BETA,
            (ALPHA,),
            {"topology": _later_contract},
            id="another-contract",
        ),
        pytest.param(
            "package_is_given_twice", BETA, (ALPHA, ALPHA), {}, id="the-same-twice"
        ),
        pytest.param(
            "package_is_given_twice",
            BETA,
            (ALPHA, LOUDER),
            {},
            id="two-builds-of-one-product",
        ),
        pytest.param(
            "product_is_not_in_relationships_products",
            ALPHA,
            (BETA,),
            {},
            id="undeclared",
        ),
    ],
)
def test_a_package_that_does_not_fit_stops_the_layer(
    graph, problem, layer, consumed, edits
):
    given = [graph.package(u) for u in consumed]
    product = graph.write(layer, **edits) if edits else graph.product(layer)
    code, report, out = graph.command("package-build", product, given)
    assert code == 2 and _no_output(out)
    assert report["diagnostics"]["problem"] == problem


def test_a_cycle_has_no_closure(graph):
    """Each half can be built over an older build of the other, and no closure binds the two together."""
    needs_beta = graph.write(replace(ALPHA, carried=(BETA,)))
    code, report, out = graph.command("package-build", needs_beta, [])
    assert code == 0, report
    code, report, over = graph.command(
        "package-build", graph.product(BETA), [out / "package"]
    )
    assert code == 0, report
    code, report, closed = graph.command(
        "birth-closure", needs_beta, [over / "package"]
    )
    assert code == 2 and _no_output(closed)
    (refusal,) = report["diagnostics"]["refusals"]
    assert refusal["code"] == "consumed_package_needs_another_package"


# ── what fits alone and not together (docs/adr/0042) ─────────────────────────

# Offers alpha's capability under alpha's contract.
RIVAL = sl.Layer("rival", own=5, limit=30, offers="alpha")
# Ships under alpha's import name.
NAMESAKE = sl.Layer("namesake", own=7, limit=30, module="layer_alpha")
COMMANDS = ("product-build", "package-build", "birth-closure")


def _one_need(topology: dict[str, Any]) -> None:
    """One requirement for the one capability that two products offer."""
    topology["capabilities"]["requires"] = topology["capabilities"]["requires"][:1]


def _refused(
    graph: Graph,
    product: sdp.Product,
    given: Sequence[Path],
    commands: Iterable[str] = COMMANDS,
) -> dict[str, Any]:
    """The one report every command gives of *given*, in whatever order."""
    told: list[dict[str, Any]] = []
    for command, order in itertools.product(commands, itertools.permutations(given)):
        code, report, out = graph.command(command, product, list(order))
        assert code == 2, report
        assert _no_output(out) and not (out / "product").exists()
        told.append(report)
    assert all(report == told[0] for report in told)
    return told[0]


def test_two_products_that_provide_one_contract_are_refused(graph):
    product = graph.write(replace(BETA, carried=(RIVAL,)), topology=_one_need)
    report = _refused(graph, product, [graph.package(ALPHA), graph.package(RIVAL)])
    assert report["typed_failure"].endswith("/AMBIGUOUS_SEMANTICS")
    for name in ("example/alpha", "example/rival", ALPHA.contract):
        assert name in report["message"]
    assert report["diagnostics"] == {
        "problem": "two_packages_provide_one_contract",
        "capability_ref": ALPHA.capability,
        "contract_refs": [ALPHA.contract],
        "product_refs": ["example/alpha", "example/rival"],
    }


def test_two_packages_with_one_import_name_are_refused(graph):
    product = graph.product(replace(BETA, carried=(NAMESAKE,), own=11))
    report = _refused(graph, product, [graph.package(ALPHA), graph.package(NAMESAKE)])
    for name in ("example/alpha", "example/namesake", "layer_alpha"):
        assert name in report["message"]
    assert report["diagnostics"] == {
        "problem": "two_packages_have_one_import_name",
        "import_package": "layer_alpha",
        "product_refs": ["example/alpha", "example/namesake"],
    }


def test_two_packages_with_one_distribution_name_are_refused(graph):
    """Two spellings of one name are one distribution, and one pin of the product names both."""
    echo = sl.Layer("echo", own=7, limit=30)
    name = sl.distribution(ALPHA)

    def distributed_as_alpha(repository: dict[str, Any]) -> None:
        repository["packaging"]["distribution_name"] = name.replace("-", "_").upper()

    def pins_the_name_once(repository: dict[str, Any]) -> None:
        repository["packaging"]["runtime_dependencies"] = [sl.pin(ALPHA)]

    code, report, out = graph.command(
        "package-build", graph.write(echo, repository=distributed_as_alpha), []
    )
    assert code == 0, report
    product = graph.write(replace(BETA, carried=(echo,)), repository=pins_the_name_once)
    report = _refused(graph, product, [graph.package(ALPHA), out / "package"])
    for told in ("example/alpha", "example/echo", name):
        assert told in report["message"]
    assert report["diagnostics"] == {
        "problem": "two_packages_have_one_distribution_name",
        "distribution": name,
        "product_refs": ["example/alpha", "example/echo"],
    }


LATER = replace(ALPHA, version="0.2.0")


@pytest.mark.parametrize(
    ("layer", "consumed", "builds"),
    [
        pytest.param(
            GAMMA,
            (BETA, LOUDER),
            {LOUDER: ["--consumed-package"], ALPHA: ["example/beta"]},
            id="another-build-is-given",
        ),
        pytest.param(
            GAMMA,
            (BETA, LATER),
            {LATER: ["--consumed-package"], ALPHA: ["example/beta"]},
            id="another-version-is-given",
        ),
        pytest.param(
            OMEGA,
            (BETA, _over(DELTA, LOUDER), ALPHA),
            {ALPHA: ["--consumed-package", "example/beta"], LOUDER: ["example/delta"]},
            id="one-branch-differs",
        ),
        pytest.param(
            OMEGA,
            (BETA, _over(DELTA, LOUDER)),
            {ALPHA: ["example/beta"], LOUDER: ["example/delta"]},
            id="two-branches-and-the-package-is-not-given",
        ),
    ],
)
def test_two_builds_of_a_shared_package_are_refused(graph, layer, consumed, builds):
    pins = LATER in consumed
    product = (
        graph.write(replace(GAMMA, carried=(LATER,))) if pins else graph.product(layer)
    )
    report = _refused(graph, product, [graph.package(u) for u in consumed])
    assert report["typed_failure"].endswith("/REVISION_MISMATCH")
    told = report["diagnostics"]
    assert told["problem"] == "one_package_is_composed_in_two_builds"
    assert told["product_ref"] == "example/alpha"
    assert {
        (b["manifest_digest"], b["version"], *b["brought_by"]) for b in told["builds"]
    } == {(graph.digest(b), b.version, *by) for b, by in builds.items()}
    assert "example/alpha" in report["message"]
    for build, by in builds.items():
        assert graph.digest(build) in report["message"]
        assert all(name in report["message"] for name in by)
    assert {r["code"] for r in told["refusals"]} == {
        "consumed_package_needs_another_package"
    }


def test_a_shared_package_nobody_gave_is_left_to_the_closure(graph):
    """One build of it is known and none is given: nothing disagrees before the closure asks for it."""
    given = [graph.package(BETA)]
    code, report, _ = graph.command("package-build", graph.product(GAMMA), given)
    assert code == 0, report
    code, report, out = graph.command("birth-closure", graph.product(GAMMA), given)
    assert code == 2 and _no_output(out)
    assert "problem" not in report["diagnostics"]


@pytest.mark.parametrize("layer", [GAMMA, OMEGA], ids=lambda layer: layer.name)
def test_the_order_of_the_packages_changes_no_byte(graph, layer):
    """The controls: a chain, and a shared dependency below products with contracts of their own."""
    given = [graph.package(u) for u in layer.consumed]
    for command in ("package-build", "birth-closure"):
        built = []
        for order in (given, given[::-1]):
            code, report, out = graph.command(command, graph.product(layer), order)
            assert code == 0, report
            built.append((_files(out), report))
        assert built[0] == built[1]


# ── the last layer as a service ──────────────────────────────────────────────


def _composes_beta(topology: dict[str, Any]) -> None:
    topology["capabilities"]["requires"] = [
        {"capability_ref": BETA.capability, "contract_refs": [BETA.contract]}
    ]
    topology["relationships"]["products"] = [
        {"product_ref": BETA.product, "relation": "compose"}
    ]
    adapter = topology["adapters"]["outbound"][1]
    del adapter["implementation_ref"]
    del topology["ports"]["outbound"][1]["implementation_ref"]
    adapter["composition"] = {
        "product_ref": BETA.product,
        "operations": [
            {
                "operation": "price_of",
                "surface": "beta",
                "request": {"record": {"units": {"parameter": "units"}}},
                "outcomes": [
                    {
                        "provider_outcomes": ["answered"],
                        "outcome": "judged",
                        "fields": {"accepted": {"const": True}},
                    }
                ],
            }
        ],
    }


def _pins_beta(repository: dict[str, Any]) -> None:
    repository["packaging"]["runtime_dependencies"].append(sl.pin(BETA))
    del repository["node_runtime"]["objects"][1]


def test_a_service_composes_no_layer_that_needs_a_port_itself(graph):
    """The admitted law refuses it, so a generated adapter reaches one package deep and no further."""
    root = graph.fresh("service")
    with contextlib.redirect_stdout(io.StringIO()):
        shs.write_service(
            root,
            graph.authority,
            edit_topology=_composes_beta,
            edit_repository=_pins_beta,
        )
    product = sdp.Product(root, "", "example/order-service", None)
    code, report, out = graph.command("package-build", product, [graph.package(BETA)])
    assert code == 2 and _no_output(out)
    assert report["diagnostics"]["adapters"] == {
        "example.adapter/pricing": [
            {"code": "composition_surface_not_composable", "at": "beta"}
        ]
    }


TWIN = "example/other-pricing"


def _twin(topology: dict[str, Any]) -> None:
    """Another product with the capability, the contract and the surface of the pricing one."""
    shs._provides(topology)
    topology["product"]["id"] = TWIN
    dimensions = topology["identity"]["dimensions"]
    dimensions["product"]["identity_ref"] = TWIN
    dimensions["release"]["identity_ref"] = f"{TWIN}.release"


def _twin_repository(repository: dict[str, Any]) -> None:
    shs._provider_repository(repository)
    repository["product_binding"]["product_ref"] = repository["repository"]["id"] = TWIN
    packaging = repository["packaging"]
    packaging.update(
        distribution_name="example-other-pricing", import_package="other_pricing"
    )
    packaging["build_system"]["packages"] = ["other_pricing"]


@pytest.fixture(scope="module")
def pricing(graph) -> list[Path]:
    """The packages of two products that both provide the quote."""
    (carried,) = shs._composition_base()["packages"]
    (document,) = carried["documents"].values()
    packages = []
    for topology, repository in (
        (shs._provides, shs._provider_repository),
        (_twin, _twin_repository),
    ):
        root = graph.fresh("pricing")
        with contextlib.redirect_stdout(io.StringIO()):
            shs.write_service(
                root,
                graph.authority,
                document=document,
                edit_topology=topology,
                edit_repository=repository,
            )
        product = sdp.Product(root, "", "example/pricing", None)
        code, report, out = graph.command("package-build", product, [])
        assert code == 0, report
        packages.append(out / "package")
    return packages


def _service_over_both(
    graph: Graph,
    edit: Callable[[dict[str, Any]], None],
    behavior: Callable[[dict[str, Any]], None] | None = None,
) -> Any:
    def topology(t: dict[str, Any]) -> None:
        shs.composes(t)
        t["relationships"]["products"].append(
            {"product_ref": TWIN, "relation": "compose"}
        )
        edit(t)

    def repository(r: dict[str, Any]) -> None:
        shs.pins(r)
        r["packaging"]["runtime_dependencies"].append("example-other-pricing==1.2.0")

    root = graph.fresh("service")
    with contextlib.redirect_stdout(io.StringIO()):
        shs.write_service(
            root,
            graph.authority,
            edit_behavior=behavior,
            edit_topology=topology,
            edit_repository=repository,
        )
    return sdp.Product(root, "", "example/order-service", None)


@pytest.mark.parametrize("meant", [shs.PROVIDER, TWIN])
def test_a_composition_says_which_of_two_providers_is_meant(graph, pricing, meant):
    """It is the one declaration that names a product for a call (docs/adr/0042)."""

    def names(t: dict[str, Any]) -> None:
        t["adapters"]["outbound"][1]["composition"]["product_ref"] = meant

    product = _service_over_both(graph, names)
    built = []
    for order in (pricing, pricing[::-1]):
        code, report, out = graph.command("package-build", product, order)
        assert code == 0, report
        assert report["required_capabilities"] == [
            {"capability_ref": shs.PROVIDED, "provided_by": meant}
        ]
        built.append(_files(out))
    assert built[0] == built[1]


def _another_adapter_states_the_contract(topology: dict[str, Any]) -> None:
    topology["adapters"]["outbound"][0]["contract_refs"] = [shs.QUOTE]


def _the_port_of_another_adapter_states_the_capability(t: dict[str, Any]) -> None:
    t["ports"]["outbound"][0]["capability_ref"] = shs.PROVIDED


@pytest.mark.parametrize(
    "edit",
    [
        _another_adapter_states_the_contract,
        _the_port_of_another_adapter_states_the_capability,
    ],
)
def test_source_of_the_product_that_may_call_either_leaves_it_open(
    graph, pricing, edit
):
    product = _service_over_both(graph, edit)
    report = _refused(graph, product, pricing, ("package-build",))
    assert report["diagnostics"]["problem"] == "two_packages_provide_one_contract"
    assert report["diagnostics"]["product_refs"] == [TWIN, shs.PROVIDER]


@pytest.fixture(scope="module")
def pricing_with_two_surfaces(graph) -> list[Path]:
    """The two pricing products, each with a second surface under the one contract."""
    ref = "example.behavior/reprice@1"
    (carried,) = shs._composition_base()["packages"]
    (document,) = carried["documents"].values()
    second = json.loads(json.dumps(document))
    second["contract"]["ref"], second["operation"]["ref"] = ref, "reprice"

    def built(topology: sdp.Edit, repository: sdp.Edit) -> Path:
        root = graph.fresh("pricing-two")
        file = root / "behavior/reprice.yaml"

        def declares(t: dict[str, Any]) -> None:
            topology(t)
            surfaces = t["interfaces"]["public_programmatic_surfaces"]
            surfaces.append(
                {**surfaces[0], "id": "reprice", "behavior_contract_ref": ref}
            )
            digest_of = f"sha256:{hashlib.sha256(file.read_bytes()).hexdigest()}"
            t["contracts"]["behavior"].append({"ref": ref, "digest": digest_of})

        def locates(r: dict[str, Any]) -> None:
            repository(r)
            domain = r["source_surfaces"]["authoritative"]["domain"]
            (own,) = [e for e in domain if "behavior/order.yaml" in str(e)]
            own = json.loads(json.dumps(own).replace("/order.yaml", "/reprice.yaml"))
            domain.append({**own, "coordinate": ref})

        with contextlib.redirect_stdout(io.StringIO()):
            shs.write_service(
                root,
                graph.authority,
                document=document,
                edit_topology=declares,
                edit_repository=locates,
                more_source=lambda _: shs._dump(file, second),
            )
        product = sdp.Product(root, "", "example/pricing", None)
        code, report, out = graph.command("package-build", product, [])
        assert code == 0, report
        return out / "package"

    return [
        built(shs._provides, shs._provider_repository),
        built(_twin, _twin_repository),
    ]


@pytest.mark.parametrize("meant", [shs.PROVIDER, TWIN])
def test_a_composition_of_either_surface_of_a_contract_says_which_is_meant(
    graph, pricing_with_two_surfaces, meant
):
    """Audit of #287 (F287-1): the composition names the product, and its surface is under the contract."""

    def names(t: dict[str, Any]) -> None:
        t["adapters"]["outbound"][1]["composition"]["product_ref"] = meant

    product = _service_over_both(graph, names)
    code, report, _ = graph.command("package-build", product, pricing_with_two_surfaces)
    assert code == 0, report["message"]
    assert report["required_capabilities"] == [
        {"capability_ref": shs.PROVIDED, "provided_by": meant}
    ]


# Reads a topology and records as JSON and prints what is required of whom, or the refusal, in a process of its own.
_REPORT = """
import json, sys
sys.path.insert(0, sys.argv[1])  # the same compiler as the caller's
from l9_semantic_compiler.engine.errors import SemanticCompilerError
from l9_semantic_compiler.product.consumed_packages import required_capabilities

given = json.load(sys.stdin)
try:
    said = required_capabilities(given["topology"], given["consumed"])
except SemanticCompilerError as exc:
    said = exc.diagnostics["problem"]
print(json.dumps(said))
"""


@pytest.mark.parametrize("both", [False, True], ids=["one-composed", "both-composed"])
def test_the_report_made_from_records_is_the_same_in_another_process(
    graph, pricing_with_two_surfaces, both
):
    """Audit of #287 (F287-3): what an earlier call in this process left behind decides no answer."""

    def names(t: dict[str, Any]) -> None:
        t["adapters"]["outbound"][1]["composition"]["product_ref"] = TWIN

    product = _service_over_both(graph, names)
    code, report, _ = graph.command("package-build", product, pricing_with_two_surfaces)
    assert code == 0, report["message"]
    topology = yaml.safe_load((product.root / "product-topology.yaml").read_text())
    if both:
        # Each product composed once, each through another surface: neither one is the provider.
        first = topology["adapters"]["outbound"][1]
        second = copy.deepcopy(first)
        second["adapter_ref"] += "-second"
        second["composition"]["product_ref"] = shs.PROVIDER
        for operation in second["composition"]["operations"]:
            operation["surface"] = "reprice"
        topology["adapters"]["outbound"].append(second)
    given = {"topology": topology, "consumed": report["consumed_packages"]}

    compiler = Path(consumed_packages.__file__).parents[2]

    def told(script: str) -> Any:
        done = subprocess.run(
            [sys.executable, "-c", script, str(compiler)],
            input=json.dumps(given),
            capture_output=True,
            text=True,
            check=False,
        )
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout)

    try:
        here: Any = consumed_packages.required_capabilities(topology, given["consumed"])
    except SemanticCompilerError as exc:
        here = exc.diagnostics["problem"]
    expected = [{"capability_ref": shs.PROVIDED, "provided_by": TWIN}]
    assert here == ("two_packages_provide_one_contract" if both else expected)
    assert told(_REPORT) == here


def test_a_malformed_contract_list_is_refused_and_not_a_crash(graph, pricing):
    """Audit of #287 (F287-2): one provider or two, the command answers with a report."""

    def malformed(t: dict[str, Any]) -> None:
        t["adapters"]["outbound"][0]["contract_refs"] = [{"ref": shs.QUOTE}]

    product = _service_over_both(graph, malformed)
    code, report, out = graph.command("package-build", product, pricing)
    assert code == 2 and report["message"]
    assert _no_output(out)


BIDS = "example.contract/bid@1"
BIDDING = "example.capability/bidding"


def _pricing_with(
    graph: Graph,
    provides: Callable[[dict[str, Any]], None],
    locates: Callable[[dict[str, Any]], None],
    *surfaces: tuple[str, str],
) -> Path:
    """The package of a pricing product with more surfaces, (id, capability), all under the bid contract."""
    (carried,) = shs._composition_base()["packages"]
    (document,) = carried["documents"].values()
    root = graph.fresh("pricing-and-bids")

    def ref(surface: str) -> str:
        return f"example.behavior/{surface}@1"

    def topology(t: dict[str, Any]) -> None:
        provides(t)
        first = t["interfaces"]["public_programmatic_surfaces"][0]
        t["contracts"]["public"].append(BIDS)
        for surface, capability in surfaces:
            raw = (root / f"behavior/{surface}.yaml").read_bytes()
            t["contracts"]["behavior"].append(
                {
                    "ref": ref(surface),
                    "digest": f"sha256:{hashlib.sha256(raw).hexdigest()}",
                }
            )
            t["interfaces"]["public_programmatic_surfaces"].append(
                {
                    **first,
                    "id": surface,
                    "capability_ref": capability,
                    "contract_ref": BIDS,
                    "behavior_contract_ref": ref(surface),
                }
            )
        (offered,), (port,) = t["capabilities"]["provides"], t["ports"]["inbound"]
        if {c for _, c in surfaces} == {shs.PROVIDED}:
            offered["contract_refs"].append(BIDS)
            port["contract_refs"].append(BIDS)
        else:
            other = {"capability_ref": BIDDING, "contract_refs": [BIDS]}
            t["capabilities"]["provides"].append(other)
            t["ports"]["inbound"].append({"port_ref": "example.port/bids", **other})

    def repository(r: dict[str, Any]) -> None:
        locates(r)
        domain = r["source_surfaces"]["authoritative"]["domain"]
        quote = next(e for e in domain if e.get("coordinate") == shs.QUOTE)
        own = next(e for e in domain if e["path"] == "behavior/order.yaml")
        domain.append({**quote, "coordinate": BIDS, "path": "contracts/bid.yaml"})
        domain += [
            {**own, "coordinate": ref(s), "path": f"behavior/{s}.yaml"}
            for s, _ in surfaces
        ]

    def files(at: Path) -> None:
        shs._dump(at / "contracts/bid.yaml", {"id": BIDS, "statement": "Synthetic."})
        for surface, _ in surfaces:
            more = copy.deepcopy(document)
            more["contract"]["ref"] = ref(surface)
            more["operation"].update(
                ref=surface, request_contract_ref=BIDS, result_contract_ref=BIDS
            )
            shs._dump(at / f"behavior/{surface}.yaml", more)

    with contextlib.redirect_stdout(io.StringIO()):
        shs.write_service(
            root,
            graph.authority,
            document=document,
            edit_topology=topology,
            edit_repository=repository,
            more_source=files,
        )
    product = sdp.Product(root, "", "example/pricing", None)
    code, report, out = graph.command("package-build", product, [])
    assert code == 0, report
    return out / "package"


@pytest.fixture(scope="module")
def pricing_under_two_contracts(graph) -> list[Path]:
    """The two pricing products, each with a second surface under a second contract of the one capability."""
    second = ("bid", shs.PROVIDED)
    return [
        _pricing_with(graph, shs._provides, shs._provider_repository, second),
        _pricing_with(graph, _twin, _twin_repository, second),
    ]


@pytest.mark.parametrize("entries", [1, 2])
def test_a_composition_of_one_contract_leaves_the_other_one_open(
    graph, pricing_under_two_contracts, entries
):
    """However many entries of ``capabilities.requires`` name the capability, all their contracts are judged."""
    needs = [
        {"capability_ref": shs.PROVIDED, "contract_refs": [BIDS]},
        {"capability_ref": shs.PROVIDED, "contract_refs": [shs.QUOTE]},
    ]
    if entries == 1:
        needs = [{**needs[0], "contract_refs": [BIDS, shs.QUOTE]}]

    def requires(t: dict[str, Any]) -> None:
        t["capabilities"]["requires"] = needs

    product = _service_over_both(graph, requires)
    report = _refused(graph, product, pricing_under_two_contracts, ("package-build",))
    assert report["diagnostics"] == {
        "problem": "two_packages_provide_one_contract",
        "capability_ref": shs.PROVIDED,
        "contract_refs": [BIDS, shs.QUOTE],
        "product_refs": [TWIN, shs.PROVIDER],
    }


def test_every_report_of_an_accepted_build_reads_what_the_packages_offer(
    graph, pricing_with_two_surfaces
):
    """Both composed surfaces are ones the records do not keep, so the records alone leave the provider open.

    ``unrealized_declarations`` asks for the providers too, and a sound build was refused in its own report.
    """
    twin = _pricing_with(
        graph, _twin, _twin_repository, ("offer", BIDDING), ("tender", BIDDING)
    )
    given = [pricing_with_two_surfaces[0], twin]
    port = "example.port/bidding"

    def asks_both(document: dict[str, Any]) -> None:
        (second,) = [p for p in document["ports"] if p["port_ref"] == shs.PRICING_PORT]
        document["ports"].append({**copy.deepcopy(second), "port_ref": port})
        (read,) = [
            s for s in document["steps"] if s.get("read", {}).get("name") == "price"
        ]
        bid = copy.deepcopy(read)
        bid["read"].update(name="bid", port_ref=port)
        document["steps"].append(bid)

    def names(t: dict[str, Any]) -> None:
        t["capabilities"]["requires"].append(
            {"capability_ref": BIDDING, "contract_refs": [BIDS]}
        )
        t["ports"]["outbound"].append(
            {"port_ref": port, "contract_refs": [shs.PRICING]}
        )
        adapter = copy.deepcopy(t["adapters"]["outbound"][1])
        adapter.update(adapter_ref="example.adapter/bidding", realizes_port=port)
        adapter["composition"]["product_ref"] = TWIN
        adapter["composition"]["operations"][0]["surface"] = "offer"
        t["adapters"]["outbound"].append(adapter)

    product = _service_over_both(graph, names, asks_both)
    provided = [
        {"capability_ref": shs.PROVIDED, "provided_by": shs.PROVIDER},
        {"capability_ref": BIDDING, "provided_by": TWIN},
    ]
    for order in (given, given[::-1]):
        code, report, out = graph.command("package-build", product, order)
        assert code == 0, report
        assert report["required_capabilities"] == provided
        gaps = report["unrealized_declarations"]["provider_gaps"]
        assert gaps["computed"] and not [
            g for g in gaps["entries"] if g["kind"] == "capability"
        ]
    # What the packages decided, the records alone do not.
    topology = yaml.safe_load((product.root / "product-topology.yaml").read_text())
    with pytest.raises(SemanticCompilerError):
        consumed_packages.required_capabilities(topology, report["consumed_packages"])


# ── a binding that generates no adapter ──────────────────────────────────────

_CENSUS = (
    Path(__file__).resolve().parents[1]
    / "docs/campaigns/SCE-FULL-PRODUCT-REALIZATION-01/COMPOSITION-CENSUS.md"
)


def _composes_alpha(topology: dict[str, Any]) -> None:
    (adapter,) = topology["adapters"]["outbound"]
    del adapter["implementation_ref"]
    del topology["ports"]["outbound"][0]["implementation_ref"]
    adapter["composition"] = {
        "product_ref": ALPHA.product,
        "operations": [
            {
                "operation": "answer",
                "surface": "alpha",
                "request": {"record": {"units": {"parameter": "units"}}},
                "outcomes": [
                    {
                        "provider_outcomes": ["answered"],
                        "outcome": "answered",
                        "fields": {"amount": {"member": ["amount"]}},
                    },
                    {
                        "provider_outcomes": ["too_many", "malformed"],
                        "outcome": "declined",
                    },
                ],
            }
        ],
    }


def test_a_binding_that_generates_no_adapter_leaves_it_open(graph):
    """A sound composition of a given package, under the binding of a dependency (docs/adr/0031, point 5)."""
    product = graph.write(BETA, topology=_composes_alpha)
    code, report, out = graph.command("package-build", product, [graph.package(ALPHA)])
    assert code == 2 and _no_output(out)
    assert report["target_binding"] == sl.BINDING
    assert report["realization_blockers"] == [ALPHA.port, "example.adapter/alpha"]


def test_the_census_names_the_test_of_a_binding_that_generates_no_adapter():
    """Audit F281-1: the row cited a module in which every composition is built for the HTTP service."""
    (row,) = [
        line
        for line in _CENSUS.read_text().splitlines()
        if line.startswith("| Binding that generates no adapter |")
    ]
    shown_by = row.split("|")[3]
    assert "a_binding_that_generates_no_adapter" in shown_by, shown_by
