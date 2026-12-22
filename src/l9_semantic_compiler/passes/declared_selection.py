"""Phase-1 target-binding selection, evaluated from a binding's own declared ``selection`` block (RG-02).

scu-2026-12 W2-RG02. Spec: ``docs/campaigns/scu-2026-12/W2-RG02.spec.md``. Distinct from
``binding_selection`` (ADR-0010), which picks the unique applicable catalog entry.

The candidate ``l9.binding/python-dependency-package@1`` (``Quantum-L9/.github#316`` at ``26b0ba5c``,
AUDIT PASS, not admitted) declares a ``selection`` block. Its rule is that selection reads only
declared paths of the resolved ProductManifest and admitted catalogs, and that an undecidable
predicate is a typed unknown with an owner, never a selection. This module evaluates such a block,
and Stage 14 calls it under the pending-admission candidate route only.

Product- and binding-neutral: every path, condition, result, code and owner is read from the
declaration, in a closed vocabulary. Nothing here names a product, a kind or a binding. A clause
outside the vocabulary that is not a grounded carried requirement is never a selection
(``SelectionUndeclared``), and an undeclared condition or predicate never selects.

Outcomes:

* ``product_kind`` / ``kind_exception`` (path clauses): the declared condition holds, or the
  declared ``otherwise`` (``refused`` / ``not_selected``) refuses the binding
  (``SelectionRefused``). A refusal never discharges a protected requirement; they are named.
* ``python_ecosystem``: ``resolved``, or ``unresolved`` with a named reason (the declared
  ``incompatible_result`` or ``unknown_code``, or ``python_ecosystem_predicate_undeclared``) and,
  for the unknown, the owner read from the manifest at ``unknown_owner``. When that owner is
  absent, blank, or not a string, the binding is refused (``SelectionRefused``) with code
  ``python_ecosystem_unknown_owner_unresolved`` and no owner. Never invented.
* ``distribution_form``: ``unresolved`` with its declared code and owner; it neither selects nor
  refuses.
* A carried clause (``carried_as: unresolved_realization``) is never a predicate. It is carried on
  every outcome that is not refused, and only when grounded in the admitted product kinds.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

SELECTION_PHASE = "selection"
SELECTED = "selected"
RESOLVED = "resolved"
UNRESOLVED = "unresolved"
REFUSED = "refused"
PATH_CLAUSES = ("product_kind", "kind_exception")
ECOSYSTEM_CLAUSE = "python_ecosystem"
DISTRIBUTION_CLAUSE = "distribution_form"
VOCABULARY = ("phase", "rule", *PATH_CLAUSES, ECOSYSTEM_CLAUSE, DISTRIBUTION_CLAUSE)
CARRIED_AS = "unresolved_realization"
PREDICATE_UNDECLARED = "python_ecosystem_predicate_undeclared"
DISTRIBUTION_UNDECLARED = "distribution_form_undeclared"
UNKNOWN_OWNER_UNRESOLVED = "python_ecosystem_unknown_owner_unresolved"
# installable_artifact is tied to the ecosystem predicate only where the binding's own rules say so;
# the tie is read from the declared rule text, never assumed.
INSTALLABLE_ARTIFACT = "installable_artifact"
INSTALLABLE_ARTIFACT_RULE_MARK = (
    "only_when_this_bindings_python_ecosystem_predicate_resolves"
)


class SelectionUndeclared(Exception):
    """The declaration is not evaluable in the closed vocabulary: never a selection."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class SelectionRefused(Exception):
    """A path clause's declared ``otherwise`` refuses the binding."""

    def __init__(self, outcome: dict[str, Any]):
        super().__init__(str(outcome.get("result")))
        self.outcome = outcome


def _dotted(document: Any, path: Any) -> Any:
    if not isinstance(path, str) or not path:
        return None
    node = document
    for part in path.split("."):
        if not isinstance(node, Mapping) or part not in node:
            return None
        node = node[part]
    return node


def _condition(value: Any, condition: Any) -> bool | None:
    """Closed vocabulary of a declared ``selected_when``; None when undeclared."""
    if condition == "absent":
        return value is None
    if isinstance(condition, str) and condition.startswith("equals "):
        return value == condition[len("equals ") :]
    return None


def _strings(value: Any) -> list[str]:
    return [x for x in value if isinstance(x, str)] if isinstance(value, list) else []


def _predicate(
    manifest: Mapping[str, Any],
    predicate: Any,
    *,
    binding_ref: str,
    bindings: Mapping[str, Mapping[str, Any]],
) -> bool | None:
    """Closed vocabulary of a declared ecosystem predicate; None when undeclared."""
    if not isinstance(predicate, Mapping) or not isinstance(predicate.get("path"), str):
        return None
    ops = set(predicate) - {"path"}
    if len(ops) != 1:
        return None
    (op,) = ops
    arg = predicate[op]
    items = _strings(_dotted(manifest, predicate["path"]))
    if op == "contains":
        return arg in items
    if op == "contains_a_technology_ref_other_than":
        if not isinstance(arg, str) or arg.count("#") != 1:
            return None
        prefix = arg.split("#")[0] + "#"
        return any(x.startswith(prefix) and x != arg for x in items)
    if op == "contains_a_binding_other_than_this_one_whose_source_ir_is":
        return any(
            x != binding_ref and (bindings.get(x) or {}).get("source_ir") == arg
            for x in items
        )
    return None


def _ecosystem(
    manifest: Mapping[str, Any],
    clause: Mapping[str, Any],
    *,
    binding_ref: str,
    bindings: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    undeclared = {"status": UNRESOLVED, "reason": PREDICATE_UNDECLARED}
    resolving = clause.get("resolved_when_any")
    incompatible = clause.get("incompatible_when_any")
    if not isinstance(resolving, list) or not isinstance(incompatible, list):
        return undeclared
    banned = set(_strings(clause.get("not_resolved_by")))
    if any(
        isinstance(p, Mapping) and p.get("path") in banned
        for p in resolving + incompatible
    ):
        return undeclared

    def verdicts(predicates: list[Any]) -> list[bool | None]:
        return [
            _predicate(manifest, p, binding_ref=binding_ref, bindings=bindings)
            for p in predicates
        ]

    against = verdicts(incompatible)
    if None in against:
        return undeclared
    if any(against):
        reason = clause.get("incompatible_result")
        return (
            {"status": UNRESOLVED, "reason": reason}
            if isinstance(reason, str)
            else undeclared
        )
    toward = verdicts(resolving)
    if None in toward:
        return undeclared
    if any(toward):
        return {"status": RESOLVED}
    code, owner = clause.get("unknown_code"), clause.get("unknown_owner")
    if not isinstance(code, str):
        return undeclared
    if not isinstance(owner, str):
        raise SelectionRefused(
            {
                "binding": binding_ref,
                "result": REFUSED,
                "clause": ECOSYSTEM_CLAUSE,
                "code": UNKNOWN_OWNER_UNRESOLVED,
            }
        )
    resolved_owner = _dotted(manifest, owner)
    if not isinstance(resolved_owner, str) or not resolved_owner.strip():
        raise SelectionRefused(
            {
                "binding": binding_ref,
                "result": REFUSED,
                "clause": ECOSYSTEM_CLAUSE,
                "code": UNKNOWN_OWNER_UNRESOLVED,
            }
        )
    return {
        "status": UNRESOLVED,
        "reason": code,
        "owner": resolved_owner,
        "owner_path": owner,
    }


def _distribution(clause: Mapping[str, Any]) -> dict[str, Any]:
    code = clause.get("unknown_code")
    if clause.get("status") != "unknown" or not isinstance(code, str):
        return {"status": UNRESOLVED, "reason": DISTRIBUTION_UNDECLARED}
    return {"status": UNRESOLVED, "reason": code, "owner": clause.get("unknown_owner")}


def _resolve_ref(catalogs: Mapping[str, Any], ref: Any) -> Any:
    if not isinstance(ref, str) or ref.count("#") != 1:
        return None
    name, path = ref.split("#")
    return _dotted(catalogs.get(name), path)


def _carried(
    name: str,
    clause: Mapping[str, Any],
    *,
    applies_kind: Any,
    catalogs: Mapping[str, Any],
) -> dict[str, Any]:
    """A carried requirement; SelectionUndeclared unless grounded in an admitted kind list."""
    forbidden = clause.get("forbidden")
    grounded_in = clause.get("grounded_in")
    grounded = _resolve_ref(catalogs, grounded_in)
    if (
        clause.get("carried_as") != CARRIED_AS
        or clause.get("selection_path") != "none"
        or "path" in clause
        or "selected_when" in clause
        or grounded_in != f"product_kinds.yaml#kinds.{applies_kind}.forbidden"
        or not isinstance(grounded, list)
        or forbidden not in grounded
    ):
        raise SelectionUndeclared(f"{name}_ungrounded")
    return {
        "clause": name,
        "requirement": f"forbidden:{forbidden}",
        "grounded_in": grounded_in,
        "status": UNRESOLVED,
        "carried_as": CARRIED_AS,
    }


def evaluate_selection(
    manifest: Mapping[str, Any],
    *,
    binding_ref: str,
    binding: Mapping[str, Any],
    binding_catalog: Mapping[str, Any],
    product_kinds: Mapping[str, Any],
) -> dict[str, Any] | None:
    """The selection outcome for *binding* over *manifest*; None when it declares no selection.

    Raises ``SelectionUndeclared`` for a declaration outside the closed vocabulary and
    ``SelectionRefused`` when a path clause's declared ``otherwise`` applies.
    """
    selection = binding.get("selection")
    if selection is None:
        return None
    if not isinstance(selection, Mapping):
        raise SelectionUndeclared("selection_not_a_mapping")
    if selection.get("phase") != SELECTION_PHASE:
        raise SelectionUndeclared("selection_phase_not_declared")
    catalogs = {"product_kinds.yaml": product_kinds}
    applies_kind = (binding.get("applies_to") or {}).get("product_kind")
    carried = []
    for name, clause in selection.items():
        if name in VOCABULARY:
            continue
        if isinstance(clause, Mapping) and "carried_as" in clause:
            carried.append(
                _carried(name, clause, applies_kind=applies_kind, catalogs=catalogs)
            )
            continue
        raise SelectionUndeclared(f"selection_clause_undeclared:{name}")
    protected = _strings(
        (product_kinds.get("kind_exception_model") or {}).get("protected_requirements")
    )
    predicates: dict[str, Any] = {}
    for name in PATH_CLAUSES:
        if name not in selection:
            continue
        clause = selection[name]
        if not isinstance(clause, Mapping):
            raise SelectionUndeclared(f"{name}_condition_undeclared")
        held = _condition(
            _dotted(manifest, clause.get("path")), clause.get("selected_when")
        )
        if held is None:
            raise SelectionUndeclared(f"{name}_condition_undeclared")
        if not held:
            raise SelectionRefused(
                {
                    "binding": binding_ref,
                    "result": clause.get("otherwise"),
                    "clause": name,
                    "path": clause.get("path"),
                    # Not selecting this binding never discharges a protected requirement.
                    "protected_requirements_remain": protected,
                }
            )
        predicates[name] = {"status": RESOLVED, "path": clause.get("path")}
    bindings = {
        str(b.get("id")): b
        for b in (binding_catalog.get("bindings") or [])
        if isinstance(b, Mapping) and b.get("id")
    }
    if ECOSYSTEM_CLAUSE in selection:
        clause = selection[ECOSYSTEM_CLAUSE]
        predicates[ECOSYSTEM_CLAUSE] = (
            _ecosystem(manifest, clause, binding_ref=binding_ref, bindings=bindings)
            if isinstance(clause, Mapping)
            else {"status": UNRESOLVED, "reason": PREDICATE_UNDECLARED}
        )
    if DISTRIBUTION_CLAUSE in selection:
        clause = selection[DISTRIBUTION_CLAUSE]
        predicates[DISTRIBUTION_CLAUSE] = (
            _distribution(clause)
            if isinstance(clause, Mapping)
            else {"status": UNRESOLVED, "reason": DISTRIBUTION_UNDECLARED}
        )
    realizations = []
    ecosystem = predicates.get(ECOSYSTEM_CLAUSE)
    ties_installable = any(
        isinstance(rule, str)
        and INSTALLABLE_ARTIFACT in rule
        and INSTALLABLE_ARTIFACT_RULE_MARK in rule
        for rule in binding.get("rules") or []
    )
    if (
        INSTALLABLE_ARTIFACT in (binding.get("maps") or {})
        and ties_installable
        and ecosystem is not None
        and ecosystem["status"] != RESOLVED
    ):
        realizations.append(
            {
                "realization": INSTALLABLE_ARTIFACT,
                "status": UNRESOLVED,
                "reason": ecosystem["reason"],
            }
        )
    return {
        "binding": binding_ref,
        "phase": SELECTION_PHASE,
        "result": SELECTED,
        "predicates": predicates,
        "carried": carried,
        "unresolved_realizations": realizations,
    }


def selection_blocks_realization(outcome: Mapping[str, Any] | None) -> bool:
    """True when any predicate, carried requirement or realization stays unresolved."""
    if not outcome:
        return False
    return (
        any(
            not isinstance(p, Mapping) or p.get("status") != RESOLVED
            for p in (outcome.get("predicates") or {}).values()
        )
        or bool(outcome.get("carried"))
        or bool(outcome.get("unresolved_realizations"))
    )


def ecosystem_resolution(
    outcome: Mapping[str, Any] | None, *, admission: str
) -> dict[str, Any] | None:
    """The Python ecosystem resolution a selection outcome supports, for the distribution plan.

    Not None only when *outcome* selected its binding and that binding's own declared
    ``python_ecosystem`` predicate resolved; an unresolved, undeclared or absent predicate resolves
    nothing here. *admission* is the authority status of the binding the outcome was evaluated
    from, stated by the caller and validated by the plan, never assumed.
    """
    if not isinstance(outcome, Mapping) or outcome.get("result") != SELECTED:
        return None
    predicate = (outcome.get("predicates") or {}).get(ECOSYSTEM_CLAUSE)
    if not isinstance(predicate, Mapping) or predicate.get("status") != RESOLVED:
        return None
    return {
        "binding": outcome.get("binding"),
        "ecosystem": "python",
        "admission": admission,
    }
