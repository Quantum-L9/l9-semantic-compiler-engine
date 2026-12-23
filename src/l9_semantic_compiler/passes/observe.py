from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

from ..engine.canonical import digest, digest_bytes
from ..engine.errors import InvalidProfile, TargetObservationFailed
from ..engine.models import ArtifactPlan, TargetObservation, TargetObservationSet
from ..engine.owned_regions import observe_owned_regions, parse_region_bundle
from .enforcing_json_schema import (
    ENFORCING_JSON_SCHEMA_TARGET,
    enforced_constraints,
    parse_enforcing_schema,
)

FILESYSTEM_OBSERVER = "filesystem/v1"
PROJECTED_OBSERVER = "projected/v1"
# l9.binding/json-schema-2020-12@1 renders its source beside a schema that constrains nothing. The
# copy says what the source was, never what the schema enforces, so it is not observed semantics
# and equivalence cannot be decided from it (ADR-0018).
UNENFORCED_JSON_SCHEMA = "json_schema_constraints_not_enforced"
ENFORCING_BINDING_ABSENT = "enforcing_json_schema_binding_not_supplied"
# Blockers under which equivalence is undecided, not merely unread: the report never passes.
UNDECIDED_BLOCKERS = frozenset({UNENFORCED_JSON_SCHEMA, ENFORCING_BINDING_ABSENT})


def observation_profile_digest(profile: dict[str, Any]) -> str:
    """Digest the executable observation profile without its self-declared digest."""
    material = {key: value for key, value in profile.items() if key != "digest"}
    return digest(material)


def validate_observation_profile(profile: dict[str, Any]) -> None:
    for field in ("ref", "digest", "observer"):
        if not profile.get(field):
            raise InvalidProfile(
                f"target_observation_profile.{field} required",
                diagnostics={"profile_field": field},
            )
    expected = observation_profile_digest(profile)
    if profile["digest"] != expected:
        raise InvalidProfile(
            "target observation profile digest mismatch",
            diagnostics={
                "profile_ref": profile["ref"],
                "expected_digest": expected,
                "observed_digest": profile["digest"],
            },
        )
    if profile["observer"] != FILESYSTEM_OBSERVER:
        raise TargetObservationFailed(
            f"unsupported target observer {profile['observer']}",
            diagnostics={
                "profile_ref": profile["ref"],
                "observer": profile["observer"],
            },
        )


def _semantic_projection(
    target: str, content: bytes, enforcing_binding: Mapping[str, Any] | None = None
) -> tuple[bool, Any | None, str | None]:
    try:
        if target == ENFORCING_JSON_SCHEMA_TARGET:
            if enforcing_binding is None:
                return False, None, ENFORCING_BINDING_ABSENT
            try:
                schema = parse_enforcing_schema(content)
            except ValueError as exc:
                raise TargetObservationFailed(
                    f"observed schema is not a valid enforcing schema: {exc}",
                    diagnostics={"target": target},
                ) from exc
            return True, enforced_constraints(schema, enforcing_binding), None
        if target == "json":
            return True, json.loads(content), None
        if target == "yaml":
            return True, yaml.safe_load(content), None
        if target == "json-schema":
            json.loads(content)
            return False, None, UNENFORCED_JSON_SCHEMA
        if target == "markdown":
            return False, None, "no_admitted_inverse_semantic_interpreter"
        if target == "markdown-regions":
            return False, None, "no_admitted_inverse_semantic_interpreter"
        return False, None, "target_semantic_projection_unavailable"
    except (UnicodeDecodeError, json.JSONDecodeError, yaml.YAMLError) as exc:
        raise TargetObservationFailed(
            f"could not interpret observed {target} artifact",
            diagnostics={"target": target, "exception_type": type(exc).__name__},
        ) from exc


def project_artifact_plan(
    plan: ArtifactPlan, *, enforcing_binding: Mapping[str, Any] | None = None
) -> TargetObservationSet:
    """Workflow-authorized P14 fallback when runtime observation is not applicable."""
    observations = []
    for artifact in plan.artifacts:
        available, semantics, blocker = _semantic_projection(
            artifact.target, artifact.content, enforcing_binding
        )
        content_digest = digest_bytes(artifact.content)
        observations.append(
            TargetObservation(
                artifact_ref=artifact.artifact_ref,
                relative_path=artifact.relative_path,
                target=artifact.target,
                observation_mode="projected",
                observer=PROJECTED_OBSERVER,
                profile_ref=None,
                profile_digest=None,
                planned_content_digest=content_digest,
                observed_content_digest=content_digest,
                semantics_available=available,
                observed_semantics=semantics,
                semantic_projection_blocker=blocker,
                evidence={
                    "source": "artifact_plan",
                    "runtime_observation_executed": False,
                },
            )
        )
    return TargetObservationSet(
        mode="structural_or_projected_semantics",
        runtime_observation_executed=False,
        profile_ref=None,
        profile_digest=None,
        observations=tuple(observations),
        blocker="exact_target_observation_contract_unresolved",
    )


def observe_filesystem(
    *,
    plan: ArtifactPlan,
    output_root: str | Path,
    profile: dict[str, Any],
    enforcing_binding: Mapping[str, Any] | None = None,
) -> TargetObservationSet:
    validate_observation_profile(profile)
    root = Path(output_root).resolve()
    observations = []
    for artifact in plan.artifacts:
        path = (root / artifact.relative_path).resolve()
        if root not in path.parents and path != root:
            raise TargetObservationFailed(
                "observed artifact escaped output root",
                diagnostics={
                    "relative_path": artifact.relative_path,
                    "output_root": str(root),
                },
            )
        if not path.is_file():
            raise TargetObservationFailed(
                "compiled artifact missing during target observation",
                diagnostics={
                    "artifact_ref": artifact.artifact_ref,
                    "relative_path": artifact.relative_path,
                },
            )
        content = path.read_bytes()
        available: bool
        semantics: Any | None
        blocker: str | None
        if artifact.target == "markdown-regions":
            current, observed_regions = observe_owned_regions(
                content=artifact.content, path=path
            )
            planned_bundle = parse_region_bundle(artifact.content)
            planned_digest = digest(planned_bundle)
            observed_digest = digest(observed_regions)
            if not current:
                raise TargetObservationFailed(
                    "observed owned markdown regions differ from compiled projection",
                    diagnostics={
                        "artifact_ref": artifact.artifact_ref,
                        "relative_path": artifact.relative_path,
                        "planned_content_digest": planned_digest,
                        "observed_content_digest": observed_digest,
                    },
                )
            available, semantics, blocker = (
                False,
                None,
                "no_admitted_inverse_semantic_interpreter",
            )
        else:
            observed_digest = digest_bytes(content)
            planned_digest = digest_bytes(artifact.content)
            if observed_digest != planned_digest:
                raise TargetObservationFailed(
                    "observed target bytes differ from compiled artifact bytes",
                    diagnostics={
                        "artifact_ref": artifact.artifact_ref,
                        "relative_path": artifact.relative_path,
                        "planned_content_digest": planned_digest,
                        "observed_content_digest": observed_digest,
                    },
                )
            available, semantics, blocker = _semantic_projection(
                artifact.target, content, enforcing_binding
            )
        observations.append(
            TargetObservation(
                artifact_ref=artifact.artifact_ref,
                relative_path=artifact.relative_path,
                target=artifact.target,
                observation_mode="runtime",
                observer=FILESYSTEM_OBSERVER,
                profile_ref=profile["ref"],
                profile_digest=profile["digest"],
                planned_content_digest=planned_digest,
                observed_content_digest=observed_digest,
                semantics_available=available,
                observed_semantics=semantics,
                semantic_projection_blocker=blocker,
                evidence={
                    "source": "filesystem",
                    "relative_path": artifact.relative_path,
                    "runtime_observation_executed": True,
                },
            )
        )
    return TargetObservationSet(
        mode="runtime_observation",
        runtime_observation_executed=True,
        profile_ref=profile["ref"],
        profile_digest=profile["digest"],
        observations=tuple(observations),
        blocker="exact_target_observation_contract_unresolved",
    )
