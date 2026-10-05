from __future__ import annotations
from dataclasses import dataclass
from ..engine.registry import SemanticRegistry
from ..engine.models import Coordinate
from ..engine.canonical import digest
from ..engine.errors import UnresolvedReference, RevisionMismatch, DependencyCycle


@dataclass(frozen=True)
class ResolvedDependencySet:
    coordinates: tuple[Coordinate, ...]
    root_dependencies: tuple[str, ...]
    edges: tuple[tuple[str, str], ...]
    digest: str


def _semantic_inputs(document: dict) -> list[dict]:
    values = document.get('semantic_inputs', [])
    if values is None:
        return []
    if not isinstance(values, list):
        raise UnresolvedReference('semantic_inputs must be a list')
    return values


def resolve_dependency_set(spec: dict, registry: SemanticRegistry) -> ResolvedDependencySet:
    roots = _semantic_inputs(spec)
    root_refs: list[str] = []
    coordinates: dict[str, Coordinate] = {}
    edges: set[tuple[str, str]] = set()
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(item: dict, parent: str | None) -> None:
        ref = item.get('ref')
        if not ref:
            raise UnresolvedReference('semantic input ref missing')
        for field in ('revision', 'digest', 'semantic_owner'):
            if not item.get(field):
                raise UnresolvedReference(f'{ref} semantic input {field} missing')
        if parent is not None:
            edges.add((parent, ref))
        if ref in visiting:
            raise DependencyCycle(f'dependency cycle at {ref}')
        entry = registry.resolve(ref)
        expected = item['digest']
        if expected != entry.loaded.digest:
            raise RevisionMismatch(f'{ref} digest mismatch')
        declared_revision = item['revision']
        if entry.revision != declared_revision:
            raise RevisionMismatch(f'{ref} revision mismatch')
        declared_owner = item['semantic_owner']
        if entry.semantic_owner != declared_owner:
            raise RevisionMismatch(f'{ref} semantic owner mismatch')
        coordinate = Coordinate(ref, entry.loaded.digest, entry.revision, entry.semantic_owner)
        existing = coordinates.get(ref)
        if existing and existing != coordinate:
            raise RevisionMismatch(f'{ref} resolved inconsistently')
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
        ref = item.get('ref')
        if ref:
            root_refs.append(ref)
        visit(item, None)

    ordered = tuple(coordinates[ref] for ref in sorted(coordinates))
    ordered_edges = tuple(sorted(edges))
    identity = digest({
        'coordinates': [
            {'ref': c.ref, 'digest': c.digest, 'revision': c.revision, 'semantic_owner': c.semantic_owner}
            for c in ordered
        ],
        'root_dependencies': sorted(set(root_refs)),
        'edges': [list(edge) for edge in ordered_edges],
    })
    return ResolvedDependencySet(ordered, tuple(sorted(set(root_refs))), ordered_edges, identity)


def resolve_dependencies(spec: dict, registry: SemanticRegistry) -> tuple[Coordinate, ...]:
    return resolve_dependency_set(spec, registry).coordinates
