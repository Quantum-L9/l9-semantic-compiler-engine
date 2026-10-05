from __future__ import annotations
from typing import Any

from .errors import SemanticCompilerError
from .models import CompilationFailure, PassObservation


_RESOLUTIONS = {
    "INVALID_REQUEST": "correct the compile request to the declared request contract",
    "INVALID_SPEC": "correct the semantic specification to an admitted schema and required shape",
    "INVALID_PROFILE": "supply an exact compilation profile ref and digest",
    "INVALID_CALCULUS": "supply a valid admitted calculus definition",
    "INVALID_TARGET_BINDING": "supply a valid explicit target binding definition",
    "UNRESOLVED_REFERENCE": "supply an exact resolvable semantic reference with current coordinates",
    "REVISION_MISMATCH": "rebind the source or dependency to its exact revision and digest",
    "UNKNOWN_SEMANTIC_OPERATOR": "resolve the operator to an admitted semantic calculus before compilation",
    "AMBIGUOUS_SEMANTICS": "resolve the ambiguous semantic meaning before compilation",
    "TYPE_MISMATCH": "correct the semantic type mismatch at the reported coordinates",
    "DIMENSION_MISMATCH": "correct the semantic dimension mismatch at the reported coordinates",
    "UNSATISFIED_PRECONDITION": "satisfy the reported compile precondition before retrying",
    "DEPENDENCY_CYCLE": "remove the dependency cycle or provide admitted fixed-point semantics",
    "UNSUPPORTED_CALCULUS": "bind an admitted supported calculus before compilation",
    "TARGET_BINDING_MISSING": "supply an explicit admitted target binding chain",
    "TARGET_CAPABILITY_INSUFFICIENT": "supply a compatible target capability or binding chain",
    "LOWERING_UNAVAILABLE": "provide an admitted lowering for the requested target",
    "OUTPUT_PATH_FORBIDDEN": "choose an authorized relative output path inside the output root",
    "FORBIDDEN_DEPENDENCY": "remove or replace the forbidden dependency",
    "STRUCTURAL_VALIDATION_FAILED": "correct the generated artifact structure before treating compilation as successful",
    "SEMANTIC_DIVERGENCE": "resolve the reported semantic divergence before accepting the compiled artifact",
    "MATERIAL_SEMANTIC_UNKNOWN": "resolve the reported material semantic Unknown to an admitted exact contract before reuse",
}


def build_failure(
    *,
    error: SemanticCompilerError,
    pass_ref: str,
    subject_ref: str,
    subject_revision: str,
    subject_digest: str,
    passes: tuple[PassObservation, ...],
) -> CompilationFailure:
    diagnostics: dict[str, Any] = {
        "error_code": error.code,
        "message": str(error),
    }
    diagnostics.update(error.diagnostics)
    required = _RESOLUTIONS.get(error.code) if error.outcome == "blocked" else None
    return CompilationFailure(
        status=error.outcome,
        typed_failure=error.typed_ref,
        failing_pass_ref=error.pass_ref or pass_ref,
        exact_subject_coordinates={
            "ref": subject_ref,
            "revision": subject_revision,
            "digest": subject_digest,
        },
        diagnostic_coordinates=diagnostics,
        required_resolution=required,
        first_divergence_report=error.first_divergence,
        passes=passes,
    )
