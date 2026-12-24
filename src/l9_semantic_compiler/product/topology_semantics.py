"""Pattern obligations and provider compatibility of one product build, as evidence beside it.

``compile_product`` calls :func:`topology_semantics` once. The result never enters the
ProductManifest: the obligations of the selected patterns are derived from the pinned catalogs and
listed with where they live, and Stage 11 judges the provider record. What a topology declares
through the candidate inputs (``passes/topology_inputs.py``) is read only with the candidate; without
it every obligation is a residual and the provider record is empty.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Callable, Hashable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from ..engine.canonical import digest
from ..engine.errors import (
    InvalidSpec,
    SemanticCompilerError,
    StructuralValidationFailed,
    UnresolvedReference,
)
from ..passes.pattern_port_obligations import (
    IR_SCHEMA_CATALOG,
    PATTERN_DERIVATION_CATALOG_PINS,
    SOURCE_FIELD_OPERATORS,
    derivation_report,
    derivation_revision,
    derive_port_obligations,
    load_pinned_inputs,
    pinned_input_problem,
    replays_before_derivation,
    selection_from_topology,
)
from ..passes.provider_compatibility import INCOMPATIBLE
from ..passes.topology_inputs import (
    COORDINATE,
    PLACEABLE_SOURCE_FIELDS,
    ProviderAuthority,
    TopologyInputsCandidate,
    declares_candidate_inputs,
    declares_pattern_roles,
    declares_provider_inputs,
    descriptive_fields,
    names_a_provider,
    resolve_pattern_roles,
    resolve_providers,
    unreadable_inputs,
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
# The lock group a derivation reads (``_OPTIONAL_LOCK_CATALOG_GROUPS``, ADR-0017).
_DERIVATION_GROUP = frozenset({*PATTERN_DERIVATION_CATALOG_PINS, IR_SCHEMA_CATALOG})


@dataclass(frozen=True)
class TopologySemantics:
    pattern_obligations: dict[str, Any]
    provider_compatibility: dict[str, Any]
    # ``topology_input:<code>:<where>`` for every refusal; each makes the topology invalid.
    refusals: tuple[str, ...]
    # ``pattern_role_refs_undecided:<reason>`` when a declared role is neither placed nor refused, and
    # ``provider_inputs_undecided:<reason>`` when no catalog could judge a declared provider input.
    undecided: tuple[str, ...] = ()
    # ``provider_incompatible:<adapter>:<port>`` for every entry decided incompatible. Stated here and
    # not only by Stage 11: a valid lock may carry no stage profile, and then no stage blocks.
    incompatible: tuple[str, ...] = ()
    # ``pattern_derivation:<catalog>:<problem>`` for every derivation catalog the lock names that does
    # not load. The one member that needs no candidate: it is a fact about the lock.
    unloaded: tuple[str, ...] = ()

    @property
    def candidate_decisions(self) -> tuple[str, ...]:
        """What the candidate fields decided against the product; empty without the candidate."""
        return (*self.refusals, *self.incompatible, *self.undecided)

    @property
    def unresolved(self) -> tuple[str, ...]:
        """What keeps the product unresolved."""
        return (*self.unloaded, *self.candidate_decisions)


def _yaml_repeated_key(text: str) -> tuple[str, int] | None:
    """The first repeated mapping key of *text* and its line.

    Reads the composed nodes, before a merge folds one mapping into another, and without recursion,
    so it reaches every mapping of every document that the parse accepts.
    """
    loader = yaml.SafeLoader(text)
    try:
        waiting = [loader.get_single_node()]
        seen: set[int] = set()
        while waiting:
            node = waiting.pop()
            if id(node) in seen or not isinstance(node, yaml.CollectionNode):
                continue
            seen.add(id(node))
            if isinstance(node, yaml.SequenceNode):
                waiting.extend(reversed(node.value))
                continue
            keys = set()
            for key_node, _ in node.value:
                kind = key_node.tag.removeprefix("tag:yaml.org,2002:")
                if kind in ("merge", "value"):
                    # ``<<`` and ``=`` construct nothing. ``=`` is that text; ``<<`` is no text key.
                    key: Any = key_node.value
                else:
                    key = loader.construct_object(key_node, deep=True)
                if not isinstance(key, Hashable):
                    continue  # An entry of ``!!omap`` or ``!!pairs``: no mapping has such a key.
                if (kind == "merge", key) in keys:
                    return str(key), key_node.start_mark.line + 1
                keys.add((kind == "merge", key))
            waiting.extend(value for _, value in reversed(node.value))
    finally:
        loader.dispose()
    return None


def require_unrepeated_keys(path: Any) -> None:
    """Refuse a topology that states a mapping key twice: the parser keeps the last one only.

    Only for a build under the gate. The parse that the build uses does not change.
    """
    text = Path(path).read_text(encoding="utf-8")

    def refuse(key: str, **where: Any) -> InvalidSpec:
        return InvalidSpec(
            f"the topology states the mapping key {key!r} twice",
            diagnostics={"repeated_key": key, **where},
        )

    def pairs(found: list[tuple[str, Any]]) -> dict[str, Any]:
        keys: dict[str, Any] = {}
        for key, value in found:
            if key in keys:
                raise refuse(key)
            keys[key] = value
        return keys

    if Path(path).suffix.lower() == ".json":
        try:
            json.loads(text, object_pairs_hook=pairs)
        except RecursionError as exc:
            raise InvalidSpec(
                "the topology is nested too deeply to look for repeated keys"
            ) from exc
        return
    repeated = _yaml_repeated_key(text)
    if repeated is not None:
        raise refuse(repeated[0], line=repeated[1])


def require_readable_inputs(topology: Mapping[str, Any]) -> None:
    """Refuse, by field, a declaration the gated reader would take for an absent one.

    Only for a build under the gate, before anything else reads the topology. Without the gate this
    module does not read these sections, and the pinned schema check of the build judges them.
    """
    problems = unreadable_inputs(topology)
    if problems:
        raise InvalidSpec(
            "the topology declares an input of the provider and role check in another shape",
            diagnostics={"problems": problems},
        )


def topology_semantics(
    topology: Mapping[str, Any],
    *,
    topology_digest: str,
    lock: Mapping[str, Any],
    lock_root: Path,
    catalog: Callable[[str], Mapping[str, Any] | None],
    resolved_contracts: set[str] | None,
    candidate: TopologyInputsCandidate | None,
    problem: Callable[[str], str | None] = lambda name: None,
) -> TopologySemantics:
    """*catalog* returns a pinned catalog of *lock* by name, or None when it does not resolve.

    *problem* says why it does not.
    """
    # The obligation record holds a decision made from a candidate field exactly when a role is
    # declared; otherwise it is the record of a build without the gate.
    roles_candidate = candidate if declares_pattern_roles(topology) else None
    unloaded = _unloaded_group(lock, lock_root, problem)
    obligations, refused, undecided = _pattern_obligations(
        topology,
        topology_digest,
        lock,
        lock_root,
        catalog,
        unloaded.get(IR_SCHEMA_CATALOG),
        roles_candidate,
    )
    providers: dict[str, Any] = {}
    if candidate is not None:
        providers = _provider_record(
            topology, catalog, problem, resolved_contracts, candidate
        )
        refused = [*providers.get("refusals", []), *refused]
        if providers[
            "applicability"
        ] == AUTHORITY_UNRESOLVED and declares_provider_inputs(topology):
            undecided = [
                *(f"provider_inputs_undecided:{r}" for r in providers["reasons"]),
                *undecided,
            ]
    return TopologySemantics(
        obligations,
        providers,
        tuple(f"topology_input:{r['code']}:{r['at']}" for r in refused),
        tuple(undecided),
        tuple(
            f"provider_incompatible:{e['adapter_ref']}:{e['port_ref']}"
            for e in providers.get("entries", [])
            if e["outcome"] == INCOMPATIBLE
        ),
        tuple(f"pattern_derivation:{name}:{why}" for name, why in unloaded.items()),
    )


def _unloaded_group(
    lock: Mapping[str, Any], lock_root: Path, problem: Callable[[str], str | None]
) -> dict[str, str]:
    """Each derivation catalog *lock* names that does not load, and why; empty when it names none.

    A lock derived before the group was carried names none of it, and a replay at a pin older than the
    derivation keeps what it had. Any other lock that names one member names the whole group. Only
    the IR schema may be absent, in a lock older than its pin, and the derivation then says that
    nothing validated its document.
    """
    sources = (lock.get("authority") or {}).get("current_global_sources") or {}
    named = _DERIVATION_GROUP & set(sources)
    if not named or replays_before_derivation(lock):
        return {}
    found = {
        name: pinned_input_problem(lock, lock_root, name)
        for name in PATTERN_DERIVATION_CATALOG_PINS
    }
    if IR_SCHEMA_CATALOG in named:
        found[IR_SCHEMA_CATALOG] = problem(IR_SCHEMA_CATALOG)
    return {name: why for name, why in sorted(found.items()) if why is not None}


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
    schema_problem: str | None,
    candidate: TopologyInputsCandidate | None,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[str]]:
    selection = selection_from_topology(topology)
    record: dict[str, Any] = {
        "schema": PATTERN_OBLIGATIONS_SCHEMA,
        "status": COMPILER_OWNED,
        "product_ref": (topology.get("product") or {}).get("id"),
        "derivation": {"status": NOT_SELECTED},
        "port_obligation_ir": None,
        "placements": [],
        "residual_obligations": [],
        **(
            {"pending_admission": copy.deepcopy(dict(candidate.label))}
            if candidate is not None
            else {}
        ),
    }
    if not selection:
        # Nothing is selected, so every well-formed role names a pattern that is not.
        return _sealed(record), _roles(topology, None, candidate)["refusals"], []
    patterns: Mapping[str, Any] | None = None
    try:
        revision = derivation_revision(lock)
        patterns, profiles = load_pinned_inputs(lock, lock_root, revision)
        if schema_problem is not None:
            raise UnresolvedReference(
                "a pinned derivation input does not resolve",
                diagnostics={"catalog": IR_SCHEMA_CATALOG, "reason": schema_problem},
            )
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
        # that selects a pattern they do not admit, builds exactly as it did. (A catalog the lock
        # does carry and that does not load is a gate: ``TopologySemantics.unloaded``.)
        record["derivation"] = {
            "status": UNRESOLVED,
            "message": str(exc),
            "diagnostics": dict(getattr(exc, "diagnostics", None) or {}),
        }
        # A role is judged as far as the topology, and the pattern catalog where it resolved, decide.
        # What is not refused has no derived obligation to place: the product stays unresolved.
        roles = _roles(topology, patterns, candidate)
        undecided = roles["undecided"] or roles["placements"]
        if not undecided:
            return _sealed(record), roles["refusals"], []
        record["derivation"]["undecided_roles"] = [
            {key: role[key] for key in (*COORDINATE, "applies_to")}
            for role in undecided
        ]
        reason = f"pattern_role_refs_undecided:{_undecided_reason(lock, exc)}"
        return _sealed(record), roles["refusals"], [reason]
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
    return _sealed(record), roles["refusals"], []


def _undecided_reason(lock: Mapping[str, Any], exc: SemanticCompilerError) -> str:
    """Why no role was judged: the lock group that is missing, else the derivation's own failure."""
    sources = (lock.get("authority") or {}).get("current_global_sources") or {}
    missing = sorted(_DERIVATION_GROUP - set(sources))
    if missing:
        state = "absent" if len(missing) == len(_DERIVATION_GROUP) else "incomplete"
        return f"optional_source_group_{state}:{','.join(missing)}"
    found = exc.diagnostics or {}
    if "reason" in found and "catalog" in found:
        return f"{found['reason']}:{found['catalog']}"
    return exc.typed_ref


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
    patterns: Mapping[str, Any] | None,
    candidate: TopologyInputsCandidate | None,
) -> dict[str, Any]:
    if candidate is None:
        return {"refusals": [], "placements": [], "undecided": []}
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
    problem: Callable[[str], str | None],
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
        reasons = [f"{name}:{problem(name) or 'does_not_resolve'}" for name in missing]
        return {**record, "applicability": AUTHORITY_UNRESOLVED, "reasons": reasons}
    try:
        authority = ProviderAuthority.from_catalogs(
            catalogs[_TECHNOLOGY_CATALOG] or {}, catalogs[_BINDING_CATALOG] or {}
        )
    except SemanticCompilerError as exc:
        # A replay revision older than the admitted tiers has no evaluation to run.
        return {
            **record,
            "applicability": AUTHORITY_UNRESOLVED,
            "reasons": [exc.typed_ref],
            "message": str(exc),
        }
    found = resolve_providers(
        topology, authority, resolved_contracts=resolved_contracts or ()
    )
    if any(found[key] for key in ("refusals", "entries", "port_capabilities_unjudged")):
        applicability = JUDGED
    elif found["unjudged"] or names_a_provider(topology):
        applicability = INPUTS_UNDECLARED
    else:
        applicability = NOT_APPLICABLE
    return {
        **record,
        "applicability": applicability,
        **found,
        "descriptive_fields": descriptive_fields(topology, candidate.schema),
    }
