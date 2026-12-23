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

from ..engine.candidate_authority import strict_candidate_preflight
from ..engine.canonical import canonical_json
from ..engine.errors import (
    InvalidTargetBinding,
    LoweringUnavailable,
    SemanticCompilerError,
)
from .structural_requirements import (
    COMPOSITIONS,
    DIGEST_FIELD,
    FORMATS,
    STRUCTURAL_REQUIREMENTS_ARTIFACT,
    TYPE_CONSTRAINTS,
    grammar_constructs,
    normal_form,
)

JSON_SCHEMA_1_BINDING = "l9.binding/json-schema-2020-12@1"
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
_DOCUMENT_KEYWORDS = {"$schema", "$id", "$comment"}
_ABSOLUTE_URI = re.compile(
    r"[A-Za-z][A-Za-z0-9+.-]*:[A-Za-z0-9._~:/?\[\]@!$&'()*+,;=%-]+\Z"
)


def require_enforcing_binding(entry: Mapping[str, Any]) -> None:
    """The catalog entry is the @2 binding this module renders, or a typed refusal."""
    rendering = entry.get("value_rendering") or {}
    observation = entry.get("observation") or {}
    checks = {
        "successor_of": entry.get("successor_of") == JSON_SCHEMA_1_BINDING,
        "schema_ref": entry.get("schema_ref") == STRUCTURAL_REQUIREMENTS_ARTIFACT,
        "schema_uri": entry.get("schema_uri") == JSON_SCHEMA_2020_12,
        "source_ir": entry.get("source_ir") == "structural_requirements_ir",
        "target_ir": entry.get("target_ir") == "json_schema_ir",
        "semantic_type_map": set(entry.get("semantic_type_map") or {})
        == set(TYPE_CONSTRAINTS),
        "maps": set(entry.get("maps") or {}) == grammar_constructs(),
        "format_map": set(entry.get("format_map") or {}) == set(FORMATS),
        "value_rendering.pattern": END_OF_INPUT in str(rendering.get("pattern")),
        "document": _DOCUMENT_KEYWORDS <= set(entry.get("document") or {}),
        "observation.ignored": isinstance(observation.get("ignored"), list),
    }
    failed = sorted(name for name, passed in checks.items() if not passed)
    if failed:
        raise InvalidTargetBinding(
            "the candidate binding is not the one this compiler renders",
            diagnostics={"binding_ref": entry.get("id"), "differing_fields": failed},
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


def parse_enforcing_schema(content: bytes) -> dict[str, Any]:
    """The schema document of *content*; ``ValueError`` unless it is a valid, local 2020-12 one."""
    try:
        document = strict_candidate_preflight("schema.json", content)
    except SemanticCompilerError as exc:
        # A repeated keyword is read differently by different validators.
        raise ValueError(str(exc)) from exc
    if not isinstance(document, dict) or document.get("$schema") != JSON_SCHEMA_2020_12:
        raise ValueError("not a JSON Schema 2020-12 document")
    try:
        Draft202012Validator.check_schema(document)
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


def _enforced(node: Any, binding: Mapping[str, Any]) -> Any:
    if not isinstance(node, dict):
        return node
    maps, types = binding["maps"], binding["semantic_type_map"]
    out = {k: v for k, v in node.items() if k not in binding["observation"]["ignored"]}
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
