"""Obligation-to-binding satisfaction for ``port_obligation_ir`` (scu-2026-12 A4).

Resolves each obligation that :mod:`pattern_port_obligations` derived against the EXISTING
qualified bindings of the pinned ``l9.binding-catalog/global@1``, and against the subject's
declared ProductTopology, giving exactly one status per obligation:

* ``SATISFIED`` — with the binding ids (or, for ``forbidden_surface``, the topology fields) that
  satisfy it and the field-level trace;
* ``UNSATISFIED`` — the declared evidence contradicts or cannot meet the obligation;
* ``UNRESOLVED`` — the declared evidence neither establishes nor refutes it.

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

* ``structural_requirement`` and ``capability_requirement``: SATISFIED when an applicable binding
  declares the obligation token; UNRESOLVED when applicable bindings exist but none declares it;
  UNSATISFIED when no binding of the catalog applies to the subject at all.
* ``forbidden_surface``: SATISFIED only when the topology declares the token in a forbidden or
  prohibited list (declared absence) and nowhere else; UNSATISFIED when the topology declares
  the token outside such lists (declared presence); UNRESOLVED otherwise. Absence of evidence is
  never satisfaction.

Output is produced only behind the A3 pending-admission gate and records pending admission.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

from ..engine.canonical import digest
from ..engine.errors import InvalidRequest, UnresolvedReference, UnsatisfiedPrecondition
from .pattern_port_obligations import (
    PENDING_ADMISSION_GATE,
    PORT_OBLIGATION_IR_KIND,
)

BINDING_CATALOG_ARTIFACT = "l9.binding-catalog/global@1"
BINDING_CATALOG = "binding_catalog.yaml"
SATISFACTION_KIND = "port_obligation_binding_satisfaction"
SATISFACTION_SCHEMA = (
    "l9.semantic-compiler.port-obligation-binding-satisfaction.pending/v1"
)

SATISFIED = "SATISFIED"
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


# L9's explicit Unknown marker. The compiler has no shared constant for it; it writes the literal
# "Unknown" for an unresolved coordinate (cli.py, _emit_failure and the compile failure path), and
# declared topologies carry it (for example identity_ref: Unknown in the State witness).
UNKNOWN_TOKEN = "Unknown"
# Values that are never evidence, compared after normalize_token (so case-insensitively):
# * negations of the key holding them;
# * L9's Unknown marker and this module's own status names, which report a verdict and never
#   declare anything (L9-UNKNOWN-001);
# * placeholders whose meaning is "not yet decided".
_NON_EVIDENCE_VALUES = frozenset(
    token
    for token in (
        normalize_token(value)
        for value in (
            "false",
            "no",
            "none",
            "absent",
            "disabled",
            "off",
            "null",
            UNKNOWN_TOKEN,
            SATISFIED,
            UNSATISFIED,
            UNRESOLVED,
            "tbd",
            "todo",
            "pending",
            "unspecified",
            "undetermined",
            "n/a",
        )
    )
    if token is not None
)
# The grammar of an affirming string: one identifier-like value such as a technology, a ref or a
# name (letters, digits and _ . : / @ + -, starting with a letter or digit), never prose. A string
# outside this grammar has no meaning this module can bound, so it never affirms.
_AFFIRMING_STRING = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/@+\-]*")


def _is_evidence(value: Any) -> bool:
    """Whether a scalar string is evidence at all (not a negation, Unknown, status or placeholder)."""
    token = normalize_token(value)
    return token is not None and token not in _NON_EVIDENCE_VALUES


def _key_affirms(value: Any) -> bool:
    """Whether a mapping value affirms its key as declared present.

    Affirming: ``True``, a non-empty mapping or list, and a string in the identifier-like grammar
    :data:`_AFFIRMING_STRING` that is evidence (:func:`_is_evidence`). Everything else does not:
    ``False``, ``None``, empty collections, negations, L9's Unknown marker, this module's status
    names, placeholders, prose, and values whose meaning is unknown here (numbers). A key is never a
    declaration on name alone (L9-COMPAT-001), and a contrary or unknown value is never counted as
    evidence for it (L9-UNKNOWN-001).
    """
    if value is True:
        return True
    if isinstance(value, (Mapping, list)):
        return bool(value)
    if isinstance(value, str):
        text = value.strip()
        return bool(_AFFIRMING_STRING.fullmatch(text)) and _is_evidence(text)
    return False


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
        if token is not None and token not in _NON_EVIDENCE_VALUES:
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
            if token is not None and token not in _NON_EVIDENCE_VALUES:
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
            "status": SATISFIED,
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
    if pending_admission_gate != PENDING_ADMISSION_GATE:
        raise UnsatisfiedPrecondition(
            "binding satisfaction over port_obligation_ir is pending admission; pass the gate",
            diagnostics={
                "precondition": "port_obligation_ir_pending_admission_gate",
                "gate": PENDING_ADMISSION_GATE,
            },
        )
    if port_obligation_ir.get("kind") != PORT_OBLIGATION_IR_KIND:
        raise InvalidRequest(
            "binding satisfaction consumes port_obligation_ir",
            diagnostics={"kind": port_obligation_ir.get("kind")},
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
        obligation_token = normalize_token(obligation.get("value"))
        record: dict[str, Any] = {
            "obligation_id": obligation["id"],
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
                    status=SATISFIED,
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
        record["obligation_trace"] = obligation.get("trace")
        records.append(record)

    counts: dict[str, int] = {SATISFIED: 0, UNSATISFIED: 0, UNRESOLVED: 0}
    for record in records:
        counts[record["status"]] += 1
    result = {
        "kind": SATISFACTION_KIND,
        "schema": SATISFACTION_SCHEMA,
        "admission": {
            "status": "pending_admission",
            "gate": PENDING_ADMISSION_GATE,
            "canonical": False,
        },
        "port_obligation_ir_digest": port_obligation_ir.get("obligation_digest"),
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
