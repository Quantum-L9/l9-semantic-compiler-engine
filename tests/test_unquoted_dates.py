"""A date without quotes in a declaration is refused by name where it used to end in a traceback (CORE-DATES).

YAML reads 2020-01-01 as a date. Where no digest is taken over it, and neither a list nor a mapping is read there, it
stays allowed, as before: real products date their decisions in the RepositorySpec.
"""

from __future__ import annotations

import contextlib
import copy
import datetime
import io
from pathlib import Path
from typing import Any

import pytest
import synthetic_dependency_product as sdp
import synthetic_http_service as shs
import synthetic_register_service as srs
import yaml
from test_consumed_package_commands import _node
from test_dependency_closure import _build
from test_product import _canonical_authority_store

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import canonical_json, date_places, digest
from l9_semantic_compiler.engine.errors import InvalidSpec, UnquotedDate
from l9_semantic_compiler.engine.loader import load_document
from l9_semantic_compiler.passes.port_realization import compile_port_realizations

DAY = datetime.date(2020, 1, 1)
TOPOLOGY, REPOSITORY = "product-topology.yaml", "repository-spec.yaml"
WORKFLOW, LOCK = "workflow-spec.yaml", "semantics.lock.yaml"
BUILD = {
    "dependency": "package-build",
    "service": "package-build",
    "node": "node-build",
}


@pytest.fixture(scope="module")
def products(tmp_path_factory) -> dict[str, Path]:
    base = tmp_path_factory.mktemp("dates")
    store = _canonical_authority_store(base / "authority")
    with contextlib.redirect_stdout(io.StringIO()):
        return {
            "dependency": shs.write_provider(base / "dependency", store),
            "service": shs.write_service(base / "service", store),
            "node": _node(base / "node", store),
        }


@pytest.fixture
def run(products, tmp_path, capsys):
    """Run a command on a product with *value* at *path* of *file*; the files are put back afterwards."""

    def command(
        kind: str, file: str, path: str, value: Any, name: str = ""
    ) -> tuple[int, dict[str, Any]]:
        root = products[kind]
        held = {f: (root / f).read_bytes() for f in (TOPOLOGY, REPOSITORY, file)}
        try:
            document = yaml.safe_load(held[file])
            *above, last = path.split(".")
            node = document
            for key in above:
                node = node.setdefault(key, {})
            node[last] = value
            (root / file).write_text(yaml.safe_dump(document, sort_keys=False))
            if file == TOPOLOGY:
                spec = yaml.safe_load(held[REPOSITORY])
                spec["product_binding"]["topology"]["digest"] = load_document(
                    root / TOPOLOGY
                ).digest
                (root / REPOSITORY).write_text(yaml.safe_dump(spec, sort_keys=False))
            argv = [name or BUILD[kind], "--source-root", str(root)]
            argv += ["--output-dir", str(tmp_path / "out")]
            if kind == "node":
                argv += ["--target-binding", "l9.binding/python-gate-node@2"]
            capsys.readouterr()
            code = main(argv)
            return code, yaml.safe_load(capsys.readouterr().out)
        finally:
            for f, content in held.items():
                (root / f).write_bytes(content)

    return command


# ── the digest ───────────────────────────────────────────────────────────────


def test_a_digest_names_every_date_and_what_to_write():
    moment = datetime.datetime(2020, 1, 1, 10, 30)
    with pytest.raises(UnquotedDate) as refused:
        digest({"a": [1, {"b": DAY}], "c": (moment,), "d": "2020-01-01"})
    assert refused.value.dates == {"a[1].b": "2020-01-01", "c[0]": str(moment)}
    assert refused.value.diagnostics["problems"] == [
        "a[1].b: 2020-01-01 is read as a date; write '2020-01-01'",
        "c[0]: 2020-01-01 10:30:00 is read as a date; write '2020-01-01 10:30:00'",
    ]
    # Readers of other documents catch what the JSON encoder used to raise here.
    with pytest.raises(TypeError, match="date without quotes"):
        digest(DAY)


def test_another_value_without_a_json_form_stays_a_type_error():
    with pytest.raises(TypeError) as refused:
        canonical_json({"a": {1, 2}})
    assert not isinstance(refused.value, InvalidSpec)
    assert date_places({"a": ["2020-01-01", 1, None]}) == {}


# ── a date a digest would be taken over ──────────────────────────────────────


@pytest.mark.parametrize("kind", BUILD)
@pytest.mark.parametrize("value", [DAY, datetime.datetime(2020, 1, 1, 10)])
def test_a_date_in_the_topology_is_named_where_it_is_declared(run, kind, value):
    path = "identity.dimensions.product.authority_source"
    code, report = run(kind, TOPOLOGY, path, value)
    assert (code, report["typed_failure"].rsplit("/", 1)[1]) == (2, "INVALID_SPEC")
    (problem,) = report["diagnostics"]["problems"]
    assert problem == (
        f"product-topology: {path}: {value} is read as a date; write '{value}'"
    )


def test_a_date_that_stands_elsewhere_in_the_manifest_is_found_by_its_value(run):
    """The manifest holds it as source_topology.ref."""
    path = "product_binding.topology.source_path"
    _, report = run("service", REPOSITORY, path, DAY)
    (problem,) = report["diagnostics"]["problems"]
    assert problem.startswith(f"repository-spec: {path}: 2020-01-01 ")


def test_a_harmless_date_elsewhere_is_not_named_with_it(run, products):
    """The same day stands in the RepositorySpec, where it is allowed."""
    repository = products["service"] / REPOSITORY
    held = repository.read_bytes()
    try:
        document = yaml.safe_load(held)
        document["ownership"]["decided"] = DAY
        repository.write_text(yaml.safe_dump(document, sort_keys=False))
        _, report = run("service", TOPOLOGY, "admission.subject", DAY)
    finally:
        repository.write_bytes(held)
    (problem,) = report["diagnostics"]["problems"]
    assert problem.startswith("product-topology: admission.subject: ")


def test_another_day_at_the_same_place_of_another_declaration_is_not_named(
    run, products
):
    """Both declarations hold a date at this place, and the manifest holds only the day of the topology."""
    path = "admission.subject"
    repository = products["service"] / REPOSITORY
    held = repository.read_bytes()
    try:
        document = yaml.safe_load(held)
        document["admission"] = {"subject": datetime.date(2021, 2, 2)}
        repository.write_text(yaml.safe_dump(document, sort_keys=False))
        _, report = run("service", TOPOLOGY, path, DAY)
    finally:
        repository.write_bytes(held)
    assert report["diagnostics"]["problems"] == [
        f"product-topology: {path}: 2020-01-01 is read as a date; write '2020-01-01'"
    ]


def test_a_date_only_the_node_manifest_holds_is_named(run):
    path = "packaging.node_distribution.status"
    code, report = run("node", REPOSITORY, path, DAY)
    assert code == 2
    (problem,) = report["diagnostics"]["problems"]
    assert problem.startswith(f"repository-spec: {path}: 2020-01-01 ")


def test_a_date_in_the_lock_is_named(run):
    _, report = run("service", LOCK, "schema", DAY)
    (problem,) = report["diagnostics"]["problems"]
    assert problem.startswith("semantics-lock: schema: 2020-01-01 ")


@pytest.mark.parametrize("name", ["product-build", "implementation-build"])
def test_the_other_builds_say_the_same(run, name):
    code, report = run("service", TOPOLOGY, "admission.subject", DAY, name)
    assert code == 2
    assert "product-topology: admission.subject: 2020-01-01" in str(
        report["diagnostics"]
    )


# ── a date where a list or a mapping is read ─────────────────────────────────


@pytest.mark.parametrize("kind", BUILD)
@pytest.mark.parametrize(
    ("file", "path"),
    [
        (TOPOLOGY, "capabilities.requires"),
        (TOPOLOGY, "unknowns.material"),
        (REPOSITORY, "unknowns.material"),
        (REPOSITORY, "repository_structure.semantic_roots"),
        (WORKFLOW, "unknowns.material"),
    ],
)
def test_a_date_in_the_place_of_a_list_is_named(run, kind, file, path):
    code, report = run(kind, file, path, DAY)
    assert code == 2
    label = f"{file.removesuffix('.yaml')}: {path} is not a list"
    assert label in report["diagnostics"]["problems"]


def test_a_date_in_the_place_of_contract_references_is_named(run):
    provides = [{"capability_ref": "example.capability/x", "contract_refs": DAY}]
    _, report = run("service", TOPOLOGY, "capabilities.provides", provides)
    label = "product-topology: capabilities.provides[0].contract_refs is not a list"
    assert label in report["diagnostics"]["problems"]


# ── a date no digest is taken over ───────────────────────────────────────────


@pytest.mark.parametrize("kind", ["dependency", "service"])
def test_a_date_no_digest_is_taken_over_is_allowed_as_before(run, kind):
    code, report = run(kind, REPOSITORY, "ownership.decided", DAY)
    assert code == 0, report


@pytest.mark.parametrize(
    ("file", "path", "compiled"),
    [
        (REPOSITORY, "ownership.decided", "repository-spec.ir.yaml"),
        (WORKFLOW, "decided", "workflow-spec.ir.yaml"),
    ],
)
def test_an_allowed_date_stands_in_the_compiled_declaration(
    products, run, tmp_path, file, path, compiled
):
    """What is allowed is a date no digest is taken over, not a date that no output holds."""
    code, report = run("service", file, path, DAY)
    assert code == 0, report
    (written,) = (tmp_path / "out").rglob(compiled)
    value = yaml.safe_load(written.read_text())["payload"]
    for key in path.split("."):
        value = value[key]
    assert value == DAY


# ── a port realization ───────────────────────────────────────────────────────


@pytest.fixture
def register(tmp_path) -> tuple[dict[str, Any], dict[str, Any], Path]:
    store = _canonical_authority_store(tmp_path / "authority")
    with contextlib.redirect_stdout(io.StringIO()):
        root = srs.write_register(tmp_path / "register", store)
    return (
        yaml.safe_load((root / TOPOLOGY).read_text()),
        yaml.safe_load((root / REPOSITORY).read_text()),
        root,
    )


def test_a_date_in_a_port_realization_is_named(register):
    topology, repository, root = register
    name = repository["port_realizations"]["documents"][0]
    document = yaml.safe_load((root / name).read_text())
    document["records"] = DAY
    (root / name).write_text(yaml.safe_dump(document))
    with pytest.raises(InvalidSpec) as refused:
        compile_port_realizations(topology, repository, root)
    assert refused.value.diagnostics == {
        "document": name,
        "problems": ["records: 2020-01-01 is read as a date; write '2020-01-01'"],
    }


@pytest.mark.parametrize("value", [DAY, "text", 7, ["x"]])
@pytest.mark.parametrize(
    ("path", "shape"),
    [
        ("source_surfaces", "a mapping"),
        ("source_surfaces.authoritative", "a mapping"),
        ("source_surfaces.authoritative.domain", "a list of mappings"),
    ],
)
def test_sources_of_another_shape_are_named_before_a_realization(
    register, path, shape, value
):
    topology, repository, root = register
    changed = copy.deepcopy(repository)
    *above, last = path.split(".")
    node = changed
    for key in above:
        node = node[key]
    node[last] = value
    with pytest.raises(InvalidSpec) as refused:
        compile_port_realizations(topology, changed, root)
    problems = refused.value.diagnostics["problems"]
    assert problems == [f"repository-spec: {path} is not {shape}"]


# ── a conformance case ───────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("place", "value", "said"),
    [
        ("steps", DAY, "$.fixture_cases[0].when.steps: expected array"),
        ("steps", 7, "$.fixture_cases[0].when.steps: expected array"),
        (
            "request",
            DAY,
            "fixture_cases[0].when.steps[0].request.entries: 2020-01-01 is read",
        ),
    ],
)
def test_a_conformance_case_is_refused_by_name(tmp_path, capsys, place, value, said):
    def edit(document: dict[str, Any]) -> None:
        if place == "steps":
            document["fixture_cases"][0]["when"]["steps"] = value
        else:
            document["fixture_cases"][0]["when"]["steps"][0]["request"]["entries"] = (
                value
            )

    store = _canonical_authority_store(tmp_path / "authority")
    product = sdp.write_product(tmp_path / "product", store, fixture=edit)
    capsys.readouterr()
    revision = ("--source-revision", product.commit)
    code = main(_build(product, store, tmp_path / "out", *revision))
    report = yaml.safe_load(capsys.readouterr().out)
    assert code == 2
    assert said in str(report["diagnostics"])
