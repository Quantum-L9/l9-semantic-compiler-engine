"""Transition guards that a named behavior decides (docs/adr/0029).

``l9.workflow-calculus/global@1`` ``decided_guard``: a declared ``{from, to, guard}`` transition may name, in
``decided_by``, the one ``l9.behavior-contract/v1`` document and the one outcome of it that decide the event
its ``guard`` names. The decision then has complete semantics and is not written again as a predicate.

:func:`decide_guards` takes what ``workflow_lowering`` lowered and discharges those guards. The behavior is a
document the product's own ``contracts.behavior`` declares, or one that exactly one consumed package attests and
carries (:func:`attested_behaviors`). A behavior that is neither leaves the guard the residual obligation it was.
Any other defect makes the WorkflowSpec invalid and is refused by the calculus' own code.

Who calls the behavior, and how its request states the state and the event, is declared by neither: each
discharged guard says so (``call``), and nothing here derives it.

:func:`decide` is the reference semantics of one event, as ``workflow_lowering.advance`` is of one signal.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

from ..engine.canonical import digest
from ..engine.errors import RevisionMismatch, SemanticCompilerError
from .behavior_contract import (
    behavior_contract_digest,
    declared_behavior_documents,
    load_behavior_document,
)
from .declared_sources import resolve_declared_source
from .workflow_lowering import (
    DECIDED_BY,
    DECIDED_GUARD,
    WorkflowLoweringRefused,
    declared_transition_entries,
)

BEHAVIOR_UNRESOLVED = "decided_behavior_unresolved"
CALL_UNDECLARED = "not_declared_by_the_workflow_or_the_calculus"
_DECIDED_SUCCESS = "success"

# A resolved behavior: its document's outcome classes, its digest, and the product whose package attests it.
Behavior = Mapping[str, Any]


def _behavior(document: Mapping[str, Any], attested_by: str | None) -> Behavior:
    return {
        "digest": behavior_contract_digest(document),
        "outcomes": {
            o["id"]: o.get("class")
            for o in document.get("outcomes") or []
            if isinstance(o, Mapping) and isinstance(o.get("id"), str)
        },
        "attested_by": attested_by,
    }


def attested_behaviors(
    package: Mapping[str, Any], directory: Path
) -> dict[str, Mapping[str, Any]]:
    """Behavior ref -> the document a verified package attests for a public surface and carries.

    *package* is the manifest ``verify_package_build`` returned for *directory*, so every listed file has its
    recorded bytes. A package compiled before packages carried their documents attests a digest alone, and
    that behavior is left out.
    """
    found: dict[str, Mapping[str, Any]] = {}
    for entry in package["emission"].get("generated_behavior") or []:
        path = entry.get("behavior_contract_path")
        if path is None:
            continue
        document = load_behavior_document((directory / path).read_bytes(), source=path)
        ref = entry["behavior_contract_ref"]
        if (
            behavior_contract_digest(document) != entry["behavior_contract_digest"]
            or (document.get("contract") or {}).get("ref") != ref
        ):
            raise RevisionMismatch(
                "a package carries a behavior document it does not attest",
                diagnostics={"product_ref": package["product_ref"], "path": path},
            )
        found[ref] = document
    return found


def behavior_index(
    *,
    topology: Mapping[str, Any],
    repository: Mapping[str, Any],
    repo_root: Path,
    packages: Iterable[tuple[str, Mapping[str, Mapping[str, Any]]]],
) -> Callable[[str], Behavior | None]:
    """The lookup ``decide_guards`` uses; None for a ref that nothing, or more than one package, answers."""
    held = list(packages)

    def lookup(ref: str) -> Behavior | None:
        # Read here, so a workflow that names no deciding behavior is judged on nothing new.
        own = declared_behavior_documents(topology)
        if ref in own:
            try:
                source = resolve_declared_source(
                    repository,
                    repo_root,
                    ref,
                    expected_digest=own[ref],
                    basis="raw_bytes",
                )
                document = load_behavior_document(source.content, source=source.path)
            except SemanticCompilerError:
                # Stage 14 names what is wrong with the document; here it answers for nothing.
                return None
            return _behavior(document, None)
        found = [(name, documents[ref]) for name, documents in held if ref in documents]
        return _behavior(found[0][1], found[0][0]) if len(found) == 1 else None

    return lookup


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def decide_guards(
    lowered: Mapping[str, Any],
    document: Mapping[str, Any],
    lookup: Callable[[str], Behavior | None],
) -> dict[str, Any]:
    """*lowered* with every guard a behavior decides discharged; the input when no transition names one."""
    entries = {
        field: entry
        for field, entry in declared_transition_entries(document)
        if isinstance(entry, Mapping) and "guard" in entry
    }
    if not any(DECIDED_BY in entry for entry in entries.values()):
        return dict(lowered)
    refusals: list[dict[str, str]] = []
    decided: dict[str, dict[str, Any]] = {}
    unresolved: dict[str, dict[str, Any]] = {}
    named: dict[str, tuple[str, str] | None] = {}
    for field, entry in entries.items():
        if DECIDED_BY not in entry:
            named[field] = None
            continue
        value = entry[DECIDED_BY]
        if (
            not isinstance(value, Mapping)
            or set(value) != {"behavior", "outcome"}
            or not all(map(_text, value.values()))
        ):
            refusals.append({"code": "decided_by_invalid", "at": field})
            continue
        ref, outcome = named[field] = (value["behavior"], value["outcome"])
        decision = {"behavior_contract_ref": ref, "outcome": outcome}
        behavior = lookup(ref)
        if behavior is None:
            unresolved[field] = {**decision, "unresolved": BEHAVIOR_UNRESOLVED}
        elif outcome not in behavior["outcomes"]:
            refusals.append({"code": "decided_outcome_undeclared", "at": field})
        elif behavior["outcomes"][outcome] != _DECIDED_SUCCESS:
            refusals.append({"code": "decided_outcome_not_success", "at": field})
        else:
            decided[field] = {
                **decision,
                "behavior_contract_digest": behavior["digest"],
                "attested_by": behavior["attested_by"],
            }
    # Two transitions out of one state: read over the lowered edges, so a selector counts for each state.
    events: dict[tuple[str, str], dict[Any, set[str]]] = {}
    for edge in lowered["transitions"]:
        field = edge["origin"].get("field")
        if field in named:
            moves = events.setdefault((edge["from"], edge["guard"]["text"]), {})
            moves.setdefault(named[field], set()).add(edge["to"])
    for (state, event), moves in events.items():
        at = f"{state}/{event}"
        if any(key is not None and len(to) > 1 for key, to in moves.items()):
            refusals.append({"code": "decided_transition_ambiguous", "at": at})
        if len({key[0] if key is not None else None for key in moves}) > 1:
            refusals.append({"code": "decided_event_ambiguous", "at": at})
    if refusals:
        raise WorkflowLoweringRefused(
            "WorkflowSpec names a deciding behavior the workflow calculus refuses",
            diagnostics={"refusals": refusals},
        )
    result = copy.deepcopy(dict(lowered))
    residuals = {r["id"]: r for r in result["residual_obligations"]}
    for edge in result["transitions"]:
        field = edge["origin"].get("field")
        if field in decided:
            guard = edge["guard"]
            held = residuals[guard["obligation_ref"]]["unlowered_declarations"]
            left = {k: v for k, v in held.items() if k != DECIDED_BY}
            edge["guard"] = {
                "kind": DECIDED_GUARD,
                "text": guard["text"],
                **decided[field],
                "call": CALL_UNDECLARED,
                # What the transition declares beside it stays bound by digest.
                **({"unlowered_declarations": left} if left else {}),
            }
    done = {f"guard_predicate:{field}" for field in decided}
    for field, decision in unresolved.items():
        residuals[f"guard_predicate:{field}"][DECIDED_BY] = decision
    result["residual_obligations"] = [
        r for r in result["residual_obligations"] if r["id"] not in done
    ]
    del result["digest"]
    result["digest"] = digest(result)
    return result


def decide(
    lowered: Mapping[str, Any],
    state: str,
    guard: str,
    evaluation: Mapping[str, Any] | None,
    entry: Any = None,
) -> str:
    """The state after one event. Only a current success that a transition names moves it.

    *evaluation* is ``{behavior, state, guard, entry, outcome, outcome_class}``, or None when the call
    returned nothing. *entry* tells this stay in *state* from an earlier one.
    """
    if evaluation is None or evaluation["outcome_class"] != _DECIDED_SUCCESS:
        return state
    current = (evaluation["state"], evaluation["guard"], evaluation.get("entry"))
    if current != (state, guard, entry):
        return state
    for edge in lowered["transitions"]:
        rule = edge["guard"]
        if (
            rule["kind"] == DECIDED_GUARD
            and (edge["from"], rule["text"]) == (state, guard)
            and (rule["behavior_contract_ref"], rule["outcome"])
            == (evaluation["behavior"], evaluation["outcome"])
        ):
            return str(edge["to"])
    return state
