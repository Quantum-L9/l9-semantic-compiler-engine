from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Coordinate:
    ref: str
    digest: str
    revision: str | None = None
    semantic_owner: str | None = None


@dataclass(frozen=True)
class SemanticIR:
    schema: str
    subject_ref: str
    source_coordinates: tuple[Coordinate, ...]
    payload: Any
    dependency_refs: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class TargetIR:
    schema: str
    subject_ref: str
    source_ir_digest: str
    binding_chain: tuple[str, ...]
    target: str
    payload: Any


@dataclass(frozen=True)
class ArtifactSpec:
    artifact_ref: str
    relative_path: str
    target: str
    target_ir_digest: str
    content: bytes


@dataclass(frozen=True)
class ArtifactPlan:
    schema: str
    artifacts: tuple[ArtifactSpec, ...]


@dataclass(frozen=True)
class PassObservation:
    pass_id: str
    state: str
    input_digest: str
    output_digest: str


@dataclass(frozen=True)
class TargetObservation:
    artifact_ref: str
    relative_path: str
    target: str
    observation_mode: str
    observer: str
    profile_ref: str | None
    profile_digest: str | None
    planned_content_digest: str
    observed_content_digest: str
    semantics_available: bool
    observed_semantics: Any | None
    semantic_projection_blocker: str | None = None
    evidence: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class TargetObservationSet:
    mode: str
    runtime_observation_executed: bool
    profile_ref: str | None
    profile_digest: str | None
    observations: tuple[TargetObservation, ...]
    blocker: str | None = None


@dataclass(frozen=True)
class CompilationReceipt:
    schema: str
    receipt_identity: str
    receipt_type: str
    exact_subject_ref: str
    claim: str
    operation: str
    inputs: tuple[dict[str, Any], ...]
    profile: dict[str, Any]
    output: dict[str, Any]
    governing_coordinates: dict[str, Any]
    result: str
    verification_basis: dict[str, Any]
    producer_identity: dict[str, Any]
    receipt_digest: str
    diagnostics: tuple[str, ...] = ()


@dataclass(frozen=True)
class CompilationFailure:
    status: str
    typed_failure: str
    failing_pass_ref: str
    exact_subject_coordinates: dict[str, Any]
    diagnostic_coordinates: dict[str, Any]
    required_resolution: str | None = None
    first_divergence_report: dict[str, Any] | None = None
    passes: tuple[PassObservation, ...] = ()


@dataclass(frozen=True)
class CompilationResult:
    status: str
    semantic_ir: SemanticIR
    target_irs: tuple[TargetIR, ...]
    artifact_plan: ArtifactPlan
    emitted_files: tuple[Path, ...]
    equivalence_result: str
    equivalence_report: dict[str, Any]
    target_observation: TargetObservationSet
    receipt: CompilationReceipt
    provenance: dict[str, Any]
    passes: tuple[PassObservation, ...]


@dataclass(frozen=True)
class EmittedProjection:
    """One delivered projection or composed-projection artifact and its compiler receipt."""

    ref: str
    digest: str
    path: Path
    content_digest: str
    rewritten: bool
    result: str
    unresolved_criteria: tuple[str, ...]
    receipt: CompilationReceipt
    receipt_path: Path


@dataclass(frozen=True)
class ProjectionResult:
    status: str
    operation: str
    result: str
    governing_coordinates: dict[str, Any]
    artifacts: tuple[EmittedProjection, ...]
