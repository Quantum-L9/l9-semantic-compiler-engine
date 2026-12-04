from __future__ import annotations

from ..engine.canonical import digest
from ..engine.errors import LoweringUnavailable, TargetCapabilityInsufficient
from ..engine.models import SemanticIR, TargetIR
from .projection import project_for_binding

SUPPORTED_TARGETS = frozenset(
    {"yaml", "json", "markdown", "markdown-regions", "json-schema"}
)


def lower_to_target_ir(
    semantic_ir: SemanticIR,
    bindings: tuple[dict, ...],
    *,
    sources: dict | None = None,
    compiler_version: str = "unknown",
    source_digest: str | None = None,
) -> TargetIR:
    expected_source_ir = bindings[0].get("source_ir")
    if expected_source_ir and expected_source_ir != semantic_ir.schema:
        raise TargetCapabilityInsufficient(
            f"binding source IR mismatch: expected {expected_source_ir}, got {semantic_ir.schema}",
            diagnostics={
                "binding_ref": bindings[0].get("id"),
                "expected_source_ir": expected_source_ir,
                "observed_source_ir": semantic_ir.schema,
            },
        )
    target = bindings[-1].get("target")
    if target not in SUPPORTED_TARGETS:
        raise LoweringUnavailable(str(target))
    payload = project_for_binding(
        semantic_ir,
        bindings[-1],
        sources=sources or {"$root": semantic_ir.payload},
        compiler_version=compiler_version,
        source_digest=source_digest,
    )
    return TargetIR(
        bindings[-1].get("target_ir", "l9.target-ir/v1"),
        semantic_ir.subject_ref,
        digest(semantic_ir),
        tuple(b["id"] for b in bindings),
        target,
        payload,
    )
