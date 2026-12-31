"""``implementation-build``, ``node-build`` and ``repo-contracts`` given a compiled package (RC-5).

``package-build`` judges a composed product against the packages it consumes. The other commands of the same
product now take the same argument, or refuse it where their output could not name the package. Every product
here is synthetic: a dependency over a dependency, a service whose adapter is generated from a composition, and
a node whose workflow guard a consumed behavior decides.
"""

from __future__ import annotations

import copy
import shutil
from collections.abc import Callable, Iterable
from dataclasses import replace
from pathlib import Path
from typing import Any, NamedTuple

import pytest
import synthetic_behavior_node as sbn
import synthetic_http_service as shs
import synthetic_layers as sl
import yaml
from test_partial_build import NOT_CONSUMABLE, _two_operations
from test_product import _CANONICAL_AUTHORITY_REVISION, _canonical_authority_store
from test_recursive_composition import (
    BIDDING,
    BIDS,
    TWIN,
    _pricing_with,
    _service_over_both,
    _twin,
    _twin_repository,
    graph,
    pricing_with_two_surfaces,
)

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import AmbiguousSemantics
from l9_semantic_compiler.product.compiler import (
    compile_product,
    compile_repo_contracts,
)
from l9_semantic_compiler.product.consumed_packages import required_capabilities

__all__ = ["graph", "pricing_with_two_surfaces"]

ALPHA = sl.Layer("alpha", own=1, limit=30)
BETA = sl.Layer("beta", own=10, limit=15, upstream=(ALPHA,))
BUILDS = ("implementation-build", "node-build")
NOT_EXPRESSIBLE = "consumed_package_not_expressible"


class Case(NamedTuple):
    root: Path
    package: Path


def _decided_by_alpha(root: Path) -> None:
    """A transition that the behavior in ALPHA's package decides, added to a written WorkflowSpec."""
    path = root / "workflow-spec.yaml"
    workflow = yaml.safe_load(path.read_text())
    initial = workflow["state_machine"]["initial_state"]
    states = workflow["state_machine"]["states"]
    names = [s["id"] if isinstance(s, dict) else s for s in states]
    workflow["transitions"]["event.sent"] = {
        "from": initial,
        "to": next(name for name in names if name != initial),
        "guard": "event.sent",
        "decided_by": {
            "behavior": sl.behavior(ALPHA)["contract"]["ref"],
            "outcome": "answered",
        },
    }
    path.write_text(yaml.safe_dump(workflow, sort_keys=False))


def _node(root: Path, store: Path) -> Path:
    def consumes(topology: dict[str, Any]) -> None:
        topology["relationships"]["products"] = [
            {"product_ref": ALPHA.product, "relation": "composes_locally"}
        ]
        topology["capabilities"]["requires"] = [
            {"capability_ref": ALPHA.capability, "contract_refs": [ALPHA.contract]}
        ]

    def pins(repository: dict[str, Any]) -> None:
        repository["packaging"]["runtime_dependencies"].append(sl.pin(ALPHA))

    paths = sbn.write_product(root, "orders", topology=consumes, repository=pins)
    _decided_by_alpha(root)
    return _locked(paths, root, store)


def _locked(paths: dict[str, Path], root: Path, store: Path) -> Path:
    """*root* with a lock the pinned authority release derives, in place of the fixture's own."""
    paths["authority_lock_path"].unlink()
    lock = ["product-lock", "--topology", str(paths["topology_path"])]
    lock += ["--repository-spec", str(paths["repository_path"])]
    lock += ["--workflow-spec", str(paths["workflow_path"])]
    lock += ["--authority-root", str(store)]
    lock += ["--authority-revision", _CANONICAL_AUTHORITY_REVISION]
    assert main([*lock, "--output", str(paths["authority_lock_path"])]) == 0
    return root


@pytest.fixture(scope="module")
def cases(tmp_path_factory) -> dict[str, Case]:
    base = tmp_path_factory.mktemp("commands")
    store = _canonical_authority_store(base / "authority")
    alpha = sl.compile_package(
        sl.write(ALPHA, base / "alpha", store), store, base / "alpha-out"
    )
    beta = sl.write(BETA, base / "beta", store).root
    _decided_by_alpha(beta)
    provider = shs.write_provider(base / "provider", store)
    out = base / "provider-out"
    argv = ["package-build", "--source-root", str(provider), "--output-dir", str(out)]
    assert main(argv) == 0
    pricing = out / "package"

    def service(name: str, edit: Callable[[dict[str, Any]], None] | None) -> Path:
        def topology(document: dict[str, Any]) -> None:
            shs.composes(document)
            if edit is not None:
                edit(document)

        return shs.write_service(
            base / name, store, edit_topology=topology, edit_repository=shs.pins
        )

    def another_port_is_open(document: dict[str, Any]) -> None:
        del document["adapters"]["outbound"][0]["implementation_ref"]
        del document["ports"]["outbound"][0]["implementation_ref"]

    return {
        "dependency": Case(beta, alpha),
        "service": Case(service("service", None), pricing),
        "open": Case(service("open", another_port_is_open), pricing),
        "node": Case(_node(base / "node", store), alpha),
    }


@pytest.fixture
def run(cases, capsys):
    def command(
        name: str, root: Path, out: Path, consumed: Iterable[Path] = (), *more: str
    ) -> tuple[int, dict[str, Any]]:
        capsys.readouterr()
        argv = [name, "--source-root", str(root), "--output-dir", str(out), *more]
        if root == cases["node"].root and name != "repo-contracts":
            # The catalog holds more than one binding for a node.
            argv += ["--target-binding", sbn.BINDING]
        for package in consumed:
            argv += ["--consumed-package", str(package)]
        code = main(argv)
        return code, yaml.safe_load(capsys.readouterr().out)

    return command


def _files(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _digest(package: Path) -> str:
    return digest(
        yaml.safe_load((package / "evidence/artifact-manifest.yaml").read_text())
    )


# ── one product, one implementation result ───────────────────────────────────


@pytest.mark.parametrize("product", ["dependency", "service", "open"])
def test_implementation_build_judges_what_package_build_judges(
    cases, run, tmp_path, product
):
    root, package = cases[product]
    code, judged = run("implementation-build", root, tmp_path / "i", [package])
    built, whole = run("package-build", root, tmp_path / "p", [package])
    assert code == built == (2 if product == "open" else 0), (judged, whole)
    held = _files(tmp_path / "i")
    assert held == _files(tmp_path / "p/implementation") != {}
    assert judged["realization_blockers"] == whole.get("realization_blockers", [])
    assert bool(judged["realization_blockers"]) is (product == "open")
    for part in (
        "blocker_diagnostics",
        "residual_obligations",
        "required_capabilities",
        "consumed_packages",
        "target_binding",
    ):
        assert judged.get(part) == whole.get(part), part
    (record,) = judged["consumed_packages"]
    assert record["manifest_digest"] == _digest(package)


def test_without_the_package_the_adapter_and_what_needs_it_stay_open(
    cases, run, tmp_path
):
    """RC-5 as it was: the same product, and every blocker follows from the package that is not given."""
    root, package = cases["service"]
    code, alone = run("implementation-build", root, tmp_path / "alone")
    assert (code, alone["status"]) == (2, "unresolved")
    assert "example.adapter/pricing" in alone["realization_blockers"]
    code, given = run("implementation-build", root, tmp_path / "given", [package])
    assert (code, given["status"]) == (0, "realizable")


@pytest.mark.parametrize(
    ("product", "command"),
    [("dependency", "implementation-build"), ("node", "node-build")],
)
def test_a_guard_the_package_decides_is_open_only_without_it(
    cases, run, tmp_path, product, command
):
    root, package = cases[product]
    code, alone = run(command, root, tmp_path / "alone")
    assert code == 0, alone
    code, given = run(command, root, tmp_path / "given", [package])
    assert code == 0, given
    totals = [r["residual_obligations"]["total"] for r in (alone, given)]
    assert totals[0] - totals[1] == 1
    # AC-4: nothing is said of a package nobody gave.
    assert not {"consumed_packages", "required_capabilities"} & set(alone)


# ── the node ─────────────────────────────────────────────────────────────────


def test_a_node_is_built_against_the_package_and_records_its_digest(
    cases, run, tmp_path
):
    root, package = cases["node"]
    code, report = run("node-build", root, tmp_path, [package])
    assert code == 0, report
    (record,) = report["consumed_packages"]
    assert record["manifest_digest"] == _digest(package)
    assert report["required_capabilities"] == [
        {"capability_ref": ALPHA.capability, "provided_by": ALPHA.product}
    ]
    manifest = yaml.safe_load((tmp_path / "product/product-manifest.yaml").read_text())
    assert manifest["provenance"]["consumed_packages"] == [record]
    # The node is bound to exactly that manifest.
    node = yaml.safe_load(
        (tmp_path / "node/evidence/artifact-manifest.yaml").read_text()
    )
    assert node["manifest_digest"] == manifest["manifest_digest"]


def test_a_birth_ready_node_refuses_a_package(cases, run, tmp_path):
    """Its closure has no field for one, so birth-closure refuses it too."""
    root, package = cases["node"]
    for given in (package, tmp_path / "absent"):
        out = tmp_path / f"out-{given.name}"
        code, report = run("node-build", root, out, [given], "--birth-ready")
        assert (code, report["status"]) == (2, "refused")
        assert report["diagnostics"]["code"] == NOT_EXPRESSIBLE
        assert "closure of a node" in report["message"]
        assert not out.exists()


# ── the repository contracts ─────────────────────────────────────────────────


@pytest.mark.parametrize("product", ["dependency", "service", "node"])
def test_repo_contracts_refuses_a_package(cases, run, tmp_path, product):
    root, package = cases[product]
    out = tmp_path / "out"
    for given in (package, tmp_path / "absent"):
        for more in ((), ("--check",)):
            code, report = run("repo-contracts", root, out, [given], *more)
            assert (code, report["status"]) == (2, "refused")
            assert report["diagnostics"]["code"] == NOT_EXPRESSIBLE
            assert "same bytes with and without it" in report["message"]
            assert not out.exists()


@pytest.mark.parametrize("product", ["dependency", "service", "node"])
def test_the_repository_contracts_do_not_depend_on_the_package(cases, product):
    """The reason above, observed. When this fails, repo-contracts has something to take a package for."""
    root, package = cases[product]
    paths = {
        "topology_path": root / "product-topology.yaml",
        "repository_path": root / "repository-spec.yaml",
        "workflow_path": root / "workflow-spec.yaml",
        "authority_lock_path": root / "semantics.lock.yaml",
    }

    def written(*consumed: Path) -> dict[str, bytes]:
        built = compile_product(
            **paths,
            contract_catalog_path=root / "contracts/compiler-core.yaml",
            consumed_packages=consumed,
        )
        plan = compile_repo_contracts(built, **paths).plan
        return {a.relative_path: a.content for a in plan.artifacts}

    assert written() == written(package) != {}


# ── a package that does not fit ──────────────────────────────────────────────


def _absent(package: Path, sound: Path) -> None:
    """Nothing is written at the path."""


def _damaged(package: Path, sound: Path) -> None:
    shutil.copytree(sound, package)
    next((package / "src").rglob("*.py")).write_text("x = 1\n")


def _unreadable(content: str) -> Callable[[Path, Path], None]:
    def damage(package: Path, sound: Path) -> None:
        shutil.copytree(sound, package)
        (package / "evidence/compilation-receipt.yaml").write_text(content)

    return damage


def _edited_evidence(package: Path, sound: Path) -> None:
    shutil.copytree(sound, package)
    path = package / "evidence/artifact-manifest.yaml"
    path.write_text(path.read_text().replace(sl.VERSION, "0.1.1"))


@pytest.fixture(scope="module")
def misfits(tmp_path_factory) -> dict[str, Path]:
    """Whole packages that do not fit: a later version, and a product nobody declared."""
    base = tmp_path_factory.mktemp("misfits")
    store = _canonical_authority_store(base / "authority")
    found = {}
    for name, layer in (
        ("stale", replace(ALPHA, version="0.2.0")),
        ("foreign", sl.Layer("omega", own=2, limit=9)),
    ):
        product = sl.write(layer, base / name, store)
        found[name] = sl.compile_package(product, store, base / f"{name}-out")
    return found


@pytest.mark.parametrize(
    ("damage", "observed"),
    [
        (_absent, "FileNotFoundError"),
        (_unreadable("- no mapping\n"), "ValueError"),
        (_unreadable("a: [\n"), "ParserError"),
    ],
    ids=["missing", "no-mapping", "no-yaml"],
)
@pytest.mark.parametrize("command", ["package-build", "product-build", *BUILDS])
def test_a_package_without_readable_evidence_is_a_typed_refusal(
    cases, run, tmp_path, command, damage, observed
):
    """It ended every one of these commands with a traceback."""
    root, package = cases["node" if command == "node-build" else "dependency"]
    given = tmp_path / "given"
    damage(given, package)
    code, report = run(command, root, tmp_path / "out", [given])
    assert (code, report["status"]) == (2, "refused")
    assert report["typed_failure"].endswith("/UNSATISFIED_PRECONDITION")
    assert (
        report["message"] == "a compiled package has no readable evidence at this path"
    )
    assert report["diagnostics"] == {"package": str(given), "observed": observed}
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("command", BUILDS)
@pytest.mark.parametrize(
    ("misfit", "problem"),
    [
        (_absent, None),
        (_damaged, None),
        (_edited_evidence, None),
        ("stale", "runtime_dependencies_do_not_pin_the_package"),
        ("foreign", "product_is_not_in_relationships_products"),
    ],
    ids=["missing", "damaged", "edited-evidence", "stale", "foreign"],
)
def test_a_package_that_does_not_fit_is_refused_as_package_build_refuses_it(
    cases, misfits, run, tmp_path, command, misfit, problem
):
    root, package = cases["node" if command == "node-build" else "dependency"]
    if isinstance(misfit, str):
        given = misfits[misfit]
    else:
        given = tmp_path / "given"
        misfit(given, package)
    code, expected = run("package-build", root, tmp_path / "p", [given])
    assert (code, expected["status"]) == (2, "refused")
    if problem is not None:
        assert expected["diagnostics"]["problem"] == problem
    code, report = run(command, root, tmp_path / "out", [given])
    assert code == 2
    assert report == expected
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("command", BUILDS)
def test_a_refused_package_leaves_no_earlier_receipt(cases, run, tmp_path, command):
    root, package = cases["node" if command == "node-build" else "dependency"]
    code, _ = run(command, root, tmp_path / "out", [package])
    assert code == 0
    assert list((tmp_path / "out").rglob("*receipt*"))
    code, _ = run(command, root, tmp_path / "out", [tmp_path / "absent"])
    assert code == 2
    assert not list((tmp_path / "out").rglob("*receipt*"))


# ── what a refused build leaves ──────────────────────────────────────────────


def test_a_refused_implementation_build_leaves_what_package_build_leaves(
    cases, run, tmp_path
):
    """One of two operations is refused, so the product build is, and the partial output says it with the package."""
    store = tmp_path / "authority"
    root = _two_operations(tmp_path / "p", _canonical_authority_store(store))
    package = cases["service"].package
    documents, models, others = [], [], []
    for command in ("implementation-build", "package-build"):
        out = tmp_path / command
        code, report = run(command, root, out, [package])
        assert (code, report["status"]) == (2, "refused")
        assert report["partial"]["accepted_operations"] == ["order"]
        assert report["partial"]["refused_operations"] == ["review"]
        files = _files(out)
        assert all(name.startswith("partial/") for name in files)
        document = yaml.safe_load(files.pop("partial/partial-build.yaml"))
        assert document.items() >= NOT_CONSUMABLE.items()
        assert document["document_digest"] == digest(
            {k: v for k, v in document.items() if k != "document_digest"}
        )
        assert document.pop("command") == command
        del document["document_digest"]
        documents.append(document)
        models.append(yaml.safe_load(files["partial/product-model.partial.yaml"]))
        others.append(files)
    assert documents[0] == documents[1]
    assert others[0] == others[1]
    provenance = models[0]["model"]["product_manifest"]["provenance"]
    (record,) = provenance["consumed_packages"]
    assert record["manifest_digest"] == _digest(package)


@pytest.mark.parametrize("consumed", [True, False])
def test_an_implementation_build_clears_an_earlier_partial_output(
    cases, run, tmp_path, consumed
):
    store = tmp_path / "authority"
    root = _two_operations(tmp_path / "p", _canonical_authority_store(store))
    service, package = cases["service"]
    out = tmp_path / "out"
    code, report = run("implementation-build", root, out, [package])
    assert code == 2 and (out / "partial/partial-build.yaml").is_file()
    code, report = run("implementation-build", service, out, [package] * consumed)
    assert "partial" not in report
    assert not (out / "partial").exists()


# ── the output folder ────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("command", "package", "output"),
    [
        ("implementation-build", "out/package", "out"),  # the output holds the package
        ("implementation-build", "out", "out"),  # the output is the package
        ("implementation-build", "given", "given/out"),  # it lies in the package
        ("node-build", "out/node/package", "out"),
        ("node-build", "out/node", "out"),
        ("node-build", "given", "given"),
    ],
)
def test_output_that_meets_the_package_leaves_it_alone(
    cases, run, tmp_path, command, package, output
):
    root, given = cases["node" if command == "node-build" else "dependency"]
    held = tmp_path / package
    shutil.copytree(given, held)
    before = _files(tmp_path)
    code, report = run(command, root, tmp_path / output, [held])
    assert code == 2
    assert report["typed_failure"] == "OUTPUT_PATH_FORBIDDEN"
    assert _files(tmp_path) == before


# ── two products that provide what one product composes ──────────────────────

BIDDING_PORT = "example.port/bidding"


@pytest.fixture(scope="module")
def contested(graph, pricing_with_two_surfaces) -> list[Path]:
    """Two packages whose composed surfaces the records do not keep: only the packages tell the providers apart."""
    offers = (("offer", BIDDING), ("tender", BIDDING))
    twin = _pricing_with(graph, _twin, _twin_repository, *offers)
    return [pricing_with_two_surfaces[0], twin]


def _requires_both(topology: dict[str, Any]) -> None:
    topology["capabilities"]["requires"] = [
        {"capability_ref": shs.PROVIDED, "contract_refs": [shs.QUOTE]},
        {"capability_ref": BIDDING, "contract_refs": [BIDS]},
    ]


def _composed_twice(topology: dict[str, Any], priced: dict[str, Any]) -> None:
    """*priced*, the adapter over the first product, and one like it over the twin."""
    bidding = copy.deepcopy(priced)
    bidding.update(adapter_ref="example.adapter/bidding", realizes_port=BIDDING_PORT)
    bidding["composition"]["product_ref"] = TWIN
    bidding["composition"]["operations"][0]["surface"] = "offer"
    topology["adapters"]["outbound"].append(bidding)


@pytest.fixture(scope="module")
def contested_service(graph) -> Path:
    def asks(document: dict[str, Any]) -> None:
        (port,) = [p for p in document["ports"] if p["port_ref"] == shs.PRICING_PORT]
        document["ports"].append({**copy.deepcopy(port), "port_ref": BIDDING_PORT})
        (read,) = [
            s for s in document["steps"] if s.get("read", {}).get("name") == "price"
        ]
        bid = copy.deepcopy(read)
        bid["read"].update(name="bid", port_ref=BIDDING_PORT)
        document["steps"].append(bid)

    def composes(topology: dict[str, Any]) -> None:
        _requires_both(topology)
        topology["ports"]["outbound"].append(
            {"port_ref": BIDDING_PORT, "contract_refs": [shs.PRICING]}
        )
        _composed_twice(topology, topology["adapters"]["outbound"][1])

    return _service_over_both(graph, composes, asks).root


@pytest.fixture(scope="module")
def contested_node(graph) -> Path:
    """The orders node, whose settlement also asks both products for a price."""
    ports = (shs.PRICING_PORT, BIDDING_PORT)

    def asks(document: dict[str, Any]) -> None:
        source = shs.behavior()
        (port,) = [p for p in source["ports"] if p["port_ref"] == shs.PRICING_PORT]
        document["enums"] += source["enums"]
        for ref in ports:
            document["ports"].append({**copy.deepcopy(port), "port_ref": ref})
            read = {
                "name": ref.rpartition("/")[2],
                "port_ref": ref,
                "operation": "price_of",
                "arguments": {
                    "region": {"sym": "north", "sort": "area"},
                    "units": {"const": 2},
                },
                "outcome_map": {
                    "judged": "continue",
                    "no_answer": {"outcome": "fulfiller_unavailable"},
                },
            }
            document["steps"].append({"read": read})

    def composes(topology: dict[str, Any]) -> None:
        _requires_both(topology)
        topology["relationships"]["products"] = [
            {"product_ref": ref, "relation": "compose"} for ref in (shs.PROVIDER, TWIN)
        ]
        (known,) = [
            p for p in topology["ports"]["outbound"] if "fulfiller" in p["port_ref"]
        ]
        topology["ports"]["outbound"] += [
            {"port_ref": ref, "contract_refs": known["contract_refs"]} for ref in ports
        ]
        priced = {
            "adapter_ref": "example.adapter/pricing",
            "realizes_port": shs.PRICING_PORT,
            "composition": shs.composition(),
        }
        topology["adapters"]["outbound"].append(priced)
        _composed_twice(topology, priced)

    def pins(repository: dict[str, Any]) -> None:
        repository["packaging"]["runtime_dependencies"] += [
            shs.PIN,
            "example-other-pricing==1.2.0",
        ]

    root = graph.fresh("node")
    paths = sbn.write_product(
        root,
        "orders",
        topology=composes,
        repository=pins,
        contracts={"order.settle": asks},
    )
    return _locked(paths, root, graph.authority)


@pytest.mark.parametrize("command", BUILDS)
def test_the_reports_tell_two_providers_apart_by_their_packages(
    request, contested, run, tmp_path, command
):
    """The product is accepted, so neither report of the command may refuse it or name another provider."""
    node = command == "node-build"
    root = request.getfixturevalue("contested_node" if node else "contested_service")
    more = ("--target-binding", sbn.BINDING) if node else ()
    provided = [
        {"capability_ref": shs.PROVIDED, "provided_by": shs.PROVIDER},
        {"capability_ref": BIDDING, "provided_by": TWIN},
    ]
    reports = []
    for order in (contested, contested[::-1]):
        code, report = run(command, root, tmp_path / "out", order, *more)
        # No binding of a node generates an adapter, so there the two ports stay open; nothing is refused.
        assert (code, report["status"]) == (
            (2, "unresolved") if node else (0, "realizable")
        ), report
        assert report["required_capabilities"] == provided
        gaps = report["unrealized_declarations"]["provider_gaps"]
        assert gaps["computed"]
        assert not [g for g in gaps["entries"] if g["kind"] == "capability"]
        reports.append(report)
    assert reports[0] == reports[1]
    if node:
        assert {"example.adapter/pricing", "example.adapter/bidding"} <= set(
            reports[0]["realization_blockers"]
        )
    # The records alone leave it open: without the directories either report would have refused.
    topology = yaml.safe_load((root / "product-topology.yaml").read_text())
    with pytest.raises(AmbiguousSemantics):
        required_capabilities(topology, reports[0]["consumed_packages"])
