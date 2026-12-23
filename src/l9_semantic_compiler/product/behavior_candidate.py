"""The candidate behavior-contract authority: one unadmitted revision, read under one named gate.

``l9.schema/behavior-contract@1``, ``l9.binding/python-behavior@1`` and the target bindings that map
generated behavior are not admitted (docs/adr/0019). This is the only way to read them. The admitted pin
is never moved: the ProductManifest is still built and locked at it, the ImplementationIR contract is
the admitted one, and everything produced here carries the pending-admission label. Nothing under it is
admitted or operationally realized, and no admitted consumer reads it.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass, replace
from typing import Any

from ..engine.errors import InvalidRequest, InvalidSpec, RevisionMismatch
from ..passes.behavior_contract import (
    BEHAVIOR_CONTRACT_PENDING_ADMISSION,
    BEHAVIOR_CONTRACT_PENDING_ADMISSION_GATE,
    BEHAVIOR_CONTRACT_SCHEMA,
    BEHAVIOR_CONTRACT_SCHEMA_ARTIFACT,
    IMPLEMENTED_RULES,
)
from ..passes.implementation import (
    IMPLEMENTATION_IR_V3_SCHEMA,
    IMPLEMENTATION_IR_V3_SCHEMA_ARTIFACT,
    V3_RULE_CHECKS,
    binding_consumes_ir_v2,
    binding_consumes_ir_v3,
)
from ..passes.python_behavior import PYTHON_BEHAVIOR_BINDING, require_behavior_binding
from .compiler import (
    _BINDING_CATALOG,
    _CANONICAL_AUTHORITY_REVISION,
    _CANONICAL_CATALOG_PINS,
    _CANONICAL_CATALOG_ROOT,
    _IMPLEMENTATION_IR_SCHEMA_CATALOG,
    _PRODUCT_TOPOLOGY_SCHEMA_CATALOG,
    _SHA1_REVISION,
    _TECHNOLOGY_CAPABILITIES_CATALOG,
    ImplementationV2Candidate,
    _candidate_catalog,
    _canonical_blob,
    _canonical_tree,
    _git_blob_sha,
    implementation_authority,
)

BEHAVIOR_CONTRACT_SCHEMA_CATALOG = "behavior_contract.schema.yaml"
IMPLEMENTATION_IR_V3_SCHEMA_CATALOG = "implementation_ir_v3.schema.yaml"
# Consumed from the admitted pin: each must be byte-identical at the candidate revision.
_UNCHANGED_CATALOGS = (
    _IMPLEMENTATION_IR_SCHEMA_CATALOG,
    _TECHNOLOGY_CAPABILITIES_CATALOG,
)


@dataclass(frozen=True)
class BehaviorCandidate(ImplementationV2Candidate):
    """The candidate Stage 14 and Stage 15 authority for generated behavior, and its label."""


def behavior_contract_gate(gate: Any) -> None:
    """The exact named gate, or a typed refusal (an unknown gate never silently compiles)."""
    if gate != BEHAVIOR_CONTRACT_PENDING_ADMISSION_GATE:
        raise InvalidRequest(
            "unknown pending-admission gate for l9.behavior-contract/v1",
            diagnostics={
                "gate": gate,
                "expected": BEHAVIOR_CONTRACT_PENDING_ADMISSION_GATE,
            },
        )


def behavior_candidate_from_flags(
    authority_lock_path,
    *,
    gate: Any,
    authority_root,
    candidate_revision: Any,
    target_binding: Any = None,
) -> BehaviorCandidate | None:
    """The candidate a command names, or None without a gate; its inputs alone are refused."""
    if gate is None and authority_root is None and candidate_revision is None:
        return None
    if gate is None:
        raise InvalidRequest(
            "a candidate authority is read only under the pending-admission gate",
            diagnostics={
                "candidate_authority_revision": candidate_revision,
                "candidate_authority_root": authority_root,
                "gate": BEHAVIOR_CONTRACT_PENDING_ADMISSION_GATE,
            },
        )
    return candidate_behavior_authority(
        authority_lock_path,
        gate=gate,
        authority_root=authority_root,
        candidate_revision=candidate_revision,
        target_binding=target_binding,
    )


def _require_schema(
    schema: Mapping[str, Any], artifact: str, const: str, rules: Collection[str]
) -> None:
    kind = ((schema.get("properties") or {}).get("schema") or {}).get("const")
    unknown = sorted(set(schema.get("semantic_rules") or ()) ^ set(rules))
    if schema.get("artifact_id") != artifact or kind != const or unknown:
        raise InvalidSpec(
            f"the candidate schema is not the {artifact} this compiler implements",
            diagnostics={
                "artifact_id": schema.get("artifact_id"),
                "schema_const": kind,
                "rules_not_implemented_or_missing": unknown,
            },
        )


def _require_topology_schema(schema: Mapping[str, Any]) -> None:
    """The candidate topology schema names behavior contracts the way this compiler reads them."""
    contracts = ((schema.get("properties") or {}).get("contracts") or {}).get("fields")
    behavior = ((contracts or {}).get("behavior") or {}).get("items") or {}
    entry = (schema.get("interface_behavior") or {}).get("field") or {}
    resolution = (schema.get("product_file_resolution") or {}).get("applies_to") or []
    if (
        schema.get("artifact_id")
        != _CANONICAL_CATALOG_PINS[_PRODUCT_TOPOLOGY_SCHEMA_CATALOG][0]
        or behavior.get("fields")
        != {"ref": "semantic_ref", "digest": "semantic_digest"}
        or entry != {"behavior_contract_ref": "semantic_ref"}
        or "properties.contracts.fields.behavior" not in resolution
    ):
        raise InvalidSpec(
            "the candidate topology schema does not name behavior contracts as {ref, digest} files",
            diagnostics={"artifact_id": schema.get("artifact_id")},
        )


def candidate_behavior_authority(
    authority_lock_path,
    *,
    gate: Any,
    authority_root,
    candidate_revision: Any,
    target_binding: Any = None,
) -> BehaviorCandidate:
    """The behavior-contract candidate authority, under the named gate only.

    Reads the behavior-contract schema, the binding catalog and the topology schema at
    *candidate_revision* from the object store at *authority_root*. The schema's rules and the
    behavior binding's text must be the ones this compiler implements. The ImplementationIR contract
    and the technology catalog stay the admitted ones and must be byte-identical there.

    With a *target_binding* whose own rules consume ``l9.implementation-ir/v3``, the contract is the
    candidate ``l9.schema/implementation-ir@3`` read at the same revision (docs/adr/0020). One that
    consumes the admitted ``@2`` maps no generated behavior and is refused: it is built without a gate.
    """
    behavior_contract_gate(gate)
    if (
        authority_root is None
        or not isinstance(candidate_revision, str)
        or not _SHA1_REVISION.match(candidate_revision)
    ):
        raise InvalidRequest(
            "the behavior candidate is read only from an authority root at an exact revision",
            diagnostics={
                "authority_root": authority_root is not None,
                "candidate_revision": candidate_revision,
            },
        )
    admitted = implementation_authority(authority_lock_path)
    store, tree = _canonical_tree(authority_root, candidate_revision)
    schema, schema_record = _candidate_catalog(
        store, tree, BEHAVIOR_CONTRACT_SCHEMA_CATALOG, candidate_revision
    )
    _require_schema(
        schema,
        BEHAVIOR_CONTRACT_SCHEMA_ARTIFACT,
        BEHAVIOR_CONTRACT_SCHEMA,
        IMPLEMENTED_RULES,
    )
    topology, topology_record = _candidate_catalog(
        store, tree, _PRODUCT_TOPOLOGY_SCHEMA_CATALOG, candidate_revision
    )
    _require_topology_schema(topology)
    bindings, binding_record = _candidate_catalog(
        store, tree, _BINDING_CATALOG, candidate_revision
    )
    if bindings.get("artifact_id") != _CANONICAL_CATALOG_PINS[_BINDING_CATALOG][0]:
        raise InvalidSpec(
            "candidate binding catalog is not the canonical binding catalog",
            diagnostics={"artifact_id": bindings.get("artifact_id")},
        )
    records = [schema_record, topology_record, binding_record]
    contract = admitted.schema
    unchanged_catalogs: tuple[str, ...] = _UNCHANGED_CATALOGS
    selected = replace(admitted, binding_catalog=bindings).binding(target_binding)
    if binding_consumes_ir_v2(selected):
        raise InvalidRequest(
            "this target binding lowers the admitted l9.implementation-ir/v2 and generates no "
            "behavior; it is built without a pending-admission gate",
            diagnostics={"binding_ref": target_binding, "gate": gate},
        )
    if binding_consumes_ir_v3(selected):
        contract, contract_record = _candidate_catalog(
            store, tree, IMPLEMENTATION_IR_V3_SCHEMA_CATALOG, candidate_revision
        )
        _require_schema(
            contract,
            IMPLEMENTATION_IR_V3_SCHEMA_ARTIFACT,
            IMPLEMENTATION_IR_V3_SCHEMA,
            V3_RULE_CHECKS,
        )
        records.append(contract_record)
        unchanged_catalogs = (_TECHNOLOGY_CAPABILITIES_CATALOG,)
    unchanged = []
    for name in unchanged_catalogs:
        raw = _canonical_blob(store, tree, name)
        pin = _CANONICAL_CATALOG_PINS[name][1]
        if raw is None or _git_blob_sha(raw) != pin:
            raise RevisionMismatch(
                "an admitted catalog differs at the candidate revision; it is not consumed",
                diagnostics={
                    "catalog": name,
                    "admitted_blob_sha": pin,
                    "candidate_revision": candidate_revision,
                },
            )
        unchanged.append(
            {
                "catalog": f"{_CANONICAL_CATALOG_ROOT}/{name}",
                "blob_sha": pin,
                "authority_status": "admitted",
            }
        )
    authority = replace(
        admitted,
        revision=candidate_revision,
        schema=contract,
        binding_catalog=bindings,
        behavior_schema=schema,
    )
    require_behavior_binding(authority.binding(PYTHON_BEHAVIOR_BINDING))
    label = {
        "gate": BEHAVIOR_CONTRACT_PENDING_ADMISSION_GATE,
        "status": BEHAVIOR_CONTRACT_PENDING_ADMISSION,
        "admitted": False,
        "operational_realization": "not_claimed",
        "admitted_authority_revision": _CANONICAL_AUTHORITY_REVISION,
        "manifest_authority_revision": admitted.revision,
        "candidate_authority_revision": candidate_revision,
        "candidate_catalogs": records,
        "admitted_catalogs": unchanged,
    }
    return BehaviorCandidate(authority, label)


__all__ = [
    "BEHAVIOR_CONTRACT_SCHEMA_CATALOG",
    "IMPLEMENTATION_IR_V3_SCHEMA_CATALOG",
    "BehaviorCandidate",
    "behavior_candidate_from_flags",
    "behavior_contract_gate",
    "candidate_behavior_authority",
]
