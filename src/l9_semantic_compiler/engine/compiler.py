from __future__ import annotations

import json
import os
import re
import tempfile
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, TypeVar

from ..passes.bind import DEFAULT_BINDINGS_PATH, BindingRegistry
from ..passes.common import observed
from ..passes.dependency import construct_dependency_graph
from ..passes.enforcement_witness import validator_identity, witness_enforcement
from ..passes.enforcing_json_schema import (
    enforced_constraints,
    lower_structural_requirements,
)
from ..passes.equivalence import canonical_equivalence_mode, compare_observations
from ..passes.expand import expand_calculi
from ..passes.lower import lower_to_target_ir
from ..passes.normalize import canonical_normalize
from ..passes.observe import observe_filesystem, project_artifact_plan
from ..passes.parse import parse_semantic_spec, require_canonical_values
from ..passes.plan import construct_artifact_plan
from ..passes.projection import (
    COMPOSED_SCHEMA_REF,
    COMPOSITION_ENGINE_REF,
    PROJECTION_ENGINE_REF,
    PROJECTION_SCHEMA_REF,
    RECEIPT_SCHEMA_REF,
    SELECTOR_MODEL_REF,
    compose_projections,
    composed_ref,
    membership_closure_inputs,
    project_profile,
    projection_ref,
    render_artifact_bytes,
    result_from_criteria,
    verify_composed_projection,
    verify_projection_artifact,
)
from ..passes.reference import reference_interpret
from ..passes.resolve import resolve_dependency_set
from ..passes.semantic_ir import construct_semantic_ir
from ..passes.structural import structurally_validate
from ..passes.structural_requirements import (
    STRUCTURAL_REQUIREMENTS_SCHEMA,
    read_document,
    require_document,
)
from ..passes.templated_text import PINNED_TARGETS
from ..passes.typecheck import type_and_dimension_check
from ..passes.validate import (
    check_preconditions,
    schema_violations,
    validate_profile,
    validate_seed,
)
from .canonical import (
    atomic_write_if_changed_bytes,
    atomic_write_immutable_bytes,
    digest,
    digest_bytes,
    normalize,
)
from .errors import (
    InternalFailure,
    InvalidRequest,
    InvalidSpec,
    MaterialSemanticUnknown,
    RenderFailed,
    RevisionMismatch,
    SemanticCompilerError,
    StructuralValidationFailed,
    TargetCapabilityInsufficient,
    UnresolvedReference,
)
from .failures import build_failure
from .incremental import build_snapshot, plan_incremental, snapshot_coordinates
from .loader import load_document
from .models import (
    ArtifactPlan,
    ArtifactSpec,
    CompilationFailure,
    CompilationResult,
    Coordinate,
    EmittedProjection,
    ProjectionResult,
    SemanticIR,
    TargetIR,
)
from .own_stack import own_stack
from .owned_regions import materialize_artifact_bytes
from .receipts import emit_receipt, validate_receipt_document
from .registry import (
    DEFAULT_COMPILER_MANIFEST_PATH,
    CanonicalAuthority,
    SemanticRegistry,
)
from .stages import StageCheckpointSession
from .structural_candidate import StructuralCandidate

T = TypeVar("T")

# The exact semantic coordinate of a dependency. A request entry also carries `path`, which only
# locates a source for the registry: it is transport, never semantics, and must not reach the
# SemanticIR, the rendered artifacts, the observed semantics, or the receipt.
_SEMANTIC_COORDINATE_FIELDS = ("ref", "revision", "digest", "semantic_owner")


# Product-neutral projection source alias: the resolved ProductManifest of the product being
# compiled. A binding that reads the product selects ``$product`` instead of naming one product's
# source ref, so the same binding serves every product repository. The alias is registered only
# when exactly one semantic input is a ProductManifest; otherwise a ``$product`` selection is an
# unresolved source, never a guess.
PRODUCT_SOURCE_ALIAS = "$product"
PRODUCT_MANIFEST_SCHEMA = "l9.product-manifest/v1"


def product_source(source_documents: dict[str, Any]) -> Any:
    """The single ProductManifest among *source_documents*, or ``None``."""
    manifests = [
        document
        for ref, document in source_documents.items()
        if not ref.startswith("$")
        and isinstance(document, dict)
        and document.get("schema") == PRODUCT_MANIFEST_SCHEMA
    ]
    return manifests[0] if len(manifests) == 1 else None


@dataclass(frozen=True)
class CompilationRequest:
    semantic_spec_path: str
    semantic_spec_ref: str
    semantic_spec_revision: str
    semantic_spec_digest: str
    compilation_profile: dict[str, Any]
    outputs: list[dict[str, Any]]
    authorized: bool = False
    semantic_inputs: list[dict[str, Any]] | None = None
    equivalence_mode: str = "STRUCTURAL"
    output_root: str = "build/out"
    prior_receipt_path: str | None = None
    target_observation_profile: dict[str, Any] | None = None
    resume_profile: dict[str, Any] | None = None
    semantic_algebra: dict[str, Any] | None = None
    domain_calculi: list[dict[str, Any]] | None = None

    @classmethod
    def from_dict(cls, d: dict):
        if not isinstance(d, dict):
            raise InvalidRequest("compile request must be a mapping")
        if d.get("schema") != "l9.semantic-compile-request/v1":
            raise InvalidRequest("request schema")
        spec = d.get("semantic_spec")
        if not isinstance(spec, dict):
            raise InvalidRequest("semantic_spec must be a mapping")
        for key in ("path", "ref", "revision", "digest"):
            if not spec.get(key):
                raise InvalidRequest(f"semantic_spec.{key} required")
        profile = d.get("compilation_profile")
        if not isinstance(profile, dict):
            raise InvalidRequest("compilation_profile must be a mapping")
        outputs = d.get("outputs")
        if not isinstance(outputs, list):
            raise InvalidRequest("outputs must be a list")
        if any(not isinstance(item, dict) for item in outputs):
            raise InvalidRequest("every output must be a mapping")
        semantic_inputs = d.get("semantic_inputs", [])
        if semantic_inputs is None:
            semantic_inputs = []
        if not isinstance(semantic_inputs, list):
            raise InvalidRequest("semantic_inputs must be a list")
        for item in semantic_inputs:
            if not isinstance(item, dict):
                raise InvalidRequest("every semantic input must be a mapping")
            if not item.get("ref") or not item.get("path"):
                raise InvalidRequest("every semantic input requires ref and path")
        for key in ("target_observation_profile", "resume_profile"):
            value = d.get(key)
            if value is not None and not isinstance(value, dict):
                raise InvalidRequest(f"{key} must be a mapping when supplied")
        semantic_algebra = d.get("semantic_algebra")
        if semantic_algebra is not None and not isinstance(semantic_algebra, dict):
            raise InvalidRequest("semantic_algebra must be a mapping when supplied")
        domain_calculi = d.get("domain_calculi", [])
        if domain_calculi is None:
            domain_calculi = []
        if not isinstance(domain_calculi, list) or any(
            not isinstance(item, dict) for item in domain_calculi
        ):
            raise InvalidRequest("domain_calculi must be a list of mappings")
        for label, items in (
            ("semantic_algebra", [semantic_algebra] if semantic_algebra else []),
            ("domain_calculi", domain_calculi),
        ):
            for item in items:
                for field in ("ref", "path", "revision", "digest", "semantic_owner"):
                    if not item.get(field):
                        raise InvalidRequest(f"{label} dependency requires {field}")
        return cls(
            spec["path"],
            spec["ref"],
            spec["revision"],
            spec["digest"],
            profile,
            outputs,
            bool(d.get("authorized")),
            semantic_inputs,
            d.get("equivalence_mode", "STRUCTURAL"),
            d.get("output_root", "build/out"),
            d.get("prior_compilation_receipt"),
            d.get("target_observation_profile"),
            d.get("resume_profile"),
            semantic_algebra,
            domain_calculi,
        )

    def semantic_dependencies(self) -> list[dict[str, Any]]:
        """Return the complete effective P2 dependency surface for every entry mode."""
        dependencies = list(self.semantic_inputs or [])
        if self.semantic_algebra:
            dependencies.append(self.semantic_algebra)
        dependencies.extend(self.domain_calculi or [])
        return dependencies


def _authority_from_request(d: Any) -> dict[str, str]:
    if not isinstance(d, dict):
        raise InvalidRequest("authority must be a mapping")
    for key in ("repository", "root", "revision"):
        if not isinstance(d.get(key), str) or not d.get(key):
            raise InvalidRequest(f"authority.{key} required")
    return {
        "repository": d["repository"],
        "root": d["root"],
        "revision": d["revision"],
        "manifest_path": str(d.get("manifest_path") or DEFAULT_COMPILER_MANIFEST_PATH),
    }


def _pinned(d: Any, label: str) -> dict[str, str]:
    if not isinstance(d, dict) or not d.get("ref") or not d.get("digest"):
        raise InvalidRequest(f"{label} requires exact ref and digest")
    return {"ref": str(d["ref"]), "digest": str(d["digest"])}


def _source_classes_from_request(value: Any) -> tuple[str, ...] | None:
    """Optional explicit restriction to declared source classes; absent means the whole profile."""
    if value is None:
        return None
    if (
        not isinstance(value, list)
        or not value
        or not all(isinstance(item, str) and item for item in value)
        or len(set(value)) != len(value)
    ):
        raise InvalidRequest(
            "source_classes must be a non-empty list of distinct source class names",
            diagnostics={"source_classes": value},
        )
    return tuple(value)


@dataclass(frozen=True)
class ProjectionRequest:
    """Canonical projection request (l9.compiler/projection-engine@1 required inputs).

    `source_classes` restricts the request to an explicit subset of the profile's declared
    source classes. Every projection artifact carries exactly one source coordinate, so a
    restricted request emits the same bytes for a source as the whole-profile request does;
    it only leaves the other declared classes unprojected. Absent means the whole profile.
    """

    authority: dict[str, str]
    projection_profile: dict[str, str]
    sources: tuple[dict[str, str], ...]
    output_root: str = "build/projections"
    source_classes: tuple[str, ...] | None = None

    @classmethod
    def from_dict(cls, d: Any) -> ProjectionRequest:
        if (
            not isinstance(d, dict)
            or d.get("schema") != "l9.semantic-projection-request/v1"
        ):
            raise InvalidRequest("projection request schema")
        sources = d.get("sources")
        if not isinstance(sources, list) or not sources:
            raise InvalidRequest("projection request requires pinned canonical sources")
        pins = tuple(_pinned(item, "every source") for item in sources)
        if len({p["ref"] for p in pins}) != len(pins):
            raise InvalidRequest("duplicate source pin")
        return cls(
            _authority_from_request(d.get("authority")),
            _pinned(d.get("projection_profile"), "projection_profile"),
            pins,
            str(d.get("output_root") or "build/projections"),
            _source_classes_from_request(d.get("source_classes")),
        )


@dataclass(frozen=True)
class CompositionRequest:
    """Canonical composition request (l9.compiler/composition-engine@1 required inputs)."""

    authority: dict[str, str]
    composition_profile: dict[str, str]
    components: tuple[str, ...]
    output_root: str = "build/projections"

    @classmethod
    def from_dict(cls, d: Any) -> CompositionRequest:
        if (
            not isinstance(d, dict)
            or d.get("schema") != "l9.semantic-composition-request/v1"
        ):
            raise InvalidRequest("composition request schema")
        components = d.get("components")
        if (
            not isinstance(components, list)
            or not components
            or not all(isinstance(c, str) and c for c in components)
        ):
            raise InvalidRequest(
                "composition request requires component projection artifact paths"
            )
        return cls(
            _authority_from_request(d.get("authority")),
            _pinned(d.get("composition_profile"), "composition_profile"),
            tuple(components),
            str(d.get("output_root") or "build/projections"),
        )


def _open_authority(spec: dict[str, str]) -> CanonicalAuthority:
    return CanonicalAuthority(
        spec["root"],
        spec["revision"],
        repository=spec["repository"],
        manifest_path=spec["manifest_path"],
    )


def _artifact_content(content: bytes) -> Any:
    """Artifact-set digest entry: UTF-8 text as before, other bytes in the stage-cache form."""
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        return {"$bytes_hex": content.hex()}


def _pinned_inputs(target_irs: tuple[TargetIR, ...], outputs: list[dict]) -> list[dict]:
    """One receipt and provenance entry per template or asset a pinned-input output consumed."""
    entries = []
    for index, (tir, out) in enumerate(zip(target_irs, outputs, strict=True)):
        if tir.target not in PINNED_TARGETS:
            continue
        for pin in tir.payload["inputs"]:
            entries.append(
                {
                    "ref": f"l9.pinned-input/{out.get('id') or index}/{pin['role']}",
                    "digest": pin["digest"],
                    "path": pin["path"],
                    "role": pin["role"],
                }
            )
    return entries


def _slug(ref: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", ref)


def load_artifact_file(path: str | Path) -> Any:
    """Read a delivered projection or composed artifact exactly as emitted (canonical JSON)."""
    raw = Path(path).read_bytes()
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InvalidSpec(
            "projection artifact is not readable JSON",
            diagnostics={"path": str(path), "exception_type": type(exc).__name__},
        ) from exc


def _governing(
    authority: CanonicalAuthority,
    engine_ref: str,
    artifact_schema_ref: str,
    profile_catalog: Any,
) -> dict[str, Any]:
    governing = authority.coordinates()
    governing["engine_contract"] = authority.contract(engine_ref).coordinate()
    governing["artifact_schema"] = authority.artifact_schema(
        artifact_schema_ref
    ).coordinate()
    governing["receipt_schema"] = authority.artifact_schema(
        RECEIPT_SCHEMA_REF
    ).coordinate()
    governing["profile_catalog"] = profile_catalog.coordinate()
    if engine_ref == PROJECTION_ENGINE_REF:
        governing["selector_model"] = authority.compiler_catalog(
            SELECTOR_MODEL_REF
        ).coordinate()
    return governing


def _deliver(
    *,
    authority: CanonicalAuthority,
    artifact: dict[str, Any],
    relative_path: str,
    root: Path,
    verify: Callable[[Any], dict[str, Any]],
    receipt_args: dict[str, Any],
    compiler_version: str,
) -> EmittedProjection:
    """Validate, emit, re-verify the delivered bytes read back, and bind them in a receipt."""
    verify(artifact)  # validate before emission: an invalid artifact is never written
    data = render_artifact_bytes(artifact)
    path = root / relative_path
    rewritten = atomic_write_if_changed_bytes(path, data)
    delivered = path.read_bytes()
    if delivered != data:
        raise RenderFailed(
            "delivered artifact bytes differ from the emitted bytes",
            diagnostics={"criterion": "delivered_bytes", "path": relative_path},
        )
    report = verify(load_artifact_file(path))
    criteria = dict(report["criteria"])
    criteria["delivered_bytes"] = {
        "status": "pass",
        "path": relative_path,
        "content_digest": digest_bytes(delivered),
    }
    result, unresolved = result_from_criteria(criteria)
    verification = {
        "criteria": criteria,
        "coverage": "complete" if not unresolved else "incomplete",
        "unresolved_criteria": unresolved,
        # PHASE-AUDIT F2-1: this re-resolution runs in the producer's own process and run, so it
        # is a producer self-check (phase 2). Independent verification is `verify-projection`
        # (passes/projection.py verify_projection_artifact), run by a non-producer. Successor of
        # the former value "independent_reresolution_from_governing_authority".
        "verification_mode": "producer_reresolution_from_governing_authority",
        "independent_check": "verify-projection",
    }
    for key in ("selection_coverage", "components"):
        if key in report:
            verification[key] = report[key]
    receipt = emit_receipt(
        verification=verification,
        result=result,
        compiler_version=compiler_version,
        **receipt_args,
    )
    receipt_document = normalize(asdict(receipt))
    violations = schema_violations(
        receipt_document, authority.artifact_schema(RECEIPT_SCHEMA_REF).document
    )
    if violations:
        raise StructuralValidationFailed(
            "compiler receipt violates the canonical compiler-receipt schema",
            diagnostics={"criterion": "receipt_schema", "violations": violations},
        )
    receipt_path = (
        root / "receipts" / (receipt.receipt_identity.rsplit("/", 1)[1] + ".json")
    )
    receipt_bytes = render_artifact_bytes(receipt_document)
    atomic_write_immutable_bytes(receipt_path, receipt_bytes)
    validate_receipt_document(
        load_artifact_file(receipt_path), expected_subject_ref=receipt.exact_subject_ref
    )
    return EmittedProjection(
        ref=receipt.exact_subject_ref,
        digest=receipt.output["digest"],
        path=path,
        content_digest=digest_bytes(delivered),
        rewritten=rewritten,
        result=result,
        unresolved_criteria=tuple(unresolved),
        receipt=receipt,
        receipt_path=receipt_path,
    )


def _render_transactionally(
    *, root: Path, plan: ArtifactPlan, affected: set[str]
) -> tuple[list[Path], list[str], list[str]]:
    root_abs = root.resolve()
    all_paths: list[Path] = []
    rewritten: list[str] = []
    byte_preserved: list[str] = []
    staged: list[tuple[ArtifactSpec, Path, Path, bool, bytes | None]] = []

    # nosemgrep: l9.baseline.python.broad-except -- preflight: any fault deletes staged temp files and raises RenderFailed
    try:
        # P11 preflight: compute every desired byte sequence and stage every changed
        # artifact before mutating any target. This preserves all-or-rollback behavior.
        for art in plan.artifacts:
            path = (root / art.relative_path).resolve()
            if root_abs not in path.parents and path != root_abs:
                raise InvalidRequest(
                    "output escaped root",
                    diagnostics={
                        "relative_path": art.relative_path,
                        "output_root": str(root),
                    },
                )
            all_paths.append(path)
            if art.relative_path not in affected:
                byte_preserved.append(art.relative_path)
                continue
            desired = materialize_artifact_bytes(
                target=art.target, content=art.content, path=path
            )
            if path.exists() and path.read_bytes() == desired:
                byte_preserved.append(art.relative_path)
                continue
            original_exists = path.exists()
            original_bytes = path.read_bytes() if original_exists else None
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, temp_name = tempfile.mkstemp(
                prefix=f".{path.name}.l9-", dir=path.parent
            )
            temp_path = Path(temp_name)
            # nosemgrep: l9.baseline.python.broad-except -- staging cleanup: any fault deletes the temp file, then re-raises
            try:
                with os.fdopen(fd, "wb") as handle:
                    handle.write(desired)
                    handle.flush()
                    os.fsync(handle.fileno())
            except Exception:
                temp_path.unlink(missing_ok=True)
                raise
            staged.append((art, path, temp_path, original_exists, original_bytes))

        committed: list[tuple[ArtifactSpec, Path, bool, bytes | None]] = []
        # nosemgrep: l9.baseline.python.broad-except -- transactional commit: any fault rolls back every replaced file, then raises
        try:
            for art, path, temp_path, original_exists, original_bytes in staged:
                os.replace(temp_path, path)
                committed.append((art, path, original_exists, original_bytes))
                rewritten.append(art.relative_path)
        except Exception as exc:
            rollback_errors: list[str] = []
            for art, path, original_exists, original_bytes in reversed(committed):
                # nosemgrep: l9.baseline.python.broad-except -- rollback must try every file; each fault is recorded and reported, not swallowed
                try:
                    if original_exists:
                        fd, rollback_name = tempfile.mkstemp(
                            prefix=f".{path.name}.l9-rollback-", dir=path.parent
                        )
                        rollback_path = Path(rollback_name)
                        with os.fdopen(fd, "wb") as handle:
                            handle.write(original_bytes or b"")
                            handle.flush()
                            os.fsync(handle.fileno())
                        os.replace(rollback_path, path)
                    else:
                        path.unlink(missing_ok=True)
                except Exception as rollback_exc:
                    rollback_errors.append(
                        f"{art.relative_path}:{type(rollback_exc).__name__}"
                    )
            for _, _, temp_path, _, _ in staged:
                temp_path.unlink(missing_ok=True)
            raise RenderFailed(
                "transactional rendering failed; committed outputs were rolled back",
                diagnostics={
                    "exception_type": type(exc).__name__,
                    "committed_before_failure": [
                        a.relative_path for a, *_ in committed
                    ],
                    "rollback_errors": rollback_errors,
                },
            ) from exc
    except SemanticCompilerError:
        for _, _, temp_path, _, _ in staged:
            temp_path.unlink(missing_ok=True)
        raise
    except Exception as exc:
        for _, _, temp_path, _, _ in staged:
            temp_path.unlink(missing_ok=True)
        raise RenderFailed(
            "transactional rendering preflight failed before commit",
            diagnostics={"exception_type": type(exc).__name__},
        ) from exc

    return all_paths, rewritten, byte_preserved


class SemanticCompiler:
    version = "0.24.0"

    def __init__(
        self,
        *,
        bindings_path: str | Path | None = None,
        authority_revision: str = "assumed-admitted-semantic-compiler-foundation@1",
        structural_candidate: StructuralCandidate | None = None,
    ):
        self.bindings = BindingRegistry(bindings_path or DEFAULT_BINDINGS_PATH)
        self.authority_revision = authority_revision
        # json-schema-2020-12@2 exists only when its authority was read: the pinned one, or a
        # candidate under the gate (ADR-0018, ADR-0021).
        self.structural_candidate = structural_candidate
        if structural_candidate is not None:
            self.bindings.add_candidate(structural_candidate.local_binding())

    @staticmethod
    def _at(tracker: dict[str, Any], pass_ref: str, fn: Callable[[], T]) -> T:
        tracker["pass_ref"] = pass_ref
        # nosemgrep: l9.baseline.python.broad-except -- pass boundary: a non-compiler fault becomes a typed InternalFailure bound to its pass
        try:
            return fn()
        except SemanticCompilerError as exc:
            raise exc.bind_pass(pass_ref)
        except Exception as exc:
            raise InternalFailure(
                str(exc),
                diagnostics={"exception_type": type(exc).__name__},
                pass_ref=pass_ref,
            ) from exc

    def project(self, request: ProjectionRequest) -> ProjectionResult:
        """Compile an admitted projection profile into digest-bound projection artifacts.

        Raises typed SemanticCompilerError on any unresolved, mismatched, stale or invalid input.
        """
        authority = _open_authority(request.authority)
        pins = {p["ref"]: p["digest"] for p in request.sources}
        profile_ref = request.projection_profile["ref"]
        artifacts = project_profile(
            authority,
            profile_ref=profile_ref,
            profile_digest=request.projection_profile["digest"],
            source_pins=pins,
            compiler_version=self.version,
            source_classes=request.source_classes,
        )
        catalog = authority.resolve_profile(profile_ref).catalog
        governing = _governing(
            authority, PROJECTION_ENGINE_REF, PROJECTION_SCHEMA_REF, catalog
        )
        # Validate every artifact before publishing any, so a failure on a later source
        # leaves no partial result set from a failed multi-source request.
        for artifact in artifacts:
            verify_projection_artifact(authority, artifact)
        root = Path(request.output_root)
        emitted = []
        for artifact in artifacts:
            ref = projection_ref(profile_ref, artifact["source_ref"])
            source_path = next(
                s["path"]
                for s in authority.source_registry.document["sources"]
                if s.get("id") == artifact["source_ref"]
            )
            emitted.append(
                _deliver(
                    authority=authority,
                    artifact=artifact,
                    relative_path=f"{_slug(profile_ref)}/{_slug(artifact['source_ref'])}.projection.json",
                    root=root,
                    verify=lambda document: verify_projection_artifact(
                        authority, document
                    ),
                    receipt_args={
                        "subject_ref": ref,
                        "operation": "projection",
                        "inputs": [
                            {
                                "ref": artifact["source_ref"],
                                "digest": artifact["source_digest"],
                                "revision": authority.revision,
                                "path": source_path,
                            },
                            # Empty unless the profile opts into membership closure.
                            *membership_closure_inputs(
                                authority, profile_ref, artifact["source_ref"]
                            ),
                        ],
                        "profile": {
                            "ref": profile_ref,
                            "digest": artifact["projection_profile_digest"],
                        },
                        "output": {"ref": ref, "digest": artifact["projection_digest"]},
                        "governing": governing,
                    },
                    compiler_version=self.version,
                )
            )
        return ProjectionResult(
            "succeeded",
            "projection",
            "pass" if all(e.result == "pass" for e in emitted) else "unknown",
            governing,
            tuple(emitted),
        )

    def compose(self, request: CompositionRequest) -> ProjectionResult:
        """Compose verified projection artifacts into one consumer view under a composition profile."""
        authority = _open_authority(request.authority)
        components = [load_artifact_file(p) for p in request.components]
        composed, _ = compose_projections(
            authority,
            profile_ref=request.composition_profile["ref"],
            profile_digest=request.composition_profile["digest"],
            components=components,
        )
        profile_ref = composed["composition_profile"]["ref"]
        catalog = authority.resolve_profile(profile_ref).catalog
        governing = _governing(
            authority, COMPOSITION_ENGINE_REF, COMPOSED_SCHEMA_REF, catalog
        )
        ref = composed_ref(profile_ref, components)
        emitted = _deliver(
            authority=authority,
            artifact=composed,
            relative_path=f"composed/{_slug(ref)}.composed.json",
            root=Path(request.output_root),
            verify=lambda document: verify_composed_projection(
                authority, document, components
            ),
            receipt_args={
                "subject_ref": ref,
                "operation": "composition",
                "inputs": [
                    {"ref": c["projection_ref"], "digest": c["projection_digest"]}
                    for c in composed["components"]
                ],
                "profile": dict(composed["composition_profile"]),
                "output": {"ref": ref, "digest": composed["composition_digest"]},
                "governing": governing,
            },
            compiler_version=self.version,
        )
        return ProjectionResult(
            "succeeded", "composition", emitted.result, governing, (emitted,)
        )

    def compile(
        self, request: CompilationRequest, *, registry: SemanticRegistry | None = None
    ) -> CompilationResult:
        """Strict compile API. Semantic failures raise typed SemanticCompilerError exceptions."""
        tracker: dict[str, Any] = {"pass_ref": "P0.parsing", "passes": []}
        return self._run(request, registry=registry, tracker=tracker)

    def compile_outcome(
        self,
        request: CompilationRequest,
        *,
        registry: SemanticRegistry | None = None,
    ) -> CompilationResult | CompilationFailure:
        """Canonical machine outcome API. Failures are returned as typed workflow results."""
        tracker: dict[str, Any] = {"pass_ref": "P0.parsing", "passes": []}
        try:
            return self._run(request, registry=registry, tracker=tracker)
        except SemanticCompilerError as exc:
            failure = build_failure(
                error=exc,
                pass_ref=tracker["pass_ref"],
                subject_ref=request.semantic_spec_ref,
                subject_revision=request.semantic_spec_revision,
                subject_digest=request.semantic_spec_digest,
                passes=tuple(tracker["passes"]),
            )
            stage_session = tracker.get("stage_session")
            if stage_session is not None and stage_session.enabled:
                diagnostics = dict(failure.diagnostic_coordinates)
                diagnostics["recovery"] = stage_session.report(tracker["passes"])
                failure = replace(failure, diagnostic_coordinates=diagnostics)
            return failure

    def _run(
        self,
        request: CompilationRequest,
        *,
        registry: SemanticRegistry | None,
        tracker: dict[str, Any],
    ) -> CompilationResult:
        run = self._compile_impl
        if self.structural_candidate is not None:
            # Its documents may nest as deep as their schema allows, whoever calls the compiler.
            run = own_stack(run)
        return run(request, registry=registry, tracker=tracker)

    def _compile_impl(
        self,
        request: CompilationRequest,
        *,
        registry: SemanticRegistry | None,
        tracker: dict[str, Any],
    ) -> CompilationResult:
        registry = registry or SemanticRegistry()
        passes = tracker["passes"]
        req = {"authorized": request.authorized, "outputs": request.outputs}
        structural = self.structural_candidate
        # What every receipt and provenance of a compile under the gate carries.
        candidate_label = (
            {"pending_admission": structural.label}
            if structural is not None and structural.label is not None
            else {}
        )
        stage_session = StageCheckpointSession(
            profile=request.resume_profile,
            semantic_spec_ref=request.semantic_spec_ref,
            semantic_spec_revision=request.semantic_spec_revision,
            semantic_spec_digest=request.semantic_spec_digest,
            compilation_profile=request.compilation_profile,
            outputs=request.outputs,
            equivalence_mode=request.equivalence_mode,
            target_observation_profile=request.target_observation_profile,
            authority_revision=self.authority_revision,
            compiler_version=self.version,
            pending_admission=candidate_label.get("pending_admission"),
        )
        tracker["stage_session"] = stage_session

        def record_pass(pass_id: str, state: str, before: Any, after: Any):
            observation = observed(pass_id, state, before, after)
            passes.append(observation)
            stage_session.record(observation, after, operation=state)
            return observation

        def run_reusable_stage(
            pass_id: str,
            state: str,
            before: Any,
            fn: Callable[[], T],
            decode: Callable[[Any], T] = lambda value: value,
        ) -> T:
            checkpoint = stage_session.try_reuse(
                stage_ref=pass_id, operation=state, input_payload=before
            )
            if checkpoint is not None:
                after = decode(checkpoint.output_payload)
                observation = observed(pass_id, state, before, after)
                if observation.output_digest != checkpoint.output_digest:
                    raise InternalFailure(
                        "reused stage payload did not reproduce receipted output digest",
                        diagnostics={
                            "stage_ref": pass_id,
                            "expected": checkpoint.output_digest,
                            "observed": observation.output_digest,
                            "stage_receipt_digest": checkpoint.stage_receipt_digest,
                        },
                        pass_ref=pass_id,
                    )
                passes.append(observation)
                return after
            after = self._at(tracker, pass_id, fn)
            record_pass(pass_id, state, before, after)
            return after

        def decode_semantic_ir(value: Any) -> SemanticIR:
            return SemanticIR(
                value["schema"],
                value["subject_ref"],
                tuple(Coordinate(**c) for c in value.get("source_coordinates", [])),
                value.get("payload"),
                tuple(value.get("dependency_refs", [])),
                dict(value.get("metadata") or {}),
            )

        def decode_target_ir(value: Any) -> TargetIR:
            return TargetIR(
                value["schema"],
                value["subject_ref"],
                value["source_ir_digest"],
                tuple(value.get("binding_chain", [])),
                value["target"],
                value.get("payload"),
            )

        def decode_artifact_plan(value: Any) -> ArtifactPlan:
            artifacts = []
            for item in value.get("artifacts", []):
                content = item.get("content")
                if isinstance(content, dict) and "$bytes_hex" in content:
                    raw = bytes.fromhex(content["$bytes_hex"])
                elif isinstance(content, str):
                    raw = content.encode("utf-8")
                else:
                    raise InternalFailure(
                        "invalid cached artifact bytes",
                        diagnostics={"artifact": item.get("artifact_ref")},
                    )
                artifacts.append(
                    ArtifactSpec(
                        item["artifact_ref"],
                        item["relative_path"],
                        item["target"],
                        item["target_ir_digest"],
                        raw,
                    )
                )
            return ArtifactPlan(value["schema"], tuple(artifacts))

        enforcing_binding = structural.binding if structural is not None else None

        def p0():
            check_preconditions(req)
            # Before any stage or receipt is reused and before anything is written.
            canonical_equivalence_mode(request.equivalence_mode)
            if structural is not None:
                path = Path(request.semantic_spec_path)
                strict = read_document(str(path), path.read_bytes())
            loaded = load_document(request.semantic_spec_path)
            # A repeated key would let the compiled requirement differ from the reviewed text.
            if structural is not None and strict != loaded.document:
                raise RevisionMismatch("semantic spec changed while it was read")
            if loaded.digest != request.semantic_spec_digest:
                raise RevisionMismatch(
                    f"semantic spec digest mismatch: expected {request.semantic_spec_digest}, got {loaded.digest}",
                    diagnostics={
                        "expected_digest": request.semantic_spec_digest,
                        "observed_digest": loaded.digest,
                        "semantic_spec_ref": request.semantic_spec_ref,
                    },
                )
            parsed = parse_semantic_spec(loaded.document)
            require_canonical_values(loaded.document)
            return loaded, parsed

        loaded, parsed = self._at(tracker, "P0.parsing", p0)
        record_pass("P0.parse", "parsing", loaded.document, parsed)

        def p1():
            validate_profile(request.compilation_profile)
            if structural is None:
                validate_seed(parsed)
                return
            if parsed["schema"] != STRUCTURAL_REQUIREMENTS_SCHEMA:
                raise InvalidRequest(
                    f"{structural.binding['id']} compiles only {STRUCTURAL_REQUIREMENTS_SCHEMA}",
                    diagnostics={"schema": parsed["schema"]},
                )
            require_document(parsed, structural.schema)

        self._at(tracker, "P1.contract_validation", p1)
        record_pass("P1.contract_validation", "contract_validation", parsed, parsed)

        spec = dict(parsed)
        effective_semantic_inputs = request.semantic_dependencies()
        requested_calculi = list(parsed.get("calculi") or [])
        if requested_calculi:
            if not request.semantic_algebra:
                raise UnresolvedReference(
                    "semantic_algebra coordinates are required when calculus expansion is requested",
                    diagnostics={"requested_operator_count": len(requested_calculi)},
                ).bind_pass("P2.exact_dependency_resolution")
            if not request.domain_calculi:
                raise UnresolvedReference(
                    "domain_calculi coordinates are required when calculus expansion is requested",
                    diagnostics={"requested_operator_count": len(requested_calculi)},
                ).bind_pass("P2.exact_dependency_resolution")
        if effective_semantic_inputs:
            # Only exact coordinates enter the subject; P2 still fails closed on a missing one.
            spec["semantic_inputs"] = [
                {key: item[key] for key in _SEMANTIC_COORDINATE_FIELDS if key in item}
                for item in effective_semantic_inputs
            ]

        resolved = self._at(
            tracker,
            "P2.exact_dependency_resolution",
            lambda: resolve_dependency_set(spec, registry),
        )
        coords = resolved.coordinates
        stage_session.bind_source_coordinates(coords, resolved.digest)
        record_pass(
            "P2.exact_dependency_resolution",
            "dependency_resolution",
            spec,
            {
                "coordinates": [asdict(c) for c in coords],
                "root_dependencies": list(resolved.root_dependencies),
                "edges": [list(edge) for edge in resolved.edges],
                "dependency_set_digest": resolved.digest,
            },
        )

        typed = run_reusable_stage(
            "P3.type_and_dimension_checking",
            "type_dimension_check",
            spec,
            lambda: type_and_dimension_check(spec),
        )

        normalized = run_reusable_stage(
            "P4.canonical_normalization",
            "normalization",
            typed,
            lambda: canonical_normalize(typed),
        )

        resolved_algebra = None
        resolved_calculi: list[dict[str, Any]] = []
        if request.semantic_algebra:
            algebra_ref = request.semantic_algebra["ref"]
            algebra_doc = registry.resolve(algebra_ref).loaded.document
            candidate = (
                algebra_doc.get("semantic_algebra")
                if isinstance(algebra_doc, dict)
                else None
            )
            if not isinstance(candidate, dict) or candidate.get("id") != algebra_ref:
                raise UnresolvedReference(
                    f"resolved semantic algebra view missing for {algebra_ref}",
                    diagnostics={"ref": algebra_ref},
                ).bind_pass("P2.exact_dependency_resolution")
            resolved_algebra = candidate
        for calculus_input in request.domain_calculi or []:
            calculus_ref = calculus_input["ref"]
            calculus_doc = registry.resolve(calculus_ref).loaded.document
            candidates = (
                calculus_doc.get("domain_calculi", [])
                if isinstance(calculus_doc, dict)
                else []
            )
            candidate = next(
                (
                    item
                    for item in candidates
                    if isinstance(item, dict) and item.get("id") == calculus_ref
                ),
                None,
            )
            if candidate is None:
                raise UnresolvedReference(
                    f"resolved Domain Calculus view missing for {calculus_ref}",
                    diagnostics={"ref": calculus_ref},
                ).bind_pass("P2.exact_dependency_resolution")
            resolved_calculi.append(candidate)

        expansion_input = {
            "normalized_semantic_model": normalized,
            "semantic_algebra": resolved_algebra,
            "domain_calculi": resolved_calculi,
        }
        expanded = run_reusable_stage(
            "P5.domain_calculus_expansion",
            "calculus_expansion",
            expansion_input,
            lambda: expand_calculi(
                normalized,
                semantic_algebra=resolved_algebra,
                domain_calculi=resolved_calculi,
            ),
        )

        sir = run_reusable_stage(
            "P6.semantic_ir_construction",
            "semantic_ir_construction",
            expanded,
            lambda: construct_semantic_ir(
                expanded,
                coords,
                root_dependencies=resolved.root_dependencies,
                dependency_edges=resolved.edges,
                **(
                    {}
                    if structural is None
                    else {
                        "ir_schema": STRUCTURAL_REQUIREMENTS_SCHEMA,
                        "subject_ref": parsed["contract"]["ref"],
                    }
                ),
            ),
            decode_semantic_ir,
        )

        dependency_input = {
            "subject_ref": sir.subject_ref,
            "root_dependencies": list(resolved.root_dependencies),
            "edges": [list(edge) for edge in resolved.edges],
            "dependency_set_digest": resolved.digest,
        }
        run_reusable_stage(
            "P7.dependency_graph_construction",
            "dependency_graph_construction",
            dependency_input,
            lambda: construct_dependency_graph(sir.subject_ref, resolved).topological(),
            lambda value: tuple(value),
        )

        def compose_authorized_bindings():
            composed = [
                self.bindings.compose(out["binding_chain"]) for out in request.outputs
            ]
            for out, chain in zip(request.outputs, composed, strict=True):
                observed_target_ir = chain[-1].get("target_ir")
                expected_target_ir = out.get("target_ir_contract")
                if observed_target_ir != expected_target_ir:
                    raise InvalidRequest(
                        "binding chain target IR does not match requested target_ir_contract",
                        diagnostics={
                            "output_id": out.get("id"),
                            "expected_target_ir_contract": expected_target_ir,
                            "observed_target_ir_contract": observed_target_ir,
                            "binding_chain": list(out.get("binding_chain", [])),
                        },
                    )
            return composed

        binding_currentness = {
            "outputs": request.outputs,
            "binding_definition_digest": self.bindings.definition_digest_for_outputs(
                request.outputs
            ),
        }
        binding_defs = run_reusable_stage(
            "P8.target_binding_composition",
            "binding_composition",
            binding_currentness,
            compose_authorized_bindings,
            lambda value: list(value),
        )
        chains = [tuple(b["id"] for b in chain) for chain in binding_defs]

        source_documents = {"$root": parsed}
        for coordinate in coords:
            if registry.contains(coordinate.ref):
                source_documents[coordinate.ref] = registry.resolve(
                    coordinate.ref
                ).loaded.document
        product = product_source(source_documents)
        if product is not None:
            source_documents[PRODUCT_SOURCE_ALIAS] = product
        lowering_input = {
            "semantic_ir": asdict(sir),
            "binding_definitions": binding_defs,
            "source_document_digests": {c.ref: c.digest for c in coords},
        }
        pinned_outputs = [
            out
            for out, chain in zip(request.outputs, binding_defs, strict=True)
            if chain[-1].get("target") in PINNED_TARGETS
        ]
        if pinned_outputs:
            # Pinned-input outputs (GDR-E3) carry their template or asset coordinates and values,
            # so those bind the lowering stage; other compilations keep their exact stage input.
            lowering_input["pinned_outputs"] = pinned_outputs

        def p9() -> tuple[TargetIR, ...]:
            if structural is not None and set(chains) != {(structural.binding["id"],)}:
                # @1 names the same source IR and enforces nothing of it.
                raise TargetCapabilityInsufficient(
                    "only json-schema-2020-12@2 enforces structural requirements",
                    diagnostics={
                        "binding_chains": [list(chain) for chain in chains],
                        "enforcing_binding": structural.binding["id"],
                    },
                )
            return tuple(
                lower_to_target_ir(
                    sir,
                    chain,
                    sources=source_documents,
                    compiler_version=self.version,
                    source_digest=loaded.digest,
                    output=out,
                )
                for out, chain in zip(request.outputs, binding_defs, strict=True)
            )

        tirs = run_reusable_stage(
            "P9.target_lowering",
            "target_lowering",
            lowering_input,
            p9,
            lambda value: tuple(decode_target_ir(v) for v in value),
        )

        planning_input = {
            "target_irs": [asdict(t) for t in tirs],
            "outputs": request.outputs,
        }
        plan = run_reusable_stage(
            "P10.artifact_planning",
            "artifact_planning",
            planning_input,
            lambda: construct_artifact_plan(tuple(tirs), request.outputs),
            decode_artifact_plan,
        )
        pinned_inputs = _pinned_inputs(tuple(tirs), request.outputs)
        out_digest = digest(
            [
                {"path": a.relative_path, "content": _artifact_content(a.content)}
                for a in plan.artifacts
            ]
        )
        root = Path(request.output_root)

        effective_receipt_inputs = [
            {
                "ref": request.semantic_spec_ref,
                "digest": loaded.digest,
                "revision": request.semantic_spec_revision,
            },
            *[asdict(c) for c in coords],
        ]
        seen_effective_refs = {item["ref"] for item in effective_receipt_inputs}
        for pinned in pinned_inputs:
            effective_receipt_inputs.append(pinned)
            seen_effective_refs.add(pinned["ref"])
        for chain in binding_defs:
            for binding in chain:
                ref = str(binding["id"])
                if ref not in seen_effective_refs:
                    effective_receipt_inputs.append(
                        {"ref": ref, "digest": digest(binding)}
                    )
                    seen_effective_refs.add(ref)
        for index, output in enumerate(request.outputs):
            output_ref = f"l9.requested-output/{output.get('id') or index}"
            if output_ref not in seen_effective_refs:
                effective_receipt_inputs.append(
                    {"ref": output_ref, "digest": digest(output)}
                )
                seen_effective_refs.add(output_ref)
        if request.target_observation_profile:
            observation_ref = str(request.target_observation_profile.get("ref"))
            observation_digest = request.target_observation_profile.get("digest")
            if (
                observation_ref
                and observation_digest
                and observation_ref not in seen_effective_refs
            ):
                effective_receipt_inputs.append(
                    {"ref": observation_ref, "digest": observation_digest}
                )
                seen_effective_refs.add(observation_ref)

        equivalence_mode = canonical_equivalence_mode(request.equivalence_mode)

        def p10_5():
            prior_receipt = None
            if request.prior_receipt_path:
                prior_receipt = load_document(request.prior_receipt_path).document
                validate_receipt_document(
                    prior_receipt, expected_subject_ref=sir.subject_ref
                )
            snapshot = build_snapshot(
                semantic_spec_ref=request.semantic_spec_ref,
                semantic_spec_revision=request.semantic_spec_revision,
                semantic_spec_digest=loaded.digest,
                profile=request.compilation_profile,
                authority_revision=self.authority_revision,
                coordinates=coords,
                outputs=request.outputs,
                binding_definitions=tuple(binding_defs),
                artifact_plan=plan,
                target_observation_profile=request.target_observation_profile,
                verification_inputs=(
                    {"validator": validator_identity()}
                    if structural is not None
                    else None
                ),
            )
            incremental = plan_incremental(
                prior_receipt=prior_receipt,
                snapshot=snapshot,
                artifact_plan=plan,
                output_root=root,
                receipt_inputs=effective_receipt_inputs,
                compiler_version=self.version,
                equivalence_mode=equivalence_mode,
            )
            return prior_receipt, snapshot, incremental

        prior_receipt, snapshot, incremental = self._at(
            tracker, "P10.5.effective_change_detection", p10_5
        )
        record_pass(
            "P10.5.effective_change_detection",
            "workflow_guard",
            {"prior_receipt": bool(prior_receipt)},
            {
                "no_change": incremental.no_change,
                "reason": incremental.reason,
                "affected_outputs": list(incremental.affected_outputs),
                "reused_outputs": list(incremental.reused_outputs),
                "changed_dependency_refs": list(incremental.changed_dependency_refs),
            },
        )

        governing = {
            "authority_revision": self.authority_revision,
            "binding_chains": [list(c) for c in chains],
            "incremental": snapshot_coordinates(snapshot),
            **candidate_label,
        }
        prior_receipt_digest = (prior_receipt or {}).get("receipt_digest")
        if prior_receipt_digest:
            governing["prior_receipt_digest"] = prior_receipt_digest

        if incremental.no_change:
            current_paths = tuple(root / a.relative_path for a in plan.artifacts)
            # Equivalence was not re-evaluated on this path; currentness is what the receipt attests.
            no_change_equivalence = {
                "result": "NOT_EXECUTED",
                "equivalence_mode": equivalence_mode,
                "observation_mode": "not_executed_no_change",
                "runtime_observation_executed": False,
                "evaluated_artifacts": [],
                "skipped_artifacts": [],
            }
            if structural is not None:
                # How much of the contract the inherited check covered, as its receipt states it.
                judged = prior_receipt["verification_basis"]["semantic_equivalence"]
                no_change_equivalence["enforcement_self_check"] = judged.get(
                    "enforcement_self_check"
                )
            receipt = self._at(
                tracker,
                "P16.receipt_and_provenance",
                lambda: emit_receipt(
                    subject_ref=sir.subject_ref,
                    operation="validation",
                    inputs=effective_receipt_inputs,
                    profile=request.compilation_profile,
                    output={
                        "ref": "l9.compiled-artifact-set/" + sir.subject_ref,
                        "digest": out_digest,
                    },
                    governing=governing,
                    result="pass",
                    verification={
                        "no_change": "pass",
                        "outputs_current": True,
                        "incremental_reason": incremental.reason,
                        # PHASE-AUDIT F2-4: P12-P15 do not run on this path; the validation
                        # verdict is the prior receipt's, named here, not re-derived.
                        "validation_inherited_from": prior_receipt_digest,
                        # The mode of that verdict, so that this receipt can lend it on.
                        "semantic_equivalence": no_change_equivalence,
                    },
                    compiler_version=self.version,
                ),
            )
            record_pass(
                "P16.receipt_and_provenance",
                "receipt_emission",
                out_digest,
                receipt.receipt_digest,
            )
            recovery = stage_session.report(passes)
            prov = {
                "semantic_spec": {
                    "ref": request.semantic_spec_ref,
                    "path": request.semantic_spec_path,
                    "revision": request.semantic_spec_revision,
                    "digest": loaded.digest,
                },
                "authority_revision": self.authority_revision,
                "profile": request.compilation_profile,
                "binding_chains": [list(c) for c in chains],
                "output_digest": out_digest,
                **candidate_label,
                "recovery": recovery,
                "no_change": True,
                "incremental": {
                    "reason": incremental.reason,
                    "affected_outputs": [],
                    "reused_outputs": list(incremental.reused_outputs),
                    "rewritten_outputs": [],
                    "changed_dependency_refs": list(
                        incremental.changed_dependency_refs
                    ),
                    "snapshot": snapshot_coordinates(snapshot),
                    "stage_reuse": recovery.get("stage_reuse", False),
                    "stage_reuse_count": recovery.get("stage_reuse_count", 0),
                    "reused_stage_refs": recovery.get("reused_stage_refs", []),
                },
            }
            no_change_observation = project_artifact_plan(
                plan, enforcing_binding=enforcing_binding
            )
            return CompilationResult(
                "no_change",
                sir,
                tuple(tirs),
                plan,
                current_paths,
                "NOT_EXECUTED",
                no_change_equivalence,
                no_change_observation,
                receipt,
                prov,
                tuple(passes),
            )

        affected = set(incremental.affected_outputs)
        all_paths: list[Path] = []
        rewritten: list[str] = []
        byte_preserved: list[str] = []

        def enforced_reference(authority: StructuralCandidate) -> dict[str, Any]:
            # Rendered again from the source, never from P9's target IR.
            schema = lower_structural_requirements(sir.payload, authority.binding)
            enforced = enforced_constraints(schema, authority.binding)
            return {
                "$artifact_expectations": {
                    art.artifact_ref: enforced for art in plan.artifacts
                }
            }

        enforcement: dict[str, Any] = {}

        def p11():
            # Validate planned representation before any filesystem mutation, then
            # materialize all affected outputs as one rollback-capable transaction.
            structurally_validate(plan)
            if structural is not None:
                # A schema weaker or stronger than its source is refused before it is written.
                compare_observations(
                    enforced_reference(structural),
                    project_artifact_plan(plan, enforcing_binding=structural.binding),
                )
                for art in plan.artifacts:
                    enforcement[art.artifact_ref] = witness_enforcement(
                        sir.payload, art.content, structural.binding
                    )
            return _render_transactionally(root=root, plan=plan, affected=affected)

        all_paths, rewritten, byte_preserved = self._at(tracker, "P11.rendering", p11)
        record_pass(
            "P11.rendering",
            "rendering",
            {"affected_outputs": list(incremental.affected_outputs)},
            {
                "artifact_set": [str(p) for p in all_paths],
                "rewritten": rewritten,
                "byte_preserved": byte_preserved,
            },
        )

        self._at(
            tracker, "P12.structural_validation", lambda: structurally_validate(plan)
        )
        record_pass(
            "P12.structural_validation", "structural_validation", plan.schema, "PASS"
        )

        has_output_projection = any(
            chain and chain[-1].get("projection") for chain in binding_defs
        )
        if structural is not None:
            reference_source = "producer_fresh_rendering_of_the_source"
        elif has_output_projection:
            reference_source = "producer_target_ir"
        else:
            reference_source = "producer_reference_interpreter"

        reference = self._at(
            tracker,
            "P13.reference_interpretation",
            lambda: (
                enforced_reference(structural)
                if structural is not None
                else {
                    "$artifact_expectations": {
                        art.artifact_ref: tir.payload
                        for art, tir in zip(plan.artifacts, tirs, strict=True)
                    }
                }
                if has_output_projection
                else reference_interpret(sir)
            ),
        )
        record_pass(
            "P13.reference_interpretation",
            "reference_interpretation",
            asdict(sir),
            reference,
        )

        def p14():
            if request.target_observation_profile:
                return observe_filesystem(
                    plan=plan,
                    output_root=root,
                    profile=request.target_observation_profile,
                    enforcing_binding=enforcing_binding,
                )
            return project_artifact_plan(plan, enforcing_binding=enforcing_binding)

        target_observation = self._at(tracker, "P14.target_observation", p14)
        record_pass(
            "P14.target_observation",
            "target_observation",
            [str(p) for p in all_paths],
            asdict(target_observation),
        )

        def p15():
            report = compare_observations(
                reference, target_observation, mode=request.equivalence_mode
            )
            if enforcement:
                report["enforcement_self_check"] = enforcement
            return report

        eq_report = self._at(tracker, "P15.semantic_equivalence", p15)
        eq = eq_report["result"]
        if eq != "PASS":
            raise MaterialSemanticUnknown(
                "semantic equivalence is not established",
                diagnostics={"undecided_artifacts": eq_report["skipped_artifacts"]},
            ).bind_pass("P15.semantic_equivalence")
        record_pass(
            "P15.semantic_equivalence", "semantic_equivalence", reference, eq_report
        )

        verification = {
            "structural_validation": "pass",
            # PHASE-AUDIT F2-2: P13's reference is derived by this producer (its own target IR
            # under an output projection, otherwise its reference interpreter), so `result` is a
            # self-consistency verdict, not independent semantic verification (phase 3).
            "semantic_equivalence": {
                **eq_report,
                "reference_source": reference_source,
                "independence": "producer_self_check",
            },
            "target_observation": asdict(target_observation),
            "incremental_reason": incremental.reason,
            "affected_outputs": list(incremental.affected_outputs),
            "rewritten_outputs": rewritten,
        }
        receipt = self._at(
            tracker,
            "P16.receipt_and_provenance",
            lambda: emit_receipt(
                subject_ref=sir.subject_ref,
                operation="rendering",
                inputs=effective_receipt_inputs,
                profile=request.compilation_profile,
                output={
                    "ref": "l9.compiled-artifact-set/" + sir.subject_ref,
                    "digest": out_digest,
                },
                governing=governing,
                result="pass",
                verification=verification,
                compiler_version=self.version,
            ),
        )
        record_pass(
            "P16.receipt_and_provenance",
            "receipt_emission",
            out_digest,
            receipt.receipt_digest,
        )
        recovery = stage_session.report(passes)
        prov = {
            "semantic_spec": {
                "ref": request.semantic_spec_ref,
                "path": request.semantic_spec_path,
                "revision": request.semantic_spec_revision,
                "digest": loaded.digest,
            },
            "authority_revision": self.authority_revision,
            "profile": request.compilation_profile,
            "binding_chains": [list(c) for c in chains],
            "output_digest": out_digest,
            **({"pinned_inputs": pinned_inputs} if pinned_inputs else {}),
            **candidate_label,
            "recovery": recovery,
            "target_observation": asdict(target_observation),
            "incremental": {
                "reason": incremental.reason,
                "affected_outputs": list(incremental.affected_outputs),
                "reused_outputs": list(incremental.reused_outputs),
                "rewritten_outputs": rewritten,
                "byte_preserved_outputs": byte_preserved,
                "changed_dependency_refs": list(incremental.changed_dependency_refs),
                "snapshot": snapshot_coordinates(snapshot),
                "stage_reuse": recovery.get("stage_reuse", False),
                "stage_reuse_count": recovery.get("stage_reuse_count", 0),
                "reused_stage_refs": recovery.get("reused_stage_refs", []),
            },
        }
        return CompilationResult(
            "succeeded",
            sir,
            tuple(tirs),
            plan,
            tuple(all_paths),
            eq,
            eq_report,
            target_observation,
            receipt,
            prov,
            tuple(passes),
        )
