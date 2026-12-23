"""The ``l9.law-ir/v1`` document check: what ``l9.schema/law-ir@1`` decides from the document alone.

A port of the Foundation reference validator (``Quantum-L9/.github`` ``scripts/law_ir.py`` at
218057b0, blob 7d1e3389). Every rule, rule name and location is the reference's, so a document the
reference refuses is refused here under the same rules; ``tests/test_law_ir_document.py`` proves that
over the Foundation's own falsifying cases and generated mutants, against the reference script.

Three things differ. Two only in how a refusal is reached:

- the shape interpreter is the compiler's own ``passes.validate.schema_violations``;
- the reference raises on a value that is not JSON (a YAML date, a non-string key, a lone
  surrogate), on an integer too long to write in decimal, and on an operator whose ``args`` is a number or ``true``. Here the first is a
  ``structural`` violation and the second a typing one.

One is a refusal the reference does not make: its patterns end in ``$``, which also matches before
a final line feed, so it accepts an id, revision or digest with one. The schema asks for a full
revision and a semantic digest; here every pattern matches the whole string.

This module decides no query and imports no solver. A rejected document is INVALID and is never
encoded (``law_ir.schema.yaml#result_mapping``).
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Mapping
from typing import Any, TypeGuard

from ..passes.validate import schema_violations
from .canonical import digest

LAW_IR = "l9.law-ir/v1"
LAW_IR_SCHEMA = "law_ir.schema.yaml"
LAW_IR_SCHEMA_ID = "l9.schema/law-ir@1"

# (rule, location, message); ``rule`` is the exact ``semantic_rules`` string or STRUCTURAL.
Violation = tuple[str, str, str]

STRUCTURAL = "structural"
R_DIGEST = "law_ir_digest_is_the_semantic_digest_of_the_normalized_document_without_law_ir_digest"
R_SOURCE = "law_source_names_owner_artifact_locator_full_revision_and_semantic_digest"
R_NAMES = "sort_variable_invariant_transition_branch_query_obligation_and_unresolved_ids_are_unique_within_their_scope"
R_SORT = "every_variable_names_a_builtin_or_declared_sort_and_every_enum_sort_declares_at_least_one_unique_value"
R_BOUNDS = "every_int_variable_declares_integer_bounds_min_le_max_and_no_bool_or_enum_variable_declares_bounds"
R_NODE = "every_expression_node_is_exactly_one_of_const_sym_var_or_op"
R_UNDECL = "every_var_node_names_a_declared_variable"
R_SYM = "every_sym_node_names_a_declared_enum_sort_and_one_of_its_values"
R_FRAGMENT = "every_operator_is_a_qf_lia_operator_and_anything_outside_the_fragment_is_listed_in_unresolved_never_encoded"
R_TYPE = "every_operator_receives_operands_of_its_declared_sorts_and_arity"
R_LINEAR = "scale_takes_an_integer_literal_coefficient_so_every_term_is_linear"
R_CONTEXT = "state_variables_carry_at_pre_or_post_only_in_step_contexts_and_input_and_observation_variables_never_carry_at"
R_READS = "guards_updates_and_observation_values_read_only_pre_state_and_input_and_invariants_read_only_their_declared_context"
R_BOOL = "initial_invariants_and_guards_are_boolean"
R_TRANS = "every_branch_and_otherwise_assigns_every_state_variable_exactly_once_by_update_or_frame_and_updates_target_only_state_variables"
R_OBS = "every_branch_and_otherwise_observes_every_observation_variable_exactly_once_with_orders_1_to_n"
R_VACUOUS = "no_initial_invariant_or_guard_normalizes_to_a_constant_and_no_branch_guard_repeats_an_earlier_guard_of_its_transition"
R_QUERY = "every_query_names_a_declared_kind_existing_subjects_and_its_kind_specific_parameters_and_carries_no_sat_or_unsat_meaning_of_its_own"
R_BOUNDED_K = "bounded_reachability_declares_an_explicit_integer_k_of_at_least_1"
R_REFINE = "refinement_names_distinct_concrete_and_abstract_transitions"
R_OBLIG = "every_law_obligation_is_realized_by_existing_model_elements_or_names_an_unresolved_entry"
R_UNRES = "every_unresolved_entry_names_a_declared_reason_and_a_declared_obligation_or_a_source_locator"
R_PROV = "provenance_names_the_ir_transition_from_the_catalog_and_its_operations"
R_KEYS = "every_mapping_carries_only_the_fields_this_schema_declares_for_it"
R_ESCAPE = "a_law_ir_with_an_int_state_update_that_can_leave_its_bounds_records_an_unbounded_domain_unresolved_entry"
R_DEPTH = "the_document_nests_at_most_max_depth_levels"
R_SIZE = "the_document_holds_at_most_max_nodes_nodes"

MAX_DEPTH = 256
MAX_NODES = 50_000
# CPython's default limit for writing an integer in decimal, which JSON and the solver both need.
MAX_INT_DIGITS = 4300
# Never a semantic digest, so the digest rule cannot hold for such a document.
DEPTH_UNAVAILABLE = "unavailable:document_exceeds_max_depth"
SIZE_UNAVAILABLE = "unavailable:document_exceeds_max_nodes"

BUILTIN_SORTS = frozenset({"bool", "int"})
# operator -> (operand rule, result sort). "+" takes two or more operands of the sort.
OPERATORS: dict[str, tuple[Any, str]] = {
    "and": ("bool+", "bool"),
    "or": ("bool+", "bool"),
    "not": (["bool"], "bool"),
    "implies": (["bool", "bool"], "bool"),
    "iff": (["bool", "bool"], "bool"),
    "eq": ("same2", "bool"),
    "ne": ("same2", "bool"),
    "lt": (["int", "int"], "bool"),
    "le": (["int", "int"], "bool"),
    "gt": (["int", "int"], "bool"),
    "ge": (["int", "int"], "bool"),
    "add": ("int+", "int"),
    "sub": (["int", "int"], "int"),
    "neg": (["int"], "int"),
    "scale": (["int"], "int"),
    "ite": ("ite", "ite"),
}
COMMUTATIVE = frozenset({"and", "or", "add", "eq", "ne", "iff"})

CONSISTENCY = "consistency"
INITIAL_CONSISTENCY = "initial_consistency"
INITIAL_INVARIANT = "initial_invariant"
INDUCTIVE_PRESERVATION = "inductive_preservation"
BOUNDED_REACHABILITY = "bounded_reachability"
REFINEMENT = "refinement"
# query kind -> the parameters an instance of it may carry (#query_kinds)
QUERY_PARAMETERS: dict[str, frozenset[str]] = {
    CONSISTENCY: frozenset({"transition", "assume"}),
    INITIAL_CONSISTENCY: frozenset(),
    INITIAL_INVARIANT: frozenset({"invariants"}),
    INDUCTIVE_PRESERVATION: frozenset({"transition", "invariants", "assume"}),
    BOUNDED_REACHABILITY: frozenset({"transition", "invariants", "k"}),
    REFINEMENT: frozenset({"concrete", "abstract", "assume"}),
}
# Kinds whose UNSAT can establish an obligation, and kinds that only witness a non-empty model.
PROVING_KINDS = frozenset({INITIAL_INVARIANT, INDUCTIVE_PRESERVATION, REFINEMENT})
WITNESS_KINDS = frozenset({CONSISTENCY, INITIAL_CONSISTENCY})

NODE_KEYS = {
    "const": {"const"},
    "sym": {"sym", "sort"},
    "var": {"var", "at"},
    "op": {"op", "args"},
}
UNBOUNDED_DOMAIN = "unbounded_domain"
UNRESOLVED_REASONS = frozenset(
    {
        "outside_fragment",
        UNBOUNDED_DOMAIN,
        "external_time_authority",
        "identity_semantics",
        "other_owner_law",
        "not_modelled_in_this_revision",
    }
)
# Used with fullmatch only: ``$`` would also match before a final line feed.
_ID = re.compile(r"[a-z][a-z0-9_.]*")
_REVISION = re.compile(r"[0-9a-f]{40}")
_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
_IR_TRANSITION = {"from": "l9.contract-ir/v1", "to": LAW_IR}
_OPERATIONS = ["derivation", "formalization"]


# --- normal form and digest ------------------------------------------------------------------


def _canon(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def normalize_expression(node: Any) -> Any:
    if not isinstance(node, dict) or not isinstance(node.get("op"), str):
        return node
    operands = node.get("args") or []
    if not isinstance(operands, (list, dict, str)):
        return node  # not iterable; the operand check refuses it
    out = dict(node)
    args = [normalize_expression(a) for a in operands]
    if node["op"] in ("and", "or"):
        flat: list[Any] = []
        for arg in args:
            if (
                isinstance(arg, dict)
                and arg.get("op") == node["op"]
                and isinstance(arg.get("args"), list)
            ):
                flat.extend(arg["args"])
            else:
                flat.append(arg)
        args = flat
    if node["op"] in COMMUTATIVE:
        args = sorted(args, key=_canon)
    out["args"] = args
    return out


def _normalize_branch(branch: dict) -> dict:
    out = dict(branch)
    if "guard" in out:
        out["guard"] = normalize_expression(out["guard"])
    for key in ("updates", "observations"):
        entries = out.get(key)
        if isinstance(entries, list):
            out[key] = sorted(
                (
                    {**e, "value": normalize_expression(e.get("value"))}
                    if isinstance(e, dict)
                    else e
                    for e in entries
                ),
                key=_canon,
            )
    if isinstance(out.get("frame"), list):
        out["frame"] = sorted(out["frame"], key=_canon)
    return out


def normalize(document: Mapping[str, Any]) -> dict[str, Any]:
    """The schema's normal form without ``law_ir_digest``; branch order is semantic and is kept."""
    doc = json.loads(json.dumps(document))
    doc.pop("law_ir_digest", None)
    for key in ("sorts", "variables", "invariants", "queries", "unresolved"):
        if isinstance(doc.get(key), list):
            doc[key] = sorted(
                doc[key],
                key=lambda e: (
                    str(e.get("id", e.get("name", ""))) if isinstance(e, dict) else ""
                ),
            )
    if isinstance(doc.get("initial"), dict):
        doc["initial"] = normalize_expression(doc["initial"])
    for invariant in doc.get("invariants") or []:
        if isinstance(invariant, dict):
            invariant["expr"] = normalize_expression(invariant.get("expr"))
    for transition in doc.get("transitions") or []:
        if not isinstance(transition, dict):
            continue
        transition["branches"] = [
            _normalize_branch(b)
            for b in transition.get("branches") or []
            if isinstance(b, dict)
        ]
        if isinstance(transition.get("otherwise"), dict):
            transition["otherwise"] = _normalize_branch(transition["otherwise"])
    if isinstance(doc.get("transitions"), list):
        doc["transitions"] = sorted(
            doc["transitions"],
            key=lambda t: str(t.get("id", "")) if isinstance(t, dict) else "",
        )
    return doc


def _depth(value: Any) -> int:
    """Nesting depth without recursion; stops past MAX_DEPTH or after MAX_NODES visits."""
    deepest, stack, visits = 0, [(value, 0)], 0
    while stack:
        visits += 1
        if visits > MAX_NODES:
            return deepest
        node, depth = stack.pop()
        if isinstance(node, dict):
            children = list(node.values())
        elif isinstance(node, list):
            children = node
        else:
            continue
        deepest = max(deepest, depth + 1)
        if deepest > MAX_DEPTH:
            return deepest
        stack.extend((child, depth + 1) for child in children)
    return deepest


def node_count(value: Any) -> int:
    """Mapping, list and scalar nodes, an alias counted at each use; stops past MAX_NODES."""
    count, stack = 0, [value]
    while stack:
        node = stack.pop()
        count += 1
        if count > MAX_NODES:
            return count
        if isinstance(node, dict):
            stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
    return count


def writable_digits() -> int:
    """The most decimal digits an integer may have: the interpreter refuses to write a longer one."""
    return min(MAX_INT_DIGITS, sys.get_int_max_str_digits() or MAX_INT_DIGITS)


def _not_json(value: Any) -> str | None:
    """Where and why the (size-bounded) document is not a JSON value with a digest, or None."""
    too_long = 10 ** writable_digits()
    stack: list[tuple[Any, Any]] = [(value, None)]  # node, (parent path, step)
    problem = None
    while stack and problem is None:
        node, path = stack.pop()
        if isinstance(node, dict):
            if not all(isinstance(key, str) for key in node):
                problem = "a mapping has a key that is not a string"
            elif not all(_encodable(key) for key in node):
                problem = "a mapping has a key that is not encodable as UTF-8"
            else:
                stack.extend((v, (path, f".{k}")) for k, v in node.items())
        elif isinstance(node, list):
            stack.extend((v, (path, f"[{i}]")) for i, v in enumerate(node))
        elif isinstance(node, str):
            if not _encodable(node):
                problem = "a string is not encodable as UTF-8"
        elif isinstance(node, int):
            if abs(node) >= too_long:
                problem = f"an integer has more than {writable_digits()} digits"
        elif node is not None and not isinstance(node, float):
            problem = f"a value of type {type(node).__name__} is not a JSON value"
    if problem is None:
        return None
    steps = []
    while path is not None:
        path, step = path
        steps.append(step)
    return f"${''.join(reversed(steps))}: {problem}"


def _encodable(text: str) -> bool:
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def is_semantic_digest(value: Any) -> bool:
    return isinstance(value, str) and _DIGEST.fullmatch(value) is not None


def undigestible(value: Any) -> str | None:
    """Why *value* has no semantic digest here, or None: a bounded check that never raises."""
    if _depth(value) > MAX_DEPTH:
        return f"it nests deeper than {MAX_DEPTH} levels"
    if node_count(value) > MAX_NODES:
        return f"it holds more than {MAX_NODES} nodes"
    return _not_json(value)


def law_ir_digest(document: Mapping[str, Any]) -> str:
    """The digest of the normal form; *document* has the shape the schema declares."""
    if _depth(document) > MAX_DEPTH:
        return DEPTH_UNAVAILABLE
    if node_count(document) > MAX_NODES:
        return SIZE_UNAVAILABLE
    return digest(normalize(document))


# --- expressions -----------------------------------------------------------------------------


class _Context:
    """What an expression may read, and whether its state reads carry ``at``."""

    def __init__(
        self, name: str, *, step: bool, post: bool, inputs: bool, obs: bool
    ) -> None:
        self.name = name
        self.step = step
        self.post = post
        self.inputs = inputs
        self.obs = obs


_GUARD = _Context("guard", step=True, post=False, inputs=True, obs=False)
_UPDATE = _Context("update", step=True, post=False, inputs=True, obs=False)
_OBSERVATION = _Context("observation", step=True, post=False, inputs=True, obs=False)
_INITIAL = _Context("initial", step=False, post=False, inputs=False, obs=False)


def _fold(node: Any) -> Any:
    """The constant a node folds to, or None when it does not."""
    if not isinstance(node, dict):
        return None
    if "const" in node:
        return node["const"]
    if "op" not in node:
        return None
    values = [_fold(a) for a in node.get("args") or []]
    op = node["op"]
    if op == "and":
        if any(v is False for v in values):
            return False
        return True if all(v is True for v in values) else None
    if op == "or":
        if any(v is True for v in values):
            return True
        return False if all(v is False for v in values) else None
    if any(v is None for v in values):
        if (
            op in ("eq", "ne")
            and len(values) == 2
            and _canon(node["args"][0]) == _canon(node["args"][1])
        ):
            return op == "eq"
        return None
    try:
        if op == "not":
            return not values[0]
        if op == "implies":
            return (not values[0]) or values[1]
        if op in ("iff", "eq"):
            return values[0] == values[1]
        if op == "ne":
            return values[0] != values[1]
        if op in ("lt", "le", "gt", "ge"):
            a, b = values
            return {"lt": a < b, "le": a <= b, "gt": a > b, "ge": a >= b}[op]
        if op == "add":
            return sum(values)
        if op == "sub":
            return values[0] - values[1]
        if op == "neg":
            return -values[0]
        if op == "scale":
            return node["k"] * values[0]
        if op == "ite":
            return values[1] if values[0] else values[2]
    except (TypeError, IndexError, KeyError):
        return None
    return None


class _Checker:
    """Collects the violations of one shape-valid document."""

    def __init__(self) -> None:
        self.out: list[Violation] = []
        self.sorts: dict[str, dict] = {}
        self.variables: dict[str, dict] = {}

    def add(self, rule: str, location: str, message: str) -> None:
        self.out.append((rule, location, message))

    def expression(self, node: Any, ctx: _Context, loc: str) -> str | None:
        """Type-check one node; its sort, or None after a violation."""
        if not isinstance(node, dict):
            self.add(R_NODE, loc, "expression node is not a mapping")
            return None
        kinds = [k for k in ("const", "sym", "var", "op") if k in node]
        if len(kinds) != 1:
            self.add(R_NODE, loc, f"node has {kinds or 'no'} kind keys")
            return None
        kind = kinds[0]
        allowed = NODE_KEYS[kind] | ({"k"} if node.get("op") == "scale" else set())
        if set(node) - allowed:
            self.add(
                R_NODE,
                loc,
                f"{kind} node carries undeclared keys {sorted(set(node) - allowed)}",
            )
            return None
        if kind == "const":
            value = node["const"]
            if isinstance(value, bool):
                return "bool"
            if isinstance(value, int):
                return "int"
            self.add(R_NODE, loc, "const is neither boolean nor integer")
            return None
        if kind == "sym":
            return self._symbol(node, loc)
        if kind == "var":
            return self._variable(node, ctx, loc)
        return self._operation(node, ctx, loc)

    def _symbol(self, node: dict, loc: str) -> str | None:
        sort = node.get("sort")
        if not (isinstance(sort, str) and isinstance(node["sym"], str)):
            self.add(R_SYM, loc, "sym node's sym and sort must be names (strings)")
            return None
        if (
            sort not in self.sorts
            or self.sorts[sort].get("kind") != "enum"
            or node["sym"] not in (self.sorts[sort].get("values") or [])
        ):
            self.add(
                R_SYM, loc, f"sym {node['sym']!r} is not a value of enum sort {sort!r}"
            )
            return None
        return sort

    def _variable(self, node: dict, ctx: _Context, loc: str) -> str | None:
        name = node["var"]
        if not isinstance(name, str):
            self.add(R_UNDECL, loc, "var node does not name a variable (string)")
            return None
        if name not in self.variables:
            self.add(R_UNDECL, loc, f"undeclared variable {name!r}")
            return None
        role = self.variables[name].get("role")
        at = node.get("at")
        if role == "state":
            if ctx.step and at not in ("pre", "post"):
                self.add(
                    R_CONTEXT,
                    loc,
                    f"state variable {name!r} needs at: pre|post in {ctx.name}",
                )
                return None
            if not ctx.step and at is not None:
                self.add(
                    R_CONTEXT,
                    loc,
                    f"state variable {name!r} carries at in single-state {ctx.name}",
                )
                return None
            if at == "post" and not ctx.post:
                self.add(R_READS, loc, f"{ctx.name} reads post-state {name!r}")
                return None
        else:
            if at is not None:
                self.add(R_CONTEXT, loc, f"{role} variable {name!r} carries at")
                return None
            if role == "input" and not ctx.inputs:
                self.add(R_READS, loc, f"{ctx.name} reads input {name!r}")
                return None
            if role == "observation" and not ctx.obs:
                self.add(R_READS, loc, f"{ctx.name} reads observation {name!r}")
                return None
        return self.variables[name].get("sort")

    def _operation(self, node: dict, ctx: _Context, loc: str) -> str | None:
        op = node["op"]
        if not isinstance(op, str):
            self.add(R_FRAGMENT, loc, "op node does not name an operator (string)")
            return None
        if op not in OPERATORS:
            self.add(R_FRAGMENT, loc, f"operator {op!r} is outside QF_LIA")
            return None
        args = node.get("args")
        if not isinstance(args, list):
            self.add(R_TYPE, loc, f"operator {op!r} has no args list")
            return None
        got = [self.expression(a, ctx, f"{loc}.args[{i}]") for i, a in enumerate(args)]
        if any(g is None for g in got):
            return None
        rule, result = OPERATORS[op]
        if op == "scale":
            k = node.get("k")
            if not (isinstance(k, int) and not isinstance(k, bool)):
                self.add(R_LINEAR, loc, "scale coefficient k is not an integer literal")
                return None
        if rule in ("bool+", "int+"):
            ok = len(got) >= 2 and all(g == rule[:-1] for g in got)
        elif rule == "same2":
            ok = len(got) == 2 and got[0] == got[1]
        elif rule == "ite":
            ok = len(got) == 3 and got[0] == "bool" and got[1] == got[2]
            if ok:
                return got[1]
        else:
            ok = got == rule
        if not ok:
            self.add(R_TYPE, loc, f"operator {op!r} got operands {got}")
            return None
        return result

    def boolean(self, node: Any, ctx: _Context, loc: str) -> None:
        sort = self.expression(node, ctx, loc)
        if sort is not None and sort != "bool":
            self.add(R_BOOL, loc, f"{ctx.name} has sort {sort}, not bool")
            return
        if sort == "bool" and _fold(node) is not None:
            self.add(
                R_VACUOUS,
                loc,
                f"{ctx.name} normalizes to the constant {_fold(node)}",
            )

    def unique(self, items: Any, key: str, scope: str) -> dict[str, dict]:
        seen: dict[str, dict] = {}
        for i, item in enumerate(items or []):
            ident = item.get(key) if isinstance(item, dict) else None
            if not isinstance(ident, str) or not _ID.fullmatch(ident) or ident in seen:
                self.add(
                    R_NAMES,
                    f"$.{scope}[{i}]",
                    f"missing, malformed or duplicate {key} {ident!r}",
                )
                continue
            seen[ident] = item
        return seen

    def closed(self, value: Any, descriptor: Any, path: str) -> None:
        """The shape interpreter is open-world, so key closure is checked here; expression
        objects have no declared properties and are closed per node kind instead."""
        if not isinstance(descriptor, dict):
            return
        if isinstance(value, dict) and "properties" in descriptor:
            properties = descriptor.get("properties") or {}
            for key in value:
                if key not in properties:
                    self.add(R_KEYS, path, f"undeclared field {key!r}")
            for key, child in properties.items():
                if key in value:
                    self.closed(value[key], child, f"{path}.{key}")
        elif isinstance(value, list) and isinstance(descriptor.get("items"), dict):
            for i, item in enumerate(value):
                self.closed(item, descriptor["items"], f"{path}[{i}]")

    def branch(self, branch: dict, loc: str, *, guarded: bool) -> None:
        if guarded:
            self.boolean(branch.get("guard"), _GUARD, f"{loc}.guard")
        elif "guard" in branch:
            self.add(R_TRANS, loc, "otherwise carries a guard")
        state = {n for n, v in self.variables.items() if v.get("role") == "state"}
        observations = {
            n for n, v in self.variables.items() if v.get("role") == "observation"
        }
        assigned: list[str] = []
        for j, update in enumerate(branch.get("updates") or []):
            at = f"{loc}.updates[{j}]"
            target = update.get("target") if isinstance(update, dict) else None
            if not _is_name(target) or target not in state:
                self.add(
                    R_TRANS, at, f"update target {target!r} is not a state variable"
                )
                continue
            assigned.append(target)
            sort = self.expression(update.get("value"), _UPDATE, f"{at}.value")
            if sort is not None and sort != self.variables[target].get("sort"):
                self.add(R_TYPE, at, f"update of {target!r} has sort {sort}")
        for name in branch.get("frame") or []:
            if not _is_name(name) or name not in state:
                self.add(R_TRANS, f"{loc}.frame", f"frame names non-state {name!r}")
                continue
            assigned.append(name)
        if sorted(assigned) != sorted(state):
            self.add(
                R_TRANS,
                loc,
                f"state variables not assigned exactly once: assigned {sorted(assigned)}",
            )
        observed: list[str] = []
        orders: list[Any] = []
        for j, entry in enumerate(branch.get("observations") or []):
            at = f"{loc}.observations[{j}]"
            entry = entry if isinstance(entry, dict) else {}
            target = entry.get("target")
            orders.append(entry.get("order"))
            if not _is_name(target) or target not in observations:
                self.add(
                    R_OBS,
                    at,
                    f"observation target {target!r} is not an observation variable",
                )
                continue
            observed.append(target)
            sort = self.expression(entry.get("value"), _OBSERVATION, f"{at}.value")
            if sort is not None and sort != self.variables[target].get("sort"):
                self.add(R_TYPE, at, f"observation {target!r} has sort {sort}")
        integers = sorted(
            o for o in orders if isinstance(o, int) and not isinstance(o, bool)
        )
        if sorted(observed) != sorted(observations) or integers != list(
            range(1, len(orders) + 1)
        ):
            self.add(
                R_OBS,
                loc,
                f"observations {observed} orders {orders} do not cover "
                f"{sorted(observations)} as 1..n",
            )


def _is_name(value: Any) -> bool:
    return isinstance(value, str) and bool(value)


def _names(value: Any) -> list[str] | None:
    if isinstance(value, list) and all(_is_name(v) for v in value):
        return list(value)
    return None


def _is_int(value: Any) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def _bounds_safe(node: Any, low: int, high: int, variables: dict[str, dict]) -> bool:
    """``bounds_escape``: the syntactic, conservative test that a value stays in [low, high]."""
    if not isinstance(node, dict):
        return False
    if "const" in node:
        return _is_int(node["const"]) and low <= node["const"] <= high
    if "var" in node:
        if not isinstance(node["var"], str):
            return False
        bounds = (variables.get(node["var"]) or {}).get("bounds") or {}
        least, most = bounds.get("min"), bounds.get("max")
        return _is_int(least) and _is_int(most) and low <= least and most <= high
    if (
        node.get("op") == "ite"
        and isinstance(node.get("args"), list)
        and len(node["args"]) == 3
    ):
        return all(_bounds_safe(a, low, high, variables) for a in node["args"][1:])
    return False


def law_ir_violations(document: Any, schema: Mapping[str, Any]) -> list[Violation]:
    """Every rule of ``law_ir.schema.yaml#semantic_rules`` the document breaks; empty when accepted.

    *schema* is the admitted ``l9.schema/law-ir@1`` document; its shape descriptor is applied first,
    because the rules presuppose it.
    """
    if _depth(document) > MAX_DEPTH:
        return [(R_DEPTH, "$", f"document nests deeper than {MAX_DEPTH} levels")]
    if node_count(document) > MAX_NODES:
        return [(R_SIZE, "$", f"document holds more than {MAX_NODES} nodes")]
    foreign = _not_json(document)
    if foreign:
        return [(STRUCTURAL, "$", foreign)]
    descriptor = {
        k: schema[k] for k in ("type", "required", "properties") if k in schema
    }
    shape = schema_violations(document, descriptor)
    if shape:
        return [(STRUCTURAL, "$", message) for message in shape]
    check = _Checker()
    check.closed(document, descriptor, "$")
    law = document["law"]
    _check_source(check, law, document["provenance"])
    _check_declarations(check, document)
    check.boolean(document["initial"], _INITIAL, "$.initial")
    invariants = check.unique(document.get("invariants"), "id", "invariants")
    for iid, invariant in invariants.items():
        kind = invariant.get("kind")
        step = kind == "step"
        check.boolean(
            invariant.get("expr"),
            _Context(f"{kind} invariant", step=step, post=step, inputs=step, obs=step),
            f"$.invariants[{iid}]",
        )
    transitions = _check_transitions(check, document)
    queries = _check_queries(check, document, invariants, transitions)
    unresolved = _check_obligations(
        check, document, invariants, transitions, queries, law
    )
    _check_bounds_escape(check, transitions, unresolved)
    expected = law_ir_digest(document)
    if document.get("law_ir_digest") != expected:
        check.add(R_DIGEST, "$.law_ir_digest", f"expected {expected}")
    return check.out


def _bound_revision(source: Mapping[str, Any]) -> bool:
    return bool(
        _REVISION.fullmatch(str(source.get("revision", "")))
        and is_semantic_digest(source.get("digest"))
    )


def _check_source(check: _Checker, law: dict, provenance: dict) -> None:
    source = law["source"]
    if not (
        _bound_revision(source)
        and law.get("owner")
        and source.get("artifact")
        and source.get("locator")
    ):
        check.add(
            R_SOURCE,
            "$.law.source",
            "owner, artifact, locator, 40-hex revision or semantic digest missing",
        )
    for i, supporting in enumerate(law.get("supporting") or []):
        if not _bound_revision(supporting):
            check.add(
                R_SOURCE,
                f"$.law.supporting[{i}]",
                "supporting source lacks revision or digest",
            )
    if (
        provenance.get("ir_transition") != _IR_TRANSITION
        or sorted(provenance.get("operations") or []) != _OPERATIONS
    ):
        check.add(
            R_PROV,
            "$.provenance",
            "ir_transition/operations do not match ir_catalog contract-ir -> law-ir",
        )


def _check_declarations(check: _Checker, document: dict) -> None:
    check.sorts = {"bool": {"kind": "bool"}, "int": {"kind": "int"}}
    for sid, sort in check.unique(document.get("sorts"), "id", "sorts").items():
        values = sort.get("values") or []
        if (
            sid in BUILTIN_SORTS
            or sort.get("kind") != "enum"
            or not values
            or len(set(values)) != len(values)
        ):
            check.add(
                R_SORT,
                f"$.sorts[{sid}]",
                "enum sort needs a non-builtin id and unique values",
            )
        check.sorts[sid] = sort
    check.variables = check.unique(document.get("variables"), "name", "variables")
    for name, variable in check.variables.items():
        loc = f"$.variables[{name}]"
        if variable.get("sort") not in check.sorts:
            check.add(R_SORT, loc, f"unknown sort {variable.get('sort')!r}")
            continue
        bounds = variable.get("bounds")
        if variable["sort"] == "int":
            low, high = (bounds or {}).get("min"), (bounds or {}).get("max")
            if not (_is_int(low) and _is_int(high)) or low > high:
                check.add(R_BOUNDS, loc, "int variable needs integer bounds min <= max")
        elif bounds is not None:
            check.add(R_BOUNDS, loc, "non-int variable declares bounds")


def _check_transitions(check: _Checker, document: dict) -> dict[str, dict]:
    transitions = check.unique(document.get("transitions"), "id", "transitions")
    for tid, transition in transitions.items():
        branches = check.unique(
            transition.get("branches"), "id", f"transitions[{tid}].branches"
        )
        if not branches or not isinstance(transition.get("otherwise"), dict):
            check.add(
                R_TRANS,
                f"$.transitions[{tid}]",
                "transition needs at least one branch and an otherwise",
            )
            continue
        guards: set[str] = set()
        for bid, branch in branches.items():
            loc = f"$.transitions[{tid}].branches[{bid}]"
            check.branch(branch, loc, guarded=True)
            guard = _canon(normalize_expression(branch.get("guard")))
            if guard in guards:
                check.add(R_VACUOUS, loc, "guard repeats an earlier branch guard")
            guards.add(guard)
        check.branch(
            transition["otherwise"], f"$.transitions[{tid}].otherwise", guarded=False
        )
    return transitions


def _check_queries(
    check: _Checker,
    document: dict,
    invariants: dict[str, dict],
    transitions: dict[str, dict],
) -> dict[str, dict]:
    queries = check.unique(document.get("queries"), "id", "queries")
    for qid, query in queries.items():
        loc = f"$.queries[{qid}]"
        kind = query.get("kind")
        if kind not in QUERY_PARAMETERS or set(query) - (
            {"id", "kind"} | QUERY_PARAMETERS[kind]
        ):
            check.add(
                R_QUERY,
                loc,
                f"undeclared kind {kind!r} or fields beyond its parameters",
            )
            continue
        targets = _names(query.get("invariants", []))
        assume = _names(query.get("assume", []))
        if targets is None or assume is None:
            check.add(
                R_QUERY, loc, "invariants and assume must be lists of invariant ids"
            )
            continue
        for ref in targets + assume:
            if ref not in invariants:
                check.add(R_QUERY, loc, f"unknown invariant {ref!r}")
        if any(invariants[r].get("kind") != "state" for r in assume if r in invariants):
            check.add(R_QUERY, loc, "assume names a step invariant")
        if kind == REFINEMENT:
            concrete, abstract = query.get("concrete"), query.get("abstract")
            if (
                not _is_name(concrete)
                or not _is_name(abstract)
                or concrete not in transitions
                or abstract not in transitions
                or concrete == abstract
            ):
                check.add(
                    R_REFINE,
                    loc,
                    "refinement needs distinct declared concrete and abstract transitions",
                )
            continue
        transition = query.get("transition")
        if kind not in (INITIAL_INVARIANT, INITIAL_CONSISTENCY) and (
            not _is_name(transition) or transition not in transitions
        ):
            check.add(R_QUERY, loc, f"unknown transition {transition!r}")
        if kind not in WITNESS_KINDS and not targets:
            check.add(R_QUERY, loc, "query names no target invariant")
        if kind == INITIAL_INVARIANT and any(
            invariants[r].get("kind") != "state" for r in targets if r in invariants
        ):
            check.add(R_QUERY, loc, "initial_invariant targets a step invariant")
        if kind == BOUNDED_REACHABILITY:
            k = query.get("k")
            if not (_is_int(k) and k >= 1):
                check.add(R_BOUNDED_K, loc, f"k {k!r} is not an explicit integer >= 1")
    return queries


def _check_obligations(
    check: _Checker,
    document: dict,
    invariants: dict[str, dict],
    transitions: dict[str, dict],
    queries: dict[str, dict],
    law: dict,
) -> dict[str, dict]:
    obligations = check.unique(law.get("obligations"), "id", "law.obligations")
    unresolved = check.unique(document.get("unresolved"), "id", "unresolved")
    for uid, entry in unresolved.items():
        loc = f"$.unresolved[{uid}]"
        if entry.get("reason") not in UNRESOLVED_REASONS or not (
            entry.get("locator") or entry.get("obligation")
        ):
            check.add(R_UNRES, loc, "undeclared reason or no locator/obligation")
        if "obligation" in entry and entry.get("obligation") not in obligations:
            check.add(
                R_UNRES, loc, f"names undeclared obligation {entry.get('obligation')!r}"
            )
    elements = (
        {f"invariant:{i}" for i in invariants}
        | {f"transition:{t}" for t in transitions}
        | {f"query:{q}" for q in queries}
        | {f"variable:{v}" for v in check.variables}
        | {f"unresolved:{u}" for u in unresolved}
        | {
            f"transition:{tid}/branch:{b.get('id')}"
            for tid, t in transitions.items()
            for b in t.get("branches") or []
            if isinstance(b, dict)
        }
        | {f"transition:{t}/otherwise" for t in transitions}
    )
    for i, obligation in enumerate(law.get("obligations") or []):
        refs = obligation.get("realized_by") or []
        if not refs or any(r not in elements for r in refs):
            check.add(
                R_OBLIG,
                f"$.law.obligations[{i}]",
                f"unrealized or dangling refs {refs}",
            )
    return unresolved


def _check_bounds_escape(
    check: _Checker, transitions: dict[str, dict], unresolved: dict[str, dict]
) -> None:
    escaping: set[str] = set()
    for transition in transitions.values():
        arms = [b for b in transition.get("branches") or [] if isinstance(b, dict)]
        if isinstance(transition.get("otherwise"), dict):
            arms.append(transition["otherwise"])
        for update in (u for arm in arms for u in arm.get("updates") or []):
            target = update.get("target") if isinstance(update, dict) else None
            variable = check.variables.get(target) if isinstance(target, str) else None
            if (
                not variable
                or variable.get("sort") != "int"
                or variable.get("role") != "state"
            ):
                continue
            bounds = variable.get("bounds") or {}
            low, high = bounds.get("min"), bounds.get("max")
            if not (isinstance(low, int) and isinstance(high, int)):
                continue
            if not _bounds_safe(update.get("value"), low, high, check.variables):
                escaping.add(str(target))
    if escaping and not any(
        u.get("reason") == UNBOUNDED_DOMAIN for u in unresolved.values()
    ):
        check.add(
            R_ESCAPE,
            "$.unresolved",
            f"updates of {sorted(escaping)} can leave their bounds and no "
            "unbounded_domain entry records it",
        )


# --- law-level ceiling -----------------------------------------------------------------------


def records_unbounded_domain(document: Mapping[str, Any]) -> bool:
    return any(
        entry.get("reason") == UNBOUNDED_DOMAIN
        for entry in document.get("unresolved") or []
    )


def pass_blockers(document: Mapping[str, Any]) -> list[str]:
    """Why no solver answer can make the law PASS, from an *accepted* document alone.

    The reference's ``verdict_ceiling`` reasons (``#result_mapping.law_result``); empty means the
    document does not exclude PASS. It is a ceiling, never a verdict.
    """
    reasons: list[str] = []
    unresolved = document.get("unresolved") or []
    if records_unbounded_domain(document):
        reasons.append(
            "unbounded_domain_recorded: every UNSAT is UNKNOWN within declared bounds"
        )
    if unresolved:
        reasons.append(
            f"unresolved_entries_present: {sorted(u['id'] for u in unresolved)}"
        )
    queries = document["queries"]
    kinds = {q["id"]: q["kind"] for q in queries}

    def of_kind(kind: str) -> list[str]:
        return sorted(qid for qid, k in kinds.items() if k == kind)

    if of_kind(BOUNDED_REACHABILITY):
        reasons.append(
            f"bounded_reachability_query_present: {of_kind(BOUNDED_REACHABILITY)}"
        )
    if of_kind(INITIAL_INVARIANT) and not of_kind(INITIAL_CONSISTENCY):
        reasons.append(
            "initial_invariant_without_initial_consistency: "
            f"{of_kind(INITIAL_INVARIANT)}"
        )
    unwitnessed = sorted(
        q["id"]
        for q in queries
        if q["kind"] in (INDUCTIVE_PRESERVATION, REFINEMENT)
        and _needed_witness(document, q) not in _consistency_witnesses(queries)
    )
    if unwitnessed:
        reasons.append(f"proving_query_without_matching_consistency: {unwitnessed}")
    for obligation in document["law"]["obligations"]:
        if not any(
            ref.startswith("query:")
            and kinds.get(ref.removeprefix("query:")) in PROVING_KINDS
            for ref in obligation["realized_by"]
        ):
            reasons.append(f"obligation_without_proving_query: {obligation['id']}")
    return reasons


def state_targets(document: Mapping[str, Any], query: Mapping[str, Any]) -> list[str]:
    kinds = {i["id"]: i["kind"] for i in document["invariants"]}
    return [r for r in query.get("invariants") or [] if kinds.get(r) == "state"]


def _needed_witness(
    document: Mapping[str, Any], query: Mapping[str, Any]
) -> tuple[str, frozenset[str]]:
    assume = frozenset(query.get("assume") or [])
    if query["kind"] == REFINEMENT:
        return query["concrete"], assume
    # A state target is assumed at pre too, so the witness must assume it as well.
    return query["transition"], assume | frozenset(state_targets(document, query))


def _consistency_witnesses(queries: Any) -> set[tuple[str, frozenset[str]]]:
    return {
        (q["transition"], frozenset(q.get("assume") or []))
        for q in queries
        if q["kind"] == CONSISTENCY
    }
