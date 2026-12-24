from __future__ import annotations

from ..engine.models import Coordinate, SemanticIR


def construct_semantic_ir(
    spec: dict,
    coords: tuple[Coordinate, ...],
    *,
    root_dependencies: tuple[str, ...] = (),
    dependency_edges: tuple[tuple[str, str], ...] = (),
    ir_schema: str = "l9.semantic-ir/v1",
    subject_ref: str | None = None,
) -> SemanticIR:
    ref = (
        subject_ref
        or spec.get("id")
        or spec.get("product", {}).get("id")
        or spec.get("repository", {}).get("id")
        or spec.get("workflow", {}).get("id")
        or "unknown"
    )
    deps = tuple(c.ref for c in coords)
    return SemanticIR(
        ir_schema,
        str(ref),
        coords,
        spec,
        deps,
        {
            "source_schema": spec.get("schema"),
            "root_dependencies": list(root_dependencies),
            "dependency_edges": [list(edge) for edge in dependency_edges],
        },
    )
