"""A declaration of another shape than its readers need is refused and named, and an empty one is not.

The stages after the ProductManifest took a malformed value for one that is not declared: architecture documents
without adapters from ``adapters.outbound: true``, no conformance closure from ``conformance: true``. The check can only
refuse, so what it accepts is read exactly as before. The commands are run in test_declared_shapes_commands.py.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from l9_semantic_compiler.engine.errors import InvalidSpec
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

ROOT = Path(__file__).resolve().parents[1]
WRONG: dict[str, list[Any]] = {
    "mapping": ["x", 5, True, False, 0, [[]], [{"x": 1}]],
    "list": ["x", 5, True, False, 0, {"x": 1}],
    "text": [5, True, False, 0, [[]], ["x"], {"x": 1}],
    "flag": ["x", 5, 0, [[]], {"x": 1}],
}
RIGHT: dict[str, Any] = {"mapping": {"x": 1}, "list": ["x"], "text": "x", "flag": False}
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
    given, where = _holding(path, RIGHT[shape])
    named = f"{document}: {where} is not a {shape}"
    assert named not in shape_problems(document, given)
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


def test_the_sections_have_the_shape_their_owner_states():
    schema = yaml.safe_load(
        (ROOT / "authority/admitted/.github/product_topology.schema.yaml").read_text()
    )
    stated = {name: node.get("type") for name, node in schema["properties"].items()}
    sections = {p: s for p, s in DECLARED_SHAPES[TOPOLOGY].items() if "." not in p}
    assert sections and set(sections.values()) == {"mapping"}
    assert {stated[name] for name in sections} == {"object"}


def _products() -> list[tuple[str, Path]]:
    found = []
    for path in sorted(ROOT.glob("tests/specimens/**/*.yaml")) + sorted(
        ROOT.glob("*.yaml")
    ):
        for document in (TOPOLOGY, REPOSITORY, WORKFLOW):
            if path.name == f"{document}.yaml":
                found.append((document, path))
    return found


def test_no_product_of_this_repository_is_refused():
    products = _products()
    assert {document for document, _ in products} == {TOPOLOGY, REPOSITORY, WORKFLOW}
    for document, path in products:
        assert shape_problems(document, yaml.safe_load(path.read_text())) == [], path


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
    del action[field]
    with pytest.raises(InvalidSpec) as refused:
        require_action_fields({"interfaces": {"actions": [action]}})
    assert refused.value.diagnostics["problems"] == [
        f"product-topology: interfaces.actions[0].{field} is not declared"
    ]
    for nothing in ({}, {"interfaces": None}, {"interfaces": {"actions": None}}):
        require_action_fields(nothing)
