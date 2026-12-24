"""The ``local-call/v2`` case table of a product consumed in-process.

Contract: l9-conformance ADR-002 (Proposed), "Contract for the compiler (normative)". The
conformance owner executes the suite; the compiler supplies one data file,
``l9_local_call_cases.json``, and no code. This module lowers a validated fixture IR to that table
and nothing else, so a change of the (still proposed) table form stays here.

Two steps, both pure and product-neutral:

* :func:`mark_inexpressible` runs before the fixture IR is derived. A case declared executable that
  the table cannot state (:func:`inexpressible`) becomes ``unresolved`` with the named reasons in
  ``blocked_by``, and is listed in ``unresolved``. The fixture IR, the conformance IR and the table
  then agree: the runner never sees a case one layer calls executable and another does not.
* :func:`case_table` renders the table: ``given`` steps are ``setup``, the ``when`` operations are
  ``calls``. No value is added, defaulted or evaluated; an unresolved case carries its reasons and
  no steps.

Which callable realizes a public surface is not semantics the Foundation admits
(``passes/python_dependency.py``), so it is never inferred from a port or a shared contract. The
product declares it in its own fixture document, whose raw digest the closure binds:
``local_call_surfaces: {<public surface id>: <module>:<callable>}``.
"""

from __future__ import annotations

import copy
import re
from collections.abc import Mapping, Sequence
from typing import Any

from .fixture_ir import OPERAND_FREE, RELATIONAL, value_references, when_steps
from .fixture_lowering import Refusal

SUITE_BINDING = "local-call/v2"
CASES_FILE = "l9_local_call_cases.json"
CALL_CONVENTION = "single_mapping_argument"
SURFACES_BLOCK = "local_call_surfaces"
_TARGET = re.compile(
    r"([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*):([A-Za-z_]\w*)", flags=re.ASCII
)
_PREDICATES = RELATIONAL | OPERAND_FREE | {"includes", "excludes"}
_STEP_KIND_BLOCKERS = {
    "port_fixture": "local_call_has_no_port_fixture",
    "harness_control": "local_call_has_no_harness_control",
}


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _mappings(value: Any) -> list[Mapping[str, Any]]:
    return (
        [v for v in value if isinstance(v, Mapping)] if isinstance(value, list) else []
    )


def split_target(target: str) -> tuple[str, str]:
    """``module:callable`` of an accepted binding target."""
    module, _, name = target.partition(":")
    return module, name


def surface_bindings(
    declared: Any, public_surfaces: Sequence[Mapping[str, Any]]
) -> tuple[dict[str, str], list[Refusal]]:
    """The declared surface -> ``module:callable`` bindings, or typed refusals.

    A surface the product binds to nothing is not a refusal: every case calling it is unresolved.
    """
    if declared is None:
        return {}, [
            Refusal(
                "local_call_surfaces_not_declared",
                SURFACES_BLOCK,
                "the fixture document binds no public programmatic surface to a callable, and "
                "none is inferred",
            )
        ]
    if not isinstance(declared, Mapping) or not declared:
        return {}, [
            Refusal(
                "local_call_surfaces_malformed",
                SURFACES_BLOCK,
                "expected a non-empty mapping of public surface id to module:callable",
            )
        ]
    known = {s.get("id") for s in public_surfaces}
    bindings: dict[str, str] = {}
    refusals: list[Refusal] = []
    for surface in sorted(declared, key=str):
        target = declared[surface]
        where = f"{SURFACES_BLOCK}.{surface}"
        if surface not in known:
            refusals.append(
                Refusal(
                    "local_call_binding_names_no_public_surface",
                    where,
                    f"{surface!r} is not a declared public programmatic surface",
                )
            )
        elif not isinstance(target, str) or not _TARGET.fullmatch(target):
            refusals.append(
                Refusal(
                    "local_call_binding_target_malformed",
                    where,
                    f"{target!r} is not module:callable",
                )
            )
        else:
            bindings[surface] = target
    return bindings, refusals


def _normalized_reference(ref: Any) -> dict[str, Any] | None:
    """``{step, path}`` of a value reference (an absent path is the whole result), or None."""
    if not isinstance(ref, Mapping) or set(ref) - {"step", "path"}:
        return None
    step, path = ref.get("step"), ref.get("path", "")
    if not isinstance(step, str) or not isinstance(path, str):
        return None
    return {"step": step, "path": path}


def _request(value: Any) -> Any:
    """A copy of a request with every ``$from`` reference in its exact two-key form."""
    if isinstance(value, Mapping):
        if set(value) == {"$from"}:
            return {"$from": _normalized_reference(value["$from"])}
        return {k: _request(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_request(v) for v in value]
    return copy.deepcopy(value)


def _request_expressible(request: Any) -> bool:
    return all(
        name == "$from" and _normalized_reference(ref) is not None
        for name, ref in value_references(request)
    )


def _assertion_blockers(assertion: Mapping[str, Any]) -> list[str]:
    predicate = assertion.get("predicate")
    if (
        predicate in ("result_contract_is", "count_where")
        or _mapping(assertion.get("target")).get("kind") == "group"
    ):
        return ["local_call_has_no_result_contract_or_group"]
    if not isinstance(predicate, str) or predicate not in _PREDICATES:
        return ["local_call_has_no_such_predicate"]
    if predicate not in OPERAND_FREE and "operand" not in assertion:
        # The fixture-IR rules refuse an operand too many, never a missing one.
        return ["local_call_operand_not_declared"]
    operand = assertion.get("operand")
    if not value_references(operand):
        return []
    if (
        not isinstance(operand, Mapping)
        or set(operand) != {"$observed"}
        or _normalized_reference(operand["$observed"]) is None
        or predicate not in RELATIONAL
    ):
        return ["local_call_operand_not_expressible"]
    return []


def inexpressible(case: Mapping[str, Any], bindings: Mapping[str, str]) -> list[str]:
    """Every reason the table cannot state *case* as declared; empty when it can."""
    when, expect = _mapping(case.get("when")), _mapping(case.get("expect"))
    setup = _mappings(_mapping(case.get("given")).get("steps"))
    calls = [s for s in when_steps(when) if isinstance(s, Mapping)]
    reasons: list[str] = []
    if when.get("mode") == "parallel":
        reasons.append("local_call_has_no_parallel_group")
    # A kind or operation that is not a string is left to the fixture-IR shape, which refuses it.
    kinds = [str(s.get("kind")) for s in setup]
    reasons.extend(_STEP_KIND_BLOCKERS[k] for k in kinds if k in _STEP_KIND_BLOCKERS)
    observations = _mappings(expect.get("observations"))
    if observations:
        reasons.append("local_call_has_no_observation_surface")
    if any("context" in holder for holder in [*setup, when, *calls, *observations]):
        reasons.append("local_call_has_no_invocation_context")
    steps = [
        s for s, k in zip(setup, kinds, strict=True) if k not in _STEP_KIND_BLOCKERS
    ] + calls
    operations = [s.get("operation") for s in steps]
    if any(isinstance(o, str) and o not in bindings for o in operations):
        reasons.append("local_call_binding_not_declared")
    if not all(_request_expressible(s.get("request")) for s in steps):
        reasons.append("local_call_request_not_expressible")
    for assertion in _mappings(expect.get("assertions")):
        reasons.extend(_assertion_blockers(assertion))
    return list(dict.fromkeys(reasons))


def mark_inexpressible(
    document: Mapping[str, Any], bindings: Mapping[str, str]
) -> dict[str, Any]:
    """*document* with every executable case the table cannot state recorded as unresolved.

    Only ever executable -> unresolved. Anything malformed is left for the fixture-IR rules.
    """
    cases, unresolved = document.get("fixture_cases"), document.get("unresolved")
    if not isinstance(cases, list) or not isinstance(unresolved, list):
        return dict(document)
    marked: list[Any] = []
    listed = copy.deepcopy(unresolved)
    for case in cases:
        reasons = (
            inexpressible(case, bindings)
            if isinstance(case, Mapping) and case.get("disposition") == "executable"
            else []
        )
        if not reasons:
            marked.append(copy.deepcopy(case))
            continue
        marked.append(
            {
                **copy.deepcopy(dict(case)),
                "disposition": "unresolved",
                "blocked_by": reasons,
            }
        )
        listed.append(
            {
                "case_ref": case.get("id"),
                "result": "unresolved",
                "reason": f"{SUITE_BINDING} cannot state the case as declared: "
                + ", ".join(reasons),
            }
        )
    return {**document, "fixture_cases": marked, "unresolved": listed}


def _step(step: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "id": step["id"],
        "surface": step["operation"],
        "request": _request(step["request"]),
    }


def _assertion(assertion: Mapping[str, Any]) -> dict[str, Any]:
    target = assertion["target"]
    row = {
        "id": assertion["id"],
        "law_ref": assertion["law_ref"],
        "step": target["ref"],
        "path": target.get("path", ""),
        "predicate": assertion["predicate"],
    }
    if "operand" in assertion:
        operand = assertion["operand"]
        row["operand"] = (
            {"$observed": _normalized_reference(operand["$observed"])}
            if value_references(operand)
            else copy.deepcopy(operand)
        )
    return row


def _case(case: Mapping[str, Any]) -> dict[str, Any]:
    row: dict[str, Any] = {
        "id": case["id"],
        "disposition": case["disposition"],
        "source_law_refs": list(case["source_law_refs"]),
    }
    if case["disposition"] != "executable":
        return {**row, "blocked_by": list(case["blocked_by"])}
    return {
        **row,
        "setup": [
            {
                **_step(step),
                **(
                    {"precondition": copy.deepcopy(step["precondition"])}
                    if "precondition" in step
                    else {}
                ),
            }
            for step in case["given"]["steps"]
        ],
        "calls": [_step(step) for step in when_steps(case["when"])],
        "assertions": [_assertion(a) for a in case["expect"]["assertions"]],
    }


def case_table(
    fixture_ir: Mapping[str, Any], bindings: Mapping[str, str]
) -> dict[str, Any]:
    """The ``local-call/v2`` table of a fixture IR that satisfies its rules and passed
    :func:`mark_inexpressible` under the same *bindings*."""
    return {
        "binding": SUITE_BINDING,
        "call_convention": CALL_CONVENTION,
        "product_ref": fixture_ir["subject"]["product_ref"],
        "closure_digest": fixture_ir["subject"]["closure_digest"],
        "surfaces": {surface: bindings[surface] for surface in sorted(bindings)},
        "cases": [_case(case) for case in fixture_ir["fixture_cases"]],
    }


__all__ = [
    "CALL_CONVENTION",
    "CASES_FILE",
    "SUITE_BINDING",
    "SURFACES_BLOCK",
    "case_table",
    "inexpressible",
    "mark_inexpressible",
    "split_target",
    "surface_bindings",
]
