"""Read and check one ``l9.behavior-contract/v1`` document, and decide whether it supports generable.

The grammar and its meaning are ``l9.schema/behavior-contract@1`` (Quantum-L9/.github, admitted by
v3.63.0; docs/adr/0021). A document is product semantics: this
module never derives, completes or repairs one.

* :func:`load_behavior_document` turns exact bytes into one JSON-shaped mapping. Duplicate keys,
  recursive aliases, non-JSON values and anything past the schema's depth and node limits are refused
  before a value is built.
* :func:`behavior_contract_violations` applies the structural schema and every semantic rule the schema
  declares. A declared rule this module does not implement is itself a violation, so an amended schema
  never passes unchecked.
* :func:`resolve_behavior_contracts` is the one resolution every Stage 14 and Stage 15 site uses. It
  reads each document the topology names in ``contracts.behavior``, checks the raw-byte digest, the
  document and ``content_admission``, and returns the documents that support generable beside a typed
  reason for each one that does not. A document that does not is never replaced by a bound
  implementation.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import yaml
from yaml.events import (
    AliasEvent,
    DocumentStartEvent,
    MappingEndEvent,
    MappingStartEvent,
    ScalarEvent,
    SequenceEndEvent,
    SequenceStartEvent,
)
from yaml.nodes import MappingNode, ScalarNode, SequenceNode

from ..engine.canonical import digest
from ..engine.errors import (
    InvalidSpec,
    SemanticCompilerError,
    StructuralValidationFailed,
)
from ..engine.own_stack import own_stack
from .declared_sources import resolve_declared_source
from .validate import schema_violations

BEHAVIOR_CONTRACT_SCHEMA = "l9.behavior-contract/v1"
BEHAVIOR_CONTRACT_SCHEMA_ARTIFACT = "l9.schema/behavior-contract@1"
BEHAVIOR_CONTRACT_PENDING_ADMISSION_GATE = (
    "l9.semantic-compiler.gate/behavior-contract-pending-foundation-admission@1"
)
BEHAVIOR_CONTRACT_PENDING_ADMISSION = "BEHAVIOR_CONTRACT_PENDING_ADMISSION"

# behavior_contract.schema.yaml enforcement.max_depth and max_nodes.
MAX_DEPTH = 256
MAX_NODES = 50_000
# sorts.int: every constant and every integer that is read has a magnitude below this.
INTEGER_BOUND = 2**64
# RFC 8785 refuses an integer whose magnitude exceeds this (expression_grammar.digest).
MAX_EXACT_INTEGER = 2**53 - 1

INTERFACE_ACTION = "interface_action"
PUBLIC_SURFACE = "public_programmatic_surface"
BUILT_IN_SORTS = ("bool", "int", "string", "digest", "opaque")
# fixture_ir_v2.schema.yaml harness context: budget_ms is int and every other field is string.
CONTEXT_FIELDS = {
    "tenant_ref": "string",
    "principal_ref": "string",
    "authorization_ref": "string",
    "budget_ms": "int",
    "idempotency_key": "string",
}
RFC8785 = "rfc8785"
PEC_CANONICAL_JSON = "projection_engine_canonical_json"
CANONICALIZATIONS = (PEC_CANONICAL_JSON, RFC8785)
ENCODINGS = ("prefixed", "bare")
CONTINUE = "continue"
OPERATION_CLASSES = {
    "read": ("returned", "unavailable"),
    "commit": ("committed", "already_applied", "not_committed", "unknown"),
    "external": ("performed", "already_performed", "not_performed", "unknown"),
}
REQUIRED_OUTCOME_CLASSES = {
    "read": ("returned", "unavailable"),
    "commit": ("committed", "not_committed", "unknown"),
    "external": ("performed", "not_performed", "unknown"),
}
# operation_classes.<class>.unanswered_call: the class whose first declared outcome an unanswered
# call counts as.
UNANSWERED_CLASS = {"read": "unavailable", "commit": "unknown", "external": "unknown"}
BOUNDARY_CLASS = {"atomic": "commit", "external": "external"}
REASONED_CLASSES = ("refusal", "unavailable", "unknown")
# behavior_contract.schema.yaml ownership.grants_nothing.
_GRANT_FIELDS = frozenset(
    {
        "authority",
        "admission",
        "approval",
        "routing",
        "credentials",
        "permissions",
        "execution_right",
    }
)
_NAME = re.compile(r"[a-z][a-z0-9_]*")
# No coordinate or identifier holds one; free text and constants may.
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_BYTE_ORDER_MARK = "\ufeff"
_COMPARES = re.compile(rf"{_NAME.pattern}\.{_NAME.pattern}")
_RESERVED_PARAMETERS = ("writes", "self")
# Line breaks in YAML 1.1 and content in YAML 1.2.
_BREAKS_OF_YAML_1_1 = "\x85\u2028\u2029"
# The YAML 1.2 core schema (section 10.3.2). A plain scalar none of these match is text.
_CORE_SCALARS: tuple[tuple[re.Pattern[str], Callable[[str], Any]], ...] = (
    (re.compile(r"null|Null|NULL|~|"), lambda _: None),
    (re.compile(r"true|True|TRUE"), lambda _: True),
    (re.compile(r"false|False|FALSE"), lambda _: False),
    (re.compile(r"[-+]?[0-9]+"), int),
    (re.compile(r"0o[0-7]+|0x[0-9a-fA-F]+"), lambda text: int(text, 0)),
    (re.compile(r"[-+]?(\.[0-9]+|[0-9]+(\.[0-9]*)?)([eE][-+]?[0-9]+)?"), float),
    (
        re.compile(r"[-+]?\.(inf|Inf|INF)"),
        lambda text: float(text.replace(".", "")),
    ),
    (re.compile(r"\.(nan|NaN|NAN)"), lambda _: math.nan),
)

# The semantic rules of l9.schema/behavior-contract@1, named once. ``SHAPE`` is the structural
# schema itself, not a declared rule.
SHAPE = "shape"
R_CLOSED = "every_object_carries_only_the_fields_this_schema_names_and_an_unknown_field_is_invalid"
R_LIMITS = "the_document_nests_and_grows_within_the_limits_enforcement_states"
R_ONE_READING = (
    "the_text_reads_the_same_under_yaml_1_1_and_under_the_yaml_1_2_core_schema"
)
R_STEP = "every_step_is_exactly_one_of_derive_read_or_guard_and_every_target_is_exactly_one_of_outcome_or_effect"
R_NAMES = "every_name_has_the_declared_form_and_is_declared_exactly_once_before_it_is_read_and_reserved_names_are_not_declared"
R_SORTS = "every_sort_is_built_in_or_a_declared_enum_with_unique_values"
R_EXPRESSION = "every_expression_is_well_sorted_under_the_reused_operators_predicates_and_digest_and_no_other_operator_exists"
R_OPTIONAL = "an_optional_or_nullable_variable_is_read_or_passed_only_where_absence_and_null_are_accepted_or_disproven"
R_CONSTRUCTED = (
    "a_constructed_record_or_list_is_a_value_only_and_is_never_read_by_an_operator"
)
R_DIGEST = "a_digest_is_the_whole_value_of_a_derive_step_and_states_its_canonicalization_and_encoding"
R_UNDIGESTIBLE = "undigestible_is_stated_exactly_when_an_rfc8785_digest_covers_an_opaque_value_or_an_integer_that_is_not_a_constant"
R_CALLED = "every_called_operation_is_declared_under_its_port_and_receives_exactly_its_parameters"
R_USED = "every_declared_port_operation_effect_and_outcome_is_used"
R_CALL_CLASS = "a_read_step_calls_only_a_read_operation_and_an_effect_calls_only_an_operation_of_its_boundary"
R_OUTCOME_CLASSES = "every_operation_declares_only_outcome_classes_of_its_class_and_at_least_one_of_each_required_class"
R_MAPPED = "every_operation_outcome_is_mapped_exactly_once_at_each_call"
R_CONTINUE = "a_read_maps_exactly_one_returned_outcome_to_continue"
R_WRITES = "a_commit_declares_at_least_one_write_and_receives_exactly_its_declared_writes_and_no_other_class_declares_writes"
R_CONDITION = "a_condition_parameter_is_only_for_a_commit_and_names_what_it_compares_and_no_other_role_does"
R_IDENTITY = "an_operation_has_at_most_one_identity_parameter_an_external_operation_has_exactly_one_and_a_read_has_none"
R_IDENTITY_VALUE = "an_identity_parameter_is_neither_optional_nor_nullable"
R_ALREADY = (
    "already_applied_and_already_performed_exist_only_with_an_identity_parameter"
)
R_ONE_BOUNDARY = "a_document_never_declares_both_an_atomic_and_an_external_effect"
R_EXTERNAL_NAMES = "an_external_effect_names_prepared_by_and_settled_by_and_an_atomic_effect_names_neither"
R_SETTLED_ELSEWHERE = "settled_by_of_an_external_effect_names_another_operation_than_the_one_the_document_states"
R_PREPARED = "prepared_by_names_a_read_before_every_site_that_selects_the_effect_and_a_guard_between_them_reads_its_fields"
R_EXTERNAL_IDENTITY = "the_identity_argument_of_an_external_effect_is_a_bare_field_of_the_read_prepared_by_names"
R_UNKNOWN = "an_unknown_class_operation_outcome_maps_only_to_an_unknown_class_outcome_and_a_step_reaches_one_only_after_a_read"
R_CONSISTENCY = "outcome_classes_follow_outcomes_consistency"
R_REASON = "every_outcome_of_class_refusal_unavailable_or_unknown_carries_a_reason_code_and_no_other_does"
R_REPLAY = "only_a_replay_returns_an_opaque_variable_as_its_entire_result"
R_DEFINED = (
    "every_variable_an_outcome_or_effect_reads_is_defined_at_every_site_that_selects_it"
)
R_IDEMPOTENCY = "idempotency_is_none_exactly_for_a_document_with_no_effect_and_gate_runtime_is_only_for_an_interface_action"
R_OPERATION_IDENTITY = (
    "operation_identity_requires_an_identity_parameter_on_the_operation_of_every_effect"
)
R_CONTEXT = "an_input_from_context_is_only_for_an_interface_action_and_names_a_fixture_ir_v2_context_field_of_its_sort"
R_SUPPORTS = (
    "a_document_with_unresolved_entries_or_status_candidate_never_supports_generable"
)
R_AUTHORITY = "a_document_adds_no_authority_and_grants_no_admission_routing_credential_or_execution_right"

IMPLEMENTED_RULES = frozenset(
    value for name, value in list(globals().items()) if name.startswith("R_")
)


MISSING = "missing"
SUPERFLUOUS = "superfluous"


@dataclass(frozen=True)
class FailureBranch:
    """The ``undigestible`` branch one digest step lacks or states without need (:data:`R_UNDIGESTIBLE`).

    ``values``: (path, what stands there, its sort) of each covered value RFC 8785 can refuse. ``target`` is
    what a superfluous branch selects, and ``unused_without`` says that nothing else selects it, so removing
    the branch alone would break :data:`R_USED`.
    """

    step: str
    state: str
    values: tuple[tuple[str, str, str], ...] = ()
    target: str | None = None
    unused_without: bool = False

    def record(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "step": self.step,
            "branch": "undigestible",
            "state": self.state,
        }
        if self.values:
            out["refusable_values"] = [
                {"path": path, "value": value, "sort": sort}
                for path, value, sort in self.values
            ]
        if self.target is not None:
            out["selects"] = self.target
            out["selected_nowhere_else"] = self.unused_without
        return out


@dataclass(frozen=True)
class Violation:
    """One broken rule at one place. ``follows`` is the violation it is only a consequence of.

    It is set only where this module's own reading makes it so: a name is missing because the read that
    gives it is refused, for example. A violation without it has to be corrected itself.
    """

    rule: str
    path: str
    detail: str
    branch: FailureBranch | None = None
    follows: Violation | None = None

    @property
    def cause(self) -> Violation:
        """The violation to correct: itself, or the first one it goes back to."""
        found = self
        while found.follows is not None:
            found = found.follows
        return found

    def record(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "rule": self.rule,
            "path": self.path,
            "detail": self.detail,
        }
        if self.branch is not None:
            out["failure_branch"] = self.branch.record()
        if self.follows is not None:
            out["follows_from"] = {"rule": self.cause.rule, "path": self.cause.path}
        return out


@dataclass(frozen=True)
class Judgement:
    """Every violation found, and which rules could not be judged because of them."""

    violations: tuple[Violation, ...] = ()
    not_judged: str | None = None


# ─────────────────────────────────────────────────────────────────────────────
# Loading: exact bytes -> one JSON-shaped mapping
# ─────────────────────────────────────────────────────────────────────────────


def _unreadable(source: str, detail: str, rule: str = R_LIMITS) -> InvalidSpec:
    return InvalidSpec(
        "behavior contract document cannot be read",
        diagnostics={"source": source, "rule": rule, "detail": detail},
    )


def is_text(value: Any) -> bool:
    """A string of Unicode scalar values: no lone surrogate (sorts.string)."""
    return isinstance(value, str) and not any(
        0xD800 <= ord(char) <= 0xDFFF for char in value
    )


def _core_value(text: str) -> Any:
    """What the YAML 1.2 core schema makes of one plain scalar."""
    for pattern, construct in _CORE_SCALARS:
        if pattern.fullmatch(text):
            return construct(text)
    return text


@dataclass
class _Node:
    value: Any
    height: int = 0
    weight: int = 1


@dataclass
class _Open:
    value: Any
    anchor: str | None
    mapping: bool
    key: Any = None
    keyed: bool = False
    height: int = 1
    weight: int = 1


class _DocumentReader:
    """An iterative reader over PyYAML's pure Python SafeLoader, never the C one.

    A deep document is refused by the limit and never by the stack. What the loader itself refuses,
    a repeated anchor included, is refused here.
    """

    def __init__(self, text: str, source: str) -> None:
        self.source = source
        self.loader = yaml.SafeLoader(text)
        self.anchors: dict[str, _Node] = {}
        self.declared: set[str] = set()
        self.open: list[_Open] = []
        self.nodes = 0
        self.result: _Node | None = None

    def refuse(self, detail: str, rule: str = R_LIMITS) -> InvalidSpec:
        return _unreadable(self.source, detail, rule)

    def read(self) -> Any:
        documents = 0
        while self.loader.check_event():
            event = self.loader.get_event()
            if isinstance(event, DocumentStartEvent):
                documents += 1
                if documents > 1:
                    raise self.refuse("more than one YAML document", SHAPE)
            elif isinstance(event, (MappingStartEvent, SequenceStartEvent)):
                self._start(event)
            elif isinstance(event, (MappingEndEvent, SequenceEndEvent)):
                self._end()
            elif isinstance(event, ScalarEvent):
                self._scalar(event)
            elif isinstance(event, AliasEvent):
                self._alias(event)
        if self.result is None:
            raise self.refuse("the document is empty", SHAPE)
        return self.result.value

    def _at_key(self) -> bool:
        return bool(self.open) and self.open[-1].mapping and not self.open[-1].keyed

    def _count(self, weight: int, height: int) -> None:
        """Count one value against the limits. A key is part of its mapping and is not counted."""
        self.nodes += weight
        if self.nodes > MAX_NODES:
            raise self.refuse(f"more than {MAX_NODES} nodes")
        if len(self.open) + height > MAX_DEPTH:
            raise self.refuse(f"nested deeper than {MAX_DEPTH} levels")

    def _declare(self, event: Any) -> None:
        """What a node states about itself: no tag, and an anchor no other node has."""
        if event.tag is not None:
            raise self.refuse(f"explicit tag {event.tag}", R_ONE_READING)
        if event.anchor is not None:
            if event.anchor in self.declared:
                raise self.refuse(f"anchor {event.anchor} is stated twice", SHAPE)
            self.declared.add(event.anchor)

    def _start(self, event: Any) -> None:
        self._count(1, 1)
        if self._at_key():
            raise self.refuse("a mapping key is not a scalar", SHAPE)
        self._declare(event)
        mapping = isinstance(event, MappingStartEvent)
        self.open.append(_Open({} if mapping else [], event.anchor, mapping))

    def _end(self) -> None:
        frame = self.open.pop()
        node = _Node(frame.value, frame.height, frame.weight)
        if frame.anchor:
            self.anchors[frame.anchor] = node
        self._place(node, key=False)

    def _scalar(self, event: ScalarEvent) -> None:
        if not self._at_key():
            self._count(1, 0)
        self._declare(event)
        shown = event.value[:40]
        plain = event.implicit[0]
        tag = self.loader.resolve(ScalarNode, event.value, event.implicit)
        try:
            value = self.loader.construct_object(ScalarNode(tag, event.value))
            # repr tells 1 from 1.0 and True.
            one_reading = not plain or repr(value) == repr(_core_value(event.value))
        except (ArithmeticError, LookupError, TypeError, ValueError, yaml.YAMLError):
            # A scalar PyYAML resolves and cannot build, a date out of range for example.
            one_reading = False
        if not one_reading:
            raise self.refuse(f"plain scalar {shown!r} has two readings", R_ONE_READING)
        if isinstance(value, float) and not math.isfinite(value):
            raise self.refuse("a number is not finite", SHAPE)
        if isinstance(value, str) and not is_text(value):
            raise self.refuse("a string holds a lone surrogate", SHAPE)
        node = _Node(value)
        if event.anchor:
            self.anchors[event.anchor] = node
        self._place(node, key=True)

    def _alias(self, event: AliasEvent) -> None:
        node = self.anchors.get(event.anchor)
        if node is None:
            raise self.refuse("an alias is recursive or undefined", SHAPE)
        if not self._at_key():
            self._count(node.weight, node.height)
        self._place(node, key=True)

    def _place(self, node: _Node, *, key: bool) -> None:
        if not self.open:
            self.result = node
            return
        frame = self.open[-1]
        if not self._at_key():
            frame.weight += node.weight
            frame.height = max(frame.height, 1 + node.height)
        if not frame.mapping:
            frame.value.append(node.value)
        elif not frame.keyed:
            # A key that is no text is read and refused by the rule of the place it stands in.
            if not key or isinstance(node.value, (dict, list)):
                raise self.refuse("a mapping key is not a scalar", SHAPE)
            if node.value in frame.value:
                raise self.refuse(f"key {node.value!r} is stated twice", R_NAMES)
            frame.key, frame.keyed = node.value, True
        else:
            frame.value[frame.key] = node.value
            frame.keyed = False


def load_behavior_document(raw: bytes, *, source: str) -> dict[str, Any]:
    """The one mapping *raw* states, or a typed refusal naming the rule it breaks."""
    try:
        text = raw.decode("utf-8")
        if text.startswith(_BYTE_ORDER_MARK):
            raise _unreadable(source, "the document has a byte order mark", SHAPE)
        if any(char in text for char in _BREAKS_OF_YAML_1_1):
            raise _unreadable(
                source, "U+0085, U+2028 or U+2029 is not escaped", R_ONE_READING
            )
        document = _DocumentReader(text, source).read()
    except UnicodeDecodeError as exc:
        raise _unreadable(source, "the document is not UTF-8", SHAPE) from exc
    except yaml.YAMLError as exc:
        raise _unreadable(source, f"not YAML: {type(exc).__name__}", SHAPE) from exc
    if not isinstance(document, dict):
        raise _unreadable(source, "the document is not a mapping", SHAPE)
    return document


# ─────────────────────────────────────────────────────────────────────────────
# Shape: the structural schema, closed
# ─────────────────────────────────────────────────────────────────────────────


def _open_world(descriptor: Any) -> bool:
    """A typed object the schema leaves to the semantic rules (expressions, arguments, maps)."""
    return isinstance(descriptor, Mapping) and not (
        descriptor.get("properties") or descriptor.get("fields")
    )


def _closed(value: Any, descriptor: Any, path: str) -> Iterator[Violation]:
    """What the open-world interpreter lets through: fields the schema does not name, optional fields
    stated as null, and a control character in a coordinate."""
    if not isinstance(descriptor, Mapping):
        return
    if descriptor.get("type") == "semantic_ref" and isinstance(value, str):
        if _CONTROL.search(value):
            yield Violation(SHAPE, path, "the coordinate holds a control character")
        return
    if descriptor.get("type") == "object" and isinstance(value, Mapping):
        if _open_world(descriptor):
            return
        fields = descriptor.get("properties") or descriptor.get("fields") or {}
        for key, child in value.items():
            where = f"{path}.{key}"
            if key not in fields:
                yield Violation(
                    R_AUTHORITY if key in _GRANT_FIELDS else R_CLOSED,
                    where,
                    "the schema names no such field",
                )
            elif child is None:
                yield Violation(SHAPE, where, "the field is null")
            else:
                yield from _closed(child, fields[key], where)
    elif descriptor.get("type") == "array" and isinstance(value, list):
        for index, item in enumerate(value):
            yield from _closed(item, descriptor.get("items"), f"{path}[{index}]")


# ─────────────────────────────────────────────────────────────────────────────
# Semantic rules
# ─────────────────────────────────────────────────────────────────────────────

# ("present" | "nonnull", variable name)
Fact = tuple[str, str]
Facts = frozenset[Fact]
_NOTHING: Facts = frozenset()


@dataclass(frozen=True)
class Variable:
    sort: str
    optional: bool = False
    nullable: bool = False


@dataclass(frozen=True)
class _Typed:
    """The sort of a well-formed expression and what it proves; ``sort`` is None after a violation."""

    sort: str | None
    when_true: Facts = _NOTHING
    when_false: Facts = _NOTHING


_ILL = _Typed(None)
_BOOLEAN = {"and", "or"}
_ORDER = {"lt", "le", "gt", "ge"}
_EQUALITY = {"eq", "ne"}


@dataclass(frozen=True)
class Site:
    """One place that selects a target, with every variable defined there and what is proven."""

    target: Mapping[str, Any]
    env: Mapping[str, Variable]
    facts: Facts
    path: str
    index: int
    after_read: bool


class _Checker:
    def __init__(self, document: Mapping[str, Any]) -> None:
        self.document = document
        self.found: list[Violation] = []
        self.enums: dict[str, list[str]] = {}
        self.operations: dict[tuple[str, str], Mapping[str, Any]] = {}
        self.effects: dict[str, Mapping[str, Any]] = {}
        self.outcomes: dict[str, Mapping[str, Any]] = {}
        self.inputs: dict[str, Variable] = {}
        self.sites: list[Site] = []
        # Targets already judged with one set of variables and proofs; the set is kept alive by its site.
        self.judged: set[tuple[str, str, int, Facts]] = set()
        self.called: set[tuple[str, str]] = set()
        self.selected_outcomes: set[str] = set()
        self.selected_effects: set[str] = set()
        # The rule an undefined variable breaks: a step reads a name before it is declared, and an
        # outcome or effect is selected where its variable is not defined.
        self.undefined = R_NAMES
        # What a later violation can be a consequence of: a sort no enum declares, a read whose fields are
        # not there (with the fields it would give, when they are known), and a superfluous branch.
        self.bad_sorts: dict[str, Violation] = {}
        self.lost: dict[str, tuple[Violation, frozenset[str] | None]] = {}
        self.within: Violation | None = None
        self.not_judged: str | None = None

    def fail(
        self,
        rule: str,
        path: str,
        detail: str,
        *,
        branch: FailureBranch | None = None,
        follows: Violation | None = None,
    ) -> Violation:
        found = Violation(rule, path, detail, branch, follows or self.within)
        self.found.append(found)
        return found

    def of_sorts(self, *sorts: str | None) -> Violation | None:
        """The violation that declares one of *sorts* wrongly, when a mismatch of them follows from it."""
        return next((self.bad_sorts[s] for s in sorts if s in self.bad_sorts), None)

    # Names and declarations.

    def name(self, value: Any, path: str) -> bool:
        if isinstance(value, str) and _NAME.fullmatch(value):
            return True
        self.fail(R_NAMES, path, f"{value!r} does not have the declared form")
        return False

    def unique(self, values: Iterable[Any], path: str, rule: str = R_NAMES) -> None:
        seen: set[Any] = set()
        for value in values:
            if value in seen:
                self.fail(rule, path, f"{value!r} is declared twice")
            seen.add(value)

    def sort(self, value: Any, path: str) -> bool:
        if value in BUILT_IN_SORTS or value in self.enums:
            return True
        found = self.fail(
            R_SORTS, path, f"{value!r} is no built-in sort and no declared enum"
        )
        if isinstance(value, str):
            self.bad_sorts.setdefault(value, found)
        return False

    def variable(self, entry: Mapping[str, Any], path: str) -> Variable:
        self.sort(entry["sort"], f"{path}.sort")
        return Variable(entry["sort"], entry["optional"], entry["nullable"])

    def declarations(self) -> None:
        document = self.document
        for index, enum in enumerate(document["enums"]):
            path = f"$.enums[{index}]"
            if self.name(enum["id"], f"{path}.id") and enum["id"] in BUILT_IN_SORTS:
                self.fail(R_NAMES, path, "an enum takes the name of a built-in sort")
            self.unique(enum["values"], f"{path}.values", R_SORTS)
            self.enums[enum["id"]] = list(enum["values"])
        self.unique((e["id"] for e in document["enums"]), "$.enums")
        self.unique((i["name"] for i in document["inputs"]), "$.inputs")
        for index, entry in enumerate(document["inputs"]):
            self.input(entry, f"$.inputs[{index}]")
        self.unique((p["port_ref"] for p in document["ports"]), "$.ports")
        for index, port in enumerate(document["ports"]):
            operations = port["operations"]
            path = f"$.ports[{index}].operations"
            self.unique((o["operation"] for o in operations), path)
            for position, operation in enumerate(operations):
                self.operation(operation, f"{path}[{position}]")
                key = (port["port_ref"], operation["operation"])
                self.operations.setdefault(key, operation)
        self.unique((e["id"] for e in document["effects"]), "$.effects")
        for index, effect in enumerate(document["effects"]):
            self.name(effect["id"], f"$.effects[{index}].id")
            self.effects.setdefault(effect["id"], effect)
        self.unique((o["id"] for o in document["outcomes"]), "$.outcomes")
        for index, outcome in enumerate(document["outcomes"]):
            self.name(outcome["id"], f"$.outcomes[{index}].id")
            self.outcomes.setdefault(outcome["id"], outcome)

        bodies = [
            (f"$.steps[{index}].{kind}.name", step[kind]["name"])
            for index, step in enumerate(document["steps"])
            for kind in ("derive", "read")
            if kind in step
        ]
        self.unique((name for _, name in bodies), "$.steps")
        for path, name in bodies:
            self.name(name, path)
            if name in ("input", "effect"):
                self.fail(R_NAMES, path, "the name is reserved")

    def input(self, entry: Mapping[str, Any], path: str) -> None:
        self.name(entry["name"], f"{path}.name")
        self.inputs[f"input.{entry['name']}"] = self.variable(entry, path)
        if entry["from"] != "context":
            return
        segments = entry["path"]
        if self.document["operation"]["kind"] != INTERFACE_ACTION:
            self.fail(R_CONTEXT, path, "only an interface action has a context")
        elif len(segments) != 1 or segments[0] not in CONTEXT_FIELDS:
            self.fail(R_CONTEXT, f"{path}.path", "no such context field")
        elif entry["sort"] != CONTEXT_FIELDS[segments[0]]:
            self.fail(
                R_CONTEXT,
                f"{path}.sort",
                f"{segments[0]} is {CONTEXT_FIELDS[segments[0]]}",
            )

    def fields(self, entries: Sequence[Mapping[str, Any]], path: str) -> None:
        self.unique((e["name"] for e in entries), path)
        for index, entry in enumerate(entries):
            self.name(entry["name"], f"{path}[{index}].name")
            self.variable(entry, f"{path}[{index}]")

    def operation(self, operation: Mapping[str, Any], path: str) -> None:
        self.name(operation["operation"], f"{path}.operation")
        kind = operation["class"]
        parameters = operation["parameters"]
        self.fields(parameters, f"{path}.parameters")
        identities = 0
        for index, parameter in enumerate(parameters):
            where = f"{path}.parameters[{index}]"
            if parameter["name"] in _RESERVED_PARAMETERS:
                self.fail(R_NAMES, where, "the name is reserved")
            role = parameter["role"]
            if (role == "condition") != ("compares" in parameter):
                self.fail(
                    R_CONDITION, where, "exactly a condition names what it compares"
                )
            elif role == "condition" and not _COMPARES.fullmatch(parameter["compares"]):
                self.fail(R_CONDITION, where, "compares is not <record>.<field>")
            if role == "condition" and kind != "commit":
                self.fail(R_CONDITION, where, f"a {kind} operation has a condition")
            if role == "identity":
                identities += 1
                if parameter["optional"] or parameter["nullable"]:
                    self.fail(R_IDENTITY_VALUE, where, "the identity can be missing")
        allowed = {"read": (0,), "commit": (0, 1), "external": (1,)}[kind]
        if identities not in allowed:
            self.fail(
                R_IDENTITY,
                f"{path}.parameters",
                f"a {kind} operation has {identities} identity parameters",
            )
        if (kind == "commit") != ("writes" in operation):
            self.fail(R_WRITES, path, "exactly a commit declares writes")
        writes = operation.get("writes") or []
        self.unique((w["record"] for w in writes), f"{path}.writes")
        for index, write in enumerate(writes):
            self.name(write["record"], f"{path}.writes[{index}].record")
            self.fields(write["fields"], f"{path}.writes[{index}].fields")
        self.unique((o["outcome"] for o in operation["outcomes"]), f"{path}.outcomes")
        classes = []
        for index, outcome in enumerate(operation["outcomes"]):
            where = f"{path}.outcomes[{index}]"
            self.name(outcome["outcome"], f"{where}.outcome")
            self.fields(outcome["fields"], f"{where}.fields")
            classes.append(outcome["class"])
            if outcome["class"] not in OPERATION_CLASSES[kind]:
                self.fail(
                    R_OUTCOME_CLASSES,
                    where,
                    f"{outcome['class']} is no {kind} outcome class",
                )
            if (
                outcome["class"] in ("already_applied", "already_performed")
                and not identities
            ):
                self.fail(R_ALREADY, where, "the operation has no identity parameter")
        for required in REQUIRED_OUTCOME_CLASSES[kind]:
            if required not in classes:
                self.fail(
                    R_OUTCOME_CLASSES, f"{path}.outcomes", f"no {required} outcome"
                )

    # Expressions and values.

    def expression(
        self, node: Any, env: Mapping[str, Variable], facts: Facts, path: str
    ) -> _Typed:
        """Type one expression; every violation is recorded where it is found."""
        if not isinstance(node, Mapping):
            self.fail(R_EXPRESSION, path, "not an expression node")
            return _ILL
        keys = set(node)
        if keys == {"const"}:
            return self.constant(node["const"], path)
        if keys == {"sym", "sort"}:
            sort = node["sort"]
            if not isinstance(sort, str) or sort not in self.enums:
                self.fail(R_SORTS, path, f"{sort!r} is no declared enum")
            elif node["sym"] not in self.enums[sort]:
                self.fail(R_EXPRESSION, path, f"{node['sym']!r} is no value of {sort}")
            else:
                return _Typed(sort)
            return _ILL
        if keys == {"var"}:
            return self.read_variable(node["var"], env, facts, path)
        if (keys == {"record"} and isinstance(node["record"], Mapping)) or (
            keys == {"list"} and isinstance(node["list"], list)
        ):
            self.fail(R_CONSTRUCTED, path, "an operator reads a constructed value")
            return _ILL
        if node.get("op") == "digest":
            self.fail(R_DIGEST, path, "a digest is not the whole value of a derive")
            return _ILL
        if keys == {"op", "var"}:
            return self.predicate(node, env, path)
        if (
            keys == {"op", "args"}
            and isinstance(node["op"], str)
            and isinstance(node["args"], list)
        ):
            return self.operator(node["op"], node["args"], env, facts, path)
        self.fail(R_EXPRESSION, path, "not one of the declared node kinds")
        return _ILL

    def constant(self, value: Any, path: str) -> _Typed:
        if isinstance(value, bool):
            return _Typed("bool")
        if isinstance(value, int) and abs(value) < INTEGER_BOUND:
            return _Typed("int")
        if is_text(value):
            return _Typed("string")
        detail = (
            "null is not accepted here"
            if value is None
            else "not a boolean, an integer below 2^64 or text"
        )
        self.fail(R_OPTIONAL if value is None else R_EXPRESSION, path, detail)
        return _ILL

    def known(self, name: Any, env: Mapping[str, Variable], path: str) -> Any:
        variable = env.get(name) if isinstance(name, str) else None
        if variable is None:
            self.fail(
                self.undefined,
                path,
                f"variable {name!r} is not defined here",
                follows=self.lost_with(name),
            )
        return variable

    def lost_with(self, name: Any) -> Violation | None:
        """The violation that keeps the read *name* belongs to from defining it."""
        read, dot, member = name.partition(".") if isinstance(name, str) else ("",) * 3
        found, fields = self.lost.get(read, (None, None))
        return found if dot and (fields is None or member in fields) else None

    def read_variable(
        self, name: Any, env: Mapping[str, Variable], facts: Facts, path: str
    ) -> _Typed:
        variable = self.known(name, env, path)
        if variable is None:
            return _ILL
        for fact, state in self.missing(name, variable, facts):
            self.fail(R_OPTIONAL, path, f"{name} may be {state}; {fact} is not proven")
        return _Typed(variable.sort)

    @staticmethod
    def missing(name: str, variable: Variable, facts: Facts) -> list[tuple[str, str]]:
        out = []
        if variable.optional and ("present", name) not in facts:
            out.append(("presence", "absent"))
        if variable.nullable and ("nonnull", name) not in facts:
            out.append(("non-nullness", "null"))
        return out

    def predicate(
        self, node: Mapping[str, Any], env: Mapping[str, Variable], path: str
    ) -> _Typed:
        name, operator = node["var"], node["op"]
        if operator not in ("is_present", "is_null"):
            self.fail(R_EXPRESSION, path, f"{operator!r} is no predicate")
            return _ILL
        variable = self.known(name, env, path)
        if variable is None:
            return _ILL
        if operator == "is_present":
            if not variable.optional:
                self.fail(R_EXPRESSION, path, f"{name} is not optional")
            return _Typed("bool", when_true=frozenset({("present", name)}))
        if not variable.nullable:
            self.fail(R_EXPRESSION, path, f"{name} is not nullable")
        return _Typed(
            "bool",
            when_true=frozenset({("present", name)}),
            when_false=frozenset({("nonnull", name)}),
        )

    def operator(
        self,
        operator: Any,
        args: Sequence[Any],
        env: Mapping[str, Variable],
        facts: Facts,
        path: str,
    ) -> _Typed:
        def at(index: int) -> str:
            return f"{path}.args[{index}]"

        def arity(expected: int | None) -> bool:
            if len(args) >= 2 if expected is None else len(args) == expected:
                return True
            self.fail(R_EXPRESSION, path, f"{operator} takes another number of args")
            return False

        def typed(index: int, sort: str | None, known: Facts) -> _Typed:
            found = self.expression(args[index], env, known, at(index))
            if sort is not None and found.sort is not None and found.sort != sort:
                self.fail(
                    R_EXPRESSION,
                    at(index),
                    f"{found.sort} where {sort} is needed",
                    follows=self.of_sorts(found.sort),
                )
                return _ILL
            return found

        if operator in _BOOLEAN:
            if not arity(None):
                return _ILL
            known, operands = facts, []
            for index in range(len(args)):
                operand = typed(index, "bool", known)
                operands.append(operand)
                known = known | (
                    operand.when_true if operator == "and" else operand.when_false
                )
            true_sets = [o.when_true for o in operands]
            false_sets = [o.when_false for o in operands]
            if operator == "and":
                return _Typed(
                    "bool",
                    frozenset().union(*true_sets),
                    frozenset.intersection(*false_sets),
                )
            return _Typed(
                "bool",
                frozenset.intersection(*true_sets),
                frozenset().union(*false_sets),
            )
        if operator == "not":
            if not arity(1):
                return _ILL
            operand = typed(0, "bool", facts)
            return _Typed("bool", operand.when_false, operand.when_true)
        if operator in _EQUALITY:
            if not arity(2):
                return _ILL
            left, right = typed(0, None, facts), typed(1, None, facts)
            if left.sort is None or right.sort is None:
                return _Typed("bool")
            if left.sort != right.sort or left.sort == "opaque":
                self.fail(
                    R_EXPRESSION,
                    path,
                    f"{operator} of {left.sort} and {right.sort}",
                    follows=self.of_sorts(left.sort, right.sort),
                )
            return _Typed("bool")
        if operator in _ORDER or operator == "sub":
            if not arity(2):
                return _ILL
            typed(0, "int", facts)
            typed(1, "int", facts)
            return _Typed("int" if operator == "sub" else "bool")
        if operator == "add":
            if not arity(None):
                return _ILL
            for index in range(len(args)):
                typed(index, "int", facts)
            return _Typed("int")
        if operator == "ite":
            if not arity(3):
                return _ILL
            condition = typed(0, "bool", facts)
            then = typed(1, None, facts | condition.when_true)
            other = typed(2, None, facts | condition.when_false)
            if then.sort is None or other.sort is None:
                return _ILL
            if then.sort != other.sort or then.sort == "opaque":
                self.fail(
                    R_EXPRESSION,
                    path,
                    f"ite of {then.sort} and {other.sort}",
                    follows=self.of_sorts(then.sort, other.sort),
                )
                return _ILL
            return _Typed(then.sort)
        self.fail(R_EXPRESSION, path, f"{operator!r} is no declared operator")
        return _ILL

    def value(
        self,
        node: Any,
        env: Mapping[str, Variable],
        facts: Facts,
        path: str,
        *,
        absent: bool,
        null: bool,
    ) -> str | None:
        """The sort of one value; *absent* and *null* say what this place accepts."""
        if isinstance(node, Mapping):
            keys = set(node)
            if keys == {"record"} and isinstance(node["record"], Mapping):
                for member, child in node["record"].items():
                    where = f"{path}.record.{member}"
                    if not is_text(member) or not member:
                        self.fail(R_EXPRESSION, where, "a record member has no name")
                    self.value(child, env, facts, where, absent=True, null=True)
                return "opaque"
            if keys == {"list"} and isinstance(node["list"], list):
                for index, child in enumerate(node["list"]):
                    where = f"{path}.list[{index}]"
                    self.value(child, env, facts, where, absent=False, null=True)
                return "opaque"
            if keys == {"const"} and node["const"] is None and null:
                return None
            if keys == {"var"}:
                variable = self.known(node["var"], env, path)
                if variable is None:
                    return None
                for fact, state in self.missing(node["var"], variable, facts):
                    if not (absent if state == "absent" else null):
                        self.fail(
                            R_OPTIONAL,
                            path,
                            f"{node['var']} may be {state}; {fact} is not proven",
                        )
                return variable.sort
        return self.expression(node, env, facts, path).sort

    def accepts(
        self,
        node: Any,
        declared: Mapping[str, Any],
        site: Site,
        path: str,
        rule: str,
    ) -> None:
        """One argument or write field: the value has the declared sort and degree of absence."""
        sort = self.value(
            node,
            site.env,
            site.facts,
            path,
            absent=declared["optional"],
            null=declared["nullable"],
        )
        if sort is not None and sort != declared["sort"]:
            self.fail(
                rule,
                path,
                f"{sort} where {declared['sort']} is needed",
                follows=self.of_sorts(sort, declared["sort"]),
            )

    def digest_leaves(
        self, node: Any, path: str
    ) -> Iterator[tuple[str, Mapping[str, Any]]]:
        """(path, value) of everything a digest covers, records and lists taken apart."""
        if isinstance(node, Mapping) and isinstance(node.get("record"), Mapping):
            for member, child in node["record"].items():
                yield from self.digest_leaves(child, f"{path}.record.{member}")
        elif isinstance(node, Mapping) and isinstance(node.get("list"), list):
            for index, child in enumerate(node["list"]):
                yield from self.digest_leaves(child, f"{path}.list[{index}]")
        elif isinstance(node, Mapping):
            yield path, node

    @staticmethod
    def digested_constants(leaf: Mapping[str, Any]) -> Iterator[int]:
        """The integer constants that can become part of a value: never one a condition reads."""
        pending: list[Any] = [leaf]
        while pending:
            node = pending.pop()
            if not isinstance(node, Mapping):
                continue
            value, args = node.get("const"), node.get("args")
            if isinstance(value, int) and not isinstance(value, bool):
                yield value
            if isinstance(args, list) and node.get("op") in ("add", "sub", "ite"):
                pending += args[1:] if node["op"] == "ite" else args

    def digest_step(
        self,
        step: Mapping[str, Any],
        env: Mapping[str, Variable],
        facts: Facts,
        where: str,
    ) -> str | None:
        node, path = step["value"], f"{where}.value"
        if (
            set(node) != {"op", "canonicalization", "encoding", "of"}
            or node["canonicalization"] not in CANONICALIZATIONS
            or node["encoding"] not in ENCODINGS
        ):
            self.fail(
                R_DIGEST, path, "a digest states a canonicalization, an encoding and of"
            )
            return None
        judged = len(self.found)
        self.value(
            node["of"],
            env,
            facts,
            f"{path}.of",
            absent=False,
            null=self.bare(node["of"]),
        )
        broken = self.found[judged:]
        refusable: list[tuple[str, str, str]] = []
        unread: Violation | None = None
        if node["canonicalization"] == RFC8785:
            for at, leaf in self.digest_leaves(node["of"], f"{path}.of"):
                for value in self.digested_constants(leaf):
                    if abs(value) > MAX_EXACT_INTEGER:
                        self.fail(R_DIGEST, path, f"{value} has no exact RFC 8785 form")
                if "const" in leaf:
                    continue
                sort = self.quiet_sort(leaf, env)
                if sort in ("opaque", "int"):
                    shown = str(leaf["var"]) if self.bare(leaf) else "an expression"
                    refusable.append((at, shown, sort))
                elif sort is None or sort in self.bad_sorts:
                    unread = (
                        unread
                        or self.of_sorts(sort)
                        or next(
                            (v for v in broken if f"{v.path}.".startswith(f"{at}.")),
                            None,
                        )
                    )
        if refusable and "undigestible" not in step:
            self.fail(
                R_UNDIGESTIBLE,
                where,
                "undigestible is missing: RFC 8785 can refuse "
                + ", ".join(f"{value} ({sort})" for _, value, sort in refusable)
                + ", so the step states the outcome of that case",
                branch=FailureBranch(step["name"], MISSING, tuple(refusable)),
            )
        elif not refusable and "undigestible" in step:
            self.superfluous(step, where, "a value that is never refused", unread)
        return "digest"

    def superfluous(
        self,
        step: Mapping[str, Any],
        where: str,
        value: str,
        unread: Violation | None = None,
    ) -> None:
        """An ``undigestible`` that has no case; with *unread* that verdict rests on a value nothing reads."""
        detail = f"undigestible is stated for {value}"
        if unread is not None:
            self.fail(
                R_UNDIGESTIBLE,
                f"{where}.undigestible",
                f"{detail}, as far as the readable values tell",
                follows=unread,
            )
            return
        target = step["undigestible"]
        selected = target.get("outcome") if isinstance(target, Mapping) else None
        self.fail(
            R_UNDIGESTIBLE,
            f"{where}.undigestible",
            f"{detail}: remove it",
            branch=FailureBranch(
                step["name"],
                SUPERFLUOUS,
                target=selected if isinstance(selected, str) else None,
            ),
        )

    @staticmethod
    def bare(node: Any) -> bool:
        return isinstance(node, Mapping) and set(node) == {"var"}

    def quiet_sort(self, node: Any, env: Mapping[str, Variable]) -> str | None:
        """The sort of a leaf whose violations are already recorded."""
        kept = self.found
        self.found = []
        try:
            facts = frozenset(
                (fact, name) for name in env for fact in ("present", "nonnull")
            )
            if self.bare(node):
                name = node["var"]
                known = isinstance(name, str) and name in env
                return env[name].sort if known else None
            return self.expression(node, env, facts, "").sort
        finally:
            self.found = kept

    # The program.

    def program(self) -> None:
        document = self.document
        env: dict[str, Variable] = dict(self.inputs)
        facts: Facts = _NOTHING
        after_read = False
        self.site({"outcome": document["invalid_input"]}, {}, _NOTHING, "$", -1, False)
        invalid = self.outcomes.get(document["invalid_input"])
        if invalid is not None and invalid["class"] != "refusal":
            self.fail(R_CONSISTENCY, "$.invalid_input", "not an outcome of refusal")
        for index, step in enumerate(document["steps"]):
            path = f"$.steps[{index}]"
            if len(step) != 1:
                self.fail(R_STEP, path, "a step is not exactly one kind")
                continue
            ((kind, body),) = step.items()
            where = f"{path}.{kind}"
            if kind == "guard":
                typed = self.expression(body["require"], env, facts, f"{where}.require")
                if typed.sort not in (None, "bool"):
                    self.fail(R_EXPRESSION, f"{where}.require", "not a boolean")
                self.site(
                    body["otherwise"],
                    env,
                    facts | typed.when_false,
                    f"{where}.otherwise",
                    index,
                    after_read,
                )
                facts = facts | typed.when_true
                continue
            if kind == "derive":
                env = self.derive(body, env, facts, where, index, after_read)
            else:
                after_read = True
                env = self.read(body, env, facts, where, index)
        self.site(
            document["finish"],
            env,
            facts,
            "$.finish",
            len(document["steps"]),
            after_read,
        )

    def derive(
        self,
        body: Mapping[str, Any],
        env: dict[str, Variable],
        facts: Facts,
        path: str,
        index: int,
        after_read: bool,
    ) -> dict[str, Variable]:
        self.sort(body["sort"], f"{path}.sort")
        value = body["value"]
        judged = len(self.found)
        if value.get("op") == "digest":
            sort = self.digest_step(body, env, facts, path)
        else:
            sort = self.expression(value, env, facts, f"{path}.value").sort
            if "undigestible" in body:
                self.superfluous(body, path, "a value that is no digest")
        if len(self.found) == judged and "opaque" in (sort, body["sort"]):
            self.fail(R_EXPRESSION, path, "a derived name is never opaque")
        elif sort is not None and sort != body["sort"]:
            self.fail(
                R_EXPRESSION,
                path,
                f"{sort} where {body['sort']} is declared",
                follows=self.of_sorts(sort, body["sort"]),
            )
        if "undigestible" in body:
            # Whatever is wrong with a branch that has no case goes when the branch does.
            self.within = next(
                (
                    v
                    for v in self.found[judged:]
                    if v.branch is not None and v.branch.state == SUPERFLUOUS
                ),
                None,
            )
            self.site(
                body["undigestible"],
                env,
                facts,
                f"{path}.undigestible",
                index,
                after_read,
            )
            self.within = None
        return {**env, body["name"]: Variable(body["sort"])}

    def call(
        self, body: Mapping[str, Any], site: Site, path: str, kinds: Sequence[str]
    ) -> Mapping[str, Any] | None:
        """One call of a declared operation of *kinds* with exactly its parameters."""
        key = (body["port_ref"], body["operation"])
        operation = self.operations.get(key)
        if operation is None:
            self.fail(R_CALLED, path, f"{key[0]} declares no operation {key[1]!r}")
            return None
        self.called.add(key)
        if operation["class"] not in kinds:
            self.fail(R_CALL_CLASS, path, f"calls a {operation['class']} operation")
            return None
        self.supplied(
            body["arguments"],
            operation["parameters"],
            site,
            f"{path}.arguments",
            R_CALLED,
        )
        return operation

    def supplied(
        self,
        values: Mapping[str, Any],
        declared: Sequence[Mapping[str, Any]],
        site: Site,
        path: str,
        rule: str,
    ) -> None:
        by_name = {d["name"]: d for d in declared}
        for name in values:
            if name not in by_name:
                self.fail(rule, f"{path}.{name}", "not declared by the operation")
        for name, entry in by_name.items():
            if name in values:
                self.accepts(values[name], entry, site, f"{path}.{name}", rule)
            elif not entry["optional"]:
                self.fail(rule, path, f"{name} is not supplied")

    def mapped(
        self, body: Mapping[str, Any], operation: Mapping[str, Any], path: str
    ) -> list[tuple[Mapping[str, Any], Any]]:
        """(declared outcome, its mapping) for every outcome that is mapped."""
        mapping = body["outcome_map"]
        declared = {o["outcome"]: o for o in operation["outcomes"]}
        for name in mapping:
            if name not in declared:
                self.fail(R_MAPPED, f"{path}.{name}", "no such operation outcome")
        for name in declared:
            if name not in mapping:
                self.fail(R_MAPPED, path, f"outcome {name} is not mapped")
        return [(declared[n], mapping[n]) for n in declared if n in mapping]

    def read(
        self,
        body: Mapping[str, Any],
        env: dict[str, Variable],
        facts: Facts,
        path: str,
        index: int,
    ) -> dict[str, Variable]:
        here = Site({}, env, facts, path, index, True)
        operation = self.call(body, here, path, ("read",))
        if operation is None:
            self.lost[body["name"]] = (self.found[-1], None)
            return env
        bound = dict(env)
        continues = 0
        for outcome, target in self.mapped(body, operation, f"{path}.outcome_map"):
            where = f"{path}.outcome_map.{outcome['outcome']}"
            if target == CONTINUE:
                continues += 1
                if outcome["class"] != "returned":
                    self.fail(R_CONTINUE, where, f"{outcome['class']} continues")
                for entry in outcome["fields"]:
                    bound[f"{body['name']}.{entry['name']}"] = Variable(
                        entry["sort"], entry["optional"], entry["nullable"]
                    )
                continue
            if outcome["class"] == "unavailable" and isinstance(target, Mapping):
                reached = self.outcomes.get(str(target.get("outcome")))
                if set(target) == {"effect"} or (
                    reached is not None
                    and reached["class"] not in ("unavailable", "refusal")
                ):
                    self.fail(
                        R_CONSISTENCY,
                        where,
                        "an unavailable read selects neither unavailable nor refusal",
                    )
                    continue
            self.site(target, env, facts, where, index, True)
        if continues != 1:
            found = self.fail(
                R_CONTINUE, f"{path}.outcome_map", f"{continues} outcomes continue"
            )
            if not continues:
                fields = frozenset(
                    entry["name"]
                    for outcome in operation["outcomes"]
                    if outcome["class"] == "returned"
                    for entry in outcome["fields"]
                )
                self.lost[body["name"]] = (found, fields)
        return bound

    def site(
        self,
        target: Any,
        env: Mapping[str, Variable],
        facts: Facts,
        path: str,
        index: int,
        after_read: bool,
    ) -> None:
        if (
            not isinstance(target, Mapping)
            or len(target) != 1
            or not set(target) <= {"outcome", "effect"}
            or not isinstance(next(iter(target.values())), str)
        ):
            self.fail(R_STEP, path, "a target is not exactly one outcome or effect")
            return
        here = Site(target, env, facts, path, index, after_read)
        self.sites.append(here)
        ((kind, selected),) = target.items()
        judged = (kind, selected, id(env), facts)
        if judged in self.judged:
            return
        self.judged.add(judged)
        self.undefined = R_DEFINED
        try:
            self.selected(target, here)
        finally:
            self.undefined = R_NAMES

    def selected(self, target: Mapping[str, Any], here: Site) -> None:
        path = here.path
        if "effect" in target:
            effect = self.effects.get(target["effect"])
            if effect is None:
                self.fail(R_NAMES, path, f"no effect {target['effect']!r}")
                return
            self.selected_effects.add(target["effect"])
            self.effect_at(effect, here)
            return
        outcome = self.select(target["outcome"], here.env, here.facts, path)
        if (
            outcome is not None
            and outcome["class"] == "unknown"
            and not here.after_read
        ):
            self.fail(
                R_UNKNOWN, path, "a step reaches an unknown outcome before any read"
            )

    def select(
        self,
        name: Any,
        env: Mapping[str, Variable],
        facts: Facts,
        path: str,
        calling: Mapping[str, Any] | None = None,
    ) -> Mapping[str, Any] | None:
        """Select one document outcome here: every variable its result reads is defined here.

        *calling* is the effect whose outcome is mapped here.
        """
        outcome = self.outcomes.get(name) if isinstance(name, str) else None
        if outcome is None:
            effect = self.effects.get(name) if isinstance(name, str) else None
            detail = f"no outcome {name!r}"
            chained = None
            if effect is not None:
                detail += "; it is an effect, and no effect leads to another"
                if calling is not None and calling["boundary"] != effect["boundary"]:
                    # The step from a commit to an external call, or back, is what one document cannot hold.
                    chained = self.both_boundaries()
            self.fail(R_NAMES, path, detail, follows=chained)
            return None
        self.selected_outcomes.add(outcome["id"])
        where = f"{path} -> $.outcomes.{outcome['id']}.result"
        sort = self.value(
            outcome["result"], env, facts, where, absent=False, null=False
        )
        opaque = self.bare(outcome["result"]) and sort == "opaque"
        if outcome["class"] == "replay" and sort is not None and not opaque:
            self.fail(R_REPLAY, where, "a replay returns no opaque variable")
        if outcome["class"] != "replay" and opaque:
            self.fail(R_REPLAY, where, "only a replay returns an opaque variable")
        return outcome

    def effect_at(self, effect: Mapping[str, Any], here: Site) -> None:
        path = f"{here.path} -> $.effects.{effect['id']}"
        kinds = (BOUNDARY_CLASS[effect["boundary"]],)
        operation = self.call(effect, here, path, kinds)
        if operation is None:
            return
        self.effect_writes(effect, operation, here, path)
        reached: dict[str, set[str]] = {}
        unread: Violation | None = None
        for outcome, name in self.mapped(effect, operation, f"{path}.outcome_map"):
            env = dict(here.env)
            for entry in outcome["fields"]:
                env[f"effect.{entry['name']}"] = Variable(
                    entry["sort"], entry["optional"], entry["nullable"]
                )
            where = f"{path}.outcome_map.{outcome['outcome']}"
            selected = self.select(name, env, here.facts, where, effect)
            if selected is None:
                if outcome["class"] in ("committed", "performed"):
                    unread = unread or self.found[-1]
                continue
            reached.setdefault(outcome["class"], set()).add(selected["class"])
            if selected["class"] == "unknown" and any(
                v.startswith("effect.") for v in read_variables(selected["result"])
            ):
                self.fail(
                    R_DEFINED, where, "an unknown outcome reads a field of the effect"
                )
            if outcome["class"] == "unknown" and selected["class"] != "unknown":
                self.fail(R_UNKNOWN, where, f"unknown is mapped to {selected['class']}")
            if outcome["class"] != "unknown" and selected["class"] == "unknown":
                self.fail(
                    R_CONSISTENCY, where, f"{outcome['class']} is mapped to unknown"
                )
        self.effect_classes(reached, path, unread)

    def effect_classes(
        self, reached: Mapping[str, set[str]], path: str, unread: Violation | None
    ) -> None:
        """*unread*: a commit or call that took place leads nowhere, so a repeat has nothing to equal."""
        for name, allowed in (
            ("committed", {"success", "refusal"}),
            ("performed", {"success"}),
            ("not_committed", {"refusal", "unavailable"}),
            ("not_performed", {"refusal", "unavailable"}),
        ):
            for found in sorted(reached.get(name, set()) - allowed - {"unknown"}):
                self.fail(R_CONSISTENCY, path, f"{name} is mapped to {found}")
        applied = reached.get("committed", set()) | reached.get("performed", set())
        if len(applied) > 1:
            self.fail(R_CONSISTENCY, path, "committed outcomes map to several classes")
        for name in ("already_applied", "already_performed"):
            for found in sorted(
                reached.get(name, set()) - applied - {"replay", "unknown"}
            ):
                self.fail(
                    R_CONSISTENCY,
                    path,
                    f"{name} is mapped to {found}",
                    follows=unread,
                )

    def effect_writes(
        self,
        effect: Mapping[str, Any],
        operation: Mapping[str, Any],
        here: Site,
        path: str,
    ) -> None:
        declared = operation.get("writes") or []
        writes = effect.get("writes") or []
        if [w["record"] for w in writes] != [w["record"] for w in declared]:
            self.fail(
                R_WRITES, f"{path}.writes", "not exactly the declared records in order"
            )
            return
        for index, (write, entry) in enumerate(zip(writes, declared, strict=True)):
            self.supplied(
                write["fields"],
                entry["fields"],
                here,
                f"{path}.writes[{index}].fields",
                R_WRITES,
            )

    # Document-wide rules.

    def both_boundaries(self) -> Violation | None:
        """The one violation of :data:`R_ONE_BOUNDARY`, equal wherever it is built, or None."""
        named: dict[str, list[str]] = {}
        for effect in self.document["effects"]:
            named.setdefault(effect["boundary"], []).append(effect["id"])
        if len(named) < 2:
            return None
        stated = " and ".join(f"{b}: {', '.join(ids)}" for b, ids in named.items())
        return Violation(
            R_ONE_BOUNDARY, "$.effects", f"both boundaries are declared ({stated})"
        )

    def effects_rules(self) -> None:
        document = self.document
        effects = document["effects"]
        mixed = self.both_boundaries()
        if mixed is not None:
            self.found.append(mixed)
        for index, effect in enumerate(effects):
            path = f"$.effects[{index}]"
            named = {"prepared_by", "settled_by"} & set(effect)
            if named != (
                {"prepared_by", "settled_by"}
                if effect["boundary"] == "external"
                else set()
            ):
                self.fail(
                    R_EXTERNAL_NAMES,
                    path,
                    "exactly an external effect names prepared_by and settled_by",
                )
            if (
                effect["boundary"] == "external"
                and effect.get("settled_by") == document["operation"]["ref"]
            ):
                # A document with an external effect holds no commit, so it records nothing.
                self.fail(
                    R_SETTLED_ELSEWHERE,
                    f"{path}.settled_by",
                    "settled_by names this operation and not the one that records what happened",
                    follows=mixed,
                )
            if effect["boundary"] == "external" and "writes" in effect:
                self.fail(R_WRITES, path, "an external effect supplies writes")
            if effect["boundary"] == "external" and "prepared_by" in effect:
                self.prepared(effect, path)
        mode = document["idempotency"]["mode"]
        if (mode == "none") != (not effects):
            self.fail(
                R_IDEMPOTENCY, "$.idempotency", f"{mode} with {len(effects)} effects"
            )
        if mode == "gate_runtime" and document["operation"]["kind"] != INTERFACE_ACTION:
            self.fail(
                R_IDEMPOTENCY, "$.idempotency", "only an action has the Gate runtime"
            )
        if mode == "operation_identity":
            for index, effect in enumerate(effects):
                operation = self.operations.get(
                    (effect["port_ref"], effect["operation"])
                )
                if operation is not None and not _identity(operation):
                    self.fail(
                        R_OPERATION_IDENTITY,
                        f"$.effects[{index}]",
                        "the operation has no identity parameter",
                    )

    def prepared(self, effect: Mapping[str, Any], path: str) -> None:
        steps = self.document["steps"]
        name = effect["prepared_by"]
        reads = [
            i
            for i, s in enumerate(steps)
            if isinstance(s.get("read"), Mapping) and s["read"]["name"] == name
        ]
        for site in self.sites:
            if site.target.get("effect") != effect["id"]:
                continue
            before = [i for i in reads if i < site.index]
            guarded = before and any(
                variable.startswith(f"{name}.")
                for step in steps[before[0] + 1 : site.index]
                if isinstance(step.get("guard"), Mapping)
                for variable in read_variables(step["guard"]["require"])
            )
            if not guarded:
                self.fail(
                    R_PREPARED,
                    site.path,
                    f"no guard on a field of read {name!r} precedes the external call",
                )
        operation = self.operations.get((effect["port_ref"], effect["operation"]))
        identity = _identity(operation) if operation is not None else None
        if identity is None:
            return
        argument = effect["arguments"].get(identity)
        if not (
            self.bare(argument)
            and isinstance(argument["var"], str)
            and argument["var"].startswith(f"{name}.")
        ):
            self.fail(
                R_EXTERNAL_IDENTITY,
                f"{path}.arguments.{identity}",
                f"not a bare field of read {name!r}",
            )

    def outcome_rules(self) -> None:
        problem = "problem_contract_ref" in self.document["operation"]
        for index, outcome in enumerate(self.document["outcomes"]):
            path = f"$.outcomes[{index}]"
            if (outcome["class"] in REASONED_CLASSES) != ("reason_code" in outcome):
                self.fail(
                    R_REASON,
                    path,
                    f"{outcome['class']} and reason_code do not agree",
                )
            if outcome["contract"] == "problem" and not problem:
                self.fail(
                    R_CONSISTENCY, path, "the operation names no problem contract"
                )

    def usage(self) -> None:
        for port_ref, operation in self.operations:
            if (port_ref, operation) not in self.called:
                self.fail(R_USED, "$.ports", f"{port_ref} {operation} is never called")
        for name in self.effects:
            if name not in self.selected_effects:
                self.fail(R_USED, "$.effects", f"{name} is never selected")
        for name in self.outcomes:
            if name not in self.selected_outcomes:
                self.fail(R_USED, "$.outcomes", f"{name} is never selected")

    def run(self) -> list[Violation]:
        """Every violation. Names are presupposed by the program, and a sound program by usage."""
        self.declarations()
        if any(v.rule == R_NAMES for v in self.found):
            self.not_judged = "steps, effects, outcomes and usage: they presuppose names that are declared once"
            return self.found
        self.program()
        self.effects_rules()
        self.outcome_rules()
        if not self.found:
            self.usage()
        else:
            self.not_judged = (
                f"{R_USED}: it presupposes a document without another violation"
            )
            self.unused_without_the_branch()
        return self.found

    def unused_without_the_branch(self) -> None:
        """Say of each superfluous branch whether its outcome is selected anywhere but in such branches."""
        going = {
            v.path
            for v in self.found
            if v.branch is not None and v.branch.state == SUPERFLUOUS
        }
        if not going:
            return
        kept: set[Any] = set()
        for site in self.sites:
            if site.path in going:
                continue
            kept.add(site.target.get("outcome"))
            effect = self.effects.get(str(site.target.get("effect")))
            kept.update(_texts(effect["outcome_map"].values()) if effect else ())
        changed: dict[Violation, Violation] = {}
        for index, found in enumerate(self.found):
            branch, follows = found.branch, found.follows
            if branch is not None and branch.target in self.outcomes:
                if branch.target not in kept:
                    changed[found] = replace(
                        found,
                        detail=f"{found.detail}, and outcome {branch.target}, which nothing else selects",
                        branch=replace(branch, unused_without=True),
                    )
            elif follows in changed:
                changed[found] = replace(found, follows=changed[follows])
            self.found[index] = changed.get(found, found)


class DocumentTypes:
    """The sorts of a sound behavior contract, for a reader of its outcomes (docs/adr/0031)."""

    def __init__(self, document: Mapping[str, Any]) -> None:
        self._checker = _Checker(document)
        if self._checker.run():
            raise StructuralValidationFailed(
                "a behavior contract that breaks its own rules has no sorts to read",
                diagnostics={"contract": (document.get("contract") or {}).get("ref")},
            )

    @staticmethod
    def is_integer(value: int) -> bool:
        return abs(value) < INTEGER_BOUND

    @property
    def outcomes(self) -> Mapping[str, Mapping[str, Any]]:
        return self._checker.outcomes

    @property
    def enums(self) -> Mapping[str, Sequence[str]]:
        return self._checker.enums

    def sites_of(self, outcome: str) -> list[Site]:
        """Every place a step, the finish or the invalid input selects *outcome*; not through an effect."""
        return [s for s in self._checker.sites if s.target.get("outcome") == outcome]

    def of(self, node: Mapping[str, Any], site: Site) -> tuple[str | None, bool, bool]:
        """(sort, may be absent, may be null) of one value of a result as *site* selects it."""
        if set(node) == {"var"}:
            variable = site.env[node["var"]]
            missing = self._checker.missing(node["var"], variable, site.facts)
            states = {state for _, state in missing}
            return variable.sort, "absent" in states, "null" in states
        typed = self._checker.expression(node, site.env, site.facts, site.path)
        return typed.sort, False, False


def _identity(operation: Mapping[str, Any]) -> str | None:
    return next(
        (p["name"] for p in operation["parameters"] if p["role"] == "identity"), None
    )


def read_variables(node: Any) -> Iterator[str]:
    """Every variable an expression or value reads, in written order."""
    pending = [node]
    while pending:
        item = pending.pop()
        if isinstance(item, Mapping):
            if isinstance(item.get("var"), str) and set(item) <= {"var", "op"}:
                yield item["var"]
            else:
                pending.extend(v for v in item.values())
        elif isinstance(item, list):
            pending.extend(item)


def _white_space_named(document: Any) -> Any:
    """*document* with each enum value and path segment of white space alone as another text.

    Only for the frozen schema interpreter, which takes white space for no text. The contract admits
    it at these two places (``enforcement.structural``, ``names.free_text``) and only there.
    """

    def stated(entries: Any, field: str) -> Any:
        if not isinstance(entries, list):
            return entries
        return [
            {
                **entry,
                field: [
                    "white space"
                    if isinstance(text, str) and text and not text.strip()
                    else text
                    for text in entry[field]
                ],
            }
            if isinstance(entry, Mapping) and isinstance(entry.get(field), list)
            else entry
            for entry in entries
        ]

    if not isinstance(document, Mapping):
        return document
    changed = {
        key: stated(document[key], field)
        for key, field in (("enums", "values"), ("inputs", "path"))
        if key in document
    }
    return {**document, **changed}


def _shape_details(document: Any, schema: Mapping[str, Any]) -> list[Violation]:
    found = [
        Violation(SHAPE, "$", d)
        for d in schema_violations(_white_space_named(document), schema)
    ]
    found.extend(_closed(document, schema, "$"))
    if found:
        return found
    # What the interpreter's symbolic types leave open: a free text is a non-empty string.
    for index, entry in enumerate(document["inputs"]):
        for position, segment in enumerate(entry["path"]):
            if not segment:
                found.append(
                    Violation(SHAPE, f"$.inputs[{index}].path[{position}]", "empty")
                )
    return found


def _is_unicode(document: Any) -> bool:
    """Whether no key and no value holds a lone surrogate, which is no text and has no digest. Iterative."""
    pending = [document]
    while pending:
        node = pending.pop()
        if isinstance(node, Mapping):
            pending.extend(node.keys())
            pending.extend(node.values())
        elif isinstance(node, list):
            pending.extend(node)
        elif isinstance(node, str) and not is_text(node):
            return False
    return True


def _within_limits(document: Any) -> bool:
    """Whether a parsed document keeps the limits the loader applies to a text. Iterative."""
    count = 1
    pending = [(document, 1)]
    while pending:
        node, depth = pending.pop()
        if isinstance(node, (Mapping, list)):
            count += len(node)
            if depth > MAX_DEPTH or count > MAX_NODES:
                return False
            children = node.values() if isinstance(node, Mapping) else node
            pending.extend((child, depth + 1) for child in children)
    return True


@own_stack
def behavior_contract_digest(document: Mapping[str, Any]) -> str:
    """The semantic digest of a resolved document, whatever its nesting."""
    return digest(document)


@own_stack
def behavior_contract_violations(
    document: Mapping[str, Any], schema: Mapping[str, Any]
) -> list[Violation]:
    """Every rule of ``l9.schema/behavior-contract@1`` *document* breaks, in a stable order."""
    return list(_judged(document, schema).violations)


@own_stack
def judge_behavior_contract(
    document: Mapping[str, Any], schema: Mapping[str, Any]
) -> Judgement:
    """:func:`behavior_contract_violations`, with what those violations keep from being judged."""
    return _judged(document, schema)


def _judged(document: Mapping[str, Any], schema: Mapping[str, Any]) -> Judgement:
    """The judgement of both functions above.

    A shape violation stops the evaluation, because the semantic rules presuppose the shape. Neither
    ``contract.status`` nor ``unresolved`` is judged here: a candidate or incomplete document is well
    formed and only :func:`resolve_behavior_contracts` decides that it supports nothing.
    """
    declared = set(schema.get("semantic_rules") or ())
    if schema.get("artifact_id") != BEHAVIOR_CONTRACT_SCHEMA_ARTIFACT:
        raise InvalidSpec(
            "not the behavior-contract schema",
            diagnostics={"artifact_id": schema.get("artifact_id")},
        )
    unknown = [
        Violation(rule, "$", "the rule is not implemented by this compiler")
        for rule in sorted(declared - IMPLEMENTED_RULES)
    ]
    if unknown:
        return Judgement(tuple(unknown), "the document: the schema states other rules")
    presupposed = "every semantic rule: they presuppose the shape"
    if not _within_limits(document):
        detail = f"more than {MAX_NODES} nodes or {MAX_DEPTH} levels"
        return Judgement((Violation(R_LIMITS, "$", detail),), presupposed)
    if not _is_unicode(document):
        detail = "a text holds a lone surrogate"
        return Judgement((Violation(SHAPE, "$", detail),), presupposed)
    shape = _shape_details(document, schema)
    if shape:
        return Judgement(tuple(shape), presupposed)
    checker = _Checker(document)
    return Judgement(tuple(dict.fromkeys(checker.run())), checker.not_judged)


def require_behavior_contract(
    document: Mapping[str, Any], schema: Mapping[str, Any], *, source: str
) -> None:
    """Refuse a document that breaks any rule; the diagnostics name every rule id.

    ``rule`` is the first one to correct: never one that only follows from another.
    """
    judgement = judge_behavior_contract(document, schema)
    if judgement.violations:
        raise StructuralValidationFailed(
            "behavior contract violates its canonical contract",
            diagnostics={
                "source": source,
                "rule": judgement.violations[0].cause.rule,
                "violations": [v.record() for v in judgement.violations],
                "not_judged": judgement.not_judged,
            },
        )


_PATH_STEP = re.compile(r"\[(\d+)\]|\.([^.\[\]]+)")


@own_stack
def source_lines(raw: bytes, paths: Iterable[str]) -> dict[str, int]:
    """path -> the line of *raw* it stands on, counted from 1, for a document that was read.

    ``a -> b`` is found at ``b``, and an entry of a list by its position or its ``id``. Where a part of a path
    is not in the text (a branch that is missing), the line is that of the nearest part that is.
    """
    root = yaml.compose(raw.decode("utf-8"), Loader=yaml.SafeLoader)
    return {path: _line(root, path.rpartition("-> ")[2]) for path in paths}


def _line(root: Any, path: str) -> int:
    node, line = root, root.start_mark.line
    for index, name in _PATH_STEP.findall(path):
        # (where it stands, what it is): a member of a mapping stands where its key does.
        entries: list[tuple[Any, Any]] = []
        if isinstance(node, SequenceNode):
            entries = [
                (entry, entry)
                for position, entry in enumerate(node.value)
                if (str(position) == index if index else _member(entry, "id") == name)
            ]
        elif isinstance(node, MappingNode) and name:
            entries = [(k, v) for k, v in node.value if k.value == name]
        if not entries:
            break
        at, node = entries[0]
        line = at.start_mark.line
    return line + 1


def _member(node: Any, name: str) -> Any:
    """The text of one member of a mapping node, or None."""
    pairs = node.value if isinstance(node, MappingNode) else ()
    return next((v.value for k, v in pairs if k.value == name), None)


# ─────────────────────────────────────────────────────────────────────────────
# content_admission: which documents of a topology support generable
# ─────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class BehaviorRefusal:
    """Why one operation's behavior contract does not support generable.

    ``reason`` is the whole of it in one text. For a document that breaks rules, ``source`` is the document,
    ``violations`` each :meth:`Violation.record` with its line, and ``not_judged`` what they left unjudged.
    """

    result: str
    reason: str
    source: str | None = None
    violations: tuple[Mapping[str, Any], ...] = ()
    not_judged: str | None = None

    def record(self) -> dict[str, Any]:
        """The form a report carries; what is not known is left out."""
        out: dict[str, Any] = {"result": self.result, "reason": self.reason}
        if self.source is not None:
            out["source"] = self.source
        if self.violations:
            out["violations"] = [dict(v) for v in self.violations]
        if self.not_judged is not None:
            out["not_judged"] = self.not_judged
        return out


def _broken(
    source: str, raw: bytes, violations: Sequence[Mapping[str, Any]], not_judged: Any
) -> BehaviorRefusal:
    """The refusal of a document that breaks rules: what to correct first, then what only follows."""
    lines = source_lines(raw, {v["path"] for v in violations})
    causes = [v for v in violations if "follows_from" not in v]
    following = [v for v in violations if "follows_from" in v]
    reason = "; ".join(f"{v['rule']}: {v['detail']} (at {v['path']})" for v in causes)
    if following:
        rules = ", ".join(dict.fromkeys(v["rule"] for v in following))
        reason += f"; and {len(following)} that only follow from these: {rules}"
    return BehaviorRefusal(
        "unresolved",
        f"behavior contract is refused: {reason}",
        source=source,
        violations=tuple(
            {**v, "line": lines[v["path"]]} for v in (*causes, *following)
        ),
        not_judged=not_judged,
    )


@dataclass(frozen=True)
class BehaviorResolution:
    """``contracts``: ref -> document, for each document that supports generable. ``refused``: the rest."""

    contracts: Mapping[str, Any] = field(default_factory=dict)
    refused: Mapping[str, BehaviorRefusal] = field(default_factory=dict)


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _entries(topology: Mapping[str, Any], key: str) -> list[Mapping[str, Any]]:
    value = _mapping(topology.get("interfaces")).get(key)
    return (
        [e for e in value if isinstance(e, Mapping)] if isinstance(value, list) else []
    )


def _texts(values: Iterable[Any]) -> set[str]:
    """The texts among *values*. A list or mapping where a text belongs names nothing."""
    return {value for value in values if isinstance(value, str)}


def _operations(topology: Mapping[str, Any]) -> list[tuple[str, Mapping[str, Any]]]:
    return [(INTERFACE_ACTION, e) for e in _entries(topology, "actions")] + [
        (PUBLIC_SURFACE, e) for e in _entries(topology, "public_programmatic_surfaces")
    ]


def declared_behavior_documents(topology: Mapping[str, Any]) -> dict[str, str]:
    """``contracts.behavior`` as ref -> raw digest; a malformed or incoherent list is refused.

    product_topology.schema.yaml: each ref is stated once, and each is the ``behavior_contract_ref`` of
    an interface entry.
    """
    declared = _mapping(topology.get("contracts")).get("behavior")
    if declared is None:
        return {}
    problems: list[str] = []
    out: dict[str, str] = {}
    if not isinstance(declared, list):
        problems.append("contracts.behavior is not a list")
        declared = []
    named = _texts(e.get("behavior_contract_ref") for _, e in _operations(topology))
    for index, entry in enumerate(declared):
        where = f"contracts.behavior[{index}]"
        if (
            not isinstance(entry, Mapping)
            or set(entry) != {"ref", "digest"}
            or not isinstance(entry["ref"], str)
            or not entry["ref"].strip()
            or not isinstance(entry["digest"], str)
        ):
            problems.append(f"{where} is not exactly {{ref, digest}}")
            continue
        if entry["ref"] in out:
            problems.append(f"{where} repeats {entry['ref']}")
        if entry["ref"] not in named:
            problems.append(f"{where} is the behavior of no interface entry")
        out[entry["ref"]] = entry["digest"]
    if problems:
        raise InvalidSpec(
            "ProductTopology contracts.behavior is malformed",
            diagnostics={"problems": problems},
        )
    return out


def _agreement(
    document: Mapping[str, Any],
    *,
    ref: str,
    kind: str,
    entry: Mapping[str, Any],
    topology: Mapping[str, Any],
) -> list[str]:
    """behavior_contract.schema.yaml content_admission.agreement, one sentence per disagreement."""
    contract, operation = document["contract"], document["operation"]
    problems: list[str] = []

    def equal(field_name: str, found: Any, expected: Any, source: str) -> None:
        if found != expected:
            problems.append(f"{field_name} {found!r} is not {source} {expected!r}")

    equal("contract.ref", contract["ref"], ref, "the entry's behavior_contract_ref")
    equal(
        "contract.owner",
        contract["owner"],
        _mapping(topology.get("identity")).get("semantic_owner"),
        "identity.semantic_owner",
    )
    equal("operation.ref", operation["ref"], entry.get("id"), "the entry's id")
    equal("operation.kind", operation["kind"], kind, "the entry's kind")
    result_key = "result_contract_ref" if kind == INTERFACE_ACTION else "contract_ref"
    equal(
        "operation.request_contract_ref",
        operation["request_contract_ref"],
        entry.get("contract_ref"),
        "the entry's contract_ref",
    )
    equal(
        "operation.result_contract_ref",
        operation["result_contract_ref"],
        entry.get(result_key),
        f"the entry's {result_key}",
    )
    outbound = _mapping(topology.get("ports")).get("outbound")
    ports = _texts(
        p.get("port_ref")
        for p in (outbound if isinstance(outbound, list) else [])
        if isinstance(p, Mapping)
    )
    for port in document["ports"]:
        if port["port_ref"] not in ports:
            problems.append(f"port_ref {port['port_ref']!r} is no outbound port")
    ids = _texts(e.get("id") for _, e in _operations(topology))
    for effect in document["effects"]:
        for key in ("reconciled_by", "settled_by"):
            if key in effect and effect[key] not in ids:
                problems.append(f"{key} {effect[key]!r} is no operation of the product")
    if kind == INTERFACE_ACTION and document["effects"]:
        consequential = _mapping(topology.get("effects")).get(
            "consequential_operations"
        )
        if entry.get("id") not in (
            consequential if isinstance(consequential, list) else []
        ):
            problems.append(
                f"{entry.get('id')!r} declares an effect and is no consequential operation"
            )
    return problems


def content_supports_generable(document: Mapping[str, Any]) -> bool:
    """:data:`R_SUPPORTS`: the owner states the document as authoritative and complete."""
    return (
        document["contract"]["status"] == "authoritative" and not document["unresolved"]
    )


def _supports(
    ref: str,
    raw_digest: str,
    *,
    kind: str,
    entry: Mapping[str, Any],
    topology: Mapping[str, Any],
    repository: Mapping[str, Any],
    repo_root: Path,
    schema: Mapping[str, Any],
) -> Mapping[str, Any] | BehaviorRefusal:
    try:
        source = resolve_declared_source(
            repository, repo_root, ref, expected_digest=raw_digest, basis="raw_bytes"
        )
        document = load_behavior_document(source.content, source=source.path)
        require_behavior_contract(document, schema, source=source.path)
    except SemanticCompilerError as exc:
        diagnostics = exc.diagnostics
        if diagnostics.get("violations"):
            return _broken(
                source.path,
                source.content,
                diagnostics["violations"],
                diagnostics.get("not_judged"),
            )
        rule = diagnostics.get("rule") or diagnostics.get("refusal")
        first = diagnostics.get("detail") or str(exc)
        return BehaviorRefusal(
            "unresolved",
            f"behavior contract is refused: {rule}: {first}",
            source=diagnostics.get("source"),
        )
    problems = _agreement(document, ref=ref, kind=kind, entry=entry, topology=topology)
    if problems:
        return BehaviorRefusal(
            "incompatible",
            "behavior contract disagrees with the topology: " + "; ".join(problems),
        )
    if not content_supports_generable(document):
        return BehaviorRefusal(
            "unresolved",
            f"behavior contract status is {document['contract']['status']} and it leaves "
            f"{len(document['unresolved'])} obligations unresolved: {R_SUPPORTS}",
        )
    return document


def resolve_behavior_contracts(
    *,
    topology: Mapping[str, Any],
    repository: Mapping[str, Any],
    repo_root: Path,
    schema: Mapping[str, Any],
) -> BehaviorResolution:
    """Every behavior contract the topology's interface entries name, judged by ``content_admission``."""
    declared = declared_behavior_documents(topology)
    contracts: dict[str, Any] = {}
    refused: dict[str, BehaviorRefusal] = {}
    named: dict[str, list[tuple[str, Mapping[str, Any]]]] = {}
    for kind, entry in _operations(topology):
        ref = entry.get("behavior_contract_ref")
        if isinstance(ref, str):
            named.setdefault(ref, []).append((kind, entry))
    for ref, entries in named.items():
        if ref not in declared:
            refused[ref] = BehaviorRefusal(
                "unresolved", "contracts.behavior does not name the behavior contract"
            )
            continue
        if len(entries) != 1:
            refused[ref] = BehaviorRefusal(
                "ambiguous", "several interface entries name one behavior contract"
            )
            continue
        kind, entry = entries[0]
        found = _supports(
            ref,
            declared[ref],
            kind=kind,
            entry=entry,
            topology=topology,
            repository=repository,
            repo_root=repo_root,
            schema=schema,
        )
        if isinstance(found, BehaviorRefusal):
            refused[ref] = found
        else:
            contracts[ref] = found
    return BehaviorResolution(contracts, refused)


__all__ = [
    "BEHAVIOR_CONTRACT_PENDING_ADMISSION",
    "BEHAVIOR_CONTRACT_PENDING_ADMISSION_GATE",
    "BEHAVIOR_CONTRACT_SCHEMA",
    "BEHAVIOR_CONTRACT_SCHEMA_ARTIFACT",
    "BehaviorRefusal",
    "BehaviorResolution",
    "FailureBranch",
    "IMPLEMENTED_RULES",
    "Judgement",
    "Violation",
    "behavior_contract_violations",
    "content_supports_generable",
    "declared_behavior_documents",
    "judge_behavior_contract",
    "load_behavior_document",
    "require_behavior_contract",
    "resolve_behavior_contracts",
    "source_lines",
]
