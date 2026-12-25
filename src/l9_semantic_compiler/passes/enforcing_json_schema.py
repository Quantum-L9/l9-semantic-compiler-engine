"""``l9.binding/json-schema-2020-12@2``: structural requirements as enforcing keywords (ADR-0018).

The binding is a Foundation candidate read from its catalog entry at an exact revision. Which keyword
a construct becomes is read from the entry's ``maps``, ``semantic_type_map`` and ``format_map``; this
module holds only how a construct's value is rendered. Nothing of the source survives beside the
keywords except its digest, and the observation reads the keywords alone.
"""

from __future__ import annotations

import functools
import json
import re
from collections.abc import Iterator, Mapping
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from ..engine.canonical import canonical_json
from ..engine.errors import (
    InvalidTargetBinding,
    LoweringUnavailable,
)
from .structural_requirements import (
    COMPOSITIONS,
    DIGEST_FIELD,
    differing_parts,
    normal_form,
)

JSON_SCHEMA_2_BINDING = "l9.binding/json-schema-2020-12@2"
JSON_SCHEMA_IR = "l9.json-schema-ir/v1"
# Kept out of lower.SUPPORTED_TARGETS: a binding registry file can never name it, so the target
# exists only through the pending-admission candidate.
ENFORCING_JSON_SCHEMA_TARGET = "json-schema-enforcing"
JSON_SCHEMA_2020_12 = "https://json-schema.org/draft/2020-12/schema"
# "$ outside a class" as both ECMA-262 and Python re decide it (value_rendering.pattern).
END_OF_INPUT = r"(?![\s\S])"

_SHAPE_CONSTRUCTS = (
    "additional_properties",
    "property_names",
    "items",
    "not",
    "when",
    "then",
    "else",
)
_NAMED_SHAPES = ("properties", "definitions")
_UNORDERED = ("required", "enum", *COMPOSITIONS)
_ABSOLUTE_URI = re.compile(
    r"[A-Za-z][A-Za-z0-9+.-]*:[A-Za-z0-9._~:/?\[\]@!$&'()*+,;=%-]+\Z"
)


# The semantic digest of every field of the catalog entry, as this module was written against it. The
# entry is mostly prose, so a reworded sentence can change what a keyword must do while every name
# stays. A pin moves only together with the code that renders the new text.
IMPLEMENTED_BINDING: dict[str, str] = {
    "id": "sha256:4fab06df5b47436163004fb12049de1cb1aa9d76abedc925ece1efc887eb7f6f",
    "class": "sha256:aa962f43aa13b734bd1704f05204720de1c69a6c1a3969fd131c78c6240e7f57",
    "source_ir": "sha256:e12072fbcc31defd71882f3535c6ca402fc1b61484608aaa8166faa66ca53200",
    "target_ir": "sha256:bee0aa928a56b035884c959d6cd824483339c7432b5b98645f5d0f8e0969f12a",
    "target": "sha256:967a935df67b73de960c70a699ddc2006a391bc76e5b6da6ed837a2e5f0f0bd0",
    "successor_of": "sha256:ae4020798d3bc46320671a16694aa0599cacd012bf8fe4ed7797081de2b86451",
    "schema_ref": "sha256:2f81d375ca3c70f98c7de2ebaa708b8853d2c9cdeff7d2611188a7e470394de2",
    "schema_uri": "sha256:d421ef34c3980655c5e6d2f56234eec5435061d7aaa499cf1728b94c35d10875",
    "semantic_type_map": "sha256:d042d35465e3ed8bff21e2d76cb66b8d48ff2434c28c5c2b67af12da097986ea",
    "maps": "sha256:f927ee38cf59af33640ec53f465ab72317e9fa9c6a19873c5bc0eb6025d2ba7a",
    "value_rendering": "sha256:600a9c9c2f5a047c4bc27ea26ef329badcd6e065586b173302d86f699dfc2d14",
    "format_map": "sha256:269149b06b0dfdd03376d598cc9ad82bff0594a919b0d824f5a1c0e6f758f6ba",
    "document": "sha256:683ce889e51000d3ad9bab9585716378ba59c7452b5c0d7baa4ecbd237704c8d",
    "observation": "sha256:d25b3e5f90b147926282f596d14e9d61dc1681e0e3a5125d2baa0f1863d3599d",
    "rules": "sha256:d114e2eca3ec48287ed361cbe2b009c0bd01392ccd39d7a1fe8c374ff0399626",
}


def require_enforcing_binding(entry: Mapping[str, Any]) -> None:
    """The catalog entry is the @2 binding this module renders, or a refusal naming the fields."""
    differing = differing_parts(entry, IMPLEMENTED_BINDING)
    if differing:
        raise InvalidTargetBinding(
            "the candidate binding is not the one this compiler renders",
            diagnostics={
                "binding_ref": entry.get("id"),
                "differing_parts": differing,
            },
        )


# --- lowering and rendering ------------------------------------------------------------------
@functools.lru_cache(maxsize=1024)
def render_pattern(text: str) -> str:
    """*text* with every end-of-input anchor stated so that Python re and ECMA-262 agree."""
    out: list[str] = []
    in_class = False
    index = 0
    while index < len(text):
        char = text[index]
        if char == "\\":
            out.append(text[index : index + 2])
            index += 2
            continue
        if char in "[]":
            in_class = char == "["
        out.append(END_OF_INPUT if char == "$" and not in_class else char)
        index += 1
    return "".join(out)


def _render_value(construct: str, value: Any, binding: Mapping[str, Any]) -> Any:
    if construct in _NAMED_SHAPES:
        return {name: lower_shape(shape, binding) for name, shape in value.items()}
    if construct in COMPOSITIONS:
        return [lower_shape(shape, binding) for shape in value]
    if construct in _SHAPE_CONSTRUCTS and not isinstance(value, bool):
        return lower_shape(value, binding)
    if construct == "definition":
        return f"#/{binding['maps']['definitions']}/{value}"
    if construct == "format":
        return render_pattern(binding["format_map"][value])
    if construct == "pattern":
        return render_pattern(value)
    return value


def lower_shape(shape: Mapping[str, Any], binding: Mapping[str, Any]) -> dict[str, Any]:
    """One shape as one schema object: the keywords of its own node and no others."""
    maps = binding["maps"]
    out: dict[str, Any] = {}
    if "type" in shape:
        out.update(binding["semantic_type_map"][shape["type"]])
        if maps["pattern"] in out:
            out[maps["pattern"]] = render_pattern(out[maps["pattern"]])
    for construct, value in shape.items():
        if construct == "type":
            continue
        keyword = maps[construct]
        if keyword in out:
            raise LoweringUnavailable(
                "one keyword would have to hold two constraints of one shape",
                diagnostics={"construct": construct, "keyword": keyword},
            )
        out[keyword] = _render_value(construct, value, binding)
    return out


def lower_structural_requirements(
    document: Mapping[str, Any], binding: Mapping[str, Any]
) -> dict[str, Any]:
    """The complete schema document of *document*, or a refusal; never a weaker schema.

    A document with ``unresolved`` entries states less than its contract, so any schema of it would
    accept what the contract refuses. It is refused whole and every entry is named.
    """
    if document["unresolved"]:
        raise LoweringUnavailable(
            "the document leaves requirements of its contract unresolved; a schema weaker "
            "than its contract is never emitted",
            diagnostics={
                "binding_ref": binding["id"],
                "unresolved": [
                    {k: entry[k] for k in ("id", "reason", "statement", "locator")}
                    for entry in document["unresolved"]
                ],
            },
        )
    source = normal_form(document)
    schema = lower_shape(source["root"], binding)
    if source["definitions"]:
        keyword = binding["maps"]["definitions"]
        schema[keyword] = _render_value("definitions", source["definitions"], binding)
    schema["$schema"] = binding["schema_uri"]
    if _ABSOLUTE_URI.match(document["contract"]["ref"]):
        schema["$id"] = document["contract"]["ref"]
    schema["$comment"] = f"{binding['id']} {document[DIGEST_FIELD]}"
    return schema


def render_enforcing_json_schema(schema: Mapping[str, Any]) -> bytes:
    text = json.dumps(schema, sort_keys=True, indent=2, ensure_ascii=False)
    return (text + "\n").encode()


# --- structure and observation ---------------------------------------------------------------
def _references(node: Any) -> Iterator[str]:
    if isinstance(node, dict):
        # A property named $ref maps to a schema object, never to text.
        if isinstance(node.get("$ref"), str):
            yield node["$ref"]
        for child in node.values():
            yield from _references(child)
    elif isinstance(node, list):
        for child in node:
            yield from _references(child)


# Where a schema holds schemas, among the keywords the binding renders.
_ONE_SCHEMA = frozenset(
    {"items", "additionalProperties", "propertyNames", "not", "if", "then", "else"}
)
_SCHEMAS_BY_NAME = frozenset({"properties", "$defs"})
_SCHEMA_LISTS = frozenset({"allOf", "anyOf", "oneOf"})
_LAYER = 16


def _layers(document: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """*document* in layers of a few levels, each of which is valid iff the schemas in it are.

    ``jsonschema`` spends many frames on one level of the meta-schema, so a schema as deep as its
    source may be does not fit in one call. Being a valid schema is a property of each schema and
    of the schemas inside it, so the deeper ones can be judged beside it.
    """
    here: list[Any] = [document]
    while here:
        below: list[Any] = []

        def cut(schema: Any, room: int, deeper: list[Any]) -> Any:
            if not isinstance(schema, dict):
                return schema
            if room == 0:
                deeper.append(schema)
                return {}
            out = dict(schema)
            for keyword, value in schema.items():
                if keyword in _ONE_SCHEMA:
                    out[keyword] = cut(value, room - 1, deeper)
                elif keyword in _SCHEMAS_BY_NAME and isinstance(value, dict):
                    out[keyword] = {
                        n: cut(s, room - 1, deeper) for n, s in value.items()
                    }
                elif keyword in _SCHEMA_LISTS and isinstance(value, list):
                    out[keyword] = [cut(s, room - 1, deeper) for s in value]
            return out

        yield {"allOf": [cut(schema, _LAYER, below) for schema in here]}
        here = below


def _unambiguous(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out = dict(pairs)
    if len(out) != len(pairs):
        # A repeated keyword is read differently by different validators.
        raise ValueError("a keyword or name is repeated")
    return out


def _not_json(constant: str) -> Any:
    raise ValueError(f"{constant} is not JSON")


def parse_enforcing_schema(content: bytes) -> dict[str, Any]:
    """The schema document of *content*; ``ValueError`` unless it is a valid, local 2020-12 one."""
    document = json.loads(
        content.decode("utf-8"),
        object_pairs_hook=_unambiguous,
        parse_constant=_not_json,
    )
    if not isinstance(document, dict) or document.get("$schema") != JSON_SCHEMA_2020_12:
        raise ValueError("not a JSON Schema 2020-12 document")
    try:
        for layer in _layers(document):
            Draft202012Validator.check_schema(layer)
    except SchemaError as exc:
        raise ValueError(f"violates the 2020-12 meta-schema: {exc.message}") from exc
    definitions = document.get("$defs", {})
    for reference in _references(document):
        prefix, _, name = reference.rpartition("/")
        if prefix != "#/$defs" or name not in definitions:
            raise ValueError(f"reference {reference!r} is not a local definition")
    return document


def enforced_constraints(
    schema: Mapping[str, Any], binding: Mapping[str, Any]
) -> dict[str, Any]:
    """What *schema* enforces, as keywords alone (the binding's ``observation``).

    Annotations and root identity are dropped, absent keywords take their 2020-12 meaning, and lists
    without an order are sorted. Any keyword outside ``maps`` stays as it is, so it diverges from
    every rendering instead of being skipped.
    """
    out = _enforced(schema, binding)
    if out.get("$schema") == binding["schema_uri"]:
        del out["$schema"]
    out.pop("$id", None)
    return out


def _by_value(value: Any) -> Any:
    """A bound or literal as the source schema's json_equality reads it: 5.0 is 5."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, list):
        return [_by_value(member) for member in value]
    return value


def _enforced(node: Any, binding: Mapping[str, Any]) -> Any:
    if not isinstance(node, dict):
        return node
    maps, types = binding["maps"], binding["semantic_type_map"]
    out = {
        k: _by_value(v)
        for k, v in node.items()
        if k not in binding["observation"]["ignored"]
    }
    if out.get("type") == types["object"]["type"]:
        out.setdefault(maps["properties"], {})
        out.setdefault(maps["required"], [])
        out.setdefault(maps["additional_properties"], True)
    if out.get("type") == types["array"]["type"]:
        out.setdefault(maps["items"], {})
    for construct in _NAMED_SHAPES:
        named = out.get(maps[construct])
        if isinstance(named, dict):
            out[maps[construct]] = {k: _enforced(v, binding) for k, v in named.items()}
    for construct in _SHAPE_CONSTRUCTS:
        if maps[construct] in out:
            out[maps[construct]] = _enforced(out[maps[construct]], binding)
    for construct in _UNORDERED:
        members = out.get(maps[construct])
        if isinstance(members, list):
            if construct in COMPOSITIONS:
                members = [_enforced(member, binding) for member in members]
            out[maps[construct]] = sorted(members, key=canonical_json)
    return out
