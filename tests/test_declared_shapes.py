"""A declaration of another shape than its readers need is refused and named, and an empty one is not.

The stages after the ProductManifest took a malformed value for one that is not declared: architecture documents
without adapters from ``adapters.outbound: true``, no conformance closure from ``conformance: true``. The check can only
refuse, so what it accepts is read exactly as before. The commands are run in test_declared_shapes_commands.py.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from l9_semantic_compiler.engine.errors import InvalidSpec
from l9_semantic_compiler.passes import (
    birth_requirements,
    fixture_lowering,
    implementation,
    node_birth,
    node_distribution,
    node_docs,
)
from l9_semantic_compiler.passes.declared_shapes import (
    DECLARED_SHAPES,
    REPOSITORY,
    TOPOLOGY,
    WORKFLOW,
    require_action_fields,
    require_declared_shapes,
    says_nothing,
    shape_problems,
)
from l9_semantic_compiler.passes.validate import schema_violations
from l9_semantic_compiler.product import compiler, dependency_closure

ROOT = Path(__file__).resolve().parents[1]
WRONG: dict[str, list[Any]] = {
    "mapping": ["x", 5, True, False, 0, [[]], [{"x": 1}]],
    "list": ["x", 5, True, False, 0, {"x": 1}],
    "text": [5, True, False, 0, [[]], ["x"], {"x": 1}],
    "flag": ["x", 5, 0, [[]], {"x": 1}],
    "text or mapping": [5, True, False, 0, ["x"], [[]]],
}
RIGHT: dict[str, list[Any]] = {
    "mapping": [{"x": 1}],
    "list": [["x"]],
    "text": ["x"],
    "flag": [False, True],
    "text or mapping": ["x", {"x": 1}],
}
PATHS = [
    pytest.param(document, path, shape, id=f"{document}:{path}")
    for document, shapes in DECLARED_SHAPES.items()
    for path, shape in shapes.items()
]


def _holding(path: str, value: Any) -> tuple[Any, str]:
    """The smallest document that holds *value* at a path of the table, and the path that names it."""
    names = path.split(".")
    for name in reversed(names):
        value = [value] if name.endswith("[]") else value
        value = {"member" if name == "*" else name.removesuffix("[]"): value}
    return value, path.replace("[]", "[0]").replace("*", "member")


@pytest.mark.parametrize(("document", "path", "shape"), PATHS)
def test_a_value_of_another_shape_is_named(document, path, shape):
    for value in WRONG[shape]:
        given, where = _holding(path, value)
        assert f"{document}: {where} is not a {shape}" in shape_problems(
            document, given
        ), value


@pytest.mark.parametrize(("document", "path", "shape"), PATHS)
def test_what_says_nothing_or_has_the_shape_is_accepted(document, path, shape):
    for value in (None, "", [], {}):
        assert shape_problems(document, _holding(path, value)[0]) == [], value
    for value in RIGHT[shape]:
        given, where = _holding(path, value)
        named = f"{document}: {where} is not a {shape}"
        assert named not in shape_problems(document, given), value
    assert shape_problems(document, {}) == []


def test_only_empty_values_say_nothing():
    assert all(map(says_nothing, (None, "", [], {}, ())))
    assert not any(map(says_nothing, (False, 0, 0.0, " ", [None], [[]], {"x": None})))


def test_every_field_is_named_at_once():
    with pytest.raises(InvalidSpec) as refused:
        require_declared_shapes(
            {"adapters": {"outbound": True}, "conformance": 5},
            {"mission": 5, "commands": True},
            {"validation": "x"},
        )
    assert refused.value.diagnostics["problems"] == [
        "product-topology: adapters.outbound is not a list",
        "product-topology: conformance is not a mapping",
        "repository-spec: commands is not a mapping",
        "repository-spec: mission is not a mapping",
        "workflow-spec: validation is not a mapping",
    ]


def test_a_document_that_is_no_mapping_is_left_to_its_reader():
    require_declared_shapes(None, [], "x")


# A path whose shape the pinned topology schema does not state, or of a document without a schema -> the reader
# that needs the shape: with another one it fails, drops the value without a word, or writes it out as undeclared.
READERS: dict[str, tuple[Any, str]] = {
    "identity.dimensions.*.identity_ref": (node_docs, "_identity_dimensions"),
    "identity.bindings[].dimension": (node_docs, "document_facts"),
    "identity.bindings[].source": (node_docs, "document_facts"),
    "identity.bindings[].rule": (node_docs, "document_facts"),
    "interfaces.forbidden_actions": (implementation, "manifest_forbidden"),
    "interfaces.forbidden_actions[]": (implementation, "manifest_forbidden"),
    "interfaces.actions[].id": (implementation, "_admit_interfaces"),
    "interfaces.actions[].contract_ref": (implementation, "inbound_routes"),
    "interfaces.actions[].result_contract_ref": (
        fixture_lowering,
        "lower_interface_surface",
    ),
    "interfaces.actions[].effect_class": (implementation, "_admit_interfaces"),
    "capabilities.provides[].capability_ref": (compiler, "_declared_capability_refs"),
    "unknowns.non_material[].decided_profile_identities": (
        birth_requirements,
        "_decided_profiles",
    ),
    "repository": (node_birth, "repository_coordinate"),
    "repository.name": (node_docs, "document_facts"),
    "repository.status": (node_birth, "architecture_spec"),
    "product_binding": (node_birth, "_product_ref"),
    "product_binding.rules": (node_docs, "document_facts"),
    "product_binding.rules[]": (node_docs, "document_facts"),
    "authority_order": (node_docs, "document_facts"),
    "authority_order[]": (node_docs, "document_facts"),
    "mission": (node_birth, "architecture_spec"),
    "mission.summary": (node_birth, "architecture_spec"),
    "mission.repository_responsibility": (node_docs, "document_facts"),
    "commands": (node_birth, "repo_mk"),
    "commands.validate": (node_birth, "repo_mk"),
    "commands.repository_execution": (node_docs, "_execution"),
    "commands.repository_execution.phases": (node_docs, "_execution"),
    "commands.repository_execution.phases.*": (node_docs, "_execution"),
    "commands.repository_execution.facade": (node_docs, "_execution"),
    "commands.repository_execution.implementation": (node_docs, "_execution"),
    "commands.repository_execution.facade_source": (node_docs, "document_facts"),
    "packaging.distribution_name": (node_distribution, "node_distribution"),
    "repository_structure.documentation_roots": (node_docs, "_documentation_file"),
    "repository_structure.documentation_roots[]": (node_docs, "_documentation_file"),
    "validation": (dependency_closure, "workflow_witnesses"),
    "validation.witnesses": (dependency_closure, "workflow_witnesses"),
}
VALUES: list[Any] = [
    *("x", 5, True, False, {"x": 1}),
    *([5], ["x"], [["x"]], [{"x": 1}], ["x", {"x": 1}]),
]


def _schema() -> dict[str, Any]:
    path = ROOT / "authority/admitted/.github/product_topology.schema.yaml"
    return yaml.safe_load(path.read_text())


def _stated(path: str) -> Callable[[Any], bool] | None:
    """What the pinned schema admits at a path of the table, or None where it states nothing.

    Shapes come from ``properties``, read by the compiler's own interpreter, and from ``entry_shapes`` for the
    entries of ports and adapters. That text permits a field it does not list, in any shape.
    """
    schema = _schema()
    node: Any = {"fields": schema["properties"]}
    entry = False
    for name in path.split("."):
        key = name.removesuffix("[]")
        if entry:
            node = {"fields": schema["entry_shapes"].get(node, {}).get("fields", {})}
        fields = node.get("fields", {}) if isinstance(node, dict) else {}
        if name == "*":
            node = "identity_dimension_declaration"
        elif key in fields:
            node = fields[key]
        else:
            return None
        node = (
            node["type"] if isinstance(node, dict) and set(node) == {"type"} else node
        )
        entry = name.endswith("[]")
    if node == "implementation_source_coordinate":
        node = schema["entry_shapes"][node]["type"]
    given = (lambda value: [value]) if entry else (lambda value: value)
    if isinstance(node, dict):  # its own shape; its fields have rows of their own
        node = node["type"]
    return lambda value: not schema_violations(given(value), node)


@pytest.mark.parametrize("path", DECLARED_SHAPES[TOPOLOGY])
def test_no_row_is_stricter_than_the_pinned_schema(path):
    """What the owner admits is never refused. Where the owner states nothing, a reader needs the shape."""
    admits = _stated(path)
    if admits is None:
        assert path in READERS
        return
    assert path not in READERS
    for value in VALUES:
        given, where = _holding(path, value)
        problems = shape_problems(TOPOLOGY, given)
        named = [p for p in problems if p.startswith(f"{TOPOLOGY}: {where} is")]
        assert not (admits(value) and named), value


def test_every_other_row_names_its_reader():
    rows = {p for d in (REPOSITORY, WORKFLOW) for p in DECLARED_SHAPES[d]}
    silent = {p for p in DECLARED_SHAPES[TOPOLOGY] if _stated(p) is None}
    assert set(READERS) == rows | silent
    for path, (module, function) in READERS.items():
        source = inspect.getsource(getattr(module, function))
        name = next(n for n in reversed(path.replace("[]", "").split(".")) if n != "*")
        assert name in source, path


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("requirements.hard_constraints", [{"id": "c-1", "rule": "x"}]),
        ("requirements.hard_constraints", ["x", {"id": "c-1"}]),
        ("unknowns.material", [{"id": "u-1"}, "x"]),
        ("ports.outbound[].name", {"en": "Store"}),
        ("ports.inbound[].name", 7),
        ("ports.extension[].note", ["x"]),
        ("adapters.provider[].name", {"en": "Store"}),
        ("product.versioning_family", 7),
        ("lifecycle.note", {"x": 1}),
    ],
)
def test_a_well_formed_or_unread_value_is_no_problem(path, value):
    assert shape_problems(TOPOLOGY, _holding(path, value)[0]) == []


def test_the_sections_have_the_shape_their_owner_states():
    schema = _schema()
    stated = {name: node.get("type") for name, node in schema["properties"].items()}
    sections = {p: s for p, s in DECLARED_SHAPES[TOPOLOGY].items() if "." not in p}
    assert sections and set(sections.values()) == {"mapping"}
    assert {stated[name] for name in sections} == {"object"}


def _kind(document: Any) -> str | None:
    """Which of the three declarations a committed document is, whatever its file is named."""
    if not isinstance(document, dict):
        return None
    for name, keys in (
        (TOPOLOGY, {"product", "identity", "purpose"}),
        (REPOSITORY, {"repository", "product_binding"}),
        (WORKFLOW, {"schema", "workflow", "passes"}),
    ):
        if keys <= set(document) and "manifest_digest" not in document:
            return name
    return None


def test_no_product_of_this_repository_is_refused():
    """Every committed topology, repository spec and workflow spec, those of the fixtures included."""
    found: dict[str, int] = {}
    for path in sorted(ROOT.rglob("*.y*ml")):
        if {".venv", ".git", "node_modules"} & set(path.relative_to(ROOT).parts):
            continue
        try:
            document = yaml.safe_load(path.read_text())
        except (yaml.YAMLError, UnicodeDecodeError):
            continue
        if name := _kind(document):
            found[name] = found.get(name, 0) + 1
            assert shape_problems(name, document) == [], path
    assert set(found) == {TOPOLOGY, REPOSITORY, WORKFLOW} and min(found.values()) > 10


@pytest.mark.parametrize(
    "field", ["id", "contract_ref", "result_contract_ref", "effect_class"]
)
def test_an_action_without_a_field_the_closure_states_is_named(field):
    action = dict.fromkeys(
        ("id", "contract_ref", "result_contract_ref", "effect_class"), "x"
    )
    require_action_fields({"interfaces": {"actions": [action]}})
    # Null is a value: the reader judges it, as before.
    require_action_fields({"interfaces": {"actions": [action | {field: None}]}})
    for nothing in ([], {}) if field == "id" else ():
        with pytest.raises(InvalidSpec, match="does not declare"):
            require_action_fields(
                {"interfaces": {"actions": [action | {field: nothing}]}}
            )
    del action[field]
    with pytest.raises(InvalidSpec) as refused:
        require_action_fields({"interfaces": {"actions": [action]}})
    assert refused.value.diagnostics["problems"] == [
        f"product-topology: interfaces.actions[0].{field} is not declared"
    ]
    for nothing in ({}, {"interfaces": None}, {"interfaces": {"actions": None}}):
        require_action_fields(nothing)
