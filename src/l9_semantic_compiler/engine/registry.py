from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from .loader import load_document, LoadedDocument
from .errors import UnresolvedReference, RevisionMismatch, AmbiguousSemantics

_CORE_SEMANTIC_REFS = {
    'l9.semantic-algebra/compiler-core@1',
    'l9.domain-calculus/compiler-core-projection@1',
}
_CORE_CONTRACT_CATALOG_DIGEST = 'sha256:bf22bf976737bd132e94ac7344a60fa3c5156b6fe7914cc5d4805693062c60da'

@dataclass(frozen=True)
class RegistryEntry:
    ref: str
    loaded: LoadedDocument
    revision: str | None = None
    semantic_owner: str | None = None

def _declared_semantic_coordinates(document: Any, ref: str) -> tuple[str | None, str | None] | None:
    """Return source-declared revision/owner for compiler algebra/calculus refs.

    These coordinates come from the resolved semantic source itself, so caller-supplied
    metadata cannot self-authorize an algebra/calculus dependency.
    """
    if not isinstance(document, dict):
        return None
    algebra = document.get("semantic_algebra")
    if isinstance(algebra, dict) and algebra.get("id") == ref:
        return algebra.get("revision"), algebra.get("semantic_owner")
    calculi = document.get("domain_calculi") or []
    if isinstance(calculi, list):
        for item in calculi:
            if isinstance(item, dict) and item.get("id") == ref:
                return item.get("revision"), item.get("semantic_owner")
    return None


class SemanticRegistry:
    def __init__(self):
        self._entries: dict[str, RegistryEntry] = {}

    def add(self, ref: str, path: str | Path, *, revision: str | None = None, semantic_owner: str | None = None, expected_digest: str | None = None) -> RegistryEntry:
        loaded = load_document(path)
        if expected_digest and loaded.digest != expected_digest:
            raise RevisionMismatch(f"digest mismatch for {ref}: expected {expected_digest}, got {loaded.digest}")
        if ref in _CORE_SEMANTIC_REFS and loaded.digest != _CORE_CONTRACT_CATALOG_DIGEST:
            raise RevisionMismatch(
                f"{ref} must resolve to the admitted compiler-core contract catalog",
                diagnostics={
                    'ref': ref,
                    'expected_catalog_digest': _CORE_CONTRACT_CATALOG_DIGEST,
                    'observed_digest': loaded.digest,
                },
            )
        declared = _declared_semantic_coordinates(loaded.document, ref)
        if declared is not None:
            declared_revision, declared_owner = declared
            if not declared_revision or not declared_owner:
                raise RevisionMismatch(f"{ref} source-declared coordinates incomplete")
            if revision is not None and revision != declared_revision:
                raise RevisionMismatch(f"{ref} revision disagrees with resolved source")
            if semantic_owner is not None and semantic_owner != declared_owner:
                raise RevisionMismatch(f"{ref} semantic owner disagrees with resolved source")
            revision, semantic_owner = str(declared_revision), str(declared_owner)
        entry = RegistryEntry(ref, loaded, revision, semantic_owner)
        existing = self._entries.get(ref)
        if existing is not None:
            same = (
                existing.loaded.digest == entry.loaded.digest
                and existing.revision == entry.revision
                and existing.semantic_owner == entry.semantic_owner
            )
            if same:
                return existing
            raise AmbiguousSemantics(
                f"duplicate semantic ref with conflicting coordinates: {ref}",
                diagnostics={
                    "ref": ref,
                    "existing_digest": existing.loaded.digest,
                    "new_digest": entry.loaded.digest,
                    "existing_revision": existing.revision,
                    "new_revision": entry.revision,
                    "existing_semantic_owner": existing.semantic_owner,
                    "new_semantic_owner": entry.semantic_owner,
                },
            )
        self._entries[ref] = entry
        return entry

    def add_document(self, ref: str, document: Any, digest: str, *, revision: str | None = None, semantic_owner: str | None = None) -> None:
        from pathlib import Path
        if ref in _CORE_SEMANTIC_REFS:
            raise RevisionMismatch(
                f"{ref} requires file-backed resolution from the admitted compiler-core contract catalog",
                diagnostics={
                    'ref': ref,
                    'expected_catalog_digest': _CORE_CONTRACT_CATALOG_DIGEST,
                    'observed_digest': digest,
                },
            )
        declared = _declared_semantic_coordinates(document, ref)
        if declared is not None:
            declared_revision, declared_owner = declared
            if not declared_revision or not declared_owner:
                raise RevisionMismatch(f"{ref} source-declared coordinates incomplete")
            if revision is not None and revision != declared_revision:
                raise RevisionMismatch(f"{ref} revision disagrees with resolved source")
            if semantic_owner is not None and semantic_owner != declared_owner:
                raise RevisionMismatch(f"{ref} semantic owner disagrees with resolved source")
            revision, semantic_owner = str(declared_revision), str(declared_owner)
        entry = RegistryEntry(ref, LoadedDocument(Path(f"<{ref}>") , document, digest), revision, semantic_owner)
        existing = self._entries.get(ref)
        if existing is not None:
            same = (
                existing.loaded.digest == entry.loaded.digest
                and existing.revision == entry.revision
                and existing.semantic_owner == entry.semantic_owner
            )
            if same:
                return
            raise AmbiguousSemantics(f"duplicate semantic ref with conflicting coordinates: {ref}")
        self._entries[ref] = entry

    def resolve(self, ref: str) -> RegistryEntry:
        try: return self._entries[ref]
        except KeyError as exc: raise UnresolvedReference(ref) from exc

    def contains(self, ref: str) -> bool: return ref in self._entries
    def refs(self) -> tuple[str, ...]: return tuple(sorted(self._entries))
