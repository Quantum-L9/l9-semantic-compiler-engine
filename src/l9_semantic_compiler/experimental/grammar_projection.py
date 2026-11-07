"""Project a caller-supplied synthetic grammar in memory, for experiments only.

This is a non-authoritative building block, not a production synthesis pass or
canonical dialect. No governing schema-synthesis contract or complete field
syntaxes are established here. It does not load, resolve, register, admit, or
write grammars, qualify projections or compositions, or interpret a data
field named ``schema`` as an authority marker. The caller must supply an
explicit synthetic grammar; neither selected values nor this output establish
semantic authority.

The experimental algebra is deliberately small and closed: object descriptors
have ``type`` and a ``fields`` mapping, plus an optional ``required`` list;
arrays have ``type`` and an ``items`` descriptor, plus an optional nonnegative
integer ``min_items``; scalar descriptors may additionally have ``const``
and/or ``enum``. All descriptors and JSON values are checked strictly. A
source's undeclared fields are permitted only when unselected; all declared
fields present in the source must conform. Whole selected subtrees must have
explicit grammars for every present field. Integers here are Python JSON ints,
not booleans or integral floats; numbers include finite floats and ints.

A partial array with no selected item masks, or with structurally different
selected item masks, has no provable common item projection and fails closed.
A partial array never inherits ``min_items``. Selector behavior is the existing
record-preserving selector behavior, not a separate JSONPath implementation.
Descriptors are not exact-selection proofs or authorization schemas. Supplied
grammars and diagnostics may contain sensitive names or constraints; this
internal function does not establish a disclosure boundary.
"""

from __future__ import annotations

import math
from copy import deepcopy
from typing import Any, NoReturn

from ..engine.errors import InvalidProfile, UnknownSemanticOperator
from ..engine.selectors import (
    _FILTER,
    _SEGMENT,
    _WHOLE,
    _Present,
    _mask,
    _merge_mask,
    _parse,
    select_records,
)

_TYPES = frozenset(
    {"object", "array", "string", "boolean", "integer", "number", "null"}
)


def _unknown(reason: str, path: str = "$") -> NoReturn:
    raise UnknownSemanticOperator(
        "experimental grammar projection is not provable",
        diagnostics={"reason": reason, "path": path},
    )


def _child_path(path: str, key: str | int) -> str:
    # JSON Pointer escaping keeps keys containing dots, slashes, or tildes distinct.
    return f"{path}/{str(key).replace('~', '~0').replace('/', '~1')}"


def _require_json(value: Any, context: str) -> None:
    """Accept bounded JSON trees; reject cycles and alias-driven expansion."""
    active: set[int] = set()
    seen: set[int] = set()
    nodes = 0

    def visit(item: Any, path: str, depth: int = 0) -> None:
        nonlocal nodes
        nodes += 1
        if nodes > 100_000:
            _unknown("json_node_limit_exceeded", path)
        if depth > 128:
            _unknown("json_depth_limit_exceeded", path)
        kind = type(item)
        if item is None or kind is bool:
            return
        if kind is int:
            try:
                str(item)
            except ValueError:
                _unknown("integer_not_json_encodable", path)
            return
        if kind is float:
            if not math.isfinite(item):
                _unknown("non_finite_number", path)
            return
        if kind is str:
            try:
                item.encode("utf-8")
            except UnicodeEncodeError:
                _unknown("string_not_utf8_encodable", path)
            return
        if kind not in (dict, list):
            _unknown("non_json_value", path)
        identity = id(item)
        if identity in active:
            _unknown("cyclic_container", path)
        if identity in seen:
            _unknown("shared_container_not_supported", path)
        seen.add(identity)
        active.add(identity)
        try:
            if kind is dict:
                for key, child in item.items():
                    # This also excludes key coercions and consequent collisions.
                    if type(key) is not str:
                        _unknown("non_string_mapping_key", path)
                    visit(key, path, depth + 1)
                    visit(child, _child_path(path, key), depth + 1)
            else:
                for index, child in enumerate(item):
                    visit(child, _child_path(path, index), depth + 1)
        finally:
            active.remove(identity)

    visit(value, context)


def _has_type(value: Any, kind: str) -> bool:
    if kind == "object":
        return type(value) is dict
    if kind == "array":
        return type(value) is list
    if kind == "string":
        return type(value) is str
    if kind == "boolean":
        return type(value) is bool
    if kind == "integer":
        return type(value) is int
    if kind == "number":
        return type(value) in (int, float)
    return kind == "null" and value is None


def _validate_grammar(grammar: Any, path: str) -> None:
    if type(grammar) is not dict:
        _unknown("grammar_descriptor_not_mapping", path)
    kind = grammar.get("type")
    if type(kind) is not str or kind not in _TYPES:
        _unknown("missing_or_unsupported_type", path)
    if kind == "object":
        allowed = {"type", "fields", "required"}
    elif kind == "array":
        allowed = {"type", "items", "min_items"}
    else:
        allowed = {"type", "const", "enum"}
    if set(grammar) - allowed:
        _unknown("unknown_grammar_keyword", path)

    if kind == "object":
        fields = grammar.get("fields")
        if type(fields) is not dict:
            _unknown("object_fields_not_mapping", path)
        if "required" in grammar:
            required = grammar["required"]
            if type(required) is not list or any(
                type(key) is not str for key in required
            ):
                _unknown("required_not_string_list", path)
            if len(required) != len(set(required)):
                _unknown("duplicate_required_field", path)
            if any(key not in fields for key in required):
                _unknown("required_field_missing_grammar", path)
        for key, descriptor in fields.items():
            _validate_grammar(descriptor, _child_path(_child_path(path, "fields"), key))
    elif kind == "array":
        if type(grammar.get("items")) is not dict:
            _unknown("array_items_not_mapping", path)
        if "min_items" in grammar and (
            type(grammar["min_items"]) is not int or grammar["min_items"] < 0
        ):
            _unknown("invalid_min_items", path)
        _validate_grammar(grammar["items"], _child_path(path, "items"))
    else:
        if "const" in grammar and not _has_type(grammar["const"], kind):
            _unknown("const_type_mismatch", path)
        if "enum" in grammar:
            enum = grammar["enum"]
            if type(enum) is not list or any(
                not _has_type(item, kind) for item in enum
            ):
                _unknown("enum_type_mismatch", path)


def _validate_source(value: Any, grammar: dict[str, Any], path: str) -> None:
    """Check all explicitly described source values, including unselected ones."""
    kind = grammar["type"]
    if not _has_type(value, kind):
        _unknown("source_type_mismatch", path)
    if kind == "object":
        for key in grammar.get("required", []):
            if key not in value:
                _unknown("required_source_field_missing", _child_path(path, key))
        for key, child_grammar in grammar["fields"].items():
            if key in value:
                _validate_source(value[key], child_grammar, _child_path(path, key))
    elif kind == "array":
        if "min_items" in grammar and len(value) < grammar["min_items"]:
            _unknown("source_min_items_mismatch", path)
        for index, item in enumerate(value):
            _validate_source(item, grammar["items"], _child_path(path, index))
    else:
        # Both operands have already passed the same strict scalar type check.
        if "const" in grammar and value != grammar["const"]:
            _unknown("source_const_mismatch", path)
        if "enum" in grammar and value not in grammar["enum"]:
            _unknown("source_enum_mismatch", path)


def _require_selected_field_coverage(
    value: Any, grammar: dict[str, Any], path: str
) -> None:
    """Ensure every present value of a fully selected subtree has a grammar."""
    kind = grammar["type"]
    if kind == "object":
        fields = grammar["fields"]
        for key, child in value.items():
            if key not in fields:
                _unknown("selected_field_missing_grammar", _child_path(path, key))
            _require_selected_field_coverage(child, fields[key], _child_path(path, key))
    elif kind == "array":
        for index, child in enumerate(value):
            _require_selected_field_coverage(
                child, grammar["items"], _child_path(path, index)
            )


def _same_mask(left: Any, right: Any) -> bool:
    """Compare structure, not identity or insertion order, of selector masks."""
    if left is _WHOLE or right is _WHOLE:
        return left is _WHOLE and right is _WHOLE
    if not isinstance(left, _Present) or not isinstance(right, _Present):
        return False
    if left.members.keys() != right.members.keys():
        return False
    return all(
        _same_mask(child, right.members[key]) for key, child in left.members.items()
    )


def _project(
    value: Any, grammar: dict[str, Any], mask: Any, path: str
) -> dict[str, Any]:
    if mask is _WHOLE:
        _require_selected_field_coverage(value, grammar, path)
        return deepcopy(grammar)
    if not isinstance(mask, _Present):
        _unknown("invalid_selection_mask", path)
    kind = grammar["type"]
    if kind == "object":
        fields = grammar["fields"]
        projected_fields: dict[str, Any] = {}
        # Iterate the source mapping, rather than selector insertion order.
        for key, child in value.items():
            if key not in mask.members:
                continue
            if key not in fields:
                _unknown("selected_field_missing_grammar", _child_path(path, key))
            projected_fields[key] = _project(
                child, fields[key], mask.members[key], _child_path(path, key)
            )
        if len(projected_fields) != len(mask.members):
            _unknown("invalid_object_selection_mask", path)
        result: dict[str, Any] = {"type": "object", "fields": projected_fields}
        if "required" in grammar:
            result["required"] = [
                key for key in grammar["required"] if key in projected_fields
            ]
        return result
    if kind == "array":
        indices = sorted(mask.members)
        if not indices:
            _unknown("empty_partial_array_mask", path)
        first = indices[0]
        first_mask = mask.members[first]
        if any(
            not _same_mask(first_mask, mask.members[index]) for index in indices[1:]
        ):
            _unknown("heterogeneous_array_item_masks", path)
        # A partial array can omit records, so its source min_items is not entailed.
        return {
            "type": "array",
            "items": _project(
                value[first], grammar["items"], first_mask, _child_path(path, first)
            ),
        }
    _unknown("partial_scalar_selection", path)
    raise AssertionError("unreachable")


def _strict_selector_steps(selector: Any) -> list[tuple[str, ...]]:
    """Use the engine parser, rejecting its trailing-newline regex edge case."""
    steps = _parse(selector)
    if selector == "$":
        return steps
    filter_match = _FILTER.fullmatch(selector)
    if filter_match is not None:
        # The evaluator treats backslashes literally; escape syntax would be ambiguous.
        literal = filter_match["value"]
        if "\\" in literal or any(
            ord(char) < 32 or ord(char) == 127 for char in literal
        ):
            raise InvalidProfile(
                "ambiguous filter literal", diagnostics={"selector": selector}
            )
        return steps
    if not all(_SEGMENT.fullmatch(token) for token in selector[2:].split(".")):
        raise InvalidProfile("unsupported selector", diagnostics={"selector": selector})
    return steps


def project_selected_grammar(
    document: Any, selectors: list[str], grammar: dict[str, Any]
) -> dict[str, Any]:
    """Return the projected synthetic grammar, or fail closed with a typed error.

    The returned mapping is independent of the caller's inputs. An invalid
    selector raises ``InvalidProfile``; unsupported grammar, non-JSON input,
    source nonconformance, and unprovable projection raise
    ``UnknownSemanticOperator``. The operation has no side effects.
    """
    try:
        _require_json(document, "document")
        _require_json(grammar, "grammar")
        _require_json(selectors, "selectors")
        _validate_grammar(grammar, "grammar")
        _validate_source(document, grammar, "document")
        if not isinstance(selectors, list) or not selectors:
            raise InvalidProfile("selection requires a non-empty selector list")
        parsed = [_strict_selector_steps(selector) for selector in selectors]
        # The existing evaluator is the authority for whether selections resolve
        # and for the resulting record-preserving payload and coverage.
        sanitized_error: InvalidProfile | None = None
        try:
            selected, _coverage = select_records(document, selectors)
        except InvalidProfile as error:
            if "records_lacking_selection" not in error.diagnostics:
                raise
            details = {
                key: value
                for key, value in error.diagnostics.items()
                if key != "records_lacking_selection"
            }
            details["records_lacking_selection_count"] = len(
                error.diagnostics["records_lacking_selection"]
            )
            sanitized_error = InvalidProfile(
                str(error),
                diagnostics=details,
                first_divergence=error.first_divergence,
                pass_ref=error.pass_ref,
            )
        # Raise after leaving the handler so the original exception is not
        # retained in __context__, even for callers inspecting the object.
        if sanitized_error is not None:
            raise sanitized_error from None
        merged: Any = None
        for selector, steps in zip(selectors, parsed):
            selected_mask = _mask(document, steps, selector, [])
            if selected_mask is None:
                # select_records has already checked this, but never weaken it.
                raise InvalidProfile(
                    "missing required selector result",
                    diagnostics={"selector": selector},
                )
            merged = _merge_mask(merged, selected_mask)
        result = _project(document, grammar, merged, "document")
        # Check every selected record, including records after the representative
        # array item used above, for source fields with no projected grammar.
        _validate_source(selected, result, "selected")
        _require_selected_field_coverage(selected, result, "selected")
        return result
    except RecursionError:
        _unknown("nesting_too_deep")
        raise AssertionError("unreachable")
