"""Pattern-to-port-obligation derivation (``l9.derivation/pattern-to-port-obligations@1``).

Lowers explicitly selected, admitted architecture patterns to ``l9.port-obligation-ir/v1`` under
the profile's three operators, generically:

* ``structural_requirement`` reads ``structure.nodes`` (roles), ``structure.edges``
  (``from``-``relation``->``to``) and ``structure.layers``;
* ``capability_requirement`` reads ``guarantees`` and ``architecture_obligations``;
* ``forbidden_surface`` reads ``forbidden``.

Only those uniform fields are consumed, and only by field name. No code path names a pattern id,
a product, or a template. A top-level field an operator reads (``structure``, ``guarantees``,
``architecture_obligations``, ``forbidden``) that is absent or not in its uniform shape yields an
explicit ``unresolved`` entry, never a default pass or an empty result (L9-UNKNOWN-001). The entry
is a record and blocks no build; a declared ``structure`` need not hold all three lists. Any other
field on a pattern record, except the descriptive fields the ``semantic_compiler`` projection of
the catalog excludes, is non-uniform and reported as not consumed.

Derivation refuses without an explicit selection (``selected_pattern_identity``) and refuses a
selected id that the pinned catalog does not admit (``admitted_pattern``). A selection is never
inferred from code or topology shape.

The document this module returns is the admitted ``l9.schema/port-obligation-ir@1`` and carries
nothing that schema does not declare. ``preconditions`` is the applicability input
(ARCH-PATTERN-008); the IR has no slot for it, so :func:`derivation_report` states it beside the
IR, never evaluated: no canonical record binds a precondition to a ProductTopology slot.
No compilation stage consumes the IR in the admitted profile (Foundation RC-035), so nothing here
is a stage verdict.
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
    StructuralValidationFailed,
    UnknownSemanticOperator,
    UnresolvedReference,
    UnsatisfiedPrecondition,
)
from ..engine.loader import load_document

DERIVATION_PROFILE_REF = "l9.derivation/pattern-to-port-obligations@1"
PATTERN_CATALOG_ARTIFACT = "l9.architecture-patterns/global@1"
DERIVATION_PROFILES_ARTIFACT = "l9.derivation-profiles/global@1"
PORT_OBLIGATION_IR_KIND = "port_obligation_ir"
IR_SCHEMA = "l9.port-obligation-ir/v1"
IR_SCHEMA_ARTIFACT = "l9.schema/port-obligation-ir@1"
IR_SCHEMA_CATALOG = "port_obligation_ir.schema.yaml"
REPORT_SCHEMA = "l9.semantic-compiler.port-obligation-derivation-report/v1"

# l9.schema/port-obligation-ir@1 was admitted by Semantic Foundation v3.55.0 (Quantum-L9/.github
# 88f6f96c, ADR-046), so nothing is gated any more. The old gate token stays accepted and changes
# nothing, as passes/product_authored_source.py does for its own admitted class.
PENDING_ADMISSION_GATE = (
    "l9.semantic-compiler.gate/port-obligation-ir-pending-foundation-admission@1"
)
# Prior pins at which both derivation inputs and the IR schema are admitted and byte-identical to
# the current pin: a lock coherent at one of them derives the same obligations as a replay.
REPLAY_REVISIONS = frozenset(
    {
        "88f6f96c2c1d7b61d7be3ede05df603f2174110b",
        "218057b03a76f7af51cf51f5cc647831b1de772e",
        "1a98aa83a5c71492ea8a5746ebea63de0495783b",
        "bd9cf6641f8cd11837c5abce220381539e862227",
        "6f4ab2cfd6956353335612ba3ede6789233ff58d",
        "4926bd02f15716e07e472630a59b0eded081c198",
    }
)

UNRESOLVED = "UNRESOLVED"
# The profile's `requires` entries this module enforces; each names the refusal it raises.
REQUIREMENT_SELECTED_PATTERN_IDENTITY = "selected_pattern_identity"
REQUIREMENT_ADMITTED_PATTERN = "admitted_pattern"

# Lock keys (catalog file names) of the two pinned inputs.
PATTERN_CATALOG = "architecture_patterns.yaml"
DERIVATION_PROFILES_CATALOG = "derivation_profiles.yaml"

# Exact admitted Quantum-L9/.github coordinates of the two inputs, at the compiler's canonical
# authority revision (both blobs are byte-identical at every REPLAY_REVISIONS entry): lock key ->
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
# Operator -> the top-level pattern fields it derives from. One a selected pattern does not declare
# is listed (IR schema: "a source field the operator needs that the pattern does not declare is
# listed in unresolved, not dropped").
_SOURCE_FIELDS = {
    operator: tuple(dict.fromkeys(path[0] for path, _, _ in fields))
    for operator, fields in _OPERATOR_FIELDS.items()
}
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
# source_field -> (operator, obligation kind): the derivation table keyed by what the IR carries.
SOURCE_FIELD_OPERATORS = {
    ".".join(path): (operator, kind)
    for operator, fields in _OPERATOR_FIELDS.items()
    for path, kind, _ in fields
}


def port_obligation_gate(gate: Any) -> None:
    """The IR is admitted, so its old gate is a no-op; an unknown gate is still a typed refusal."""
    if gate is not None and gate != PENDING_ADMISSION_GATE:
        raise InvalidRequest(
            "unknown pending-admission gate for port_obligation_ir",
            diagnostics={"gate": gate, "expected": PENDING_ADMISSION_GATE},
        )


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
    for name in PATTERN_DERIVATION_CATALOG_PINS:
        document, problem = _pinned_input(sources, lock_root, authority_revision, name)
        if document is None:
            raise UnresolvedReference(
                "a pinned derivation input does not resolve",
                diagnostics={"catalog": name, "reason": problem},
            )
        documents.append(document)
    return documents[0], documents[1]


def pinned_input_problem(
    lock: Mapping[str, Any], lock_root: Path, name: str
) -> str | None:
    """Why the derivation input *name* of *lock* does not load, or None when it does."""
    sources = (lock.get("authority") or {}).get("current_global_sources") or {}
    return _pinned_input(sources, lock_root, derivation_revision(lock), name)[1]


def _pinned_input(
    sources: Mapping[str, Any], lock_root: Path, authority_revision: str, name: str
) -> tuple[dict | None, str | None]:
    artifact_id, blob_sha, semantic_digest, sha256 = PATTERN_DERIVATION_CATALOG_PINS[
        name
    ]
    source = sources.get(name)
    if not isinstance(source, Mapping):
        return None, "catalog_not_pinned_in_lock"
    if source.get("source_revision") != authority_revision:
        return None, "catalog_not_bound_at_the_canonical_authority_revision"
    if (
        source.get("blob_sha") != blob_sha
        or source.get("semantic_digest") != semantic_digest
        # A derived product lock's entry has no sha256 field; the bytes are checked below.
        or source.get("sha256", sha256) != sha256
    ):
        return None, "catalog_coordinates_differ_from_the_compiler_pin"
    if not _nonempty_str(source.get("path")):
        return None, "catalog_path_missing"
    path = Path(source["path"])
    if not path.is_absolute():
        path = lock_root / path
    try:
        raw = path.read_bytes()
        document = load_document(path).document
    except (OSError, SemanticCompilerError):
        return None, "catalog_bytes_unreadable"
    if (
        _git_blob_sha(raw) != blob_sha
        or hashlib.sha256(raw).hexdigest() != sha256
        or digest(document) != semantic_digest
    ):
        return None, "catalog_bytes_differ_from_the_pin"
    if (
        not isinstance(document, dict)
        or document.get("artifact_id") != artifact_id
        or document.get("canonical") is not True
    ):
        return None, "catalog_identity_differs_from_the_pin"
    return document, None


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


def _catalog_index(catalog: Mapping[str, Any]) -> dict[str, Mapping]:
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
    index: dict[str, Mapping] = {}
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
        index[pattern_id] = record
    return index


def _validated_selection(selection: Any, index: Mapping[str, Mapping]) -> list[str]:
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


def _unresolved(
    pattern_id: str, reason: str, source_field: str, operator: str | None = None
) -> dict:
    return {
        "pattern_ref": pattern_id,
        **({"operator": operator} if operator is not None else {}),
        "source_field": source_field,
        "reason": reason,
    }


def _applicability(record: Mapping) -> dict[str, Any]:
    """The declared preconditions, never evaluated: no canonical record binds one to a topology."""
    present, preconditions = _field(record, (_APPLICABILITY_FIELD,))
    if not present:
        return {
            "status": UNRESOLVED,
            "reason": "required_field_absent",
            "field": _APPLICABILITY_FIELD,
        }
    if not isinstance(preconditions, list) or not all(
        _nonempty_str(p) for p in preconditions
    ):
        return {
            "status": UNRESOLVED,
            "reason": "field_not_in_uniform_shape",
            "field": _APPLICABILITY_FIELD,
        }
    return {
        "status": "PRECONDITIONS_DECLARED_NOT_EVALUATED",
        "preconditions": [
            {
                "precondition": p,
                "status": UNRESOLVED,
                "reason": "no_canonical_binding_to_a_product_topology_slot",
            }
            for p in preconditions
        ],
    }


def _derive_pattern(
    pattern_id: str, record: Mapping, operators: Sequence[str]
) -> tuple[list[dict], list[dict]]:
    """The obligations and unresolved entries of one record, in the admitted IR's item shapes."""
    obligations: list[dict] = []
    unresolved: list[dict] = []
    for operator in operators:
        for field in _SOURCE_FIELDS[operator]:
            reason = None
            if field not in record:
                reason = "required_field_absent"
            elif field == "structure" and not (
                isinstance(record[field], Mapping)
                and _STRUCTURE_FIELDS & set(record[field])
            ):
                reason = "field_not_in_uniform_shape"
            if reason is not None:
                unresolved.append(_unresolved(pattern_id, reason, field, operator))
        for path, kind, shape in _OPERATOR_FIELDS[operator]:
            field = ".".join(path)
            present, items = _field(record, path)
            if not present:
                continue
            if not isinstance(items, list):
                unresolved.append(
                    _unresolved(
                        pattern_id, "field_not_in_uniform_shape", field, operator
                    )
                )
                continue
            seen: set[str] = set()
            for item_index, item in enumerate(items):
                value = _item_value(item, shape)
                if value is None or value in seen:
                    unresolved.append(
                        _unresolved(
                            pattern_id,
                            "item_not_in_uniform_shape"
                            if value is None
                            else "item_repeated",
                            f"{field}[{item_index}]",
                            operator,
                        )
                    )
                    continue
                seen.add(value)
                obligations.append(
                    {
                        "obligation_id": f"{pattern_id}#{operator}/{kind}:{value}",
                        "pattern_ref": pattern_id,
                        "operator": operator,
                        "source_field": field,
                        "item": value,
                    }
                )
    applicability = _applicability(record)
    if applicability["status"] == UNRESOLVED:
        unresolved.append(
            _unresolved(pattern_id, applicability["reason"], _APPLICABILITY_FIELD)
        )
    for key in sorted(str(k) for k in record):
        if key in _DESCRIPTIVE_FIELDS or key in _CONSUMED_TOP_FIELDS:
            continue
        unresolved.append(
            _unresolved(pattern_id, "non_uniform_field_not_consumed", key)
        )
    present, structure = _field(record, ("structure",))
    if present and isinstance(structure, Mapping):
        for key in sorted(str(k) for k in structure):
            if key not in _STRUCTURE_FIELDS:
                unresolved.append(
                    _unresolved(
                        pattern_id,
                        "non_uniform_field_not_consumed",
                        f"structure.{key}",
                        "structural_requirement",
                    )
                )
    return obligations, unresolved


def derive_port_obligations(
    *,
    pattern_catalog: Mapping[str, Any],
    derivation_profiles: Mapping[str, Any],
    selection: Any,
    subject: Mapping[str, Any] | None,
    authority_revision: str,
    pending_admission_gate: str | None = None,
) -> dict:
    """The ``l9.port-obligation-ir/v1`` document of an explicit *selection* of admitted patterns.

    *subject* names the product (``product_ref``, and optionally the ``topology_digest`` its
    selection was read from). It is carried as a coordinate and never changes what is derived.
    """
    port_obligation_gate(pending_admission_gate)
    profile = _profile(derivation_profiles)
    index = _catalog_index(pattern_catalog)
    selected = _validated_selection(selection, index)
    product_ref = subject.get("product_ref") if isinstance(subject, Mapping) else None
    if not _nonempty_str(product_ref):
        raise UnsatisfiedPrecondition(
            "a port-obligation IR names the product its obligations belong to",
            diagnostics={"precondition": "subject.product_ref"},
        )
    operators = [op for op in _OPERATOR_FIELDS if op in profile["allowed_operators"]]
    obligations: list[dict] = []
    unresolved: list[dict] = []
    for pattern_id in selected:
        found, missing = _derive_pattern(pattern_id, index[pattern_id], operators)
        obligations.extend(found)
        unresolved.extend(missing)
    obligations.sort(key=lambda o: o["obligation_id"])
    topology_digest = (subject or {}).get("topology_digest")
    ir = {
        "schema": IR_SCHEMA,
        "subject": {
            "product_ref": product_ref,
            **({"topology_digest": topology_digest} if topology_digest else {}),
        },
        "derivation": {"profile_ref": DERIVATION_PROFILE_REF},
        "selection": {"selected_pattern_refs": selected},
        "obligations": obligations,
        "unresolved": unresolved,
        "provenance": {
            "authority_revision": authority_revision,
            "pattern_catalog_digest": digest(pattern_catalog),
            "derivation_profile_digest": digest(profile),
        },
    }
    problems = port_obligation_rule_violations(ir, pattern_catalog=pattern_catalog)
    if problems:
        raise StructuralValidationFailed(
            "produced port-obligation IR violates its canonical rules",
            diagnostics={"violations": problems},
        )
    return ir


def port_obligation_rule_violations(
    ir: Mapping[str, Any], *, pattern_catalog: Mapping[str, Any]
) -> list[str]:
    """The document-decidable ``semantic_rules`` of the IR schema that *ir* breaks.

    Read back from the catalog, not from the derivation: every obligation names a selected admitted
    pattern, one declared item of its source field and that field's operator, ids are unique, no
    declared item of a selected pattern is missing from both lists, and every source field a selected
    pattern does not declare is listed.
    """
    problems: list[str] = []
    index = _catalog_index(pattern_catalog)
    selected = (ir.get("selection") or {}).get("selected_pattern_refs") or []
    obligations = ir.get("obligations") or []
    if not selected:
        problems.append("selection: empty")
    problems += [
        f"selection: {ref} is not admitted" for ref in selected if ref not in index
    ]
    ids = [o.get("obligation_id") for o in obligations]
    problems += [
        f"{i}: repeated" for i in sorted({str(i) for i in ids if ids.count(i) > 1})
    ]
    carried: set[tuple[Any, Any, Any]] = set()
    for obligation in obligations:
        ref, field = obligation.get("pattern_ref"), obligation.get("source_field")
        name = str(obligation.get("obligation_id"))
        if ref not in selected or ref not in index:
            problems.append(f"{name}: pattern_ref is not in the selection")
            continue
        operator, _ = SOURCE_FIELD_OPERATORS.get(str(field), (None, None))
        if operator is None or operator != obligation.get("operator"):
            problems.append(f"{name}: source_field does not carry its operator")
            continue
        if obligation.get("item") not in _declared_items(index[ref], str(field)):
            problems.append(f"{name}: item is not declared by its source field")
        carried.add((ref, field, obligation.get("item")))
    listed = {
        (u.get("pattern_ref"), str(u.get("source_field")).partition("[")[0])
        for u in ir.get("unresolved") or []
    }
    for ref in selected:
        if ref not in index:
            continue
        problems += [
            f"{ref}: {field} is not declared and not listed"
            for fields in _SOURCE_FIELDS.values()
            for field in fields
            if field not in index[ref] and (ref, field) not in listed
        ]
        for field in SOURCE_FIELD_OPERATORS:
            for item in _declared_items(index[ref], field):
                if (ref, field, item) not in carried and (ref, field) not in listed:
                    problems.append(f"{ref}: {field} item {item!r} was dropped")
    return problems


def _declared_items(record: Mapping, field: str) -> list[str]:
    _, items = _field(record, tuple(field.split(".")))
    shape = "edge" if SOURCE_FIELD_OPERATORS[field][1] == "edge" else "str"
    values = (_item_value(i, shape) for i in items) if isinstance(items, list) else ()
    return [v for v in values if v is not None]


def derivation_report(
    ir: Mapping[str, Any], *, pattern_catalog: Mapping[str, Any]
) -> dict:
    """What the IR has no slot for: applicability and per-operator state, compiler-owned evidence."""
    index = _catalog_index(pattern_catalog)
    obligations = ir["obligations"]
    unresolved = {(u["pattern_ref"], u.get("operator")) for u in ir["unresolved"]}
    patterns = []
    for ref in ir["selection"]["selected_pattern_refs"]:
        derived = {o["operator"] for o in obligations if o["pattern_ref"] == ref}
        patterns.append(
            {
                "pattern_ref": ref,
                "applicability": _applicability(index[ref]),
                "operators": {
                    op: "DERIVED"
                    if op in derived
                    else (UNRESOLVED if (ref, op) in unresolved else "NONE_DECLARED")
                    for op in _OPERATOR_FIELDS
                },
            }
        )
    return {
        "schema": REPORT_SCHEMA,
        "port_obligation_ir_digest": digest(ir),
        "patterns": patterns,
        "counts": {
            op: sum(1 for o in obligations if o["operator"] == op)
            for op in _OPERATOR_FIELDS
        },
    }


def derivation_revision(lock: Mapping[str, Any]) -> str:
    """The revision *lock* binds the pattern catalog at, when it is a replay revision; else the pin.

    A lock at any other revision is then refused by :func:`load_pinned_inputs`, by catalog name.
    """
    from ..product.compiler import _CANONICAL_AUTHORITY_REVISION, _lock_source_revision

    revision = _lock_source_revision(dict(lock)) if isinstance(lock, Mapping) else None
    return revision if revision in REPLAY_REVISIONS else _CANONICAL_AUTHORITY_REVISION


def replays_before_derivation(lock: Mapping[str, Any]) -> bool:
    """True for a lock coherent at an older pin where this compiler replays no derivation input.

    The compiler's own locks at such a pin name the two catalogs. Its replay keeps the outputs it
    had: the derivation says why it did not run, and nothing in the lock is damaged.
    """
    from ..product.compiler import (
        _HISTORICAL_REPLAY_CATALOG_PINS,
        _lock_source_revision,
    )

    revision = _lock_source_revision(dict(lock))
    return (
        revision in _HISTORICAL_REPLAY_CATALOG_PINS and revision not in REPLAY_REVISIONS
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
    port_obligation_gate(pending_admission_gate)
    revision = derivation_revision(lock)
    pattern_catalog, derivation_profiles = load_pinned_inputs(lock, lock_root, revision)
    return derive_port_obligations(
        pattern_catalog=pattern_catalog,
        derivation_profiles=derivation_profiles,
        selection=selection,
        subject=subject,
        authority_revision=revision,
        pending_admission_gate=pending_admission_gate,
    )
