from __future__ import annotations

from ..ir.dependency import DependencyGraph
from .resolve import ResolvedDependencySet


def construct_dependency_graph(
    subject_ref: str, resolved: ResolvedDependencySet
) -> DependencyGraph:
    graph = DependencyGraph()
    graph.edges.setdefault(subject_ref, set())
    for dep in resolved.root_dependencies:
        graph.add(subject_ref, dep)
    for parent, dep in resolved.edges:
        graph.add(parent, dep)
    return graph
