from __future__ import annotations

from ..engine.canonical import digest
from ..engine.errors import (
    InvalidRequest,
    LoweringUnavailable,
    TargetCapabilityInsufficient,
)
from ..engine.models import SemanticIR, TargetIR
from .enforcing_json_schema import (
    ENFORCING_JSON_SCHEMA_TARGET,
    lower_structural_requirements,
)
from .projection import _eval_shape, project_for_binding
from .templated_text import PINNED_TARGETS, lower_pinned_output

SUPPORTED_TARGETS = (
    frozenset({"yaml", "json", "markdown", "markdown-regions", "json-schema"})
    | PINNED_TARGETS
)


def lower_to_target_ir(
    semantic_ir: SemanticIR,
    bindings: tuple[dict, ...],
    *,
    sources: dict | None = None,
    compiler_version: str = "unknown",
    source_digest: str | None = None,
    output: dict | None = None,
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
    if target not in SUPPORTED_TARGETS and target != ENFORCING_JSON_SCHEMA_TARGET:
        raise LoweringUnavailable(str(target))
    resolved_sources = sources or {"$root": semantic_ir.payload}
    if target == ENFORCING_JSON_SCHEMA_TARGET:
        # json-schema-2020-12@2 (ADR-0018, admitted by v3.63.0): the catalog entry states the keywords.
        payload = lower_structural_requirements(
            semantic_ir.payload, bindings[-1]["catalog_entry"]
        )
    elif target in PINNED_TARGETS:
        # Generic pinned-input targets: the output names its own template or asset and values.
        if not isinstance(output, dict):
            raise InvalidRequest(
                f"target {target} requires its output declaration at lowering",
                diagnostics={"binding_ref": bindings[-1].get("id")},
            )
        payload = lower_pinned_output(
            target,
            output,
            evaluate_values=lambda shape: _eval_shape(shape, resolved_sources),
        )
    else:
        payload = project_for_binding(
            semantic_ir,
            bindings[-1],
            sources=resolved_sources,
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
