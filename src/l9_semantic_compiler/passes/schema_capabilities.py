"""Capability matrices: which schema constraints each validator actually enforces.

Two validators exist:

* ``l9.schema-definition/v1``, the historical interpreter in
  ``passes.validate.schema_violations``. Its behavior is frozen: admitted
  artifacts depend on it, so this module records it and never changes it.
* The proposed strict candidate successor in ``passes.schema_candidate_v2``,
  where every supported keyword is enforced and anything else fails closed.

Each matrix entry states whether one keyword on one type is enforced, and
carries a probe: a descriptor plus a value that violates the constraint. The
test suite runs every probe against the real validator, so the matrix is
evidence, not documentation. ``v1_unenforced_constraints`` lists the declared
constraints of a v1 descriptor that the v1 interpreter would silently ignore,
so a generator can refuse to claim enforcement it does not have.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

V1_DIALECT = "l9.schema-definition/v1"
CANDIDATE_V2_DIALECT = "l9.schema-dialect/candidate-v2@1"


@dataclass(frozen=True)
class Capability:
    dialect: str
    type: str
    keyword: str
    enforced: bool
    descriptor: dict[str, Any]
    violating_value: Any
    conforming_value: Any
    note: str = ""


def _v1(type_: str, keyword: str, enforced: bool, descriptor, bad, good, note=""):
    return Capability(V1_DIALECT, type_, keyword, enforced, descriptor, bad, good, note)


def _v2(type_: str, keyword: str, descriptor, bad, good, note=""):
    return Capability(
        CANDIDATE_V2_DIALECT, type_, keyword, True, descriptor, bad, good, note
    )


V1_CAPABILITIES: tuple[Capability, ...] = (
    _v1("string", "type", True, {"type": "string"}, "", "x", "blank strings fail"),
    _v1("string", "const", True, {"type": "string", "const": "a"}, "b", "a"),
    _v1("string", "enum", True, {"type": "string", "enum": ["a"]}, "b", "a"),
    _v1("boolean", "type", True, {"type": "boolean"}, 1, True),
    _v1("boolean", "const", True, {"type": "boolean", "const": True}, False, True),
    _v1(
        "string_list",
        "type",
        True,
        {"type": "string_list"},
        ["a", ""],
        ["a"],
        "items must be non-blank strings",
    ),
    _v1(
        "string_list",
        "min_items",
        False,
        {"type": "string_list", "min_items": 1},
        [],
        ["a"],
        "min_items is evaluated only for type array",
    ),
    _v1(
        "string_list",
        "items",
        False,
        {"type": "string_list", "items": {"type": "string", "const": "a"}},
        ["b"],
        ["a"],
        "items is evaluated only for type array",
    ),
    _v1("array", "type", True, {"type": "array"}, {}, []),
    _v1("array", "min_items", True, {"type": "array", "min_items": 1}, [], [1]),
    _v1(
        "array",
        "items",
        True,
        {"type": "array", "items": {"type": "string", "const": "a"}},
        ["b"],
        ["a"],
    ),
    _v1(
        "array",
        "max_items",
        False,
        {"type": "array", "max_items": 1},
        [1, 2],
        [1],
        "keyword not recognized",
    ),
    _v1("object", "type", True, {"type": "object"}, [], {}),
    _v1(
        "object", "required", True, {"type": "object", "required": ["a"]}, {}, {"a": 1}
    ),
    _v1(
        "object",
        "properties",
        True,
        {"type": "object", "properties": {"a": {"type": "string"}}},
        {"a": 1},
        {"a": "x"},
    ),
    _v1(
        "object",
        "fields",
        True,
        {"type": "object", "fields": {"a": {"type": "string"}}},
        {"a": 1},
        {"a": "x"},
        "alias of properties",
    ),
    _v1(
        "object",
        "additional_properties",
        False,
        {"type": "object", "properties": {}, "additional_properties": False},
        {"x": 1},
        {},
        "keyword not recognized; objects are always open",
    ),
    _v1(
        "object",
        "properties.null",
        False,
        {"type": "object", "properties": {"a": {"type": "string"}}},
        {"a": None},
        {"a": "x"},
        "a null value of a non-required property is never checked",
    ),
    _v1(
        "string",
        "required",
        False,
        {"type": "string", "required": ["a"]},
        "x",
        "x",
        "required is evaluated only for type object",
    ),
    _v1(
        "string",
        "pattern",
        False,
        {"type": "string", "pattern": "^a$"},
        "b",
        "a",
        "keyword not recognized",
    ),
    _v1(
        "integer",
        "type",
        False,
        {"type": "integer"},
        "x",
        1,
        "type not recognized: every value, including integers, is rejected",
    ),
    _v1(
        "number",
        "type",
        False,
        {"type": "number"},
        "x",
        1.5,
        "type not recognized: every value, including numbers, is rejected",
    ),
)

V2_CAPABILITIES: tuple[Capability, ...] = (
    _v2("string", "type", {"type": "string"}, 1, ""),
    _v2("string", "const", {"type": "string", "const": "a"}, "b", "a"),
    _v2("string", "enum", {"type": "string", "enum": ["a"]}, "b", "a"),
    _v2("boolean", "type", {"type": "boolean"}, 1, True),
    _v2("boolean", "const", {"type": "boolean", "const": True}, False, True),
    _v2("integer", "type", {"type": "integer"}, 1.5, 1),
    _v2("integer", "enum", {"type": "integer", "enum": [1, 2]}, 3, 2),
    _v2("number", "type", {"type": "number"}, "1", 1.5),
    _v2("null", "type", {"type": "null"}, 0, None),
    _v2("string_list", "type", {"type": "string_list"}, [1], ["", "a"]),
    _v2("string_list", "min_items", {"type": "string_list", "min_items": 1}, [], ["a"]),
    _v2(
        "array",
        "items",
        {"type": "array", "items": {"type": "string", "const": "a"}},
        ["b"],
        ["a"],
    ),
    _v2(
        "array",
        "min_items",
        {"type": "array", "items": {"type": "string"}, "min_items": 1},
        [],
        ["a"],
    ),
    _v2(
        "object",
        "required",
        {
            "type": "object",
            "fields": {"a": {"type": "string"}},
            "required": ["a"],
            "additional_properties": False,
        },
        {},
        {"a": "x"},
    ),
    _v2(
        "object",
        "fields",
        {
            "type": "object",
            "fields": {"a": {"type": "string"}},
            "additional_properties": False,
        },
        {"a": 1},
        {"a": "x"},
    ),
    _v2(
        "object",
        "additional_properties",
        {
            "type": "object",
            "fields": {"a": {"type": "string"}},
            "additional_properties": False,
        },
        {"b": "x"},
        {"a": "x"},
    ),
)

# Descriptors the strict successor must reject before evaluating any payload.
V2_REJECTED_DESCRIPTORS: tuple[tuple[str, dict[str, Any]], ...] = (
    ("unknown_keyword", {"type": "string", "pattern": "^a$"}),
    ("unknown_type", {"type": "any"}),
    ("missing_type", {"const": "a"}),
    ("min_items_on_scalar", {"type": "string", "min_items": 1}),
    ("items_on_string_list", {"type": "string_list", "items": {"type": "string"}}),
    ("array_without_items", {"type": "array"}),
    ("object_without_openness", {"type": "object", "fields": {}}),
    (
        "unrestricted_open_object",
        {"type": "object", "fields": {}, "additional_properties": True},
    ),
    (
        "required_without_descriptor",
        {
            "type": "object",
            "fields": {},
            "required": ["a"],
            "additional_properties": False,
        },
    ),
    ("const_type_mismatch", {"type": "string", "const": 1}),
    ("object_const", {"type": "object", "const": {}}),
    ("negative_min_items", {"type": "string_list", "min_items": -1}),
)

_V1_OBJECT_KEYS = {"required", "properties", "fields"}
_V1_RECOGNIZED = {"type", "const", "enum", "required", "properties", "fields"}
_V1_RECOGNIZED |= {"items", "min_items"}
_V1_UNRECOGNIZED_TYPES = {"integer", "number"}


def v1_unenforced_constraints(descriptor: Any, path: str = "$") -> list[dict[str, str]]:
    """List the declared constraints of a v1 descriptor that v1 would not enforce.

    The result mirrors ``V1_CAPABILITIES``: it does not run or change the v1
    interpreter. An empty list means every declared keyword is evaluated.
    """
    found: list[dict[str, str]] = []
    if not isinstance(descriptor, dict):
        return found
    kind = descriptor.get("type")

    def record(keyword: str, reason: str, at: str = path) -> None:
        found.append({"path": at, "keyword": keyword, "reason": reason})

    for keyword in sorted(set(descriptor) - _V1_RECOGNIZED):
        record(keyword, "keyword not recognized by the v1 interpreter")
    if kind in _V1_UNRECOGNIZED_TYPES:
        record("type", "type not recognized: every value is rejected")
    if "min_items" in descriptor and kind != "array":
        record("min_items", "min_items is evaluated only for type array")
    if "items" in descriptor and kind != "array":
        record("items", "items is evaluated only for type array")
    # v1 evaluates required only on objects, plus one special case: an array
    # items descriptor with no type whose items must carry the required keys.
    items_without_type = kind is None and path.endswith("[]")
    if "required" in descriptor and kind != "object" and not items_without_type:
        record("required", "required is evaluated only for type object")
    for keyword in sorted((_V1_OBJECT_KEYS - {"required"}) & set(descriptor)):
        if kind != "object":
            record(keyword, f"{keyword} is evaluated only for type object")
    children = descriptor.get("fields")
    if children is None:
        children = descriptor.get("properties")
    if kind == "object" and isinstance(children, dict):
        required = set(descriptor.get("required") or [])
        for key, child in children.items():
            child_path = f"{path}.{key}"
            if key not in required:
                record(
                    "properties.null",
                    "a null value of this non-required property is never checked",
                    child_path,
                )
            found.extend(v1_unenforced_constraints(child, child_path))
    if kind == "array" and isinstance(descriptor.get("items"), dict):
        found.extend(v1_unenforced_constraints(descriptor["items"], f"{path}[]"))
    return found
