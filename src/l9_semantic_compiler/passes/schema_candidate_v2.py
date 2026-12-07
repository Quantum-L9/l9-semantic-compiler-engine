"""Strict, standalone interpreter for one *proposed* candidate dialect.

This module does not register, admit, resolve, or authenticate a schema or a
source, and is not used by project/compose or the historical v1 interpreter.
The caller must independently verify both the candidate/dialect coordinates and
projection envelope identity. Supplying a class/ref to this API is not evidence
of verification. Composition namespace names likewise do not authenticate the
origin of their values. A successful check is only structural conformance; it
is not proof of exact selection, conflict freedom, admission, or compatibility.

The dialect reference below is a local prototype identifier, not an admitted
L9 contract. Its coordinate is metadata, not a capability negotiation or proof
that the identified bytes implement this interpreter. Callers must verify that
binding separately. Unknown identifiers and unsupported operators fail closed.
Object openness must be explicitly declared by ``additional_properties``: a boolean,
or a value descriptor (a mapping with ``type``) that every key not named in
``fields`` must satisfy. Such a typed mapping keeps string keys and typed values,
so it is not an unrestricted open object even with empty ``fields``. Unrestricted
open objects (``true`` with empty ``fields``), ``any``, and object/array const or
enum are unsupported.
``string_list`` is a list of JSON strings, including empty strings.
"""

from __future__ import annotations

import bisect
import math
import re
from typing import Any, NoReturn

from ..engine.errors import StructuralValidationFailed, UnknownSemanticOperator

# A proposal only. Never use this label to assert governance or compatibility.
CANDIDATE_DIALECT_REF = "l9.schema-dialect/candidate-v2@1"

_MAX_NODES = 100_000
_MAX_DEPTH = 128
# Shared across a complete validation call, not reset per shape, array item or
# namespace. String bytes count each occurrence, including keys and aliases.
_MAX_UTF8_BYTES = 8 * 1024 * 1024
_MAX_KEY_BYTES = 1024
_MAX_PATH_BYTES = 4096
_MAX_PATH_DEPTH = 128
_MAX_INTEGER_BITS = 12_000
_MAX_WORK = 2_000_000
_REVISION = re.compile(r"[0-9a-f]{40}\Z")
_DIGEST = re.compile(r"sha256:[0-9a-f]{64}\Z")
_DOT_SEGMENT = re.compile(r"(?:^|/)\.{1,2}(?:/|$)")
_SCALARS = frozenset({"string", "boolean", "integer", "number", "null"})
_TYPES = _SCALARS | {"object", "array", "string_list"}


class _Path:
    """Persistent path nodes: never copy a long parent path for each child."""

    __slots__ = ("parent", "segment", "size", "depth")

    def __init__(
        self, parent: str | _Path, segment: str, size: int, depth: int
    ) -> None:
        self.parent = parent
        self.segment = segment
        self.size = size
        self.depth = depth


def _render_path(path: str | _Path) -> str:
    segments: list[str] = []
    while isinstance(path, _Path):
        segments.append(path.segment.replace("~", "~0").replace("/", "~1"))
        path = path.parent
    return "/".join([path, *reversed(segments)])


def _unknown(reason: str, path: str | _Path) -> NoReturn:
    raise UnknownSemanticOperator(
        "candidate schema is malformed or not supported",
        diagnostics={"reason": reason, "path": _render_path(path)},
    )


def _mismatch(reason: str, path: str | _Path) -> NoReturn:
    raise StructuralValidationFailed(
        "payload does not match the candidate schema",
        diagnostics={"reason": reason, "path": _render_path(path)},
    )


def _path(parent: str | _Path, child: str | int) -> _Path:
    segment = str(child)
    # The fast check avoids allocating an encoding of an arbitrarily large key.
    if len(segment) > _MAX_PATH_BYTES:
        _unknown("json_path_bytes_limit_exceeded", parent)
    try:
        length = len(segment.encode("utf-8"))
    except UnicodeEncodeError:
        _unknown("path_not_utf8_encodable", parent)
    parent_size = parent.size if isinstance(parent, _Path) else len(parent.encode())
    parent_depth = parent.depth if isinstance(parent, _Path) else parent.count("/")
    size = parent_size + 1 + length + segment.count("~") + segment.count("/")
    depth = parent_depth + 1
    if size > _MAX_PATH_BYTES:
        _unknown("json_path_bytes_limit_exceeded", parent)
    if depth > _MAX_PATH_DEPTH:
        _unknown("json_path_depth_limit_exceeded", parent)
    return _Path(parent, segment, size, depth)


class _Budget:
    """Bound input occurrences, raw scalar UTF-8 bytes, and evaluation work."""

    def __init__(self) -> None:
        self.nodes = 0
        self.bytes = 0
        self.work = 0
        self.enums: dict[int, list[Any]] = {}

    def charge(self, amount: int, path: str | _Path) -> None:
        self.work += amount
        if self.work > _MAX_WORK:
            _unknown("evaluation_work_limit_exceeded", path)

    def scalar_bytes(self, amount: int, path: str | _Path) -> None:
        self.bytes += amount
        if self.bytes > _MAX_UTF8_BYTES:
            _unknown("json_utf8_bytes_limit_exceeded", path)

    def node(self, path: str | _Path) -> None:
        self.nodes += 1
        if self.nodes > _MAX_NODES:
            _unknown("json_node_limit_exceeded", path)
        self.charge(1, path)


def _nonempty_string(value: Any) -> bool:
    return type(value) is str and bool(value.strip())


def _check_json(
    value: Any, *, candidate: bool, budget: _Budget, root: str | None = None
) -> None:
    """Bound traversal and reject non-JSON values, even in open payload fields.

    Shared acyclic containers are allowed but each occurrence is counted. This
    bounds alias-driven expansion without rejecting ordinary equal/reused Python
    values. Iterators retain only one path per active depth, never one per sibling.
    Exceeding implementation limits is Unknown, never a schema verdict.
    """
    root = root or ("candidate" if candidate else "payload")
    active: set[int] = set()
    queued = 1
    # Each frame is (container, child iterator, path, depth).
    stack: list[tuple[Any, Any, str | _Path, int]] = []
    pending: tuple[Any, str | _Path, int] | None = (value, root, 0)

    def invalid(reason: str, path: str | _Path) -> NoReturn:
        if candidate:
            _unknown(reason, path)
        _mismatch(reason, path)

    def string_bytes(item: str, path: str | _Path, *, key: bool) -> None:
        if key and len(item) > _MAX_KEY_BYTES:
            _unknown("json_key_bytes_limit_exceeded", path)
        if len(item) > _MAX_UTF8_BYTES - budget.bytes:
            _unknown("json_utf8_bytes_limit_exceeded", path)
        try:
            size = len(item.encode("utf-8"))
        except UnicodeEncodeError:
            invalid("string_not_utf8_encodable", path)
        if key and size > _MAX_KEY_BYTES:
            _unknown("json_key_bytes_limit_exceeded", path)
        budget.scalar_bytes(size, path)

    while pending is not None or stack:
        if pending is not None:
            item, path, depth = pending
            pending = None
            queued -= 1
            budget.node(path)
            if depth > _MAX_DEPTH:
                _unknown("json_depth_limit_exceeded", path)
            kind = type(item)
            if item is None:
                budget.scalar_bytes(4, path)
            elif kind is bool:
                budget.scalar_bytes(4 if item else 5, path)
            elif kind is int:
                if item.bit_length() > _MAX_INTEGER_BITS:
                    _unknown("json_integer_limit_exceeded", path)
                try:
                    budget.scalar_bytes(len(str(item)), path)
                except ValueError:
                    invalid("integer_not_json_encodable", path)
            elif kind is float:
                if not math.isfinite(item):
                    invalid("non_finite_number", path)
                budget.scalar_bytes(len(repr(item)), path)
            elif kind is str:
                string_bytes(item, path, key=False)
            elif kind in (dict, list):
                if id(item) in active:
                    invalid("cyclic_container", path)
                children = len(item) * (2 if kind is dict else 1)
                if budget.nodes + queued + children > _MAX_NODES:
                    _unknown("json_node_limit_exceeded", path)
                queued += children
                active.add(id(item))
                iterator = iter(item.items()) if kind is dict else enumerate(item)
                stack.append((item, iterator, path, depth))
            else:
                invalid("non_json_value", path)
            continue

        container, iterator, path, depth = stack[-1]
        try:
            key, child = next(iterator)
        except StopIteration:
            stack.pop()
            active.remove(id(container))
            continue
        if depth + 1 > _MAX_DEPTH:
            _unknown("json_depth_limit_exceeded", path)
        if type(container) is dict:
            if type(key) is not str:
                invalid("non_string_mapping_key", path)
            queued -= 1
            budget.node(path)
            string_bytes(key, path, key=True)
        pending = (child, _path(path, key), depth + 1)


def _has_type(value: Any, kind: str) -> bool:
    if kind == "object":
        return type(value) is dict
    if kind in {"array", "string_list"}:
        return type(value) is list
    if kind == "string":
        return type(value) is str
    if kind == "boolean":
        return type(value) is bool
    if kind == "integer":
        return type(value) is int
    if kind == "number":
        return type(value) in (int, float) and (
            type(value) is int or math.isfinite(value)
        )
    return kind == "null" and value is None


def _descriptor(descriptor: Any, path: str | _Path, budget: _Budget) -> None:
    """Validate the *entire* dialect before evaluating any payload value."""
    budget.charge(1, path)
    if type(descriptor) is not dict:
        _unknown("descriptor_not_mapping", path)
    kind = descriptor.get("type")
    if type(kind) is not str or kind not in _TYPES:
        _unknown("missing_or_unsupported_type", path)
    if kind == "object":
        allowed = {"type", "fields", "required", "additional_properties"}
    elif kind == "array":
        allowed = {"type", "items", "min_items"}
    elif kind == "string_list":
        allowed = {"type", "min_items"}
    else:
        allowed = {"type", "const", "enum"}
    if set(descriptor) - allowed:
        _unknown("unsupported_descriptor_keyword", path)

    if kind == "object":
        fields = descriptor.get("fields")
        if type(fields) is not dict:
            _unknown("object_fields_not_mapping", path)
        openness = descriptor.get("additional_properties")
        # A value descriptor is a mapping that names its ``type``; anything else
        # that is not a boolean keeps the historical diagnostic unchanged.
        typed = type(openness) is dict and "type" in openness
        if type(openness) is not bool and not typed:
            _unknown("object_additional_properties_not_boolean", path)
        if not fields and openness is True:
            _unknown("unrestricted_open_object", path)
        if "required" in descriptor:
            required = descriptor["required"]
            if type(required) is not list or any(
                type(key) is not str for key in required
            ):
                _unknown("required_not_string_list", path)
            if len(required) != len(set(required)):
                _unknown("duplicate_required_field", path)
            if any(key not in fields for key in required):
                _unknown("required_field_missing_descriptor", path)
        for key, child in fields.items():
            _descriptor(child, _path(_path(path, "fields"), key), budget)
        if typed:
            _descriptor(openness, _path(path, "additional_properties"), budget)
    elif kind in {"array", "string_list"}:
        if "min_items" in descriptor and (
            type(descriptor["min_items"]) is not int or descriptor["min_items"] < 0
        ):
            _unknown("invalid_min_items", path)
        if kind == "array":
            if "items" not in descriptor:
                _unknown("array_items_missing", path)
            _descriptor(descriptor["items"], _path(path, "items"), budget)
    else:
        if "const" in descriptor and not _has_type(descriptor["const"], kind):
            _unknown("const_type_mismatch", path)
        if "enum" in descriptor:
            enum = descriptor["enum"]
            if type(enum) is not list or any(not _has_type(v, kind) for v in enum):
                _unknown("enum_type_mismatch", path)
            # Sorting avoids hash-collision quadratic behavior and provides a
            # logarithmic membership index reused across all array items. None
            # has no ordering, but null can have at most one unique enum value.
            budget.charge(len(enum) * max(1, len(enum).bit_length()), path)
            ordered = list(enum) if kind == "null" else sorted(enum)
            if (kind == "null" and len(ordered) > 1) or any(
                left == right for left, right in zip(ordered, ordered[1:])
            ):
                _unknown("duplicate_enum_value", path)
            budget.enums[id(descriptor)] = ordered


def validate_candidate_descriptor(descriptor: Any) -> None:
    """Preflight one proposed descriptor without checking any payload.

    This proves only that this local interpreter recognizes the descriptor; it
    does not verify governing documents, source bindings, or qualify an output.
    Malformed or unsupported descriptors raise ``UnknownSemanticOperator``.
    """
    budget = _Budget()
    _check_json(descriptor, candidate=True, budget=budget)
    _descriptor(descriptor, "descriptor", budget)


def validate_descriptor_payload(descriptor: Any, payload: Any) -> None:
    """Strictly validate *payload* against exactly one descriptor of this dialect.

    The descriptor is preflighted in full before any payload value is read. The
    payload is data only: no payload field, including a root ``schema`` key,
    selects or alters the descriptor. Callers own the identity binding that chose
    this descriptor. Raises ``UnknownSemanticOperator`` for an unsupported or
    malformed descriptor and ``StructuralValidationFailed`` for a genuine mismatch.
    """
    budget = _Budget()
    _check_json(descriptor, candidate=True, budget=budget, root="descriptor")
    _descriptor(descriptor, "descriptor", budget)
    _check_json(payload, candidate=False, budget=budget)
    _validate(payload, descriptor, "payload", budget)


def _dialect(coordinate: Any) -> None:
    path = "candidate/dialect"
    required = {
        "ref",
        "path",
        "revision",
        "digest",
        "owner",
        "approval_status",
    }
    bases = {
        "owner_identity_basis": "caller_asserted_not_independently_verified",
        "approval_status_basis": "document_declared_not_authenticated",
    }
    if (
        type(coordinate) is not dict
        or not required <= set(coordinate)
        or set(coordinate) - required - set(bases)
    ):
        _unknown("malformed_dialect_coordinate", path)
    if coordinate["ref"] != CANDIDATE_DIALECT_REF:
        _unknown("unsupported_dialect_ref", _path(path, "ref"))
    location = coordinate["path"]
    if (
        not _nonempty_string(location)
        or location.startswith("/")
        or "\\" in location
        or location.endswith("/")
        or "//" in location
        or _DOT_SEGMENT.search(location) is not None
        or any(ord(char) < 32 or ord(char) == 127 for char in location)
    ):
        _unknown("invalid_dialect_path", _path(path, "path"))
    revision = coordinate["revision"]
    if type(revision) is not str or _REVISION.fullmatch(revision) is None:
        _unknown("invalid_dialect_revision", _path(path, "revision"))
    digest = coordinate["digest"]
    if type(digest) is not str or _DIGEST.fullmatch(digest) is None:
        _unknown("invalid_dialect_digest", _path(path, "digest"))
    if not _nonempty_string(coordinate["owner"]):
        _unknown("invalid_dialect_owner", _path(path, "owner"))
    if coordinate["approval_status"] != "candidate":
        _unknown("dialect_not_candidate", _path(path, "approval_status"))
    for key, expected in bases.items():
        if key in coordinate and coordinate[key] != expected:
            _unknown("invalid_dialect_assurance", _path(path, key))


def _candidate(
    candidate: Any, *, composition: bool, budget: _Budget | None = None
) -> dict[str, dict[str, Any]]:
    if budget is None:
        budget = _Budget()
    _check_json(candidate, candidate=True, budget=budget)
    keys = {
        "document_kind",
        "canonical",
        "admission",
        "schema_id",
        "dialect",
        "source_shapes",
    }
    if composition:
        keys.add("required_namespaces")
    if type(candidate) is not dict or set(candidate) != keys:
        _unknown("malformed_candidate_keys", "candidate")
    expected_kind = (
        "composition_schema_candidate" if composition else "projection_schema_candidate"
    )
    if candidate["document_kind"] != expected_kind:
        _unknown("unexpected_document_kind", "candidate/document_kind")
    if candidate["canonical"] is not False or candidate["admission"] != "not_granted":
        _unknown("candidate_not_explicitly_non_admitted", "candidate")
    if not _nonempty_string(candidate["schema_id"]):
        _unknown("missing_schema_id", "candidate/schema_id")
    _dialect(candidate["dialect"])
    shapes = candidate["source_shapes"]
    if type(shapes) is not list or not shapes:
        _unknown("source_shapes_not_nonempty_list", "candidate/source_shapes")
    by_class: dict[str, dict[str, Any]] = {}
    refs: set[str] = set()
    for index, shape in enumerate(shapes):
        path = _path("candidate/source_shapes", index)
        if type(shape) is not dict or set(shape) != {
            "source_class",
            "source_ref",
            "descriptor",
        }:
            _unknown("malformed_source_shape", path)
        source_class, source_ref = shape["source_class"], shape["source_ref"]
        if not _nonempty_string(source_class) or not _nonempty_string(source_ref):
            _unknown("missing_source_identity", path)
        if source_class in by_class:
            _unknown("duplicate_source_class", path)
        if source_ref in refs:
            _unknown("duplicate_source_ref", path)
        _descriptor(shape["descriptor"], _path(path, "descriptor"), budget)
        by_class[source_class] = shape
        refs.add(source_ref)
    if composition:
        namespaces = candidate["required_namespaces"]
        if type(namespaces) is not list or any(
            not _nonempty_string(namespace) for namespace in namespaces
        ):
            _unknown("invalid_required_namespaces", "candidate/required_namespaces")
        if len(set(namespaces)) != len(namespaces):
            _unknown("duplicate_required_namespace", "candidate/required_namespaces")
        if set(namespaces) != set(by_class):
            _unknown("namespace_shape_mismatch", "candidate/required_namespaces")
    return by_class


def _validate(
    value: Any, descriptor: dict[str, Any], path: str | _Path, budget: _Budget
) -> None:
    budget.charge(1, path)
    kind = descriptor["type"]
    if not _has_type(value, kind):
        _mismatch("type_mismatch", path)
    if kind == "object":
        for key in descriptor.get("required", []):
            budget.charge(1, path)
            if key not in value:
                _mismatch("required_field_missing", _path(path, key))
        fields = descriptor["fields"]
        openness = descriptor["additional_properties"]
        for key, child_value in value.items():
            budget.charge(1, path)
            if key in fields:
                _validate(child_value, fields[key], _path(path, key), budget)
            elif openness is False:
                _mismatch("additional_property_not_allowed", _path(path, key))
            elif openness is not True:
                _validate(child_value, openness, _path(path, key), budget)
    elif kind in {"array", "string_list"}:
        if "min_items" in descriptor and len(value) < descriptor["min_items"]:
            _mismatch("min_items_mismatch", path)
        for index, item in enumerate(value):
            if kind == "string_list":
                budget.charge(1, path)
                if type(item) is not str:
                    _mismatch("type_mismatch", _path(path, index))
            else:
                _validate(item, descriptor["items"], _path(path, index), budget)
    else:
        if "const" in descriptor and value != descriptor["const"]:
            _mismatch("const_mismatch", path)
        if "enum" in descriptor:
            ordered = budget.enums[id(descriptor)]
            budget.charge(max(1, len(ordered).bit_length()), path)
            if kind == "null":
                found = bool(ordered)
            else:
                position = bisect.bisect_left(ordered, value)
                found = position < len(ordered) and ordered[position] == value
            if not found:
                _mismatch("enum_mismatch", path)


def validate_candidate_projection(
    candidate: Any, payload: Any, *, source_class: str, source_ref: str
) -> None:
    """Validate using separately supplied, externally verified envelope identity.

    The function cannot verify the identity or the dialect coordinate itself.
    The selected payload, including a root ``schema`` key, is only data. Raises
    UnknownSemanticOperator for an unsupported/malformed candidate or missing
    dispatch identity, and StructuralValidationFailed for a genuine mismatch.
    """
    budget = _Budget()
    shapes = _candidate(candidate, composition=False, budget=budget)
    if type(source_class) is not str or type(source_ref) is not str:
        _unknown("missing_dispatch_identity", "source_identity")
    _check_json(
        source_class, candidate=True, budget=budget, root="source_identity/class"
    )
    _check_json(source_ref, candidate=True, budget=budget, root="source_identity/ref")
    if not _nonempty_string(source_class) or not _nonempty_string(source_ref):
        _unknown("missing_dispatch_identity", "source_identity")
    shape = shapes.get(source_class)
    if shape is None or shape["source_ref"] != source_ref:
        _mismatch("source_identity_mismatch", "source_identity")
    _check_json(payload, candidate=False, budget=budget)
    _validate(payload, shape["descriptor"], "payload", budget)


def validate_candidate_composition(candidate: Any, payload: Any) -> None:
    """Validate exact class namespaces; their provenance must be checked elsewhere."""
    budget = _Budget()
    shapes = _candidate(candidate, composition=True, budget=budget)
    _check_json(payload, candidate=False, budget=budget)
    if type(payload) is not dict:
        _mismatch("composition_not_mapping", "payload")
    expected = set(candidate["required_namespaces"])
    if set(payload) != expected:
        _mismatch("composition_namespace_mismatch", "payload")
    for namespace in candidate["required_namespaces"]:
        _validate(
            payload[namespace],
            shapes[namespace]["descriptor"],
            _path("payload", namespace),
            budget,
        )
