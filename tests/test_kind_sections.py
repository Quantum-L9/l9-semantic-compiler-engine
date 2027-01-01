"""No section the kind check reads ends a product build in a traceback, whatever its shape (CORE-TAIL).

Each is tried in every other shape, for a dependency, a service and a node: a typed refusal, or a manifest.
"""

from __future__ import annotations

import contextlib
import copy
import io
from pathlib import Path
from typing import Any

import pytest
import synthetic_http_service as shs
import yaml
from test_consumed_package_commands import _node
from test_product import _canonical_authority_store

from l9_semantic_compiler.engine.errors import InvalidSpec, SemanticCompilerError
from l9_semantic_compiler.engine.loader import load_document
from l9_semantic_compiler.product.compiler import compile_product

KINDS = ("dependency", "service", "node")
SHAPES: dict[str, Any] = {
    "text": "text",
    "number": 7,
    "flag": True,
    "list": ["x"],
    "null": None,
    "list of mappings": [{"x": 1}],
    "list of lists": [["x"]],
    "list of nulls": [None],
    "mapping": {"x": 1},
}
# What _missing_kind_declarations, the coherence of the kind and its identity dimensions read.
READ_BY_THE_KIND = (
    "product",
    "consumption",
    "consumption.public_entry_modes",
    "security",
    "security.authentication_contract_refs",
    "contracts",
    "contracts.public",
    "deployment",
    "communication",
    "communication.constellation_boundary_required",
    "identity",
    "identity.dimensions",
    "identity.identity_contract_refs",
    "capabilities",
    "capabilities.provides",
    "capabilities.requires",
    "conformance",
    "conformance.required_classes",
)


@pytest.fixture(scope="module")
def products(tmp_path_factory) -> dict[str, Path]:
    base = tmp_path_factory.mktemp("kinds")
    store = _canonical_authority_store(base / "authority")
    with contextlib.redirect_stdout(io.StringIO()):
        return {
            "dependency": shs.write_provider(base / "dependency", store),
            "service": shs.write_service(base / "service", store),
            "node": _node(base / "node", store),
        }


def _build(root: Path, path: str, value: Any) -> Any:
    """The product build of *root* with *value* at *path*; the files are put back afterwards."""
    topology, repository = root / "product-topology.yaml", root / "repository-spec.yaml"
    held = {p: p.read_bytes() for p in (topology, repository)}
    try:
        document = copy.deepcopy(yaml.safe_load(held[topology]))
        *above, last = path.split(".")
        node = document
        for name in above:
            node = node.setdefault(name, {})
        node[last] = value
        topology.write_text(yaml.safe_dump(document, sort_keys=False))
        spec = yaml.safe_load(held[repository])
        spec["product_binding"]["topology"]["digest"] = load_document(topology).digest
        repository.write_text(yaml.safe_dump(spec, sort_keys=False))
        return compile_product(
            topology_path=topology,
            repository_path=repository,
            workflow_path=root / "workflow-spec.yaml",
            authority_lock_path=root / "semantics.lock.yaml",
            contract_catalog_path=root / "none.yaml",
        )
    finally:
        for file, content in held.items():
            file.write_bytes(content)


@pytest.mark.parametrize("path", READ_BY_THE_KIND)
@pytest.mark.parametrize("kind", KINDS)
def test_no_shape_of_a_section_ends_in_a_traceback(products, kind, path):
    for name, value in SHAPES.items():
        try:
            built = _build(products[kind], path, value)
        except SemanticCompilerError as exc:
            assert str(exc), name
        else:
            assert built.product_manifest["product"]["kind"] == kind, name


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize(
    ("path", "shape", "values"),
    [
        ("security", "mapping", ["text", 7, True, ["x"], [["x"]]]),
        ("capabilities.requires", "list", [7, True]),
    ],
)
def test_a_section_of_another_shape_is_named(products, kind, path, shape, values):
    for value in values:
        with pytest.raises(InvalidSpec) as refused:
            _build(products[kind], path, value)
        problems = refused.value.diagnostics["problems"]
        assert f"product-topology: {path} is not a {shape}" in problems


GATE = "resolved_manifest_gate:identity_topology_resolved"


@pytest.mark.parametrize("kind", KINDS)
def test_two_dimensions_with_one_identity_leave_the_manifest_unresolved(products, kind):
    """l9.contract/identity-topology@1: dimensions remain distinct, and collapsed ones are invalid."""
    shared = {"identity_ref": " example.shared ", "authority_source": "example/owner"}
    dimensions = {"product": {**shared, "identity_ref": "example.shared"}}
    built = _build(
        products[kind], "identity.dimensions", {**dimensions, "release": shared}
    )
    unresolved = built.product_manifest["unresolved"]
    assert GATE in unresolved
    for name in ("product", "release"):
        named = f"identity.dimensions.{name}:shares_its_identity_with_another_dimension"
        assert named in unresolved


@pytest.mark.parametrize("value", ["Unknown", "unknown", " ", "", None])
def test_dimensions_that_know_no_identity_share_none(products, value):
    """The topologies of known nodes write Unknown in three dimensions at once."""
    names = ("product", "release", "runtime", "constellation")
    dimensions = {n: {"identity_ref": value} for n in names}
    dimensions["product"] = {"identity_ref": "example.node"}
    built = _build(products["node"], "identity.dimensions", dimensions)
    unresolved = built.product_manifest["unresolved"]
    assert GATE not in unresolved
    assert not [u for u in unresolved if "shares_its_identity" in u]


@pytest.mark.parametrize("value", [None, {}, [], ""])
def test_an_empty_security_section_declares_nothing_as_before(products, value):
    """For a service that is a missing authentication contract, and no malformed one."""
    built = _build(products["service"], "security", value)
    missing = "product_kind:security.authentication_contract_refs:not_declared"
    assert missing in built.product_manifest["unresolved"]
