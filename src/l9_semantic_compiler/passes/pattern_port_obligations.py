"""Pattern-to-port-obligation derivation (``l9.derivation/pattern-to-port-obligations@1``).

Lowers explicitly selected, admitted architecture patterns to ``port_obligation_ir`` under the
profile's three operators, generically:

* ``structural_requirement`` reads ``structure.nodes`` (roles), ``structure.edges``
  (``from``-``relation``->``to``) and ``structure.layers``;
* ``capability_requirement`` reads ``guarantees`` and ``architecture_obligations``;
* ``forbidden_surface`` reads ``forbidden``.

``preconditions`` is read as the applicability input (ARCH-PATTERN-008). It is reported, never
evaluated here: no canonical record binds a precondition to a ProductTopology slot.

Only those uniform fields are consumed, and only by field name. No code path names a pattern id,
a product, or a template. A field that is absent or not in its uniform shape yields an explicit
``UNRESOLVED`` entry, never a default pass or an empty result (L9-UNKNOWN-001). Any other field on
a pattern record, except the descriptive fields the ``semantic_compiler`` projection of the
catalog excludes, is non-uniform and reported as not consumed.

Derivation refuses without an explicit selection (``selected_pattern_identity``) and refuses a
selected id that the pinned catalog does not admit (``admitted_pattern``). A selection is never
inferred from code or topology shape.

``port_obligation_ir`` has no admitted ``ir_catalog`` registration yet; its registration is a
pending Foundation candidate. Every IR this module produces therefore carries
``admission.status: pending_admission`` and is produced only when the caller passes the exact
:data:`PENDING_ADMISSION_GATE` token. No ``l9.port-ir/v1`` record is produced.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ..engine.canonical import digest
from ..engine.errors import (
    AmbiguousSemantics,
    InvalidProfile,
    InvalidRequest,
    SemanticCompilerError,
    UnknownSemanticOperator,
    UnresolvedReference,
    UnsatisfiedPrecondition,
)
from ..engine.loader import load_document

DERIVATION_PROFILE_REF = "l9.derivation/pattern-to-port-obligations@1"
PATTERN_CATALOG_ARTIFACT = "l9.architecture-patterns/global@1"
DERIVATION_PROFILES_ARTIFACT = "l9.derivation-profiles/global@1"
PORT_OBLIGATION_IR_KIND = "port_obligation_ir"
IR_SCHEMA = "l9.semantic-compiler.port-obligation-ir.pending/v1"

# The named gate behind which port_obligation_ir is produced. Its value names the state honestly:
# the IR class is a pending Foundation candidate, not an admitted ir_catalog entry.
PENDING_ADMISSION_GATE = (
    "l9.semantic-compiler.gate/port-obligation-ir-pending-foundation-admission@1"
)

UNRESOLVED = "UNRESOLVED"
# The profile's `requires` entries this module enforces; each names the refusal it raises.
REQUIREMENT_SELECTED_PATTERN_IDENTITY = "selected_pattern_identity"
REQUIREMENT_ADMITTED_PATTERN = "admitted_pattern"

# Lock keys (catalog file names) of the two pinned inputs.
PATTERN_CATALOG = "architecture_patterns.yaml"
DERIVATION_PROFILES_CATALOG = "derivation_profiles.yaml"

# Exact admitted Quantum-L9/.github coordinates of the two inputs, at the compiler's canonical
# authority revision (both blobs are byte-identical at .github main 7ed3ac5): lock key ->
# (artifact_id, git blob sha, semantic digest, raw-bytes sha256).
PATTERN_DERIVATION_CATALOG_PINS = {
    PATTERN_CATALOG: (
        PATTERN_CATALOG_ARTIFACT,
        "34514b74f464b52133ce2d58c33416a9bf967c5d",
        "sha256:47d50782aeddef1e30584f9b6985113a29cdb3f291ae50349571f16751c71952",
        "c4adbeff6e953404aaafe275a13a387e9fdd0d9bd8dbe3adfa46af88cfe2a323",
    ),
    DERIVATION_PROFILES_CATALOG: (
        DERIVATION_PROFILES_ARTIFACT,
        "7f35ecfbdd921bbf817bfa325e6ad4f04c3bac15",
        "sha256:0872e140194dc3d54f55ea3e8a2bbc53d4156be03a0ff7dec12338128afc0655",
        "98c3d74473f099d68d777e0934d4fb8eab9b8daebc69b873a2273aafea0f169b",
    ),
}

# Operator -> ordered (field path, obligation kind, item shape). Field paths are uniform field
# names on a pattern record, never pattern ids. Item shape "str" is a non-empty string;
# "edge" is a mapping of exactly the scalar strings from, relation and to.
_OPERATOR_FIELDS: dict[str, tuple[tuple[tuple[str, ...], str, str], ...]] = {
    "structural_requirement": (
        (("structure", "nodes"), "role", "str"),
        (("structure", "edges"), "edge", "edge"),
        (("structure", "layers"), "layer", "str"),
    ),
    "capability_requirement": (
        (("guarantees",), "guarantee", "str"),
        (("architecture_obligations",), "architecture_obligation", "str"),
    ),
    "forbidden_surface": ((("forbidden",), "forbidden", "str"),),
}
# The fields whose absence leaves an operator or applicability UNRESOLVED (ARCH-PATTERN-004/006).
_REQUIRED_FIELDS = {"forbidden_surface": ("forbidden",)}
_APPLICABILITY_FIELD = "preconditions"
# Descriptive fields the catalog's semantic_compiler projection excludes; never consumed.
_DESCRIPTIVE_FIELDS = frozenset(
    {"id", "class", "purpose", "common_examples", "examples", "compatible_with"}
)
_CONSUMED_TOP_FIELDS = frozenset(
    {path[0] for fields in _OPERATOR_FIELDS.values() for path, _, _ in fields}
    | {_APPLICABILITY_FIELD}
)
_STRUCTURE_FIELDS = frozenset(
    path[1]
    for fields in _OPERATOR_FIELDS.values()
    for path, _, _ in fields
    if path[0] == "structure"
)
_EDGE_KEYS = frozenset({"from", "relation", "to"})
_RULE = "obligation_must_follow_from_pattern_structure_or_guarantees"
_FORBIDDEN_IR_REFS = frozenset({"l9.port-ir/v1"})


def _nonempty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _git_blob_sha(raw: bytes) -> str:
    # Git's own object name for the bytes; not a cryptographic use.
    return hashlib.sha1(  # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1
        b"blob %d\0" % len(raw) + raw, usedforsecurity=False
    ).hexdigest()


# ─────────────────────────────────────────────────────────────────────────────
# Pinned inputs
# ─────────────────────────────────────────────────────────────────────────────


def load_pinned_inputs(
    lock: Mapping[str, Any], lock_root: Path, authority_revision: str
) -> tuple[dict, dict]:
    """Return (pattern catalog, derivation profiles) from *lock*'s exact pinned bytes.

    Each source must be bound at *authority_revision*, carry the pinned blob sha and semantic
    digest, and its bytes and parsed document must match both. Anything else is refused with
    the catalog name; nothing is read from a working tree of the authority repository.
    """
    authority = lock.get("authority") if isinstance(lock, Mapping) else None
    sources = (
        authority.get("current_global_sources")
        if isinstance(authority, Mapping)
        else None
    )
    if not isinstance(sources, Mapping):
        raise UnresolvedReference(
            "the lock binds no current_global_sources",
            diagnostics={"requirement": "pinned_pattern_catalog"},
        )
    documents: list[dict] = []
    for name in (PATTERN_CATALOG, DERIVATION_PROFILES_CATALOG):
        artifact_id, blob_sha, semantic_digest, sha256 = (
            PATTERN_DERIVATION_CATALOG_PINS[name]
        )
        source = sources.get(name)
        problem = None
        if not isinstance(source, Mapping):
            problem = "catalog_not_pinned_in_lock"
        elif source.get("source_revision") != authority_revision:
            problem = "catalog_not_bound_at_the_canonical_authority_revision"
        elif (
            source.get("blob_sha") != blob_sha
            or source.get("semantic_digest") != semantic_digest
            or source.get("sha256") != sha256
        ):
            problem = "catalog_coordinates_differ_from_the_compiler_pin"
        elif not _nonempty_str(source.get("path")):
            problem = "catalog_path_missing"
        document: Any = None
        if problem is None and isinstance(source, Mapping):
            path = Path(source["path"])
            if not path.is_absolute():
                path = lock_root / path
            try:
                raw = path.read_bytes()
                document = load_document(path).document
            except (OSError, SemanticCompilerError):
                problem = "catalog_bytes_unreadable"
            else:
                if (
                    _git_blob_sha(raw) != blob_sha
                    or hashlib.sha256(raw).hexdigest() != sha256
                    or digest(document) != semantic_digest
                ):
                    problem = "catalog_bytes_differ_from_the_pin"
                elif (
                    not isinstance(document, dict)
                    or document.get("artifact_id") != artifact_id
                    or document.get("canonical") is not True
                ):
                    problem = "catalog_identity_differs_from_the_pin"
        if problem is not None or not isinstance(document, dict):
            raise UnresolvedReference(
                "a pinned derivation input does not resolve",
                diagnostics={"catalog": name, "reason": problem},
            )
        documents.append(document)
    return documents[0], documents[1]


def selection_from_topology(topology: Mapping[str, Any] | None) -> list[str] | None:
    """The explicit selection a ProductTopology declares, else None.

    Reads only ``architecture.required_pattern_refs``. Optional or recommended pattern refs are
    not a selection, and nothing is inferred from any other part of the topology.
    """
    if not isinstance(topology, Mapping):
        return None
    architecture = topology.get("architecture")
    if not isinstance(architecture, Mapping):
        return None
    refs = architecture.get("required_pattern_refs")
    return list(refs) if isinstance(refs, list) else None


# ─────────────────────────────────────────────────────────────────────────────
# Derivation
# ─────────────────────────────────────────────────────────────────────────────


def _profile(derivation_profiles: Mapping[str, Any]) -> dict:
    if derivation_profiles.get("artifact_id") != DERIVATION_PROFILES_ARTIFACT:
        raise InvalidProfile(
            "derivation profiles are not the pinned catalog",
            diagnostics={"artifact_id": derivation_profiles.get("artifact_id")},
        )
    matches = [
        p
        for p in derivation_profiles.get("profiles") or []
        if isinstance(p, Mapping) and p.get("id") == DERIVATION_PROFILE_REF
    ]
    if len(matches) != 1:
        raise InvalidProfile(
            "the derivation profile is absent or ambiguous",
            diagnostics={"profile": DERIVATION_PROFILE_REF, "matches": len(matches)},
        )
    profile = dict(matches[0])
    if (
        profile.get("source_semantic_class") != "architecture_pattern"
        or profile.get("target_semantic_class") != "port_obligation"
        or PORT_OBLIGATION_IR_KIND not in (profile.get("produces") or [])
    ):
        raise InvalidProfile(
            "the derivation profile does not lower architecture patterns to port obligations",
            diagnostics={"profile": DERIVATION_PROFILE_REF},
        )
    operators = profile.get("allowed_operators")
    if not isinstance(operators, list) or not operators:
        raise InvalidProfile(
            "the derivation profile declares no operators",
            diagnostics={"profile": DERIVATION_PROFILE_REF},
        )
    unknown = sorted(str(op) for op in operators if op not in _OPERATOR_FIELDS)
    if unknown:
        raise UnknownSemanticOperator(
            "the derivation profile declares an operator this compiler cannot lower",
            diagnostics={"profile": DERIVATION_PROFILE_REF, "operators": unknown},
        )
    requires = profile.get("requires") or []
    for requirement in (
        REQUIREMENT_ADMITTED_PATTERN,
        REQUIREMENT_SELECTED_PATTERN_IDENTITY,
    ):
        if requirement not in requires:
            raise InvalidProfile(
                "the derivation profile no longer requires a refusal this compiler enforces",
                diagnostics={
                    "profile": DERIVATION_PROFILE_REF,
                    "requirement": requirement,
                },
            )
    return profile


def _catalog_index(catalog: Mapping[str, Any]) -> dict[str, tuple[int, Mapping]]:
    if catalog.get("artifact_id") != PATTERN_CATALOG_ARTIFACT:
        raise InvalidRequest(
            "the pattern catalog is not the pinned catalog",
            diagnostics={"artifact_id": catalog.get("artifact_id")},
        )
    patterns = catalog.get("patterns")
    if not isinstance(patterns, list):
        raise InvalidRequest(
            "the pattern catalog declares no pattern list",
            diagnostics={"catalog": PATTERN_CATALOG_ARTIFACT},
        )
    index: dict[str, tuple[int, Mapping]] = {}
    for position, record in enumerate(patterns):
        pattern_id = record.get("id") if isinstance(record, Mapping) else None
        if not isinstance(pattern_id, str) or not pattern_id.strip():
            raise InvalidRequest(
                "a pattern record has no id",
                diagnostics={"catalog": PATTERN_CATALOG_ARTIFACT, "index": position},
            )
        if pattern_id in index:
            raise AmbiguousSemantics(
                "the pattern catalog declares an id twice",
                diagnostics={"pattern": pattern_id},
            )
        index[pattern_id] = (position, record)
    return index


def _validated_selection(
    selection: Any, index: Mapping[str, tuple[int, Mapping]]
) -> list[str]:
    if selection is None or (isinstance(selection, list) and not selection):
        raise UnsatisfiedPrecondition(
            "derivation requires an explicit pattern selection",
            diagnostics={
                "precondition": REQUIREMENT_SELECTED_PATTERN_IDENTITY,
                "profile": DERIVATION_PROFILE_REF,
            },
        )
    if not isinstance(selection, list) or not all(_nonempty_str(s) for s in selection):
        raise InvalidRequest(
            "a pattern selection is a list of pattern ids",
            diagnostics={"requirement": REQUIREMENT_SELECTED_PATTERN_IDENTITY},
        )
    if len(set(selection)) != len(selection):
        raise InvalidRequest(
            "a pattern selection names an id twice",
            diagnostics={"requirement": REQUIREMENT_SELECTED_PATTERN_IDENTITY},
        )
    unknown = sorted(s for s in selection if s not in index)
    if unknown:
        raise UnresolvedReference(
            "a selected pattern is not admitted by the pinned pattern catalog",
            diagnostics={
                "requirement": REQUIREMENT_ADMITTED_PATTERN,
                "unknown_pattern_refs": unknown,
                "catalog": PATTERN_CATALOG_ARTIFACT,
            },
        )
    return sorted(selection)


def _field(record: Mapping, path: tuple[str, ...]) -> tuple[bool, Any]:
    value: Any = record
    for key in path:
        if not isinstance(value, Mapping) or key not in value:
            return False, None
        value = value[key]
    return True, value


def _item_value(item: Any, shape: str) -> str | None:
    if shape == "str":
        return item if _nonempty_str(item) else None
    if (
        isinstance(item, Mapping)
        and set(item) == _EDGE_KEYS
        and all(_nonempty_str(item[k]) for k in _EDGE_KEYS)
    ):
        return f"{item['from']}-{item['relation']}->{item['to']}"
    return None


def _unresolved(pattern_id: str, scope: str, reason: str, field: str) -> dict:
    return {
        "pattern_ref": pattern_id,
        "scope": scope,
        "status": UNRESOLVED,
        "reason": reason,
        "field": field,
    }


def _derive_pattern(
    pattern_id: str, position: int, record: Mapping, operators: Sequence[str]
) -> tuple[list[dict], list[dict], dict]:
    obligations: list[dict] = []
    unresolved: list[dict] = []
    pointer = f"/patterns/{position}"
    operator_status: dict[str, str] = {}
    for operator in operators:
        derived = 0
        missing_required = False
        for path, kind, shape in _OPERATOR_FIELDS[operator]:
            field = ".".join(path)
            present, items = _field(record, path)
            if not present:
                if path in {(f,) for f in _REQUIRED_FIELDS.get(operator, ())}:
                    missing_required = True
                    unresolved.append(
                        _unresolved(
                            pattern_id, operator, "required_field_absent", field
                        )
                    )
                continue
            if not isinstance(items, list):
                unresolved.append(
                    _unresolved(
                        pattern_id, operator, "field_not_in_uniform_shape", field
                    )
                )
                continue
            for item_index, item in enumerate(items):
                value = _item_value(item, shape)
                if value is None:
                    unresolved.append(
                        _unresolved(
                            pattern_id,
                            operator,
                            "item_not_in_uniform_shape",
                            f"{field}[{item_index}]",
                        )
                    )
                    continue
                derived += 1
                obligations.append(
                    {
                        "id": f"{pattern_id}#{operator}/{kind}:{value}",
                        "pattern_ref": pattern_id,
                        "operator": operator,
                        "kind": kind,
                        "value": value,
                        # Role and edge obligations name pattern roles only. No canonical record
                        # binds a role to a ProductTopology slot, so none is bound here.
                        "topology_binding": "UNBOUND",
                        "trace": {
                            "source_artifact": PATTERN_CATALOG_ARTIFACT,
                            "pattern_ref": pattern_id,
                            "field": field,
                            "item_index": item_index,
                            "json_pointer": f"{pointer}/{'/'.join(path)}/{item_index}",
                            "derivation_profile": DERIVATION_PROFILE_REF,
                            "operator": operator,
                            "rule": _RULE,
                        },
                    }
                )
        operator_status[operator] = (
            UNRESOLVED
            if missing_required
            else ("DERIVED" if derived else "NONE_DECLARED")
        )
    present, preconditions = _field(record, (_APPLICABILITY_FIELD,))
    if not present:
        applicability: dict[str, Any] = {
            "status": UNRESOLVED,
            "reason": "required_field_absent",
            "field": _APPLICABILITY_FIELD,
        }
        unresolved.append(
            _unresolved(
                pattern_id,
                "applicability",
                "required_field_absent",
                _APPLICABILITY_FIELD,
            )
        )
    elif not isinstance(preconditions, list) or not all(
        _nonempty_str(p) for p in preconditions
    ):
        applicability = {
            "status": UNRESOLVED,
            "reason": "field_not_in_uniform_shape",
            "field": _APPLICABILITY_FIELD,
        }
        unresolved.append(
            _unresolved(
                pattern_id,
                "applicability",
                "field_not_in_uniform_shape",
                _APPLICABILITY_FIELD,
            )
        )
    else:
        # Declared, not evaluated: no canonical record binds a precondition to a topology slot.
        applicability = {
            "status": "PRECONDITIONS_DECLARED_NOT_EVALUATED",
            "preconditions": [
                {
                    "precondition": p,
                    "status": UNRESOLVED,
                    "reason": "no_canonical_binding_to_a_product_topology_slot",
                    "trace": {
                        "source_artifact": PATTERN_CATALOG_ARTIFACT,
                        "pattern_ref": pattern_id,
                        "field": _APPLICABILITY_FIELD,
                        "item_index": i,
                        "json_pointer": f"{pointer}/{_APPLICABILITY_FIELD}/{i}",
                    },
                }
                for i, p in enumerate(preconditions)
            ],
        }
    for key in sorted(str(k) for k in record):
        if key in _DESCRIPTIVE_FIELDS or key in _CONSUMED_TOP_FIELDS:
            continue
        unresolved.append(
            _unresolved(pattern_id, "pattern", "non_uniform_field_not_consumed", key)
        )
    present, structure = _field(record, ("structure",))
    if present and isinstance(structure, Mapping):
        for key in sorted(str(k) for k in structure):
            if key not in _STRUCTURE_FIELDS:
                unresolved.append(
                    _unresolved(
                        pattern_id,
                        "structural_requirement",
                        "non_uniform_field_not_consumed",
                        f"structure.{key}",
                    )
                )
    summary = {
        "pattern_ref": pattern_id,
        "applicability": applicability,
        "operators": operator_status,
    }
    return obligations, unresolved, summary


def derive_port_obligations(
    *,
    pattern_catalog: Mapping[str, Any],
    derivation_profiles: Mapping[str, Any],
    selection: Any,
    subject: Mapping[str, Any] | None = None,
    pending_admission_gate: str | None = None,
) -> dict:
    """Derive ``port_obligation_ir`` for an explicit *selection* of admitted patterns.

    *subject* is carried as an opaque coordinate; it never changes what is derived. The result
    is produced only behind :data:`PENDING_ADMISSION_GATE` and always records that its IR class
    is pending admission.
    """
    if pending_admission_gate != PENDING_ADMISSION_GATE:
        raise UnsatisfiedPrecondition(
            "port_obligation_ir is a pending Foundation candidate; pass the pending-admission gate",
            diagnostics={
                "precondition": "port_obligation_ir_pending_admission_gate",
                "gate": PENDING_ADMISSION_GATE,
            },
        )
    profile = _profile(derivation_profiles)
    index = _catalog_index(pattern_catalog)
    selected = _validated_selection(selection, index)
    operators = [op for op in _OPERATOR_FIELDS if op in profile["allowed_operators"]]
    obligations: list[dict] = []
    unresolved: list[dict] = []
    patterns: list[dict] = []
    for pattern_id in selected:
        position, record = index[pattern_id]
        found, missing, summary = _derive_pattern(
            pattern_id, position, record, operators
        )
        obligations.extend(found)
        unresolved.extend(missing)
        patterns.append(summary)
    obligations.sort(key=lambda o: o["id"])
    counts = {
        op: sum(1 for o in obligations if o["operator"] == op) for op in operators
    }
    ir = {
        "kind": PORT_OBLIGATION_IR_KIND,
        "schema": IR_SCHEMA,
        "admission": {
            "status": "pending_admission",
            "gate": PENDING_ADMISSION_GATE,
            "canonical": False,
            "ir_catalog_registration": "pending_foundation_candidate",
        },
        "derivation": {
            "profile": DERIVATION_PROFILE_REF,
            "profile_digest": digest(profile),
            "operators": operators,
            "rules": list(profile.get("rules") or []),
        },
        "authority": {
            "pattern_catalog": {
                "artifact_id": PATTERN_CATALOG_ARTIFACT,
                "semantic_digest": digest(pattern_catalog),
            },
            "derivation_profiles": {
                "artifact_id": DERIVATION_PROFILES_ARTIFACT,
                "semantic_digest": digest(derivation_profiles),
            },
        },
        "subject": dict(subject) if isinstance(subject, Mapping) else None,
        "selection": selected,
        "patterns": patterns,
        "obligations": obligations,
        "unresolved": unresolved,
        "counts": counts,
    }
    # The derived content is digested without the subject coordinate, so the same selection over
    # the same pinned catalog yields the same digest whatever the subject is.
    ir["obligation_digest"] = digest(
        {k: v for k, v in ir.items() if k not in {"subject"}}
    )
    _assert_no_admitted_ir_claim(ir)
    return ir


def _assert_no_admitted_ir_claim(value: Any) -> None:
    """Refuse an IR that names an admitted IR record it is not."""
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, Mapping):
            stack.extend(item.values())
            stack.extend(item.keys())
        elif isinstance(item, list):
            stack.extend(item)
        elif isinstance(item, str) and item in _FORBIDDEN_IR_REFS:
            raise InvalidRequest(
                "port_obligation_ir must not claim an admitted IR record",
                diagnostics={"ir_ref": item},
            )


def derive_from_lock(
    *,
    lock: Mapping[str, Any],
    lock_root: Path,
    selection: Any,
    subject: Mapping[str, Any] | None = None,
    pending_admission_gate: str | None = None,
) -> dict:
    """Derive from the exact pinned catalogs of *lock* (see :func:`load_pinned_inputs`)."""
    from ..product.compiler import _CANONICAL_AUTHORITY_REVISION

    pattern_catalog, derivation_profiles = load_pinned_inputs(
        lock, lock_root, _CANONICAL_AUTHORITY_REVISION
    )
    return derive_port_obligations(
        pattern_catalog=pattern_catalog,
        derivation_profiles=derivation_profiles,
        selection=selection,
        subject=subject,
        pending_admission_gate=pending_admission_gate,
    )
