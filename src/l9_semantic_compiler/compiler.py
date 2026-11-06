"""Public compiler API.

Consumers should import from this module rather than internal implementation
modules. Internal package layout may evolve without changing this surface.
"""

from .engine.compiler import CompilationRequest, SemanticCompiler
from .engine.models import (
    CompilationFailure,
    CompilationResult,
    TargetObservation,
    TargetObservationSet,
)

__all__ = [
    "CompilationRequest",
    "CompilationResult",
    "CompilationFailure",
    "TargetObservation",
    "TargetObservationSet",
    "SemanticCompiler",
]
