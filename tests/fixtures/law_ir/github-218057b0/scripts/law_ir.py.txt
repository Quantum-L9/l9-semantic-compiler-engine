#!/usr/bin/env python3
"""Reference validator for l9.law-ir/v1 (schema l9.schema/law-ir@1).

Read-only and deterministic. Shape is checked with the repository's own
l9.schema-definition/v1 interpreter (``scripts/fixture_conformance_ir.py``,
``schema_violations``), reused unchanged. Every document-decidable semantic rule
of ``semantics/law_ir.schema.yaml`` is checked here and
reported as ``(rule, location, message)``, where ``rule`` is the exact
``semantic_rules`` string, so a negative fixture names the rule it falsifies.

This validator is a structural and typing checker. It decides no query, runs no
solver and never reports SAT, UNSAT, PASS or FAIL for a query: those belong to
the provider bound for ``logic-sat/v1`` (solver_catalog.yaml) through its
validation binding (binding_catalog.yaml, family LocalSATBinding).

Usage:
  law_ir.py suite  --fixtures <dir> --schema <law_ir.schema.yaml>
  law_ir.py digest <law-ir.yaml>                    # print the normalized digest
  law_ir.py ceiling <law-ir.yaml> --schema <schema> # law-level result ceiling (never a verdict)
  law_ir.py record-digest <yaml> <list-key> <id>    # semantic digest of one owner record
  law_ir.py mapping-digest <yaml> <key>             # semantic digest of one top-level mapping

Exit status: suite is 0 only when every case passes. ceiling prints its value and
is 0 for UNKNOWN or UNCAPPED and 1 for INVALID, so a caller keyed on the status
never mistakes a rejected document for success. digest is 1, printing INVALID,
for a document that is not a mapping.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))
from fixture_conformance_ir import schema_violations, semantic_digest

STRUCTURAL = "structural"
Violation = tuple[str, str, str]

# --- rule strings (law_ir.schema.yaml#semantic_rules) -------------------------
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
# Mapping, list and scalar nodes a document may hold, counting a node again each
# time a YAML alias repeats it (F-pr418-9: an alias fan-out is 10**levels nodes).
# The largest pack fixture holds 1065; the walk stops at this bound, so a
# fan-out costs bounded work and is reported INVALID.
MAX_NODES = 50_000
# law_ir_digest of a document deeper than MAX_DEPTH: never a semantic digest, so the
# digest rule can never hold for it and the document is reported INVALID, not crashed on.
DEPTH_UNAVAILABLE = "unavailable:document_exceeds_max_depth"
# The same for a document holding more than MAX_NODES nodes.
SIZE_UNAVAILABLE = "unavailable:document_exceeds_max_nodes"

BUILTIN_SORTS = {"bool", "int"}
OPS: dict[str, dict[str, Any]] = {
    "and": {"args": "bool+", "result": "bool"},
    "or": {"args": "bool+", "result": "bool"},
    "not": {"args": ["bool"], "result": "bool"},
    "implies": {"args": ["bool", "bool"], "result": "bool"},
    "iff": {"args": ["bool", "bool"], "result": "bool"},
    "eq": {"args": "same2", "result": "bool"},
    "ne": {"args": "same2", "result": "bool"},
    "lt": {"args": ["int", "int"], "result": "bool"},
    "le": {"args": ["int", "int"], "result": "bool"},
    "gt": {"args": ["int", "int"], "result": "bool"},
    "ge": {"args": ["int", "int"], "result": "bool"},
    "add": {"args": "int+", "result": "int"},
    "sub": {"args": ["int", "int"], "result": "int"},
    "neg": {"args": ["int"], "result": "int"},
    "scale": {"args": ["int"], "result": "int"},
    "ite": {"args": "ite", "result": "ite"},
}
COMMUTATIVE = {"and", "or", "add", "eq", "ne", "iff"}
QUERY_KINDS = {
    "consistency",
    "initial_consistency",
    "initial_invariant",
    "inductive_preservation",
    "bounded_reachability",
    "refinement",
}
# The parameters each query kind takes (law_ir.schema.yaml#query_kinds). A query
# carries exactly id, kind and a subset of these; anything else (a verdict, a
# result, a meaning, a parameter of another kind) is rejected.
QUERY_PARAMS: dict[str, set[str]] = {
    "consistency": {"transition", "assume"},
    "initial_consistency": set(),
    "initial_invariant": {"invariants"},
    "inductive_preservation": {"transition", "invariants", "assume"},
    "bounded_reachability": {"transition", "invariants", "k"},
    "refinement": {"concrete", "abstract", "assume"},
}
# Query kinds whose UNSAT can be PASS (law_ir.schema.yaml#result_mapping); a
# bounded_reachability UNSAT is never PASS and a consistency query proves no law.
PROVING_KINDS = {"initial_invariant", "inductive_preservation", "refinement"}
NODE_KEYS = {
    "const": {"const"},
    "sym": {"sym", "sort"},
    "var": {"var", "at"},
    "op": {"op", "args"},
}
UNRESOLVED_REASONS = {
    "outside_fragment",
    "unbounded_domain",
    "external_time_authority",
    "identity_semantics",
    "other_owner_law",
    "not_modelled_in_this_revision",
}
ID_RE = re.compile(r"^[a-z][a-z0-9_.]*$")
REV_RE = re.compile(r"^[0-9a-f]{40}$")


# --- normalization and digest -------------------------------------------------
def _canon(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def normalize_expr(node: Any) -> Any:
    # A node whose op is not a name is kept as it is (check_expr rejects it), so
    # normalization never hashes a list or mapping (F-pr418-5).
    if not isinstance(node, dict) or not isinstance(node.get("op"), str):
        return node
    out = dict(node)
    args = [normalize_expr(a) for a in node.get("args") or []]
    if node["op"] in ("and", "or"):
        flat: list[Any] = []
        for a in args:
            if isinstance(a, dict) and a.get("op") == node["op"]:
                flat.extend(a["args"])
            else:
                flat.append(a)
        args = flat
    if node["op"] in COMMUTATIVE:
        args = sorted(args, key=_canon)
    out["args"] = args
    return out


def _norm_branch(branch: dict) -> dict:
    b = dict(branch)
    if "guard" in b:
        b["guard"] = normalize_expr(b["guard"])
    # Entries are normalized only when they are mappings; a malformed entry is kept
    # as it is (the shape check rejects it) so normalization never raises.
    # Sorting by canonical JSON is deterministic for any entry; updates and
    # observations keep their target and order fields, so nothing is lost.
    for key in ("updates", "observations"):
        entries = b.get(key)
        if isinstance(entries, list):
            b[key] = sorted(
                (
                    {**e, "value": normalize_expr(e.get("value"))}
                    if isinstance(e, dict)
                    else e
                    for e in entries
                ),
                key=_canon,
            )
    if isinstance(b.get("frame"), list):
        b["frame"] = sorted(b["frame"], key=_canon)
    return b


def normalize(doc: dict) -> dict:
    """Deterministic normal form: declarations sorted by id, commutative operands
    sorted, nested and/or flattened. Branch order is semantic and is kept."""
    d = json.loads(json.dumps(doc))
    d.pop("law_ir_digest", None)
    for key in ("sorts", "variables", "invariants", "queries", "unresolved"):
        if isinstance(d.get(key), list):
            d[key] = sorted(
                d[key],
                key=lambda e: (
                    str(e.get("id", e.get("name", ""))) if isinstance(e, dict) else ""
                ),
            )
    if isinstance(d.get("initial"), dict):
        d["initial"] = normalize_expr(d["initial"])
    for inv in d.get("invariants") or []:
        if isinstance(inv, dict):
            inv["expr"] = normalize_expr(inv.get("expr"))
    for t in d.get("transitions") or []:
        if not isinstance(t, dict):
            continue
        t["branches"] = [
            _norm_branch(b) for b in t.get("branches") or [] if isinstance(b, dict)
        ]
        if isinstance(t.get("otherwise"), dict):
            t["otherwise"] = _norm_branch(t["otherwise"])
    if isinstance(d.get("transitions"), list):
        d["transitions"] = sorted(
            d["transitions"],
            key=lambda t: str(t.get("id", "")) if isinstance(t, dict) else "",
        )
    return d


def document_depth(value: Any) -> int:
    """Nesting depth of mappings and lists, computed without recursion.

    The walk also stops after MAX_NODES visits (an alias counted at each use), so
    an alias fan-out costs bounded work here; such a document is then refused by
    document_nodes, which callers check next (F-429-1).
    """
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
        stack.extend((c, depth + 1) for c in children)
    return deepest


def document_nodes(value: Any) -> int:
    """Nodes in the document, an alias counted at each use; stops past MAX_NODES."""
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


def law_ir_digest(doc: dict) -> str:
    if document_depth(doc) > MAX_DEPTH:
        return DEPTH_UNAVAILABLE
    if document_nodes(doc) > MAX_NODES:
        return SIZE_UNAVAILABLE
    return semantic_digest(normalize(doc))


# --- expression checking ------------------------------------------------------
class Ctx:
    """Which variables an expression may read, and whether state reads carry at."""

    def __init__(
        self,
        name: str,
        step: bool,
        allow_post: bool,
        allow_input: bool,
        allow_obs: bool,
    ):
        self.name, self.step = name, step
        self.allow_post, self.allow_input, self.allow_obs = (
            allow_post,
            allow_input,
            allow_obs,
        )


def _const_fold(node: Any) -> Any:
    """Return a Python bool/int when the node folds to a constant, else None."""
    if not isinstance(node, dict):
        return None
    if "const" in node:
        return node["const"]
    if "op" not in node:
        return None
    vals = [_const_fold(a) for a in node.get("args") or []]
    op = node["op"]
    if op == "and":
        if any(v is False for v in vals):
            return False
        return True if all(v is True for v in vals) else None
    if op == "or":
        if any(v is True for v in vals):
            return True
        return False if all(v is False for v in vals) else None
    if any(v is None for v in vals):
        # x == x and x != x fold even over variables
        if (
            op in ("eq", "ne")
            and len(vals) == 2
            and _canon(node["args"][0]) == _canon(node["args"][1])
        ):
            return op == "eq"
        return None
    try:
        if op == "not":
            return not vals[0]
        if op == "implies":
            return (not vals[0]) or vals[1]
        if op in ("iff", "eq"):
            return vals[0] == vals[1]
        if op == "ne":
            return vals[0] != vals[1]
        if op in ("lt", "le", "gt", "ge"):
            a, b = vals
            return {"lt": a < b, "le": a <= b, "gt": a > b, "ge": a >= b}[op]
        if op == "add":
            return sum(vals)
        if op == "sub":
            return vals[0] - vals[1]
        if op == "neg":
            return -vals[0]
        if op == "scale":
            return node["k"] * vals[0]
        if op == "ite":
            return vals[1] if vals[0] else vals[2]
    except (TypeError, IndexError, KeyError):
        return None
    return None


def check_expr(
    node: Any, ctx: Ctx, env: dict, loc: str, out: list[Violation]
) -> str | None:
    """Type-check one expression node; return its sort or None after a violation."""
    variables, sorts = env["variables"], env["sorts"]
    if not isinstance(node, dict):
        out.append((R_NODE, loc, "expression node is not a mapping"))
        return None
    kinds = [k for k in ("const", "sym", "var", "op") if k in node]
    if len(kinds) != 1:
        out.append((R_NODE, loc, f"node has {kinds or 'no'} kind keys"))
        return None
    kind = kinds[0]
    allowed = NODE_KEYS[kind] | ({"k"} if node.get("op") == "scale" else set())
    if set(node) - allowed:
        out.append(
            (
                R_NODE,
                loc,
                f"{kind} node carries undeclared keys {sorted(set(node) - allowed)}",
            )
        )
        return None
    if kind == "const":
        v = node["const"]
        if isinstance(v, bool):
            return "bool"
        if isinstance(v, int):
            return "int"
        out.append((R_NODE, loc, "const is neither boolean nor integer"))
        return None
    if kind == "sym":
        sort = node.get("sort")
        # F-pr418-5: a non-string sym or sort is reported, never hashed.
        if not (isinstance(sort, str) and isinstance(node["sym"], str)):
            out.append((R_SYM, loc, "sym node's sym and sort must be names (strings)"))
            return None
        if (
            sort not in sorts
            or sorts[sort].get("kind") != "enum"
            or node["sym"] not in (sorts[sort].get("values") or [])
        ):
            out.append(
                (
                    R_SYM,
                    loc,
                    f"sym {node.get('sym')!r} is not a value of enum sort {sort!r}",
                )
            )
            return None
        return sort
    if kind == "var":
        name = node["var"]
        if not isinstance(name, str):
            out.append((R_UNDECL, loc, "var node does not name a variable (string)"))
            return None
        if name not in variables:
            out.append((R_UNDECL, loc, f"undeclared variable {name!r}"))
            return None
        var = variables[name]
        role = var.get("role")
        at = node.get("at")
        if role == "state":
            if ctx.step and at not in ("pre", "post"):
                out.append(
                    (
                        R_CONTEXT,
                        loc,
                        f"state variable {name!r} needs at: pre|post in {ctx.name}",
                    )
                )
                return None
            if not ctx.step and at is not None:
                out.append(
                    (
                        R_CONTEXT,
                        loc,
                        f"state variable {name!r} carries at in single-state {ctx.name}",
                    )
                )
                return None
            if at == "post" and not ctx.allow_post:
                out.append((R_READS, loc, f"{ctx.name} reads post-state {name!r}"))
                return None
        else:
            if at is not None:
                out.append((R_CONTEXT, loc, f"{role} variable {name!r} carries at"))
                return None
            if role == "input" and not ctx.allow_input:
                out.append((R_READS, loc, f"{ctx.name} reads input {name!r}"))
                return None
            if role == "observation" and not ctx.allow_obs:
                out.append((R_READS, loc, f"{ctx.name} reads observation {name!r}"))
                return None
        return var.get("sort")
    op = node["op"]
    if not isinstance(op, str):
        out.append((R_FRAGMENT, loc, "op node does not name an operator (string)"))
        return None
    if op not in OPS:
        out.append((R_FRAGMENT, loc, f"operator {op!r} is outside QF_LIA"))
        return None
    args = node.get("args")
    if not isinstance(args, list):
        out.append((R_TYPE, loc, f"operator {op!r} has no args list"))
        return None
    got = [check_expr(a, ctx, env, f"{loc}.args[{i}]", out) for i, a in enumerate(args)]
    if any(g is None for g in got):
        return None
    spec = OPS[op]["args"]
    if op == "scale":
        k = node.get("k")
        if not (isinstance(k, int) and not isinstance(k, bool)):
            out.append((R_LINEAR, loc, "scale coefficient k is not an integer literal"))
            return None
    if spec == "bool+":
        ok = len(got) >= 2 and all(g == "bool" for g in got)
    elif spec == "int+":
        ok = len(got) >= 2 and all(g == "int" for g in got)
    elif spec == "same2":
        ok = len(got) == 2 and got[0] == got[1]
    elif spec == "ite":
        ok = len(got) == 3 and got[0] == "bool" and got[1] == got[2]
        if ok:
            return got[1]
    else:
        ok = got == spec
    if not ok:
        out.append((R_TYPE, loc, f"operator {op!r} got operands {got}"))
        return None
    return OPS[op]["result"]


def _expect_bool(
    node: Any, ctx: Ctx, env: dict, loc: str, out: list[Violation]
) -> None:
    sort = check_expr(node, ctx, env, loc, out)
    if sort is not None and sort != "bool":
        out.append((R_BOOL, loc, f"{ctx.name} has sort {sort}, not bool"))
        return
    if sort == "bool" and _const_fold(node) is not None:
        out.append(
            (
                R_VACUOUS,
                loc,
                f"{ctx.name} normalizes to the constant {_const_fold(node)}",
            )
        )


# --- document rules -----------------------------------------------------------
def _unique(items: Any, key: str, scope: str, out: list[Violation]) -> dict:
    seen: dict = {}
    for i, item in enumerate(items or []):
        ident = item.get(key) if isinstance(item, dict) else None
        if not isinstance(ident, str) or not ID_RE.match(ident) or ident in seen:
            out.append(
                (
                    R_NAMES,
                    f"$.{scope}[{i}]",
                    f"missing, malformed or duplicate {key} {ident!r}",
                )
            )
            continue
        seen[ident] = item
    return seen


def _is_name(value: Any) -> bool:
    return isinstance(value, str) and bool(value)


def _names(value: Any) -> list[str] | None:
    """A list of non-empty strings, or None when it is anything else."""
    if isinstance(value, list) and all(_is_name(v) for v in value):
        return list(value)
    return None


def _check_branch(
    branch: dict, loc: str, env: dict, out: list[Violation], guarded: bool
) -> None:
    variables = env["variables"]
    if guarded:
        _expect_bool(
            branch.get("guard"),
            Ctx("guard", True, False, True, False),
            env,
            f"{loc}.guard",
            out,
        )
    elif "guard" in branch:
        out.append((R_TRANS, loc, "otherwise carries a guard"))
    state_vars = {n for n, v in variables.items() if v.get("role") == "state"}
    obs_vars = {n for n, v in variables.items() if v.get("role") == "observation"}
    assigned: list[str] = []
    for j, upd in enumerate(branch.get("updates") or []):
        target = upd.get("target") if isinstance(upd, dict) else None
        if not _is_name(target) or target not in state_vars:
            out.append(
                (
                    R_TRANS,
                    f"{loc}.updates[{j}]",
                    f"update target {target!r} is not a state variable",
                )
            )
            continue
        assigned.append(target)
        sort = check_expr(
            upd.get("value"),
            Ctx("update", True, False, True, False),
            env,
            f"{loc}.updates[{j}].value",
            out,
        )
        if sort is not None and sort != variables[target].get("sort"):
            out.append(
                (R_TYPE, f"{loc}.updates[{j}]", f"update of {target!r} has sort {sort}")
            )
    for name in branch.get("frame") or []:
        if not _is_name(name) or name not in state_vars:
            out.append((R_TRANS, f"{loc}.frame", f"frame names non-state {name!r}"))
            continue
        assigned.append(name)
    if sorted(assigned) != sorted(state_vars):
        out.append(
            (
                R_TRANS,
                loc,
                f"state variables not assigned exactly once: assigned {sorted(assigned)}",
            )
        )
    observed: list[str] = []
    orders: list[Any] = []
    for j, obs in enumerate(branch.get("observations") or []):
        if not isinstance(obs, dict):
            obs = {}
        target = obs.get("target")
        orders.append(obs.get("order"))
        if not _is_name(target) or target not in obs_vars:
            out.append(
                (
                    R_OBS,
                    f"{loc}.observations[{j}]",
                    f"observation target {target!r} is not an observation variable",
                )
            )
            continue
        observed.append(target)
        sort = check_expr(
            obs.get("value"),
            Ctx("observation", True, False, True, False),
            env,
            f"{loc}.observations[{j}].value",
            out,
        )
        if sort is not None and sort != variables[target].get("sort"):
            out.append(
                (
                    R_TYPE,
                    f"{loc}.observations[{j}]",
                    f"observation {target!r} has sort {sort}",
                )
            )
    int_orders = sorted(
        o for o in orders if isinstance(o, int) and not isinstance(o, bool)
    )
    if sorted(observed) != sorted(obs_vars) or int_orders != list(
        range(1, len(orders) + 1)
    ):
        out.append(
            (
                R_OBS,
                loc,
                f"observations {observed} orders {orders} do not cover {sorted(obs_vars)} as 1..n",
            )
        )


def _closed_keys(value: Any, descriptor: Any, path: str, out: list[Violation]) -> None:
    """Reject keys an object descriptor does not declare. The reused interpreter is
    open-world, so closure is a semantic rule checked here. Expression objects
    (descriptors without properties) are closed per node kind by check_expr."""
    if not isinstance(descriptor, dict):
        return
    if isinstance(value, dict) and "properties" in descriptor:
        props = descriptor.get("properties") or {}
        for key in value:
            if key not in props:
                out.append((R_KEYS, path, f"undeclared field {key!r}"))
        for key, child in props.items():
            if key in value:
                _closed_keys(value[key], child, f"{path}.{key}", out)
    elif isinstance(value, list) and isinstance(descriptor.get("items"), dict):
        for i, item in enumerate(value):
            _closed_keys(item, descriptor["items"], f"{path}[{i}]", out)


def _bounds_safe(node: Any, lo: int, hi: int, variables: dict) -> bool:
    """True when an update value provably stays within [lo, hi] by its syntax alone:
    an integer constant within the bounds, a read of an int variable whose declared
    bounds lie within them, or an ite whose two values are both bounds-safe.
    Everything else (add, sub, neg, scale, ...) may leave the bounds."""
    if not isinstance(node, dict):
        return False
    if "const" in node:
        v = node["const"]
        return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi
    if "var" in node:
        # a var that is not a name is reported under its node rule by check_expr;
        # here it is simply not bounds-safe, never a lookup that can raise
        if not isinstance(node["var"], str):
            return False
        b = (variables.get(node["var"]) or {}).get("bounds") or {}
        vlo, vhi = b.get("min"), b.get("max")
        return (
            isinstance(vlo, int)
            and isinstance(vhi, int)
            and not isinstance(vlo, bool)
            and not isinstance(vhi, bool)
            and lo <= vlo
            and vhi <= hi
        )
    if (
        node.get("op") == "ite"
        and isinstance(node.get("args"), list)
        and len(node["args"]) == 3
    ):
        return all(_bounds_safe(a, lo, hi, variables) for a in node["args"][1:])
    return False


def law_ir_violations(doc: dict, schema: dict) -> list[Violation]:
    if document_depth(doc) > MAX_DEPTH:
        return [(R_DEPTH, "$", f"document nests deeper than {MAX_DEPTH} levels")]
    if document_nodes(doc) > MAX_NODES:
        return [(R_SIZE, "$", f"document holds more than {MAX_NODES} nodes")]
    descriptor = {
        k: schema[k] for k in ("type", "required", "properties") if k in schema
    }
    shape = [(STRUCTURAL, "$", m) for m in schema_violations(doc, descriptor)]
    if shape:
        return shape
    out: list[Violation] = []
    _closed_keys(doc, descriptor, "$", out)

    # identity, source, provenance
    law = doc["law"]
    src = law["source"]
    if not (
        REV_RE.match(str(src.get("revision", "")))
        and str(src.get("digest", "")).startswith("sha256:")
        and law.get("owner")
        and src.get("artifact")
        and src.get("locator")
    ):
        out.append(
            (
                R_SOURCE,
                "$.law.source",
                "owner, artifact, locator, 40-hex revision or semantic digest missing",
            )
        )
    for i, sup in enumerate(law.get("supporting") or []):
        if not (
            REV_RE.match(str(sup.get("revision", "")))
            and str(sup.get("digest", "")).startswith("sha256:")
        ):
            out.append(
                (
                    R_SOURCE,
                    f"$.law.supporting[{i}]",
                    "supporting source lacks revision or digest",
                )
            )
    prov = doc["provenance"]
    if prov.get("ir_transition") != {
        "from": "l9.contract-ir/v1",
        "to": "l9.law-ir/v1",
    } or sorted(prov.get("operations") or []) != ["derivation", "formalization"]:
        out.append(
            (
                R_PROV,
                "$.provenance",
                "ir_transition/operations do not match ir_catalog contract-ir -> law-ir",
            )
        )

    # declarations
    sorts: dict[str, dict] = {"bool": {"kind": "bool"}, "int": {"kind": "int"}}
    for sid, s in _unique(doc.get("sorts"), "id", "sorts", out).items():
        values = s.get("values") or []
        if (
            sid in BUILTIN_SORTS
            or s.get("kind") != "enum"
            or not values
            or len(set(values)) != len(values)
        ):
            out.append(
                (
                    R_SORT,
                    f"$.sorts[{sid}]",
                    "enum sort needs a non-builtin id and unique values",
                )
            )
        sorts[sid] = s
    variables = _unique(doc.get("variables"), "name", "variables", out)
    for name, v in variables.items():
        if v.get("sort") not in sorts:
            out.append(
                (R_SORT, f"$.variables[{name}]", f"unknown sort {v.get('sort')!r}")
            )
            continue
        bounds = v.get("bounds")
        if v["sort"] == "int":
            lo, hi = (bounds or {}).get("min"), (bounds or {}).get("max")
            if (
                not all(
                    isinstance(x, int) and not isinstance(x, bool) for x in (lo, hi)
                )
                or lo > hi
            ):
                out.append(
                    (
                        R_BOUNDS,
                        f"$.variables[{name}]",
                        "int variable needs integer bounds min <= max",
                    )
                )
        elif bounds is not None:
            out.append(
                (R_BOUNDS, f"$.variables[{name}]", "non-int variable declares bounds")
            )
    env = {"variables": variables, "sorts": sorts}

    # initial and invariants
    _expect_bool(
        doc["initial"],
        Ctx("initial", False, False, False, False),
        env,
        "$.initial",
        out,
    )
    invariants = _unique(doc.get("invariants"), "id", "invariants", out)
    for iid, inv in invariants.items():
        step = inv.get("kind") == "step"
        _expect_bool(
            inv.get("expr"),
            Ctx(f"{inv.get('kind')} invariant", step, step, step, step),
            env,
            f"$.invariants[{iid}]",
            out,
        )

    # transitions
    transitions = _unique(doc.get("transitions"), "id", "transitions", out)
    for tid, t in transitions.items():
        branches = _unique(t.get("branches"), "id", f"transitions[{tid}].branches", out)
        if not branches or not isinstance(t.get("otherwise"), dict):
            out.append(
                (
                    R_TRANS,
                    f"$.transitions[{tid}]",
                    "transition needs at least one branch and an otherwise",
                )
            )
            continue
        seen_guards: set[str] = set()
        for bid, b in branches.items():
            _check_branch(
                b, f"$.transitions[{tid}].branches[{bid}]", env, out, guarded=True
            )
            g = _canon(normalize_expr(b.get("guard")))
            if g in seen_guards:
                out.append(
                    (
                        R_VACUOUS,
                        f"$.transitions[{tid}].branches[{bid}]",
                        "guard repeats an earlier branch guard",
                    )
                )
            seen_guards.add(g)
        _check_branch(
            t["otherwise"], f"$.transitions[{tid}].otherwise", env, out, guarded=False
        )

    # queries
    queries = _unique(doc.get("queries"), "id", "queries", out)
    for qid, q in queries.items():
        loc = f"$.queries[{qid}]"
        kind = q.get("kind")
        if kind not in QUERY_KINDS or set(q) - ({"id", "kind"} | QUERY_PARAMS[kind]):
            out.append(
                (
                    R_QUERY,
                    loc,
                    f"undeclared kind {kind!r} or fields beyond its parameters",
                )
            )
            continue
        targets = _names(q.get("invariants", []))
        assume = _names(q.get("assume", []))
        if targets is None or assume is None:
            out.append(
                (R_QUERY, loc, "invariants and assume must be lists of invariant ids")
            )
            continue
        # assumptions are checked for every kind, refinement included
        for ref in targets + assume:
            if ref not in invariants:
                out.append((R_QUERY, loc, f"unknown invariant {ref!r}"))
        if any(invariants[r].get("kind") != "state" for r in assume if r in invariants):
            out.append((R_QUERY, loc, "assume names a step invariant"))
        if kind == "refinement":
            c, a = q.get("concrete"), q.get("abstract")
            if (
                not _is_name(c)
                or not _is_name(a)
                or c not in transitions
                or a not in transitions
                or c == a
            ):
                out.append(
                    (
                        R_REFINE,
                        loc,
                        "refinement needs distinct declared concrete and abstract transitions",
                    )
                )
            if targets:
                out.append((R_QUERY, loc, "refinement takes no target invariants"))
            continue
        transition = q.get("transition")
        if kind not in ("initial_invariant", "initial_consistency") and (
            not _is_name(transition) or transition not in transitions
        ):
            out.append((R_QUERY, loc, f"unknown transition {transition!r}"))
        if kind not in ("consistency", "initial_consistency") and not targets:
            out.append((R_QUERY, loc, "query names no target invariant"))
        if kind == "initial_invariant" and any(
            invariants[r].get("kind") != "state" for r in targets if r in invariants
        ):
            out.append((R_QUERY, loc, "initial_invariant targets a step invariant"))
        if kind == "bounded_reachability":
            k = q.get("k")
            if not (isinstance(k, int) and not isinstance(k, bool) and k >= 1):
                out.append(
                    (R_BOUNDED_K, loc, f"k {k!r} is not an explicit integer >= 1")
                )

    # unresolved and obligations
    obligation_ids = _unique(law.get("obligations"), "id", "law.obligations", out)
    unresolved = _unique(doc.get("unresolved"), "id", "unresolved", out)
    for uid, u in unresolved.items():
        if u.get("reason") not in UNRESOLVED_REASONS or not (
            u.get("locator") or u.get("obligation")
        ):
            out.append(
                (
                    R_UNRES,
                    f"$.unresolved[{uid}]",
                    "undeclared reason or no locator/obligation",
                )
            )
        if "obligation" in u and u.get("obligation") not in obligation_ids:
            out.append(
                (
                    R_UNRES,
                    f"$.unresolved[{uid}]",
                    f"names undeclared obligation {u.get('obligation')!r}",
                )
            )
    elements = (
        {f"invariant:{i}" for i in invariants}
        | {f"transition:{t}" for t in transitions}
        | {f"query:{q}" for q in queries}
        | {f"variable:{v}" for v in variables}
        | {f"unresolved:{u}" for u in unresolved}
        | {
            f"transition:{t}/branch:{b.get('id')}"
            for t, tr in transitions.items()
            for b in tr.get("branches") or []
            if isinstance(b, dict)
        }
        | {f"transition:{t}/otherwise" for t in transitions}
    )
    for i, ob in enumerate(law.get("obligations") or []):
        refs = ob.get("realized_by") or []
        if not refs or any(r not in elements for r in refs):
            out.append(
                (
                    R_OBLIG,
                    f"$.law.obligations[{i}]",
                    f"unrealized or dangling refs {refs}",
                )
            )

    # bounds escape: a step whose update leaves the bounds is excluded from the
    # bounded model, so a law IR that can take one must record the abstraction
    escaping: set[str] = set()
    for t in transitions.values():
        arms = [b for b in t.get("branches") or [] if isinstance(b, dict)]
        if isinstance(t.get("otherwise"), dict):
            arms.append(t["otherwise"])
        for arm in arms:
            for upd in arm.get("updates") or []:
                target = upd.get("target") if isinstance(upd, dict) else None
                var = variables.get(target) if isinstance(target, str) else None
                if not var or var.get("sort") != "int" or var.get("role") != "state":
                    continue
                b = var.get("bounds") or {}
                lo, hi = b.get("min"), b.get("max")
                if not (isinstance(lo, int) and isinstance(hi, int)):
                    continue
                if not _bounds_safe(upd.get("value"), lo, hi, variables):
                    escaping.add(target)
    if escaping and not any(
        u.get("reason") == "unbounded_domain" for u in unresolved.values()
    ):
        out.append(
            (
                R_ESCAPE,
                "$.unresolved",
                f"updates of {sorted(escaping)} can leave their bounds and no unbounded_domain entry records it",
            )
        )

    if doc.get("law_ir_digest") != law_ir_digest(doc):
        out.append((R_DIGEST, "$.law_ir_digest", f"expected {law_ir_digest(doc)}"))
    return out


# --- law-level ceiling --------------------------------------------------------
def verdict_ceiling(doc: Any, schema: dict) -> tuple[str, list[str]]:
    """The highest law-level result law_ir.schema.yaml#result_mapping still allows
    for this document, decided from the document alone. It is not a verdict: no
    query is decided here. INVALID - the document is rejected. UNKNOWN - no solver
    answer can make the law PASS (reasons listed). UNCAPPED - the document itself
    does not exclude PASS; whether the law passes is for the bound provider."""
    found = law_ir_violations(doc, schema)
    if found:
        return "INVALID", sorted({f[0] for f in found})
    reasons: list[str] = []
    unresolved = doc.get("unresolved") or []
    if any(u.get("reason") == "unbounded_domain" for u in unresolved):
        reasons.append(
            "unbounded_domain_recorded: every UNSAT is UNKNOWN within declared bounds"
        )
    if unresolved:
        reasons.append(
            f"unresolved_entries_present: {sorted(u['id'] for u in unresolved)}"
        )
    kinds = {q["id"]: q["kind"] for q in doc.get("queries") or []}
    # law_result needs every query PASS; a bounded_reachability query is never
    # PASS (SAT is FAIL, UNSAT is UNKNOWN), so its presence alone caps the law.
    bounded = sorted(
        qid for qid, kind in kinds.items() if kind == "bounded_reachability"
    )
    if bounded:
        reasons.append(f"bounded_reachability_query_present: {bounded}")
    # vacuity: a proving UNSAT is PASS only over a model that is not empty. Initial
    # or an assume set unsatisfiable within bounds makes every such UNSAT vacuous,
    # and only a solver can tell, so law_result needs the matching non-vacuity
    # query (whose UNSAT is FAIL) in the document; without it the law is capped.
    queries = doc.get("queries") or []
    if any(q["kind"] == "initial_invariant" for q in queries) and not any(
        q["kind"] == "initial_consistency" for q in queries
    ):
        reasons.append(
            "initial_invariant_without_initial_consistency: "
            f"{sorted(q['id'] for q in queries if q['kind'] == 'initial_invariant')}"
        )
    invariant_kinds = {i["id"]: i.get("kind") for i in doc.get("invariants") or []}
    witnessed = {
        (q["transition"], frozenset(q.get("assume") or []))
        for q in queries
        if q["kind"] == "consistency"
    }
    unwitnessed: list[str] = []
    for q in queries:
        if q["kind"] == "inductive_preservation":
            # a state target is also assumed at pre (query_kinds.inductive_preservation)
            pre = set(q.get("assume") or []) | {
                r
                for r in q.get("invariants") or []
                if invariant_kinds.get(r) == "state"
            }
            need = (q["transition"], frozenset(pre))
        elif q["kind"] == "refinement":
            need = (q["concrete"], frozenset(q.get("assume") or []))
        else:
            continue
        if need not in witnessed:
            unwitnessed.append(q["id"])
    if unwitnessed:
        reasons.append(
            f"proving_query_without_matching_consistency: {sorted(unwitnessed)}"
        )
    for ob in doc["law"]["obligations"]:
        proving = [
            r
            for r in ob["realized_by"]
            if r.startswith("query:") and kinds.get(r[len("query:") :]) in PROVING_KINDS
        ]
        if not proving:
            reasons.append(f"obligation_without_proving_query: {ob['id']}")
    return ("UNKNOWN" if reasons else "UNCAPPED"), reasons


# --- suite --------------------------------------------------------------------
class DocumentTooDeep(ValueError):
    """The YAML parser exhausted the interpreter's recursion limit (F-429-2).

    A document nesting that deeply exceeds MAX_DEPTH by construction, so it is
    reported INVALID under R_DEPTH, never as a traceback. A ValueError, so
    callers that refuse unreadable input (RC-049) fail closed on it.
    """

    def __init__(self, source: str) -> None:
        super().__init__(
            f"{R_DEPTH}: {source} nests deeper than the parser can read "
            f"(more than {MAX_DEPTH} levels)"
        )


def _load_text(text: str, source: str = "<document>") -> Any:
    try:
        return yaml.safe_load(text)
    except RecursionError:
        raise DocumentTooDeep(source) from None


def _load(path: Path) -> Any:
    return _load_text(path.read_text(encoding="utf-8"), str(path))


def _apply(base: Any, mutations: list[dict]) -> Any:
    doc = json.loads(json.dumps(base))
    for m in mutations:
        *parents, last = m["path"]
        node = doc
        for key in parents:
            node = node[key]
        if m["op"] == "set":
            node[last] = m["value"]
        elif m["op"] == "delete":
            del node[last]
        elif m["op"] == "append":
            node[last].append(m["value"])
        elif m["op"] == "wrap":
            # nest the node `times` levels deep in {op: <with>, args: [...]}
            value = node[last]
            for _ in range(m["times"]):
                value = {"op": m["with"], "args": [value]}
            node[last] = value
        else:
            raise ValueError(f"unknown mutation op {m['op']}")
    return doc


def run_suite(fixtures: Path, schema_path: Path) -> tuple[list[str], list[str]]:
    schema = _load(schema_path)
    passes: list[str] = []
    failures: list[str] = []
    positives: dict[str, dict] = {}
    for path in sorted((fixtures / "positive").glob("*.law_ir.yaml")):
        doc = _load(path)
        positives[path.name.removesuffix(".law_ir.yaml")] = doc
        found = law_ir_violations(doc, schema)
        (failures if found else passes).append(
            f"positive {path.name}" + (f" {found}" if found else "")
        )
        # the normalized digest is independent of declaration order
        shuffled = json.loads(json.dumps(doc))
        for key in (
            "variables",
            "sorts",
            "invariants",
            "queries",
            "unresolved",
            "transitions",
        ):
            if isinstance(shuffled.get(key), list):
                shuffled[key] = list(reversed(shuffled[key]))
        same = law_ir_digest(shuffled) == doc.get("law_ir_digest")
        (passes if same else failures).append(f"digest-order-independence {path.name}")
    declared = set(schema.get("semantic_rules") or []) | {STRUCTURAL}
    code_rules = {v for k, v in globals().items() if k.startswith("R_")}
    missing = sorted(declared - {STRUCTURAL} - code_rules)
    extra = sorted(code_rules - declared)
    (failures if missing or extra else passes).append(
        f"rule-catalog parity (schema-only {missing}, code-only {extra})"
    )
    for path in sorted((fixtures / "negative").glob("*.yaml")):
        group = _load(path)
        # a file is one case, or {document, cases: [{id, violates, mutation, redigest?}]}
        cases = group.get("cases", [group])
        ids: set[str] = set()
        for spec in cases:
            name = f"{path.name}#{spec.get('id', '')}"
            if spec.get("id") in ids:
                failures.append(f"negative {name}: duplicate case id")
                continue
            ids.add(spec.get("id"))
            rule = spec["violates"]
            if rule not in declared:
                failures.append(
                    f"negative {name}: violates names undeclared rule {rule}"
                )
                continue
            doc = _apply(
                positives[spec.get("document", group.get("document"))], spec["mutation"]
            )
            if spec.get("redigest", True) and isinstance(doc, dict):
                doc["law_ir_digest"] = law_ir_digest(doc)
            found = law_ir_violations(doc, schema)
            rules = {f[0] for f in found}
            if rule in rules:
                passes.append(f"negative {name} rejected under {rule}")
            else:
                failures.append(
                    f"negative {name}: expected {rule}, got {sorted(rules) or 'no violation'}"
                )
    covered = {
        spec["violates"]
        for path in sorted((fixtures / "negative").glob("*.yaml"))
        for spec in (_load(path).get("cases") or [_load(path)])
    }
    uncovered = sorted(declared - {STRUCTURAL} - covered)
    (failures if uncovered else passes).append(
        f"every semantic rule has a negative case (uncovered {uncovered})"
    )
    # law-level ceilings: which documents can never reach a law-level PASS
    seen_ceilings: set[str] = set()
    for path in sorted((fixtures / "ceiling").glob("*.yaml")):
        group = _load(path)
        for spec in group.get("cases") or []:
            name = f"{path.name}#{spec.get('id', '')}"
            doc = _apply(
                positives[spec.get("document", group.get("document"))],
                spec.get("mutation") or [],
            )
            doc["law_ir_digest"] = law_ir_digest(doc)
            got, reasons = verdict_ceiling(doc, schema)
            seen_ceilings.add(got)
            want_reason = spec.get("reason")
            ok = got == spec["expect"] and (
                want_reason is None or any(r.startswith(want_reason) for r in reasons)
            )
            (passes if ok else failures).append(
                f"ceiling {name} expect {spec['expect']}"
                + ("" if ok else f": got {got} {reasons}")
            )
    missing_ceilings = sorted({"INVALID", "UNKNOWN", "UNCAPPED"} - seen_ceilings)
    (failures if missing_ceilings else passes).append(
        f"every ceiling value has a case (missing {missing_ceilings})"
    )
    passes_bound, failures_bound = _resource_bound_cases()
    passes.extend(passes_bound)
    failures.extend(failures_bound)
    return passes, failures


# A YAML alias fan-out: nine levels of ten references expand to 10**9 nodes while
# the text and the parsed object graph stay tiny (F-429-1).
_ALIAS_FANOUT = "\n".join(
    ["a0: &a0 [x, x, x, x, x, x, x, x, x, x]"]
    + [f"a{i}: &a{i} [{', '.join([f'*a{i - 1}'] * 10)}]" for i in range(1, 10)]
)
_ALIAS_FANOUT_SECONDS = 5.0


def _resource_bound_cases() -> tuple[list[str], list[str]]:
    """Both size guards refuse hostile documents with bounded work, never a crash."""
    import time

    passes: list[str] = []
    failures: list[str] = []
    doc = _load_text(_ALIAS_FANOUT, "alias fan-out")
    start = time.monotonic()
    found = law_ir_violations(doc, {})
    digest = law_ir_digest(doc)
    elapsed = time.monotonic() - start
    ok = (
        bool(found)
        and found[0][0] == R_SIZE
        and digest == SIZE_UNAVAILABLE
        and elapsed < _ALIAS_FANOUT_SECONDS
    )
    (passes if ok else failures).append(
        f"bound alias fan-out of 10**9 nodes refused under {R_SIZE}"
        + ("" if ok else f": got {found[:1]} {digest} in {elapsed:.2f} s")
    )
    deep = "[" * 5000 + "]" * 5000
    try:
        _load_text(deep, "deep flow sequence")
        refused = "parsed"
    except DocumentTooDeep as exc:
        refused = str(exc)
    ok = refused.startswith(R_DEPTH)
    (passes if ok else failures).append(
        f"bound 5000-deep flow sequence refused under {R_DEPTH}"
        + ("" if ok else f": got {refused}")
    )
    return passes, failures


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("suite")
    s.add_argument("--fixtures", type=Path, required=True)
    s.add_argument("--schema", type=Path, required=True)
    d = sub.add_parser("digest")
    d.add_argument("path", type=Path)
    r = sub.add_parser("record-digest")
    r.add_argument("path", type=Path)
    r.add_argument("list_key")
    r.add_argument("record_id")
    c = sub.add_parser("ceiling")
    c.add_argument("path", type=Path)
    c.add_argument("--schema", type=Path, required=True)
    m = sub.add_parser("mapping-digest")
    m.add_argument("path", type=Path)
    m.add_argument("key")
    args = parser.parse_args(argv)
    if args.cmd == "digest":
        try:
            doc = _load(args.path)
        except DocumentTooDeep:
            print(DEPTH_UNAVAILABLE)
            return 1
        if not isinstance(doc, dict):
            print(f"INVALID: the document is a {type(doc).__name__}, not a mapping")
            return 1
        print(law_ir_digest(doc))
        return 0
    if args.cmd == "ceiling":
        try:
            doc = _load(args.path)
        except DocumentTooDeep as exc:
            print("INVALID")
            print(" ", exc)
            return 1
        got, reasons = verdict_ceiling(doc, _load(args.schema))
        print(got)
        for r in reasons:
            print(" ", r)
        return 1 if got == "INVALID" else 0
    if args.cmd == "record-digest":
        records = [
            x for x in _load(args.path)[args.list_key] if x.get("id") == args.record_id
        ]
        if len(records) != 1:
            print(f"UNKNOWN: {len(records)} records with id {args.record_id}")
            return 1
        print(semantic_digest(records[0]))
        return 0
    if args.cmd == "mapping-digest":
        print(semantic_digest(_load(args.path)[args.key]))
        return 0
    passes, failures = run_suite(args.fixtures, args.schema)
    for line in passes:
        print("PASS", line)
    for line in failures:
        print("FAIL", line)
    print(f"{len(passes)} passed, {len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
