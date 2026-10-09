from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from ..engine.canonical import digest
from ..engine.errors import (
    AmbiguousSemantics,
    DependencyCycle,
    ForbiddenDependency,
    InvalidProfile,
    RevisionMismatch,
    UnresolvedReference,
)
from ..engine.models import Coordinate
from ..engine.registry import SemanticRegistry
from ..engine.selectors import select


@dataclass(frozen=True)
class ResolvedDependencySet:
    coordinates: tuple[Coordinate, ...]
    root_dependencies: tuple[str, ...]
    edges: tuple[tuple[str, str], ...]
    digest: str


# Reference integrity.
#
# Canonical Quantum-L9/.github ledgers point at one another with the form
# ``<ledger>.yaml#a.b.c`` (for example ``strategic_cognition_model.yaml#concepts.strategy``).
# The admitted mechanical interpretation of that form is the one the canonical validator
# applies (scripts/validate-semantics.py ``_resolve_ref``, RC-024 / ADR-016): the text before
# ``#`` names the ledger file, the text after ``#`` is a dotted path of mapping keys descended
# inside that ledger. Nothing else is interpreted here. In particular this checker makes no
# claim about what the referenced definition means; it proves only that the reference lands
# on an exact, digest-bound, owner-consistent P2-resolved source.
#
# Discovery is limited to declared reference fields: a mapping key ending in ``_ref`` (the
# only key shape the canonical ledgers use for this form: ``concept_ref``, ``authority_ref``,
# ``resolution_ref``, ``semantics_ref``, ``compiler_boundary_ref``, ``strategy_concept_ref``)
# whose string value carries the ``.yaml#`` fragment marker. Such a value is a declared
# reference and must fully match the admitted form or it fails closed as an unsupported form.
# A string under any other key, or inside a list, is ordinary literal content even when it
# resembles a reference; it is never interpreted.
_REFERENCE_FIELD_SUFFIX = "_ref"
_REFERENCE_MARKER = ".yaml#"
_LEDGER_REFERENCE = re.compile(r"(?P<ledger>[^#\s]+\.yaml)#(?P<anchor>\S*)")
_ANCHOR_SEGMENT = re.compile(r"[A-Za-z0-9_-]+")
REFERENCE_INTEGRITY_CLAIM = "structural_reference_integrity"
SUBJECT_HOLDER_REF = "$root"


@dataclass(frozen=True)
class ResolvedLedgerReference:
    holder_ref: str
    location: str
    reference: str
    ledger: str
    selector: str
    target: Coordinate


@dataclass(frozen=True)
class ReferenceIntegrityReport:
    references: tuple[ResolvedLedgerReference, ...]
    claim: str = REFERENCE_INTEGRITY_CLAIM
    semantic_meaning_verified: bool = False


def _canonical_ledger_name(document: Any) -> str | None:
    """Return the ledger file name a document declares as its own canonical source, else None."""
    if not isinstance(document, dict):
        return None
    source = document.get("canonical_source")
    if not isinstance(source, dict):
        return None
    artifact = source.get("artifact")
    if isinstance(artifact, str) and artifact:
        return artifact
    return None


def _declared_references(node: Any, location: str) -> Iterator[tuple[str, str, dict]]:
    """Yield ``(location, value, holder_mapping)`` for every declared reference field."""
    if isinstance(node, dict):
        for key, value in node.items():
            if (
                isinstance(key, str)
                and key.endswith(_REFERENCE_FIELD_SUFFIX)
                and isinstance(value, str)
                and _REFERENCE_MARKER in value
            ):
                yield f"{location}.{key}", value, node
            else:
                yield from _declared_references(value, f"{location}.{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _declared_references(value, f"{location}[{index}]")


def _owner_bound(
    coordinate: Coordinate, document: Any, *, diagnostics: dict[str, Any]
) -> None:
    authority = document.get("authority") if isinstance(document, dict) else None
    owner = authority.get("owner") if isinstance(authority, dict) else None
    if not owner:
        raise RevisionMismatch(
            f"{coordinate.ref} does not declare a canonical semantic owner",
            diagnostics={
                **diagnostics,
                "reason": "owner_undeclared",
                "source_ref": coordinate.ref,
            },
        )
    if owner != coordinate.semantic_owner:
        raise RevisionMismatch(
            f"{coordinate.ref} semantic owner disagrees with resolved canonical source",
            diagnostics={
                **diagnostics,
                "reason": "owner_mismatch",
                "source_ref": coordinate.ref,
                "resolved_semantic_owner": coordinate.semantic_owner,
                "declared_semantic_owner": owner,
            },
        )


def verify_reference_integrity(
    subject: Any,
    resolved: ResolvedDependencySet,
    registry: SemanticRegistry,
) -> ReferenceIntegrityReport:
    """Validate every explicitly declared ``<ledger>.yaml#anchor`` reference structurally.

    Runs only after P2 has frozen the exact dependency set, so every reference target is an
    already-bound coordinate whose identity, revision, digest and semantic owner were verified
    first. A reference is accepted only when exactly one bound source self-declares the named
    ledger as its canonical source, that source is canonical and owner-consistent, the anchor
    descends existing mapping keys to a non-null value, and no ``owned_here`` claim transfers
    ownership of a concept defined in another ledger. Anything else fails closed.

    The returned report is evidence of structural resolution only; it never asserts that the
    referenced natural-language definition is complete, non-circular or semantically correct.
    """
    documents: dict[str, Any] = {}
    ledgers: dict[str, list[Coordinate]] = {}
    for coordinate in resolved.coordinates:
        document = registry.resolve(coordinate.ref).loaded.document
        documents[coordinate.ref] = document
        name = _canonical_ledger_name(document)
        if name is not None:
            ledgers.setdefault(name, []).append(coordinate)
    by_ref = {coordinate.ref: coordinate for coordinate in resolved.coordinates}

    holders: list[tuple[str, Any]] = [(SUBJECT_HOLDER_REF, subject)]
    holders.extend(
        (coordinate.ref, documents[coordinate.ref])
        for coordinate in resolved.coordinates
    )

    references: list[ResolvedLedgerReference] = []
    for holder_ref, holder in holders:
        holder_ledger = _canonical_ledger_name(holder)
        holder_owner_checked = False
        for location, value, parent in _declared_references(holder, "$"):
            diagnostics: dict[str, Any] = {
                "claim": REFERENCE_INTEGRITY_CLAIM,
                "holder_ref": holder_ref,
                "location": location,
                "reference": value,
            }
            match = _LEDGER_REFERENCE.fullmatch(value)
            if match is None:
                raise UnresolvedReference(
                    f"unsupported canonical reference form: {value}",
                    diagnostics={**diagnostics, "reason": "unsupported_reference_form"},
                )
            ledger, anchor = match["ledger"], match["anchor"]
            diagnostics["ledger"] = ledger
            diagnostics["anchor"] = anchor
            segments = anchor.split(".") if anchor else []
            if (
                "/" in ledger
                or not segments
                or any(not _ANCHOR_SEGMENT.fullmatch(s) for s in segments)
            ):
                raise UnresolvedReference(
                    f"unsupported canonical reference form: {value}",
                    diagnostics={**diagnostics, "reason": "unsupported_reference_form"},
                )
            # A holder that is itself a canonical ledger must agree with its own coordinate's
            # owner. Ordinary dependencies already had their declared owner verified at P2 and
            # are not required to carry the ledger shape.
            if (
                holder_ledger is not None
                and holder_ref != SUBJECT_HOLDER_REF
                and not holder_owner_checked
            ):
                _owner_bound(by_ref[holder_ref], holder, diagnostics=diagnostics)
                holder_owner_checked = True
            candidates = ledgers.get(ledger, [])
            if not candidates:
                raise UnresolvedReference(
                    f"referenced canonical source is not a resolved dependency: {ledger}",
                    diagnostics={**diagnostics, "reason": "unregistered_source"},
                )
            if len(candidates) > 1:
                raise AmbiguousSemantics(
                    f"referenced canonical source resolves to multiple dependencies: {ledger}",
                    diagnostics={
                        **diagnostics,
                        "reason": "ambiguous_source",
                        "candidate_refs": [c.ref for c in candidates],
                    },
                )
            target = candidates[0]
            target_document = documents[target.ref]
            diagnostics["target_ref"] = target.ref
            if target_document.get("canonical") is not True:
                raise UnresolvedReference(
                    f"referenced source is not declared canonical: {ledger}",
                    diagnostics={**diagnostics, "reason": "target_not_canonical"},
                )
            if target_document["canonical_source"].get("format") != "yaml":
                raise UnresolvedReference(
                    f"referenced source format does not match reference: {ledger}",
                    diagnostics={
                        **diagnostics,
                        "reason": "target_format_mismatch",
                        "declared_format": target_document["canonical_source"].get(
                            "format"
                        ),
                    },
                )
            _owner_bound(target, target_document, diagnostics=diagnostics)
            selector = "$." + anchor
            try:
                resolved_value = select(target_document, selector)
            except InvalidProfile as exc:
                raise UnresolvedReference(
                    f"referenced concept is missing from its canonical source: {value}",
                    diagnostics={
                        **diagnostics,
                        "reason": "missing_anchor",
                        "selector": selector,
                    },
                ) from exc
            if resolved_value is None:
                raise UnresolvedReference(
                    f"referenced concept is explicitly null in its canonical source: {value}",
                    diagnostics={
                        **diagnostics,
                        "reason": "null_anchor_target",
                        "selector": selector,
                    },
                )
            if (
                isinstance(parent, dict)
                and "owned_here" in parent
                and parent["owned_here"] is not False
                and ledger != holder_ledger
            ):
                raise ForbiddenDependency(
                    f"reference claims ownership of a concept defined in another canonical source: {value}",
                    diagnostics={
                        **diagnostics,
                        "reason": "ownership_transfer",
                        "owned_here": parent["owned_here"],
                        "holder_ledger": holder_ledger,
                    },
                )
            references.append(
                ResolvedLedgerReference(
                    holder_ref, location, value, ledger, selector, target
                )
            )
    return ReferenceIntegrityReport(tuple(references))


def _semantic_inputs(document: dict) -> list[dict]:
    values = document.get("semantic_inputs", [])
    if values is None:
        return []
    if not isinstance(values, list):
        raise UnresolvedReference("semantic_inputs must be a list")
    return values


def resolve_dependency_set(
    spec: dict, registry: SemanticRegistry
) -> ResolvedDependencySet:
    roots = _semantic_inputs(spec)
    root_refs: list[str] = []
    coordinates: dict[str, Coordinate] = {}
    edges: set[tuple[str, str]] = set()
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(item: dict, parent: str | None) -> None:
        ref = item.get("ref")
        if not ref:
            raise UnresolvedReference("semantic input ref missing")
        for field in ("revision", "digest", "semantic_owner"):
            if not item.get(field):
                raise UnresolvedReference(f"{ref} semantic input {field} missing")
        if parent is not None:
            edges.add((parent, ref))
        if ref in visiting:
            raise DependencyCycle(f"dependency cycle at {ref}")
        entry = registry.resolve(ref)
        expected = item["digest"]
        if expected != entry.loaded.digest:
            raise RevisionMismatch(f"{ref} digest mismatch")
        declared_revision = item["revision"]
        if entry.revision != declared_revision:
            raise RevisionMismatch(f"{ref} revision mismatch")
        declared_owner = item["semantic_owner"]
        if entry.semantic_owner != declared_owner:
            raise RevisionMismatch(f"{ref} semantic owner mismatch")
        coordinate = Coordinate(
            ref, entry.loaded.digest, entry.revision, entry.semantic_owner
        )
        existing = coordinates.get(ref)
        if existing and existing != coordinate:
            raise RevisionMismatch(f"{ref} resolved inconsistently")
        coordinates[ref] = coordinate
        if ref in visited:
            return
        visiting.add(ref)
        document = entry.loaded.document
        if isinstance(document, dict):
            for child in _semantic_inputs(document):
                visit(child, ref)
        visiting.remove(ref)
        visited.add(ref)

    for item in roots:
        ref = item.get("ref")
        if ref:
            root_refs.append(ref)
        visit(item, None)

    ordered = tuple(coordinates[ref] for ref in sorted(coordinates))
    ordered_edges = tuple(sorted(edges))
    identity = digest(
        {
            "coordinates": [
                {
                    "ref": c.ref,
                    "digest": c.digest,
                    "revision": c.revision,
                    "semantic_owner": c.semantic_owner,
                }
                for c in ordered
            ],
            "root_dependencies": sorted(set(root_refs)),
            "edges": [list(edge) for edge in ordered_edges],
        }
    )
    resolved = ResolvedDependencySet(
        ordered, tuple(sorted(set(root_refs))), ordered_edges, identity
    )
    # Exact identity, revision, digest and owner are frozen above; only then may declared
    # references into those sources be inspected. The set itself is unchanged by the check.
    verify_reference_integrity(spec, resolved, registry)
    return resolved


def resolve_dependencies(
    spec: dict, registry: SemanticRegistry
) -> tuple[Coordinate, ...]:
    return resolve_dependency_set(spec, registry).coordinates
