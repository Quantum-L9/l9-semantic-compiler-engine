"""Pattern obligations and provider compatibility of one product build, as evidence beside it.

``compile_product`` calls :func:`topology_semantics` once. The result never enters the
ProductManifest: the obligations of the selected patterns are derived from the pinned catalogs and
listed with where they live, and Stage 11 judges the provider record. What a topology declares
through the candidate inputs (``passes/topology_inputs.py``) is read only with the candidate; without
it every obligation is a residual and the provider record is empty.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..engine.canonical import digest
from ..engine.errors import SemanticCompilerError, StructuralValidationFailed
from ..passes.pattern_port_obligations import (
    IR_SCHEMA_CATALOG,
    SOURCE_FIELD_OPERATORS,
    derivation_report,
    derivation_revision,
    derive_port_obligations,
    load_pinned_inputs,
    selection_from_topology,
)
from ..passes.topology_inputs import (
    COORDINATE,
    PLACEABLE_SOURCE_FIELDS,
    ProviderAuthority,
    TopologyInputsCandidate,
    declares_candidate_inputs,
    declares_pattern_roles,
    names_a_provider,
    resolve_pattern_roles,
    resolve_providers,
)
from ..passes.validate import schema_violations

PATTERN_OBLIGATIONS_SCHEMA = "l9.semantic-compiler.pattern-obligations/v1"
PROVIDER_RECORD_SCHEMA = "l9.semantic-compiler.provider-compatibility/v1"
COMPILER_OWNED = "compiler_owned_not_admitted"

# Derivation states of the obligation record.
DERIVED = "derived"
NOT_SELECTED = "no_pattern_selected"
UNRESOLVED = "unresolved"
# Applicability of the provider record; only JUDGED carries verdicts.
JUDGED = "judged"
NOT_APPLICABLE = "not_applicable"
INPUTS_UNDECLARED = "inputs_undeclared"
AUTHORITY_UNRESOLVED = "authority_unresolved"

_BINDING_CATALOG = "binding_catalog.yaml"
_TECHNOLOGY_CATALOG = "technology_capabilities.yaml"


@dataclass(frozen=True)
class TopologySemantics:
    pattern_obligations: dict[str, Any]
    provider_compatibility: dict[str, Any]
    # ``topology_input:<code>:<where>`` for every refusal; each makes the topology invalid.
    refusals: tuple[str, ...]


def topology_semantics(
    topology: Mapping[str, Any],
    *,
    topology_digest: str,
    lock: Mapping[str, Any],
    lock_root: Path,
    catalog: Callable[[str], Mapping[str, Any] | None],
    resolved_contracts: set[str] | None,
    candidate: TopologyInputsCandidate | None,
) -> TopologySemantics:
    """*catalog* returns a pinned catalog of *lock* by name, or None when it does not resolve."""
    obligations, refused = _pattern_obligations(
        topology, topology_digest, lock, lock_root, catalog, candidate
    )
    providers: dict[str, Any] = {}
    if candidate is not None:
        providers = _provider_record(topology, catalog, resolved_contracts, candidate)
        refused = [*providers.get("refusals", []), *refused]
    return TopologySemantics(
        obligations,
        providers,
        tuple(f"topology_input:{r['code']}:{r['at']}" for r in refused),
    )


def consumed_label(
    topology: Mapping[str, Any], candidate: TopologyInputsCandidate | None
) -> dict[str, Any] | None:
    """The pending-admission label, only when the candidate changed what was read."""
    if candidate is None or not declares_candidate_inputs(topology):
        return None
    return copy.deepcopy(dict(candidate.label))


def _pattern_obligations(
    topology: Mapping[str, Any],
    topology_digest: str,
    lock: Mapping[str, Any],
    lock_root: Path,
    catalog: Callable[[str], Mapping[str, Any] | None],
    candidate: TopologyInputsCandidate | None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    selection = selection_from_topology(topology)
    record: dict[str, Any] = {
        "schema": PATTERN_OBLIGATIONS_SCHEMA,
        "status": COMPILER_OWNED,
        "product_ref": (topology.get("product") or {}).get("id"),
        "derivation": {"status": NOT_SELECTED},
        "port_obligation_ir": None,
        "placements": [],
        "residual_obligations": [],
    }
    if not selection:
        roles = _roles(topology, {}, candidate)
        return _sealed(record), roles["refusals"]
    try:
        revision = derivation_revision(lock)
        patterns, profiles = load_pinned_inputs(lock, lock_root, revision)
        ir = derive_port_obligations(
            pattern_catalog=patterns,
            derivation_profiles=profiles,
            selection=selection,
            subject={
                "product_ref": record["product_ref"],
                "topology_digest": topology_digest,
            },
            authority_revision=revision,
        )
        schema = catalog(IR_SCHEMA_CATALOG)
        violations = schema_violations(ir, dict(schema)) if schema is not None else []
        if violations:
            raise StructuralValidationFailed(
                "the derived port-obligation IR does not satisfy its pinned schema",
                diagnostics={"violations": violations},
            )
    except SemanticCompilerError as exc:
        # Evidence, never a gate: a product whose lock does not carry the derivation catalogs, or
        # that selects a pattern they do not admit, builds exactly as it did.
        record["derivation"] = {
            "status": UNRESOLVED,
            "message": str(exc),
            "diagnostics": dict(getattr(exc, "diagnostics", None) or {}),
        }
        if candidate is not None and declares_pattern_roles(topology):
            # Declared, and neither placed nor refused: no pattern record is available to decide.
            record["derivation"]["pattern_role_refs"] = "undecided"
        return _sealed(record), []
    record["derivation"] = {
        "status": DERIVED,
        "schema_validation": "pass" if schema is not None else "not_pinned_in_lock",
        **{
            key: value
            for key, value in derivation_report(ir, pattern_catalog=patterns).items()
            if key in ("patterns", "counts")
        },
    }
    record["port_obligation_ir"] = ir
    roles = _roles(topology, patterns, candidate)
    placed = {tuple(p[k] for k in COORDINATE): p for p in roles["placements"]}
    for obligation in ir["obligations"]:
        placement = placed.get(tuple(obligation[k] for k in COORDINATE))
        if placement is not None:
            record["placements"].append(
                {
                    "obligation_ref": obligation["obligation_id"],
                    "applies_to": list(placement["applies_to"]),
                }
            )
            continue
        record["residual_obligations"].append(
            {
                "id": obligation["obligation_id"],
                "kind": f"pattern_{SOURCE_FIELD_OPERATORS[obligation['source_field']][1]}",
                "pattern_ref": obligation["pattern_ref"],
                "source_field": obligation["source_field"],
                "item": obligation["item"],
                "reason": _residual_reason(obligation["source_field"], candidate),
                "result": UNRESOLVED,
            }
        )
    return _sealed(record), roles["refusals"]


def _residual_reason(
    source_field: str, candidate: TopologyInputsCandidate | None
) -> str:
    if source_field in PLACEABLE_SOURCE_FIELDS:
        return (
            "no_port_or_adapter_declares_it"
            if candidate is not None
            else "no_admitted_field_places_it"
        )
    if SOURCE_FIELD_OPERATORS[source_field][0] == "forbidden_surface":
        return "a_forbidden_use_is_placed_nowhere"
    if SOURCE_FIELD_OPERATORS[source_field][1] == "edge":
        return "an_edge_follows_from_the_roles_at_its_ends"
    return "its_source_field_has_no_placement"


def _roles(
    topology: Mapping[str, Any],
    patterns: Mapping[str, Any],
    candidate: TopologyInputsCandidate | None,
) -> dict[str, Any]:
    if candidate is None:
        return {"refusals": [], "placements": []}
    return resolve_pattern_roles(topology, patterns)


def _sealed(record: dict[str, Any]) -> dict[str, Any]:
    record["summary"] = {
        "placed": len(record["placements"]),
        "residual": len(record["residual_obligations"]),
    }
    record["realization"] = {
        "status": "not_claimed",
        "reason": (
            "a placement says which port or adapter carries an obligation, a residual that none "
            "does; neither says that the obligation holds"
        ),
    }
    record["document_digest"] = digest(record)
    return record


def _provider_record(
    topology: Mapping[str, Any],
    catalog: Callable[[str], Mapping[str, Any] | None],
    resolved_contracts: set[str] | None,
    candidate: TopologyInputsCandidate,
) -> dict[str, Any]:
    record: dict[str, Any] = {
        "schema": PROVIDER_RECORD_SCHEMA,
        "status": COMPILER_OWNED,
        "pending_admission": copy.deepcopy(dict(candidate.label)),
    }
    catalogs = {n: catalog(n) for n in (_TECHNOLOGY_CATALOG, _BINDING_CATALOG)}
    missing = sorted(name for name, document in catalogs.items() if document is None)
    if missing:
        return {**record, "applicability": AUTHORITY_UNRESOLVED, "catalogs": missing}
    try:
        authority = ProviderAuthority.from_catalogs(
            catalogs[_TECHNOLOGY_CATALOG] or {}, catalogs[_BINDING_CATALOG] or {}
        )
    except SemanticCompilerError as exc:
        # A replay revision older than the admitted tiers has no evaluation to run.
        return {**record, "applicability": AUTHORITY_UNRESOLVED, "message": str(exc)}
    found = resolve_providers(
        topology, authority, resolved_contracts=resolved_contracts or ()
    )
    if any(found[key] for key in ("refusals", "entries", "port_capabilities_unjudged")):
        applicability = JUDGED
    elif names_a_provider(topology):
        applicability = INPUTS_UNDECLARED
    else:
        applicability = NOT_APPLICABLE
    return {**record, "applicability": applicability, **found}
