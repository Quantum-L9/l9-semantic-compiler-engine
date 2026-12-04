from __future__ import annotations

from collections import defaultdict, deque

from ..engine.errors import DependencyCycle


class DependencyGraph:
    def __init__(self):
        self.edges: dict[str, set[str]] = defaultdict(set)

    def add(self, node: str, depends_on: str) -> None:
        self.edges[node].add(depends_on)
        self.edges.setdefault(depends_on, set())

    def topological(self) -> tuple[str, ...]:
        indeg = {n: 0 for n in self.edges}
        rev = defaultdict(set)
        for n, deps in self.edges.items():
            indeg[n] += len(deps)
            for d in deps:
                rev[d].add(n)
        q = deque(sorted(n for n, v in indeg.items() if v == 0))
        out = []
        while q:
            n = q.popleft()
            out.append(n)
            for child in sorted(rev[n]):
                indeg[child] -= 1
                if indeg[child] == 0:
                    q.append(child)
        if len(out) != len(indeg):
            raise DependencyCycle("dependency cycle")
        return tuple(out)

    def transitive_dependencies(self, node: str) -> tuple[str, ...]:
        seen = set()
        stack = list(self.edges.get(node, ()))
        while stack:
            n = stack.pop()
            if n in seen:
                continue
            seen.add(n)
            stack.extend(self.edges.get(n, ()))
        return tuple(sorted(seen))

    def affected_dependents(self, changed: str) -> tuple[str, ...]:
        rev = defaultdict(set)
        for n, deps in self.edges.items():
            for d in deps:
                rev[d].add(n)
        seen = set()
        stack = list(rev.get(changed, ()))
        while stack:
            n = stack.pop()
            if n in seen:
                continue
            seen.add(n)
            stack.extend(rev.get(n, ()))
        return tuple(sorted(seen))
