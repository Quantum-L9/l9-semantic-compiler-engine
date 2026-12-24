"""Obligation-to-binding token diagnostic over ``l9.port-obligation-ir/v1`` (scu-2026-12 A4).

A diagnostic, never a placement. It reports where an obligation's token also appears in a declared
binding or topology field. Equal strings do not say that a port or adapter carries an obligation
(L9-COMPAT-001), so no build path reads this result: placement comes only from a topology's declared
pattern roles (``passes/topology_inputs.py``, ``product/pattern_obligations.py``).

Resolves each obligation that :mod:`pattern_port_obligations` derived against the EXISTING
qualified bindings of the pinned ``l9.binding-catalog/global@1``, and against the subject's
declared ProductTopology, giving exactly one status per obligation:

* ``DECLARED`` — with the binding ids (or, for ``forbidden_surface``, the topology fields) whose
  declarations cover it and the field-level trace;
* ``UNSATISFIED`` — the declared evidence contradicts or cannot meet the obligation;
* ``UNRESOLVED`` — the declared evidence neither establishes nor refutes it.

Every status is read from declarations only (phase 2): nothing here observes a realized artifact,
so no record claims that an obligation is satisfied. ``DECLARED`` means "declared by an applicable
binding" or, for a ``forbidden_surface``, "declared absent"; a phase-3 consumer binds an
independent realization receipt before anything is called satisfied (PHASE-AUDIT F2-3).

Matching is by exact normalized token equality between an obligation's value and a declared
field (a key or a scalar value) of a binding or of the topology. Nothing is fuzzy, inferred,
or keyed on a product, pattern or binding id; no binding, binding kind or registry is added.

Binding applicability uses only declared fields:

* a binding that declares ``applies_to`` applies when each declared key equals the topology's
  corresponding declared field (``product_kind`` is the topology's ``product.kind``); an
  ``applies_to`` key without a declared topology counterpart leaves the binding not applicable
  and is reported;
* a ``provider``-class binding applies when its ``provider.technology`` equals a provider the
  topology declares under ``providers.allowed``;
* any other binding maps IR classes, not a product, and is not applicable to a product subject.

Status rules:

* ``structural_requirement`` and ``capability_requirement``: DECLARED when an applicable binding
  declares the obligation token; UNRESOLVED when applicable bindings exist but none declares it;
  UNSATISFIED when no binding of the catalog applies to the subject at all.
* ``forbidden_surface``: DECLARED only when the topology declares the token in a forbidden or
  prohibited list (declared absence) and nowhere else; UNSATISFIED when the topology declares
  the token outside such lists (declared presence); UNRESOLVED otherwise. Absence of evidence is
  never a declaration of absence.

The input IR is admitted; the old A3 gate token is accepted and changes nothing.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

from ..engine.canonical import digest
from ..engine.errors import InvalidRequest, UnresolvedReference, UnsatisfiedPrecondition
from .pattern_port_obligations import IR_SCHEMA, port_obligation_gate

BINDING_CATALOG_ARTIFACT = "l9.binding-catalog/global@1"
BINDING_CATALOG = "binding_catalog.yaml"
SATISFACTION_KIND = "port_obligation_binding_satisfaction"
# /v3 reads the admitted IR's fields and names itself a diagnostic; /v2 read the pending IR.
SATISFACTION_SCHEMA = "l9.semantic-compiler.port-obligation-binding-satisfaction/v3"
ROLE = "diagnostic_never_placement"

# PHASE-AUDIT F2-3: a status read from declarations is DECLARED, never SATISFIED.
DECLARED = "DECLARED"
UNSATISFIED = "UNSATISFIED"
UNRESOLVED = "UNRESOLVED"
_FORBIDDEN_OPERATOR = "forbidden_surface"
# A declared applies_to key -> the topology field path it is compared with.
_APPLIES_TO_TOPOLOGY_FIELDS: dict[str, tuple[str, ...]] = {
    "product_kind": ("product", "kind")
}
# A list held under a key whose name contains one of these declares absence.
_ABSENCE_KEY_MARKERS = ("forbidden", "prohibited")
_TOKEN_SEPARATORS = re.compile(r"[\s\-./:]+")


def normalize_token(value: Any) -> str | None:
    """The exact comparison form of a declared scalar: lower case, separators as ``_``."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    text = _TOKEN_SEPARATORS.sub("_", str(value).strip().lower()).strip("_")
    return text or None


def _key_affirms(value: Any) -> bool:
    """Whether a mapping value makes its key a declaration of the key's own token.

    Fail closed (CTO decision on audit F120-3): only the boolean literal ``True`` does. Every other
    value — any string, number, ``None``, ``False`` and any collection — is never a declaration by
    key name and so never SATISFIES an obligation or marks a surface present; such obligations stay
    UNRESOLVED. A key name is never a declaration on its own (L9-COMPAT-001), and a value whose
    meaning is not the explicit boolean affirmation is not evidence for it (L9-UNKNOWN-001).
    Declaration by VALUE is separate: a scalar field value equal to a token declares that token.
    """
    return value is True


def _declared_tokens(value: Any, path: str = "") -> Iterator[tuple[str, str]]:
    """Every (normalized token, field path) a declared document affirms: keys and scalars.

    A key is yielded only when its value affirms it (:func:`_key_affirms`); scalar values are
    yielded as declared, except negating ones.
    """
    if isinstance(value, Mapping):
        for key in sorted(value, key=str):
            child = f"{path}.{key}" if path else str(key)
            token = normalize_token(key)
            if token is not None and _key_affirms(value[key]):
                yield token, child
            yield from _declared_tokens(value[key], child)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _declared_tokens(item, f"{path}[{index}]")
    else:
        token = normalize_token(value)
        if token is not None:
            yield token, path


def _field(document: Any, path: tuple[str, ...]) -> tuple[bool, Any]:
    for key in path:
        if not isinstance(document, Mapping) or key not in document:
            return False, None
        document = document[key]
    return True, document


def _binding_applicability(
    binding: Mapping, topology: Mapping
) -> tuple[bool, list[dict]]:
    """Whether *binding* applies to the subject, with the declared fields that decided it."""
    trace: list[dict] = []
    applies_to = binding.get("applies_to")
    if isinstance(applies_to, Mapping) and applies_to:
        for key in sorted(applies_to, key=str):
            topology_path = _APPLIES_TO_TOPOLOGY_FIELDS.get(str(key))
            if topology_path is None:
                trace.append(
                    {
                        "binding_field": f"applies_to.{key}",
                        "status": UNRESOLVED,
                        "reason": "applies_to_key_has_no_declared_topology_counterpart",
                    }
                )
                return False, trace
            present, value = _field(topology, topology_path)
            matched = present and normalize_token(value) == normalize_token(
                applies_to[key]
            )
            trace.append(
                {
                    "binding_field": f"applies_to.{key}",
                    "topology_field": ".".join(topology_path),
                    "matched": matched,
                }
            )
            if not matched:
                return False, trace
        return True, trace
    if binding.get("class") == "provider":
        present, technology = _field(binding, ("provider", "technology"))
        allowed = (
            (topology.get("providers") or {}).get("allowed")
            if isinstance(topology.get("providers"), Mapping)
            else None
        )
        if present and isinstance(allowed, list):
            wanted = normalize_token(technology)
            for index, entry in enumerate(allowed):
                provider = entry.get("provider") if isinstance(entry, Mapping) else None
                if wanted is not None and normalize_token(provider) == wanted:
                    trace.append(
                        {
                            "binding_field": "provider.technology",
                            "topology_field": f"providers.allowed[{index}].provider",
                            "matched": True,
                        }
                    )
                    return True, trace
        trace.append(
            {
                "binding_field": "provider.technology",
                "topology_field": "providers.allowed",
                "matched": False,
            }
        )
        return False, trace
    trace.append({"reason": "binding_declares_no_product_applicability"})
    return False, trace


def _topology_token_index(topology: Mapping) -> dict[str, dict[str, list[str]]]:
    """token -> {"absence": [paths], "presence": [paths]} over the declared topology."""
    index: dict[str, dict[str, list[str]]] = {}

    def visit(value: Any, path: str, in_absence: bool) -> None:
        if isinstance(value, Mapping):
            for key in sorted(value, key=str):
                child = f"{path}.{key}" if path else str(key)
                absence = in_absence or any(
                    m in str(key).lower() for m in _ABSENCE_KEY_MARKERS
                )
                token = normalize_token(key)
                # A key declares presence only when its value affirms it; a negated or unknown
                # value is neither presence nor proven absence.
                if token is not None and not absence and _key_affirms(value[key]):
                    index.setdefault(token, {"absence": [], "presence": []})[
                        "presence"
                    ].append(child)
                visit(value[key], child, absence)
        elif isinstance(value, list):
            for i, item in enumerate(value):
                visit(item, f"{path}[{i}]", in_absence)
        else:
            token = normalize_token(value)
            if token is not None:
                index.setdefault(token, {"absence": [], "presence": []})[
                    "absence" if in_absence else "presence"
                ].append(path)

    visit(topology, "", False)
    return index


def _forbidden_status(token: str, topology_index: Mapping) -> dict:
    found = topology_index.get(token, {"absence": [], "presence": []})
    if found["presence"]:
        return {
            "status": UNSATISFIED,
            "reason": "surface_declared_present_in_topology",
            "evidence": [{"topology_field": p} for p in found["presence"]],
        }
    if found["absence"]:
        return {
            "status": DECLARED,
            "reason": "surface_declared_absent_in_topology",
            "evidence": [{"topology_field": p} for p in found["absence"]],
        }
    return {
        "status": UNRESOLVED,
        "reason": "no_declared_evidence_of_absence",
        "evidence": [],
    }


def resolve_binding_satisfaction(
    *,
    port_obligation_ir: Mapping[str, Any],
    binding_catalog: Mapping[str, Any],
    topology: Mapping[str, Any] | None,
    pending_admission_gate: str | None = None,
) -> dict:
    """One satisfaction record per obligation of *port_obligation_ir*."""
    port_obligation_gate(pending_admission_gate)
    if port_obligation_ir.get("schema") != IR_SCHEMA:
        raise InvalidRequest(
            "binding satisfaction consumes l9.port-obligation-ir/v1",
            diagnostics={"schema": port_obligation_ir.get("schema")},
        )
    if not isinstance(topology, Mapping):
        raise UnsatisfiedPrecondition(
            "binding satisfaction requires the subject's declared ProductTopology",
            diagnostics={"precondition": "declared_product_topology"},
        )
    if binding_catalog.get("artifact_id") != BINDING_CATALOG_ARTIFACT or not isinstance(
        binding_catalog.get("bindings"), list
    ):
        raise UnresolvedReference(
            "the binding catalog is not the pinned catalog",
            diagnostics={"catalog": BINDING_CATALOG},
        )
    bindings: list[Mapping] = []
    seen: set[str] = set()
    for position, binding in enumerate(binding_catalog["bindings"]):
        binding_id = binding.get("id") if isinstance(binding, Mapping) else None
        if not isinstance(binding_id, str) or not binding_id or binding_id in seen:
            raise InvalidRequest(
                "a binding has no unique id",
                diagnostics={"catalog": BINDING_CATALOG, "index": position},
            )
        seen.add(binding_id)
        bindings.append(binding)

    applicability = []
    applicable: list[tuple[str, int, dict[str, list[str]]]] = []
    for position, binding in enumerate(bindings):
        applies, trace = _binding_applicability(binding, topology)
        applicability.append(
            {"binding_id": binding["id"], "applicable": applies, "trace": trace}
        )
        if applies:
            tokens: dict[str, list[str]] = {}
            for token, path in _declared_tokens(binding):
                tokens.setdefault(token, []).append(path)
            applicable.append((binding["id"], position, tokens))
    topology_index = _topology_token_index(topology)

    records = []
    for obligation in port_obligation_ir.get("obligations") or []:
        obligation_token = normalize_token(obligation.get("item"))
        record: dict[str, Any] = {
            "obligation_id": obligation["obligation_id"],
            "operator": obligation["operator"],
            "token": obligation_token,
        }
        if obligation_token is None:
            record.update(
                status=UNRESOLVED, reason="obligation_value_not_a_token", evidence=[]
            )
        elif obligation["operator"] == _FORBIDDEN_OPERATOR:
            record.update(_forbidden_status(obligation_token, topology_index))
        elif not applicable:
            record.update(
                status=UNSATISFIED,
                reason="no_catalog_binding_applies_to_the_subject",
                evidence=[],
            )
        else:
            matches = [
                {
                    "binding_id": binding_id,
                    "binding_field": path,
                    "json_pointer": f"/bindings/{position}",
                }
                for binding_id, position, tokens in applicable
                for path in tokens.get(obligation_token, [])
            ]
            if matches:
                record.update(
                    status=DECLARED,
                    reason="applicable_binding_declares_the_obligation_token",
                    binding_ids=sorted({m["binding_id"] for m in matches}),
                    evidence=matches,
                )
            else:
                record.update(
                    status=UNRESOLVED,
                    reason="no_applicable_binding_declares_the_obligation_token",
                    candidate_binding_ids=sorted(b for b, _, _ in applicable),
                    evidence=[],
                )
        record["obligation_trace"] = {
            key: obligation.get(key) for key in ("pattern_ref", "source_field", "item")
        }
        records.append(record)

    counts: dict[str, int] = {DECLARED: 0, UNSATISFIED: 0, UNRESOLVED: 0}
    for record in records:
        counts[record["status"]] += 1
    result = {
        "kind": SATISFACTION_KIND,
        "schema": SATISFACTION_SCHEMA,
        "role": ROLE,
        "canonical": False,
        "port_obligation_ir_digest": digest(port_obligation_ir),
        "binding_catalog": {
            "artifact_id": BINDING_CATALOG_ARTIFACT,
            "semantic_digest": digest(binding_catalog),
        },
        "subject": port_obligation_ir.get("subject"),
        "binding_applicability": applicability,
        "records": records,
        "counts": counts,
    }
    result["digest"] = digest(result)
    return result


def resolve_from_lock(
    *,
    lock: Mapping[str, Any],
    lock_root: Path,
    port_obligation_ir: Mapping[str, Any],
    topology: Mapping[str, Any] | None,
    pending_admission_gate: str | None = None,
) -> dict:
    """Resolve against the lock's exact pinned binding catalog."""
    from ..product.compiler import _pinned_catalog

    catalog = _pinned_catalog(dict(lock), lock_root, BINDING_CATALOG)
    if catalog is None:
        raise UnresolvedReference(
            "the pinned binding catalog does not resolve",
            diagnostics={"catalog": BINDING_CATALOG},
        )
    return resolve_binding_satisfaction(
        port_obligation_ir=port_obligation_ir,
        binding_catalog=catalog,
        topology=topology,
        pending_admission_gate=pending_admission_gate,
    )
