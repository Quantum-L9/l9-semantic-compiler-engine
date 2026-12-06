"""Project an explicitly supplied grammar descriptor in memory, candidate-only.

This is a non-authoritative building block, not a production synthesis pass or
canonical dialect. It accepts synthetic inputs for experiments; a future
resolver calling it must supply an explicitly verified, externally bound grammar.
This function does not verify pins, bindings or approval, generate schemas,
execute project or compose, or confer authority. It does not load, resolve,
register, admit, or write grammars, qualify projections or compositions, or
interpret a data field named ``schema`` as an authority marker. Neither selected
values nor this output establish semantic authority.

The candidate algebra is deliberately small and closed: object descriptors
have ``type`` and a ``fields`` mapping, plus optional ``required`` and boolean
``additional_properties`` constraints; arrays have ``type`` and an ``items``
descriptor, plus an optional nonnegative integer ``min_items``; ``string_list``
has only ``type`` and optional ``min_items``, and permits empty strings; scalar
descriptors may additionally have ``const`` and/or ``enum``. All descriptors
and JSON values are checked strictly. An explicitly closed object disallows
undeclared source fields; otherwise they are permitted only when unselected.
All declared fields present in the source must conform. Whole selected subtrees
must have explicit grammars for every present field. Integers here are Python
JSON ints, not booleans or integral floats; numbers include finite floats and ints.

A partial array with no selected item masks, or with structurally different
selected item masks, has no provable common item projection and fails closed.
A partial array or string list never inherits ``min_items``. Selector behavior
is the existing record-preserving selector behavior, not a separate JSONPath
implementation. Descriptors are not exact-selection proofs or authorization
schemas. Supplied grammars and diagnostics may contain sensitive names or
constraints; this internal function does not establish a disclosure boundary.
"""

from __future__ import annotations

import math
from bisect import bisect_left
from copy import deepcopy
from typing import Any, NoReturn

from .errors import InvalidProfile, UnknownSemanticOperator
from .selectors import (
    _FILTER,
    _SEGMENT,
    _WHOLE,
    _mask,
    _merge_mask,
    _parse,
    _Present,
    select_records,
)

_TYPES = frozenset(
    {"object", "array", "string_list", "string", "boolean", "integer", "number", "null"}
)

# These are aggregate limits, not per-tree allowances. A caller that processes
# many sources may also reuse a ProjectionWorkBudget to bound their total.
PROJECTION_MAX_NODES = 100_000
PROJECTION_MAX_BYTES = 64_000_000
PROJECTION_MAX_WORK = 12_000_000
PROJECTION_MAX_SELECTOR_WORK = 1_000_000
_MAX_DEPTH = 128
_MAX_PATH_CHARS = 16_384


def _unknown(reason: str, path: str = "$") -> NoReturn:
    raise UnknownSemanticOperator(
        "experimental grammar projection is not provable",
        diagnostics={"reason": reason, "path": path},
    )


class ProjectionWorkBudget:
    """Conservative cumulative charges, available to a multi-source caller.

    ``nodes`` counts input JSON nodes, ``bytes`` includes input UTF-8 and
    conservative allocations, and ``work`` includes traversals and reservations
    for the uninstrumented selector/deepcopy code. Counters are charged before
    the corresponding work. Reusing one instance across calls also caps their
    aggregate; it must not be shared concurrently. Charges remain after errors.
    """

    def __init__(self) -> None:
        self.nodes = 0
        self.bytes = 0
        self.input_bytes = 0
        self.work = 0

    def node(self, path: str) -> None:
        self.nodes += 1
        if self.nodes > PROJECTION_MAX_NODES:
            _unknown("json_node_limit_exceeded", path)
        self.charge_work(1, path)

    def charge_bytes(self, amount: int, path: str = "$") -> None:
        self.bytes += amount
        if self.bytes > PROJECTION_MAX_BYTES:
            _unknown("byte_limit_exceeded", path)

    def charge_input_bytes(self, amount: int, path: str) -> None:
        self.input_bytes += amount
        self.charge_bytes(amount, path)

    def charge_work(self, amount: int, path: str = "$") -> None:
        self.work += amount
        if self.work > PROJECTION_MAX_WORK:
            _unknown("work_limit_exceeded", path)


def _child_path(path: str, key: str | int, budget: ProjectionWorkBudget) -> str:
    # Estimate before escaping or concatenating, so even hostile keys are bounded.
    text = str(key)
    size = len(path) + 1 + 2 * len(text)
    if size > _MAX_PATH_CHARS:
        _unknown("path_limit_exceeded", path)
    budget.charge_work(size, path)
    budget.charge_bytes(4 * size, path)
    # JSON Pointer escaping keeps keys containing dots, slashes, or tildes distinct.
    return f"{path}/{text.replace('~', '~0').replace('/', '~1')}"


def _require_json(
    value: Any, context: str, budget: ProjectionWorkBudget | None = None
) -> int:
    """Accept bounded JSON trees; reject cycles and aliases; return node count.

    The optional meter lets callers include this traversal in a wider budget;
    the historical two-argument call still returns an integer node count.
    """
    if budget is None:
        budget = ProjectionWorkBudget()
    active: set[int] = set()
    seen: set[int] = set()
    nodes = 0

    def visit(item: Any, path: str, depth: int = 0) -> None:
        nonlocal nodes
        nodes += 1
        budget.node(path)
        if depth > _MAX_DEPTH:
            _unknown("json_depth_limit_exceeded", path)
        kind = type(item)
        if item is None or kind is bool:
            budget.charge_input_bytes(5, path)
            return
        if kind is int:
            bits = item.bit_length()
            # Decimal conversion is not linear for large integers. Reserve for
            # it before calling str, and cap bytes before allocating the result.
            budget.charge_work((bits // 30 + 1) ** 2, path)
            min_digits = max(1, ((bits - 1) * 30103) // 100000 + 1)
            if min_digits > PROJECTION_MAX_BYTES - budget.bytes:
                _unknown("byte_limit_exceeded", path)
            try:
                encoded = str(item)
            except ValueError:
                _unknown("integer_not_json_encodable", path)
            budget.charge_input_bytes(len(encoded), path)
            return
        if kind is float:
            if not math.isfinite(item):
                _unknown("non_finite_number", path)
            budget.charge_input_bytes(32, path)
            return
        if kind is str:
            # UTF-8 requires at least one byte per code point; reject before
            # constructing a potentially enormous encoded copy.
            if len(item) > PROJECTION_MAX_BYTES - budget.bytes:
                _unknown("byte_limit_exceeded", path)
            budget.charge_work(len(item) + 1, path)
            try:
                if 4 * len(item) <= PROJECTION_MAX_BYTES - budget.bytes:
                    budget.charge_input_bytes(len(item.encode("utf-8")), path)
                else:
                    # Bound temporary encoding even when only a little budget
                    # remains. UTF-8 encoding is independent per code point.
                    for start in range(0, len(item), 4096):
                        budget.charge_input_bytes(
                            len(item[start : start + 4096].encode("utf-8")), path
                        )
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
        budget.charge_bytes(128, path)
        seen.add(identity)
        active.add(identity)
        try:
            if kind is dict:
                for key, child in item.items():
                    # This also excludes key coercions and consequent collisions.
                    if type(key) is not str:
                        _unknown("non_string_mapping_key", path)
                    visit(key, path, depth + 1)
                    visit(child, _child_path(path, key, budget), depth + 1)
            else:
                for index, child in enumerate(item):
                    visit(child, _child_path(path, index, budget), depth + 1)
        finally:
            active.remove(identity)

    visit(value, context)
    return nodes


def _has_type(value: Any, kind: str) -> bool:
    if kind == "object":
        return type(value) is dict
    if kind in ("array", "string_list"):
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


def _scalar_cost(value: Any) -> int:
    if type(value) is str:
        return len(value) + 1
    if type(value) is int:
        return value.bit_length() // 30 + 1
    return 1


#: Payload-scoped constraints (SCU P2, F117-2/F117-3). A grammar node may carry a ``selected``
#: block of descriptor keywords. Unlike the node's own constraints they are not checked against
#: the source ledger, which may hold records outside a profile's selection (e.g. a non-global
#: invariant). Projection lowers them into the descriptor, and the selected-payload check then
#: holds every selected record to them, failing closed. Grammars without the key are unchanged.
SELECTED = "selected"
_SELECTED_KEYWORDS = {
    "object": frozenset({"required"}),
    "array": frozenset({"min_items"}),
    "string_list": frozenset({"min_items"}),
}
_SELECTED_SCALAR_KEYWORDS = frozenset({"const", "enum"})


def _selected_keywords(kind: str) -> frozenset[str]:
    return _SELECTED_KEYWORDS.get(kind, _SELECTED_SCALAR_KEYWORDS)


def _lower_selected(descriptor: Any, path: str = "document") -> None:
    if not isinstance(descriptor, dict):
        return
    block = descriptor.pop(SELECTED, None)
    if block is not None:
        for keyword, value in block.items():
            if keyword in descriptor and descriptor[keyword] != value:
                _unknown("selected_constraint_conflict", path)
            if keyword == "required" and any(
                key not in descriptor.get("fields", {}) for key in value
            ):
                _unknown("selected_required_field_not_projected", path)
            descriptor[keyword] = deepcopy(value)
    for key, child in descriptor.get("fields", {}).items():
        _lower_selected(child, f"{path}.{key}")
    if "items" in descriptor:
        _lower_selected(descriptor["items"], f"{path}[*]")


def _validate_selected(
    grammar: dict[str, Any], kind: str, path: str, budget: ProjectionWorkBudget
) -> None:
    block = grammar[SELECTED]
    if type(block) is not dict or not block:
        _unknown("selected_block_invalid", path)
    for keyword, value in block.items():
        budget.charge_work(len(keyword) + 1, path)
        if keyword not in _selected_keywords(kind) or keyword in grammar:
            _unknown("selected_block_invalid", path)
        if keyword == "const" and not _has_type(value, kind):
            _unknown("selected_block_invalid", path)
        if keyword == "enum" and (
            type(value) is not list or not all(_has_type(item, kind) for item in value)
        ):
            _unknown("selected_block_invalid", path)
        if keyword == "min_items" and (type(value) is not int or value < 0):
            _unknown("selected_block_invalid", path)
        if keyword == "required" and (
            type(value) is not list
            or not all(type(key) is str for key in value)
            or len(set(value)) != len(value)
            or any(key not in grammar.get("fields", {}) for key in value)
        ):
            _unknown("selected_block_invalid", path)


def _validate_grammar(grammar: Any, path: str, budget: ProjectionWorkBudget) -> None:
    budget.charge_work(1, path)
    if type(grammar) is not dict:
        _unknown("grammar_descriptor_not_mapping", path)
    kind = grammar.get("type")
    if type(kind) is not str:
        _unknown("missing_or_unsupported_type", path)
    budget.charge_work(len(kind) + 1, path)
    if kind not in _TYPES:
        _unknown("missing_or_unsupported_type", path)
    if kind == "object":
        allowed = {"type", "fields", "required", "additional_properties", SELECTED}
    elif kind == "array":
        allowed = {"type", "items", "min_items", SELECTED}
    elif kind == "string_list":
        allowed = {"type", "min_items", SELECTED}
    else:
        allowed = {"type", "const", "enum", SELECTED}
    for key in grammar:
        budget.charge_work(len(key) + 1, path)
        if key not in allowed:
            _unknown("unknown_grammar_keyword", path)
    if SELECTED in grammar:
        _validate_selected(grammar, kind, path, budget)

    if kind == "object":
        fields = grammar.get("fields")
        if type(fields) is not dict:
            _unknown("object_fields_not_mapping", path)
        if (
            "additional_properties" in grammar
            and type(grammar["additional_properties"]) is not bool
        ):
            _unknown("invalid_additional_properties", path)
        if "required" in grammar:
            required = grammar["required"]
            if type(required) is not list:
                _unknown("required_not_string_list", path)
            for key in required:
                if type(key) is not str:
                    _unknown("required_not_string_list", path)
                budget.charge_work(len(key) + 1, path)
            budget.charge_bytes(32 * len(required), path)
            if len(required) != len(set(required)):
                _unknown("duplicate_required_field", path)
            if any(key not in fields for key in required):
                _unknown("required_field_missing_grammar", path)
        fields_path = _child_path(path, "fields", budget)
        for key, descriptor in fields.items():
            _validate_grammar(descriptor, _child_path(fields_path, key, budget), budget)
    elif kind == "array":
        if type(grammar.get("items")) is not dict:
            _unknown("array_items_not_mapping", path)
        if "min_items" in grammar and (
            type(grammar["min_items"]) is not int or grammar["min_items"] < 0
        ):
            _unknown("invalid_min_items", path)
        _validate_grammar(grammar["items"], _child_path(path, "items", budget), budget)
    elif kind == "string_list":
        if "min_items" in grammar and (
            type(grammar["min_items"]) is not int or grammar["min_items"] < 0
        ):
            _unknown("invalid_min_items", path)
    else:
        if "const" in grammar and not _has_type(grammar["const"], kind):
            _unknown("const_type_mismatch", path)
        if "enum" in grammar:
            enum = grammar["enum"]
            if type(enum) is not list:
                _unknown("enum_type_mismatch", path)
            for item in enum:
                budget.charge_work(1, path)
                if not _has_type(item, kind):
                    _unknown("enum_type_mismatch", path)


def _enum_index(
    grammar: dict[str, Any],
    path: str,
    budget: ProjectionWorkBudget,
    indexes: dict[int, tuple[list[Any], int]],
) -> tuple[list[Any], int]:
    identity = id(grammar)
    if identity in indexes:
        return indexes[identity]
    enum = grammar["enum"]
    # JSON null has no ordering, but all valid null enum entries are equal.
    if grammar["type"] == "null":
        index = ([None] if enum else [], 1)
    else:
        weight = 1
        for item in enum:
            budget.charge_work(1, path)
            weight = max(weight, _scalar_cost(item))
        # Sorting avoids adversarial numeric hash collisions and is charged at
        # the worst scalar-comparison cost before allocating or sorting.
        comparisons = len(enum) * max(1, len(enum).bit_length())
        budget.charge_work(comparisons * weight, path)
        budget.charge_bytes(16 * len(enum), path)
        index = (sorted(enum), weight)
    indexes[identity] = index
    return index


def _validate_source(
    value: Any,
    grammar: dict[str, Any],
    path: str,
    budget: ProjectionWorkBudget,
    indexes: dict[int, tuple[list[Any], int]],
) -> None:
    """Check all explicitly described source values, including unselected ones."""
    budget.charge_work(1, path)
    kind = grammar["type"]
    if not _has_type(value, kind):
        _unknown("source_type_mismatch", path)
    if kind == "object":
        fields = grammar["fields"]
        for key in grammar.get("required", []):
            budget.charge_work(len(key) + 1, path)
            if key not in value:
                _unknown(
                    "required_source_field_missing", _child_path(path, key, budget)
                )
        if grammar.get("additional_properties") is False:
            for key in value:
                budget.charge_work(len(key) + 1, path)
                if key not in fields:
                    _unknown(
                        "source_additional_field_not_allowed",
                        _child_path(path, key, budget),
                    )
        # Work is proportional to present fields, not all optional grammar fields.
        for key, child in value.items():
            budget.charge_work(len(key) + 1, path)
            if key in fields:
                _validate_source(
                    child, fields[key], _child_path(path, key, budget), budget, indexes
                )
    elif kind == "array":
        if "min_items" in grammar and len(value) < grammar["min_items"]:
            _unknown("source_min_items_mismatch", path)
        for index, item in enumerate(value):
            _validate_source(
                item,
                grammar["items"],
                _child_path(path, index, budget),
                budget,
                indexes,
            )
    elif kind == "string_list":
        if "min_items" in grammar and len(value) < grammar["min_items"]:
            _unknown("source_min_items_mismatch", path)
        for index, item in enumerate(value):
            budget.charge_work(1, path)
            if type(item) is not str:
                _unknown("source_type_mismatch", _child_path(path, index, budget))
    else:
        if "const" in grammar:
            budget.charge_work(
                max(_scalar_cost(value), _scalar_cost(grammar["const"])), path
            )
            if value != grammar["const"]:
                _unknown("source_const_mismatch", path)
        if "enum" in grammar:
            ordered, weight = _enum_index(grammar, path, budget, indexes)
            budget.charge_work(
                (len(ordered).bit_length() + 1) * max(weight, _scalar_cost(value)), path
            )
            # number intentionally retains the previous int/float numeric equality;
            # bool is excluded by strict grammar/source type checks before lookup.
            if kind == "null":
                present = bool(ordered)
            else:
                position = bisect_left(ordered, value)
                present = position < len(ordered) and ordered[position] == value
            if not present:
                _unknown("source_enum_mismatch", path)


def _require_selected_field_coverage(
    value: Any, grammar: dict[str, Any], path: str, budget: ProjectionWorkBudget
) -> None:
    """Ensure every present value of a fully selected subtree has a grammar."""
    budget.charge_work(1, path)
    kind = grammar["type"]
    if kind == "object":
        fields = grammar["fields"]
        for key, child in value.items():
            budget.charge_work(len(key) + 1, path)
            child_path = _child_path(path, key, budget)
            if key not in fields:
                _unknown("selected_field_missing_grammar", child_path)
            _require_selected_field_coverage(child, fields[key], child_path, budget)
    elif kind == "array":
        for index, child in enumerate(value):
            _require_selected_field_coverage(
                child, grammar["items"], _child_path(path, index, budget), budget
            )


def _same_mask(left: Any, right: Any, budget: ProjectionWorkBudget, path: str) -> bool:
    """Compare structure, not identity or insertion order, of selector masks."""
    budget.charge_work(1, path)
    if left is _WHOLE or right is _WHOLE:
        return left is _WHOLE and right is _WHOLE
    if not isinstance(left, _Present) or not isinstance(right, _Present):
        return False
    if len(left.members) != len(right.members):
        return False
    for key, child in left.members.items():
        budget.charge_work(_scalar_cost(key), path)
        if key not in right.members or not _same_mask(
            child, right.members[key], budget, path
        ):
            return False
    return True


def _bind_copied_indexes(
    original: dict[str, Any],
    copied: dict[str, Any],
    budget: ProjectionWorkBudget,
    indexes: dict[int, tuple[list[Any], int]],
    path: str,
) -> None:
    """Reuse source indexes for a copied grammar without sharing its values."""
    pending = [(original, copied)]
    while pending:
        source, result = pending.pop()
        budget.charge_work(1, path)
        if id(source) in indexes:
            indexes[id(result)] = indexes[id(source)]
        kind = source["type"]
        if kind == "object":
            fields = source["fields"]
            budget.charge_bytes(16 * len(fields), path)
            for key, child in fields.items():
                budget.charge_work(len(key) + 1, path)
                pending.append((child, result["fields"][key]))
        elif kind == "array":
            pending.append((source["items"], result["items"]))


def _project(
    value: Any,
    grammar: dict[str, Any],
    mask: Any,
    path: str,
    budget: ProjectionWorkBudget,
    indexes: dict[int, tuple[list[Any], int]],
) -> dict[str, Any]:
    budget.charge_work(1, path)
    if mask is _WHOLE:
        _require_selected_field_coverage(value, grammar, path, budget)
        # Copies of whole subtrees are disjoint; their aggregate was reserved
        # before entering _project, rather than recounting each grammar subtree.
        copied = deepcopy(grammar)
        _bind_copied_indexes(grammar, copied, budget, indexes, path)
        return copied
    if not isinstance(mask, _Present):
        _unknown("invalid_selection_mask", path)
    kind = grammar["type"]
    if kind == "object":
        fields = grammar["fields"]
        projected_fields: dict[str, Any] = {}
        # Iterate the source mapping, rather than selector insertion order.
        for key, child in value.items():
            budget.charge_work(len(key) + 1, path)
            if key not in mask.members:
                continue
            child_path = _child_path(path, key, budget)
            if key not in fields:
                _unknown("selected_field_missing_grammar", child_path)
            projected_fields[key] = _project(
                child, fields[key], mask.members[key], child_path, budget, indexes
            )
        if len(projected_fields) != len(mask.members):
            _unknown("invalid_object_selection_mask", path)
        result: dict[str, Any] = {"type": "object", "fields": projected_fields}
        if "additional_properties" in grammar:
            result["additional_properties"] = grammar["additional_properties"]
        if SELECTED in grammar:
            result[SELECTED] = deepcopy(grammar[SELECTED])
        if "required" in grammar:
            required = []
            for key in grammar["required"]:
                budget.charge_work(len(key) + 1, path)
                if key in projected_fields:
                    required.append(key)
            result["required"] = required
        return result
    if kind == "array":
        count = len(mask.members)
        budget.charge_work(count * max(1, count.bit_length()), path)
        budget.charge_bytes(16 * count, path)
        indices = sorted(mask.members)
        if not indices:
            _unknown("empty_partial_array_mask", path)
        first = indices[0]
        first_mask = mask.members[first]
        if any(
            not _same_mask(first_mask, mask.members[index], budget, path)
            for index in indices[1:]
        ):
            _unknown("heterogeneous_array_item_masks", path)
        # A partial array can omit records, so its source min_items is not entailed;
        # a payload-scoped ``selected`` min_items is, and is carried.
        projected_array = {
            "type": "array",
            "items": _project(
                value[first],
                grammar["items"],
                first_mask,
                _child_path(path, first, budget),
                budget,
                indexes,
            ),
        }
        if SELECTED in grammar:
            projected_array[SELECTED] = deepcopy(grammar[SELECTED])
        return projected_array
    if kind == "string_list":
        if not mask.members:
            _unknown("empty_partial_array_mask", path)
        budget.charge_work(len(mask.members), path)
        if any(child is not _WHOLE for child in mask.members.values()):
            _unknown("partial_string_list_item_selection", path)
        # As with partial arrays, do not infer or inherit source cardinality.
        projected_list: dict[str, Any] = {"type": "string_list"}
        if SELECTED in grammar:
            projected_list[SELECTED] = deepcopy(grammar[SELECTED])
        return projected_list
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
    document: Any,
    selectors: list[str],
    grammar: dict[str, Any],
    *,
    work_budget: ProjectionWorkBudget | None = None,
) -> dict[str, Any]:
    """Return a candidate grammar descriptor, or fail closed with a typed error.

    The returned mapping is independent of the caller's inputs. An invalid
    selector raises ``InvalidProfile``; unsupported grammar, non-JSON input,
    source nonconformance, unprovable projection and budget exhaustion raise
    ``UnknownSemanticOperator``. An optional caller-owned work_budget records
    conservative cumulative charges, including on failure. The operation does
    not verify the supplied grammar's authority or generate an admitted schema.
    """
    if work_budget is not None and type(work_budget) is not ProjectionWorkBudget:
        _unknown("invalid_work_budget")
    budget = work_budget if work_budget is not None else ProjectionWorkBudget()
    if any(
        type(counter) is not int or counter < 0
        for counter in (budget.nodes, budget.bytes, budget.input_bytes, budget.work)
    ):
        _unknown("invalid_work_budget")
    try:
        before_bytes = budget.input_bytes
        document_nodes = _require_json(document, "document", budget)
        document_bytes = budget.input_bytes - before_bytes
        before_bytes = budget.input_bytes
        grammar_nodes = _require_json(grammar, "grammar", budget)
        grammar_bytes = budget.input_bytes - before_bytes
        _require_json(selectors, "selectors", budget)
        _validate_grammar(grammar, "grammar", budget)
        indexes: dict[int, tuple[list[Any], int]] = {}
        _validate_source(document, grammar, "document", budget, indexes)
        if not isinstance(selectors, list) or not selectors:
            raise InvalidProfile("selection requires a non-empty selector list")
        # Keep the historical aggregate selector gate in addition to the global
        # work/byte meter. Neither selector evaluation nor mask rebuilding runs
        # if their aggregate input work exceeds this bound.
        if document_nodes * len(selectors) > PROJECTION_MAX_SELECTOR_WORK:
            _unknown("selector_work_limit_exceeded")
        parsed = []
        for selector in selectors:
            if type(selector) is str:
                budget.charge_work(8 * (len(selector) + 1))
                budget.charge_bytes(16 * (len(selector) + 1))
            steps = _strict_selector_steps(selector)
            parsed.append(steps)
            # Reserve before either evaluator runs. Ordinary field selectors
            # traverse the source by parsed steps, not by every character of
            # the selector. Charge those per-selector traversals and masks,
            # while the document copy is reserved once below. Wildcard and filter
            # selectors retain the stronger per-selector expansion allowance.
            estimate = document_nodes * (1 + len(steps))
            if any(step[0] in ("all", "filter") for step in steps):
                estimate += document_nodes * len(selector) + document_bytes
            budget.charge_work(4 * estimate)
            budget.charge_bytes(16 * estimate)
        # _apply sorts mask indices and deep-copies selected source values;
        # all full grammar subtrees copied by _project are disjoint.
        budget.charge_work(
            document_nodes * max(1, document_nodes.bit_length())
            + 4 * (document_nodes + grammar_nodes)
            + document_bytes
            + grammar_bytes
        )
        budget.charge_bytes(
            64 * (document_nodes + grammar_nodes) + document_bytes + grammar_bytes
        )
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
        result = _project(document, grammar, merged, "document", budget, indexes)
        # A ``selected`` block binds the selected payload, not the source ledger: it is
        # lowered into the descriptor here, and the check below then holds every selected
        # record to it, failing closed on any that differs.
        _lower_selected(result)
        # Check every selected record, including records after the representative
        # array item used above, for source fields with no projected grammar.
        _validate_source(selected, result, "selected", budget, indexes)
        _require_selected_field_coverage(selected, result, "selected", budget)
        return result
    except RecursionError:
        _unknown("nesting_too_deep")
        raise AssertionError("unreachable")
