from __future__ import annotations

from typing import Any


class SemanticCompilerError(Exception):
    code = "INTERNAL_FAILURE"
    outcome = "failed"

    def __init__(
        self,
        message: str,
        *,
        diagnostics: dict[str, Any] | None = None,
        first_divergence: dict[str, Any] | None = None,
        pass_ref: str | None = None,
    ) -> None:
        super().__init__(message)
        self.diagnostics = diagnostics or {}
        self.first_divergence = first_divergence
        self.pass_ref = pass_ref

    @property
    def typed_ref(self) -> str:
        return f"l9.semantic-compiler.error/{self.code}"

    def bind_pass(self, pass_ref: str) -> "SemanticCompilerError":
        if self.pass_ref is None:
            self.pass_ref = pass_ref
        return self


class InvalidRequest(SemanticCompilerError):
    code = "INVALID_REQUEST"
    outcome = "blocked"


class InvalidSpec(SemanticCompilerError):
    code = "INVALID_SPEC"
    outcome = "blocked"


class UnquotedDate(InvalidSpec, TypeError):
    """YAML read a text such as 2020-01-01 as a date, and a compiled document has no form for one.

    *dates* are its places in the document that was to be digested. A ``TypeError`` as well, because that is
    what the JSON encoder raises and what some readers of it catch.
    """

    def __init__(self, dates: dict[str, str]) -> None:
        super().__init__(
            "a date without quotes has no form in a compiled document",
            diagnostics={
                "problems": [
                    f"{place or 'the value'}: {value} is read as a date; write '{value}'"
                    for place, value in dates.items()
                ]
            },
        )
        self.dates = dates


class InvalidProfile(SemanticCompilerError):
    code = "INVALID_PROFILE"
    outcome = "blocked"


class InvalidCalculus(SemanticCompilerError):
    code = "INVALID_CALCULUS"
    outcome = "blocked"


class InvalidTargetBinding(SemanticCompilerError):
    code = "INVALID_TARGET_BINDING"
    outcome = "blocked"


class UnresolvedReference(SemanticCompilerError):
    code = "UNRESOLVED_REFERENCE"
    outcome = "blocked"


class RevisionMismatch(SemanticCompilerError):
    code = "REVISION_MISMATCH"
    outcome = "blocked"


class UnknownSemanticOperator(SemanticCompilerError):
    code = "UNKNOWN_SEMANTIC_OPERATOR"
    outcome = "blocked"


class AmbiguousSemantics(SemanticCompilerError):
    code = "AMBIGUOUS_SEMANTICS"
    outcome = "blocked"


class TypeMismatch(SemanticCompilerError):
    code = "TYPE_MISMATCH"
    outcome = "blocked"


class DimensionMismatch(SemanticCompilerError):
    code = "DIMENSION_MISMATCH"
    outcome = "blocked"


class UnsatisfiedPrecondition(SemanticCompilerError):
    code = "UNSATISFIED_PRECONDITION"
    outcome = "blocked"


class DependencyCycle(SemanticCompilerError):
    code = "DEPENDENCY_CYCLE"
    outcome = "blocked"


class UnsupportedCalculus(SemanticCompilerError):
    code = "UNSUPPORTED_CALCULUS"
    outcome = "blocked"


class TargetBindingMissing(SemanticCompilerError):
    code = "TARGET_BINDING_MISSING"
    outcome = "blocked"


class TargetCapabilityInsufficient(SemanticCompilerError):
    code = "TARGET_CAPABILITY_INSUFFICIENT"
    outcome = "blocked"


class LoweringUnavailable(SemanticCompilerError):
    code = "LOWERING_UNAVAILABLE"
    outcome = "blocked"


class OutputPathForbidden(SemanticCompilerError):
    code = "OUTPUT_PATH_FORBIDDEN"
    outcome = "blocked"


class ForbiddenDependency(SemanticCompilerError):
    code = "FORBIDDEN_DEPENDENCY"
    outcome = "blocked"


class StructuralValidationFailed(SemanticCompilerError):
    code = "STRUCTURAL_VALIDATION_FAILED"
    outcome = "blocked"


class ReferenceEvaluationFailed(SemanticCompilerError):
    code = "REFERENCE_EVALUATION_FAILED"
    outcome = "failed"


class TargetObservationFailed(SemanticCompilerError):
    code = "TARGET_OBSERVATION_FAILED"
    outcome = "failed"


class RenderFailed(SemanticCompilerError):
    code = "RENDER_FAILED"
    outcome = "failed"


class SemanticDivergence(SemanticCompilerError):
    code = "SEMANTIC_DIVERGENCE"
    outcome = "blocked"


class MaterialSemanticUnknown(SemanticCompilerError):
    code = "MATERIAL_SEMANTIC_UNKNOWN"
    outcome = "blocked"


class InternalFailure(SemanticCompilerError):
    code = "INTERNAL_FAILURE"
    outcome = "failed"
