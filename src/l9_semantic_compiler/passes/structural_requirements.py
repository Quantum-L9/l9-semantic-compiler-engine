"""The document check and normal form of ``l9.structural-requirements-ir/v1`` (ADR-0018).

The contract is ``l9.schema/structural-requirements-ir@1``, a Foundation candidate read at an exact
revision (``engine/structural_candidate.py``). Every rule below is one of its ``semantic_rules`` and
is reported under that exact string. The grammar this module implements is stated as tables, and
:func:`require_implemented_grammar` refuses a candidate schema whose grammar is not exactly these
tables, so a construct is never read by one side alone.

A document states what a JSON value must be. Whether a value is that is decided in
``passes/enforcement_witness.py``; how a target enforces it, in ``passes/enforcing_json_schema.py``.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterator, Mapping
from typing import Any

from ..engine.canonical import canonical_json, digest
from ..engine.errors import InvalidSpec, UnknownSemanticOperator
from .validate import schema_violations

STRUCTURAL_REQUIREMENTS_SCHEMA = "l9.structural-requirements-ir/v1"
STRUCTURAL_REQUIREMENTS_ARTIFACT = "l9.schema/structural-requirements-ir@1"
DIGEST_FIELD = "structural_requirements_digest"
STRUCTURAL = "structural"
MAX_DEPTH = 256
MAX_NODES = 50_000
MAX_REPORTED = 20
_REVISION = re.compile(r"[0-9a-f]{40}\Z")
Violation = tuple[str, str, str]

# --- rules (structural_requirements_ir.schema.yaml#semantic_rules) ---------------------------
R_DEPTH = "the_document_nests_at_most_max_depth_levels"
R_SIZE = "the_document_holds_at_most_max_nodes_nodes"
R_JSON = (
    "every_value_in_the_document_is_a_json_value_with_string_keys_and_encodable_text"
)
R_DIGEST = "structural_requirements_digest_is_the_semantic_digest_of_the_normalized_document_without_it"
R_SOURCE = "contract_source_names_artifact_locator_full_revision_and_semantic_digest"
R_KEYS = "every_mapping_carries_only_the_fields_this_schema_declares_for_it"
R_NODE = "every_shape_is_exactly_one_node_kind_with_exactly_the_fields_of_that_kind"
R_TYPE = "every_type_is_a_semantic_type_of_this_grammar_and_an_unknown_type_is_refused_never_defaulted"
R_CONSTRAINT = (
    "every_constraint_is_one_the_grammar_declares_for_the_type_it_stands_beside"
)
R_STATED = "every_object_states_properties_required_and_additional_properties_and_every_array_states_items"
R_REQUIRED = "every_required_name_is_unique_and_is_named_in_properties"
R_COUNT = "every_count_bound_is_an_integer_of_at_least_0"
R_NUMBER = "every_numeric_literal_is_an_integer_in_the_interoperable_range"
R_RANGE = "no_range_is_empty_by_its_own_bounds"
R_LITERAL = "every_literal_is_a_scalar_and_no_two_values_of_an_enum_are_equal"
R_PATTERN = "every_pattern_is_in_the_pattern_dialect"
R_FORMAT = "every_format_is_in_the_closed_format_set_and_stands_beside_no_pattern"
R_MEMBERS = (
    "every_composition_states_at_least_two_members_and_no_two_are_the_same_shape"
)
R_REF = "every_definition_reference_names_a_definition_of_the_same_document"
R_REACH = "every_definition_name_is_a_lower_snake_case_identifier_and_every_definition_is_reachable_from_root"
R_CYCLE = "every_cycle_of_definitions_descends_into_the_value"
R_UNRES = "every_unresolved_entry_has_a_unique_id_and_a_declared_reason"
R_PROV = "provenance_names_the_ir_transition_from_the_catalog_and_its_operations"

# --- grammar -------------------------------------------------------------------------------
_NUMERIC = ("minimum", "maximum", "exclusive_minimum", "exclusive_maximum")
TYPE_CONSTRAINTS: dict[str, tuple[str, ...]] = {
    "string": ("min_length", "max_length", "pattern", "format"),
    "integer": _NUMERIC,
    "number": _NUMERIC,
    "boolean": (),
    "null": (),
    "object": (
        "properties",
        "required",
        "additional_properties",
        "property_names",
        "min_properties",
        "max_properties",
    ),
    "array": ("items", "min_items", "max_items", "unique_items"),
    "semantic_digest": (),
    "reference": (),
    "any": (),
}
ALWAYS_STATED = {
    "object": ("properties", "required", "additional_properties"),
    "array": ("items",),
}
COMPOSITIONS = ("all_of", "any_of", "one_of")
# node kind -> (required fields, optional fields)
NODE_KINDS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "type": (("type",), ()),
    "const": (("const",), ()),
    "enum": (("enum",), ()),
    "definition": (("definition",), ()),
    "all_of": (("all_of",), ()),
    "any_of": (("any_of",), ()),
    "one_of": (("one_of",), ()),
    "not": (("not",), ()),
    "when": (("when", "then"), ("else",)),
}
FORMATS = ("rfc3339_date_time_no_leap_second",)
UNRESOLVED_REASONS = (
    "outside_grammar",
    "pattern_outside_dialect",
    "format_not_exactly_enforceable",
    "lexical_form",
    "cross_field_relation",
    "contract_silent",
)
COUNT_RANGES = (
    ("min_length", "max_length"),
    ("min_items", "max_items"),
    ("min_properties", "max_properties"),
)
MAX_INTEROPERABLE = 2**53 - 1
IR_TRANSITION = {"from": "l9.contract-ir/v1", "to": "l9.structural-requirements-ir/v1"}
DEFINITION_NAME = re.compile(r"[a-z][a-z0-9_]*\Z")


def grammar_constructs() -> set[str]:
    """Every construct a target binding must map, the semantic types excepted."""
    constraints = {c for names in TYPE_CONSTRAINTS.values() for c in names}
    fields = {f for req, opt in NODE_KINDS.values() for f in (*req, *opt)}
    return constraints | (fields - {"type"}) | {"definitions"}


# --- pattern dialect -------------------------------------------------------------------------
_SYNTAX = frozenset("^$\\.*+?()[]{}|")
_CONTROL = {"t": "\t", "n": "\n", "r": "\r", "f": "\f", "v": "\v"}
_HEX = re.compile(r"x([0-9A-Fa-f]{2})|u([0-9A-Fa-f]{4})")
_COUNTED = re.compile(r"\{([0-9]{1,5})(?:(,)([0-9]{1,5})?)?\}")
_SET_OPERATORS = ("--", "&&", "~~", "||")
MAX_REPEAT = 65535


class _Outside(ValueError):
    """The pattern leaves the dialect."""


def _escape(text: str, i: int, *, in_class: bool) -> tuple[str, int]:
    """The character an escape at ``i`` stands for, and the index after it."""
    follow = text[i + 1 : i + 2]
    if follow and (follow in _SYNTAX or follow == "/" or (in_class and follow == "-")):
        return follow, i + 2
    if follow in _CONTROL:
        return _CONTROL[follow], i + 2
    found = _HEX.match(text, i + 1)
    if found:
        code = int(found.group(1) or found.group(2), 16)
        if 0xD800 <= code <= 0xDFFF:
            raise _Outside("escape names a surrogate")
        return chr(code), found.end()
    raise _Outside(f"escape \\{follow} is not in the dialect")


def _class_member(text: str, i: int) -> tuple[str, int]:
    if text[i] == "\\":
        return _escape(text, i, in_class=True)
    if text[i] == "[":
        raise _Outside("unescaped [ in a class")
    return text[i], i + 1


def _class_end(text: str, i: int) -> int:
    """Index after the character class that opens at ``i``."""
    i += 2 if text.startswith("[^", i) else 1
    start = i
    while i < len(text) and text[i] != "]":
        if text.startswith(_SET_OPERATORS, i):
            raise _Outside(f"{text[i : i + 2]} in a class")
        low, i = _class_member(text, i)
        if text[i : i + 1] == "-" and text[i + 1 : i + 2] not in ("", "]"):
            if text.startswith("--", i):
                raise _Outside("-- in a class")
            high, i = _class_member(text, i + 1)
            if low > high:
                raise _Outside(f"class range {low!r} to {high!r} descends")
    if i >= len(text):
        raise _Outside("class does not end")
    if i == start:
        raise _Outside("empty class")
    return i + 1


def _repeat_end(text: str, i: int) -> int:
    """Index after the quantifier that starts at ``i``, its lazy mark included."""
    if text[i] == "{":
        found = _COUNTED.match(text, i)
        if not found:
            raise _Outside("{ is neither escaped nor a counted quantifier")
        low = int(found.group(1))
        high = int(found.group(3)) if found.group(3) else low
        if max(low, high) > MAX_REPEAT or low > high:
            raise _Outside(f"quantifier {found.group()} is out of range")
        i = found.end()
    else:
        i += 1
    return i + 1 if text[i : i + 1] == "?" else i


def pattern_problem(text: str) -> str | None:
    """None when ``text`` is in pattern_dialect, else why not."""
    groups: list[bool] = []  # for each open group, whether it may be quantified
    repeatable = False
    i = 0
    try:
        while i < len(text):
            char = text[i]
            if char == "\\":
                _, i = _escape(text, i, in_class=False)
                repeatable = True
            elif char == "[":
                i = _class_end(text, i)
                repeatable = True
            elif char == "(":
                look = text.startswith(("(?=", "(?!"), i)
                if text.startswith("(?", i) and not look and text[i + 2 : i + 3] != ":":
                    raise _Outside("group form is not in the dialect")
                groups.append(not look)
                i += 3 if text.startswith("(?", i) else 1
                repeatable = False
            elif char == ")":
                if not groups:
                    raise _Outside("unbalanced )")
                repeatable = groups.pop()
                i += 1
            elif char in "|^$":
                repeatable = False
                i += 1
            elif char in "*+?{":
                if not repeatable:
                    raise _Outside(f"{char} repeats nothing the dialect lets repeat")
                i = _repeat_end(text, i)
                repeatable = False
            elif char in _SYNTAX:
                raise _Outside(f"unescaped {char}")
            else:
                repeatable = True
                i += 1
        if groups:
            raise _Outside("group does not end")
        re.compile(text)
    except (_Outside, re.error, RecursionError, OverflowError) as exc:
        return str(exc) or type(exc).__name__
    return None


# --- normal form and digest ------------------------------------------------------------------
def _canon_text(value: Any) -> bytes:
    return canonical_json(value)


def normalize_shape(node: Any) -> Any:
    """Normal form of one shape. A malformed node is kept as it is; the checks reject it."""
    if not isinstance(node, dict):
        return node
    out = dict(node)
    for key in ("then", "else", "items", "additional_properties", "property_names"):
        if key in out:
            out[key] = normalize_shape(out[key])
    for key in ("not", "when"):
        if key in out:
            out[key] = normalize_shape(out[key])
    if isinstance(out.get("properties"), dict):
        out["properties"] = {
            k: normalize_shape(v) for k, v in out["properties"].items()
        }
    for key in ("required", "enum"):
        if isinstance(out.get(key), list):
            out[key] = sorted(out[key], key=_canon_text)
    for key in COMPOSITIONS:
        if isinstance(out.get(key), list):
            members: list[Any] = []
            for member in map(normalize_shape, out[key]):
                nested = member.get(key) if isinstance(member, dict) else None
                if key != "one_of" and isinstance(nested, list):
                    members.extend(nested)
                else:
                    members.append(member)
            out[key] = sorted(members, key=_canon_text)
    return out


def normal_form(doc: Mapping[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in doc.items() if k != DIGEST_FIELD}
    out["root"] = normalize_shape(doc.get("root"))
    if isinstance(doc.get("definitions"), dict):
        out["definitions"] = {
            k: normalize_shape(v) for k, v in doc["definitions"].items()
        }
    if isinstance(doc.get("unresolved"), list):
        out["unresolved"] = sorted(doc["unresolved"], key=_canon_by_id)
    return out


def _canon_by_id(entry: Any) -> tuple[str, bytes]:
    return (
        str(entry.get("id", "")) if isinstance(entry, dict) else "",
        _canon_text(entry),
    )


def structural_requirements_digest(doc: Mapping[str, Any]) -> str:
    """Digest of a document whose size and values the guards have accepted."""
    return digest(normal_form(doc))


# --- the document check ----------------------------------------------------------------------
def _bound_problem(document: Any) -> Violation | None:
    """Depth and node bounds, before anything walks the document; an alias counts at each use."""
    visits, stack = 0, [(document, 0)]
    while stack:
        node, depth = stack.pop()
        visits += 1
        if visits > MAX_NODES:
            return R_SIZE, "$", f"document holds more than {MAX_NODES} nodes"
        children_of = (
            list(node.values())
            if isinstance(node, dict)
            else node
            if isinstance(node, list)
            else None
        )
        if children_of is None:
            continue
        if depth + 1 > MAX_DEPTH:
            return R_DEPTH, "$", f"document nests deeper than {MAX_DEPTH} levels"
        stack.extend((child, depth + 1) for child in children_of)
    return None


def _json_problems(value: Any, loc: str) -> Iterator[Violation]:
    if isinstance(value, dict):
        for key, child in value.items():
            if not isinstance(key, str):
                yield R_JSON, loc, f"key {key!r} is not a string"
                continue
            yield from _json_problems(key, f"{loc} key")
            yield from _json_problems(child, f"{loc}.{key}")
    elif isinstance(value, list):
        for i, child in enumerate(value):
            yield from _json_problems(child, f"{loc}[{i}]")
    elif isinstance(value, str):
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            yield R_JSON, ascii(loc), "text holds a surrogate and has no UTF-8 form"
    elif isinstance(value, float) and not math.isfinite(value):
        yield R_JSON, loc, "number is not finite"
    elif value is not None and not isinstance(value, (bool, int, float)):
        yield R_JSON, loc, f"{type(value).__name__} is not a JSON value"


def _is_integer(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _numeric_problem(value: Any, loc: str) -> list[Violation]:
    if _is_integer(value) and abs(value) <= MAX_INTEROPERABLE:
        return []
    return [(R_NUMBER, loc, f"{value!r} is not an integer in the interoperable range")]


def _literal_problems(value: Any, loc: str) -> list[Violation]:
    if value is None or isinstance(value, (str, bool)):
        return []
    if isinstance(value, (int, float)):
        return _numeric_problem(value, loc)
    return [(R_LITERAL, loc, f"{type(value).__name__} literal is not a scalar")]


def _numeric_range_empty(node: dict) -> bool:
    """True when no number, or for type integer no integer, lies within the bounds."""
    whole = node["type"] == "integer"
    lows = [(node["minimum"], False)] if "minimum" in node else []
    highs = [(node["maximum"], False)] if "maximum" in node else []
    if "exclusive_minimum" in node:
        value = node["exclusive_minimum"]
        lows.append((value + 1, False) if whole else (value, True))
    if "exclusive_maximum" in node:
        value = node["exclusive_maximum"]
        highs.append((value - 1, False) if whole else (value, True))
    return any(
        low > high or (low == high and (low_open or high_open))
        for low, low_open in lows
        for high, high_open in highs
    )


Path = tuple[str | int, ...]


def children(node: Mapping[str, Any]) -> Iterator[tuple[Path, Any, bool]]:
    """Every child shape: its path in the node, itself, and whether it judges a part of the value."""
    if isinstance(node.get("properties"), dict):
        for name, child in node["properties"].items():
            yield ("properties", name), child, True
    if "additional_properties" in node and not isinstance(
        node["additional_properties"], bool
    ):
        yield ("additional_properties",), node["additional_properties"], True
    for key in ("property_names", "items"):
        if key in node:
            yield (key,), node[key], True
    for key in COMPOSITIONS:
        if isinstance(node.get(key), list):
            for index, child in enumerate(node[key]):
                yield (key, index), child, False
    for key in ("not", "when", "then", "else"):
        if key in node:
            yield (key,), node[key], False


def location(path: Path) -> str:
    """The path of a shape or keyword as one readable location."""
    return "$" + "".join(f"[{p}]" if isinstance(p, int) else f".{p}" for p in path)


def _type_problems(node: dict, loc: str) -> Iterator[Violation]:
    name = node["type"]
    if not isinstance(name, str) or name not in TYPE_CONSTRAINTS:
        yield R_TYPE, loc, f"{name!r} is not a semantic type"
        return
    foreign = sorted(set(node) - {"type"} - set(TYPE_CONSTRAINTS[name]))
    if foreign:
        yield R_CONSTRAINT, loc, f"type {name} declares no {foreign}"
        return
    missing = [k for k in ALWAYS_STATED.get(name, ()) if k not in node]
    if missing:
        yield R_STATED, loc, f"{missing} not stated"
        return
    found: list[Violation] = []
    for low, high in COUNT_RANGES:
        for key in (low, high):
            if key in node and not (_is_integer(node[key]) and node[key] >= 0):
                found.append((R_COUNT, f"{loc}.{key}", f"{node[key]!r}"))
            elif key in node:
                found.extend(_numeric_problem(node[key], f"{loc}.{key}"))
    for key in _NUMERIC:
        if key in node:
            found.extend(_numeric_problem(node[key], f"{loc}.{key}"))
    if not found:
        counts = any(
            low in node and high in node and node[low] > node[high]
            for low, high in COUNT_RANGES
        )
        if counts or (name in ("integer", "number") and _numeric_range_empty(node)):
            found.append((R_RANGE, loc, "the bounds admit no value"))
    yield from found
    if name == "object":
        named, required = node["properties"], node["required"]
        if not isinstance(named, dict):
            yield R_STATED, f"{loc}.properties", "not a mapping"
            return
        if (
            not isinstance(required, list)
            or not all(isinstance(r, str) for r in required)
            or len(set(required)) != len(required)
            or not set(required) <= set(named)
        ):
            yield R_REQUIRED, f"{loc}.required", f"{required!r}"
    if name == "array" and node.get("unique_items", True) is not True:
        yield R_CONSTRAINT, f"{loc}.unique_items", "true is the only value"
    if "pattern" in node:
        text = node["pattern"]
        why = pattern_problem(text) if isinstance(text, str) else "not text"
        if why:
            yield R_PATTERN, f"{loc}.pattern", why
    if "format" in node and (node["format"] not in FORMATS or "pattern" in node):
        yield R_FORMAT, f"{loc}.format", f"{node['format']!r}"


def shape_problems(node: Any, loc: str) -> Iterator[Violation]:
    """Every violation of the constraint grammar in one shape and the shapes inside it."""
    kinds = [k for k in NODE_KINDS if isinstance(node, dict) and k in node]
    if len(kinds) != 1:
        yield R_NODE, loc, f"shape states {kinds or 'no'} node kinds"
        return
    kind = kinds[0]
    required, optional = NODE_KINDS[kind]
    if kind == "type":
        yield from _type_problems(node, loc)
    elif not set(required) <= set(node) or set(node) - {*required, *optional}:
        yield R_NODE, loc, f"{kind} shape states {sorted(node)}"
        return
    if kind == "definition" and not isinstance(node["definition"], str):
        yield R_REF, loc, f"{node['definition']!r} is not a name"
    if kind == "const":
        yield from _literal_problems(node["const"], loc)
    if kind == "enum":
        values = node["enum"]
        if not isinstance(values, list) or not values:
            yield R_LITERAL, loc, "enum is not a non-empty list"
            return
        for i, value in enumerate(values):
            yield from _literal_problems(value, f"{loc}.enum[{i}]")
        if len({_canon_text(v) for v in values}) != len(values):
            yield R_LITERAL, loc, "enum repeats a value"
    if kind in COMPOSITIONS:
        members = normalize_shape(node)[kind]
        if (
            not isinstance(members, list)
            or len(node[kind]) < 2
            or len({_canon_text(m) for m in members}) != len(members)
        ):
            yield R_MEMBERS, loc, f"{kind} needs at least two distinct members"
    for path, child, _ in children(node):
        yield from shape_problems(child, loc + location(path)[1:])


def references(node: Any, descends: bool = False) -> Iterator[tuple[str, bool]]:
    """Every definition a shape names, with whether the path to it descends into the value."""
    if not isinstance(node, dict):
        return
    if isinstance(node.get("definition"), str):
        yield node["definition"], descends
    for _, child, inner in children(node):
        yield from references(child, descends or inner)


def _reachable(starts: set[str], edges: dict[str, set[str]]) -> set[str]:
    seen: set[str] = set()
    stack = list(starts)
    while stack:
        name = stack.pop()
        if name not in seen:
            seen.add(name)
            stack.extend(edges.get(name, ()))
    return seen


def _definition_problems(doc: dict) -> Iterator[Violation]:
    definitions = doc["definitions"]
    named = {
        "$.root": doc["root"],
        **{f"$.definitions.{k}": v for k, v in definitions.items()},
    }
    for loc, shape in named.items():
        for name, _ in references(shape):
            if name not in definitions:
                yield R_REF, loc, f"{name!r} is not defined in this document"
    every = {k: {n for n, _ in references(v)} for k, v in definitions.items()}
    same_value = {
        k: {n for n, descends in references(v) if not descends}
        for k, v in definitions.items()
    }
    used = _reachable({n for n, _ in references(doc["root"])}, every)
    for name in definitions:
        if not DEFINITION_NAME.match(name):
            yield R_REACH, "$.definitions", f"{name!r} is not an identifier"
        if name not in used:
            yield R_REACH, "$.definitions", f"{name!r} is not reachable from root"
        if name in _reachable(same_value[name], same_value):
            yield R_CYCLE, f"$.definitions.{name}", "returns to the same value"


def _undeclared_fields(value: Any, descriptor: Any, loc: str) -> Iterator[Violation]:
    """Fields the schema does not declare; the shape interpreter is open-world, the document is not."""
    if not isinstance(descriptor, dict):
        return
    if isinstance(value, dict) and "properties" in descriptor:
        for key, child in value.items():
            if key not in descriptor["properties"]:
                yield R_KEYS, loc, f"undeclared field {key!r}"
            else:
                yield from _undeclared_fields(
                    child, descriptor["properties"][key], f"{loc}.{key}"
                )
    elif isinstance(value, list) and isinstance(descriptor.get("items"), dict):
        for index, item in enumerate(value):
            yield from _undeclared_fields(item, descriptor["items"], f"{loc}[{index}]")


def document_violations(document: Any, schema: Mapping[str, Any]) -> list[Violation]:
    """Every rule of ``l9.schema/structural-requirements-ir@1`` the document breaks."""
    bound = _bound_problem(document)
    if bound:
        return [bound]
    if not_json := list(_json_problems(document, "$")):
        return not_json
    descriptor = {k: schema[k] for k in ("type", "required", "properties")}
    if shape := schema_violations(document, descriptor):
        return [(STRUCTURAL, "$", message) for message in shape]
    out = list(_undeclared_fields(document, descriptor, "$"))
    contract = document["contract"]
    sources = [contract["source"], *(contract.get("supporting") or [])]
    for index, source in enumerate(sources):
        if not _REVISION.match(source["revision"]):
            out.append((R_SOURCE, f"$.contract source {index}", "revision is not full"))
    out.extend(shape_problems(document["root"], "$.root"))
    for name, shape_ in document["definitions"].items():
        out.extend(shape_problems(shape_, f"$.definitions.{name}"))
    out.extend(_definition_problems(document))
    ids = [entry["id"] for entry in document["unresolved"]]
    for entry in document["unresolved"]:
        if ids.count(entry["id"]) != 1 or entry["reason"] not in UNRESOLVED_REASONS:
            out.append((R_UNRES, f"$.unresolved[{entry['id']}]", entry["reason"]))
    provenance = document["provenance"]
    if provenance["ir_transition"] != IR_TRANSITION or provenance["operations"] != [
        "derivation"
    ]:
        out.append((R_PROV, "$.provenance", "not the ir_catalog transition"))
    if document[DIGEST_FIELD] != structural_requirements_digest(document):
        out.append((R_DIGEST, "$", "digest does not match the normal form"))
    return out


def require_document(document: Any, schema: Mapping[str, Any]) -> None:
    """A valid document, or a typed refusal naming every broken rule and where."""
    violations = document_violations(document, schema)
    if violations:
        raise InvalidSpec(
            "the document is not a valid l9.structural-requirements-ir/v1",
            diagnostics={
                "violations": [
                    {"rule": rule, "location": loc, "message": message}
                    for rule, loc, message in violations[:MAX_REPORTED]
                ],
                "violation_count": len(violations),
            },
        )


def require_implemented_grammar(schema: Mapping[str, Any]) -> None:
    """Refuse a candidate schema whose grammar or rules are not exactly the ones implemented here."""
    grammar = schema.get("grammar") or {}
    types = grammar.get("semantic_types") or {}
    stated = {
        "semantic_types": {t: tuple(e["constraints"]) for t, e in types.items()},
        "always_stated": {
            t: tuple(e["always_stated"])
            for t, e in types.items()
            if e.get("always_stated")
        },
        "node_kinds": set(grammar.get("node_kinds") or {}),
        "constraints": set(grammar.get("constraints") or {}),
        "formats": set(grammar.get("formats") or {}),
        "unresolved_reasons": set(schema.get("unresolved_reasons") or {}),
        "semantic_rules": set(schema.get("semantic_rules") or []),
    }
    implemented = {
        "semantic_types": TYPE_CONSTRAINTS,
        "always_stated": ALWAYS_STATED,
        "node_kinds": set(NODE_KINDS),
        "constraints": {c for names in TYPE_CONSTRAINTS.values() for c in names},
        "formats": set(FORMATS),
        "unresolved_reasons": set(UNRESOLVED_REASONS),
        "semantic_rules": {
            value for name, value in globals().items() if name.startswith("R_")
        },
    }
    differing = sorted(key for key in stated if stated[key] != implemented[key])
    if differing:
        raise UnknownSemanticOperator(
            "the candidate grammar is not the grammar this compiler implements",
            diagnostics={"differing_sections": differing},
        )
