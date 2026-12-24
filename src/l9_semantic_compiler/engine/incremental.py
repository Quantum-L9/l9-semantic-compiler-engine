from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .canonical import digest, digest_bytes
from .models import ArtifactPlan, Coordinate
from .owned_regions import owned_regions_current


@dataclass(frozen=True)
class IncrementalSnapshot:
    semantic_inputs_digest: str
    dependency_set_digest: str
    dependency_coordinates: dict[str, str]
    output_fingerprints: dict[str, str]
    output_content_digests: dict[str, str]
    verification_fingerprint: str


@dataclass(frozen=True)
class IncrementalPlan:
    no_change: bool
    reason: str
    affected_outputs: tuple[str, ...]
    reused_outputs: tuple[str, ...]
    changed_dependency_refs: tuple[str, ...]


def build_snapshot(
    *,
    semantic_spec_ref: str,
    semantic_spec_revision: str,
    semantic_spec_digest: str,
    profile: dict[str, Any],
    authority_revision: str,
    coordinates: tuple[Coordinate, ...],
    outputs: list[dict[str, Any]],
    binding_definitions: tuple[tuple[dict[str, Any], ...], ...],
    artifact_plan: ArtifactPlan,
    target_observation_profile: dict[str, Any] | None = None,
    verification_inputs: dict[str, Any] | None = None,
) -> IncrementalSnapshot:
    """*verification_inputs* is whatever else decides the verdict a no-change compile inherits."""
    deps = {
        c.ref: digest(
            {
                "ref": c.ref,
                "digest": c.digest,
                "revision": c.revision,
                "semantic_owner": c.semantic_owner,
            }
        )
        for c in coordinates
    }
    dep_digest = digest(deps)
    semantic_inputs_digest = digest(
        {
            "semantic_spec": {
                "ref": semantic_spec_ref,
                "revision": semantic_spec_revision,
                "digest": semantic_spec_digest,
            },
            "profile": {
                "ref": profile.get("ref"),
                "revision": profile.get("revision"),
                "digest": profile.get("digest"),
            },
            "authority_revision": authority_revision,
            "dependency_set_digest": dep_digest,
        }
    )

    output_fingerprints: dict[str, str] = {}
    for out, chain in zip(outputs, binding_definitions, strict=True):
        path = str(out["path"])
        output_fingerprints[path] = digest(
            {
                "path": path,
                "id": out.get("id", path),
                "target_ir_contract": out.get("target_ir_contract"),
                "binding_chain": list(out.get("binding_chain", [])),
                "binding_definitions": list(chain),
            }
        )

    output_content_digests = {
        artifact.relative_path: digest_bytes(artifact.content)
        for artifact in artifact_plan.artifacts
    }
    verification_fingerprint = digest(
        {
            "target_observation_profile": target_observation_profile,
            **(verification_inputs or {}),
        }
    )
    return IncrementalSnapshot(
        semantic_inputs_digest=semantic_inputs_digest,
        dependency_set_digest=dep_digest,
        dependency_coordinates=deps,
        output_fingerprints=output_fingerprints,
        output_content_digests=output_content_digests,
        verification_fingerprint=verification_fingerprint,
    )


def snapshot_coordinates(snapshot: IncrementalSnapshot) -> dict[str, Any]:
    return {
        "semantic_inputs_digest": snapshot.semantic_inputs_digest,
        "dependency_set_digest": snapshot.dependency_set_digest,
        "dependency_coordinates": dict(snapshot.dependency_coordinates),
        "output_fingerprints": dict(snapshot.output_fingerprints),
        "output_content_digests": dict(snapshot.output_content_digests),
        "verification_fingerprint": snapshot.verification_fingerprint,
    }


def _changed_dependencies(
    prior: dict[str, Any], current: IncrementalSnapshot
) -> tuple[str, ...]:
    before = prior.get("dependency_coordinates") or {}
    refs = set(before) | set(current.dependency_coordinates)
    return tuple(
        sorted(
            ref
            for ref in refs
            if before.get(ref) != current.dependency_coordinates.get(ref)
        )
    )


def _not_the_same(
    name: str, current: str, receipt: dict[str, Any], *path: str
) -> str | None:
    """Why the *name* that *receipt* states at *path* is not *current*, if it is not."""
    stated: Any = receipt
    for key in path:
        stated = stated.get(key) if isinstance(stated, dict) else None
    if stated is None:
        return f"prior_receipt_missing_{name}"
    return None if stated == current else f"{name}_changed"


def plan_incremental(
    *,
    prior_receipt: dict[str, Any] | None,
    snapshot: IncrementalSnapshot,
    artifact_plan: ArtifactPlan,
    output_root: str | Path,
    receipt_inputs: list[dict[str, Any]],
    compiler_version: str,
    equivalence_mode: str,
) -> IncrementalPlan:
    """What of the prior result still holds.

    A no-change compile inherits the verdict of the prior receipt. So everything that receipt states
    about what was judged, and by what, must be what this compilation would state. The current values
    come from the caller and not from the snapshot, whose bytes are part of every receipt.
    """
    paths = tuple(a.relative_path for a in artifact_plan.artifacts)
    root = Path(output_root)
    if prior_receipt is None:
        return IncrementalPlan(False, "no_prior_receipt", paths, (), ())
    # PHASE-AUDIT F2-4: a no-change compile inherits the prior receipt's validation verdict, so it
    # may reuse only a prior receipt whose own result is pass. Byte currency alone (checked below)
    # does not make a failed or unknown prior result a pass; anything else runs the full pipeline.
    if prior_receipt.get("result") != "pass":
        return IncrementalPlan(False, "prior_receipt_not_pass", paths, (), ())

    prior_incremental = (prior_receipt.get("governing_coordinates") or {}).get(
        "incremental"
    ) or {}
    if not prior_incremental:
        return IncrementalPlan(
            False, "prior_receipt_missing_incremental_coordinates", paths, (), ()
        )

    changed_dependencies = _changed_dependencies(prior_incremental, snapshot)
    if (
        prior_incremental.get("semantic_inputs_digest")
        != snapshot.semantic_inputs_digest
    ):
        return IncrementalPlan(
            False, "semantic_inputs_changed", paths, (), changed_dependencies
        )

    other_compiler = _not_the_same(
        "compiler_version",
        compiler_version,
        prior_receipt,
        "producer_identity",
        "version",
    )
    if other_compiler:
        return IncrementalPlan(False, other_compiler, paths, (), changed_dependencies)
    other_mode = _not_the_same(
        "equivalence_mode",
        equivalence_mode,
        prior_receipt,
        *("verification_basis", "semantic_equivalence", "equivalence_mode"),
    )

    prior_fingerprints = prior_incremental.get("output_fingerprints") or {}
    prior_contents = prior_incremental.get("output_content_digests") or {}
    replanned: list[str] = []
    affected: list[str] = []
    reused: list[str] = []
    for artifact in artifact_plan.artifacts:
        rel = artifact.relative_path
        current_path = root / rel
        plan_changed = prior_fingerprints.get(rel) != snapshot.output_fingerprints.get(
            rel
        ) or prior_contents.get(rel) != snapshot.output_content_digests.get(rel)
        if plan_changed:
            replanned.append(rel)
        if artifact.target == "markdown-regions":
            content_current = owned_regions_current(
                content=artifact.content, path=current_path
            )
        else:
            content_current = (
                current_path.exists()
                and digest_bytes(current_path.read_bytes())
                == snapshot.output_content_digests[rel]
            )
        if plan_changed or not content_current:
            affected.append(rel)
        else:
            reused.append(rel)

    # A change of the judge alone rewrites nothing that is current, but a missing file is missing.
    if other_mode:
        reason = other_mode
    elif (
        prior_incremental.get("verification_fingerprint")
        != snapshot.verification_fingerprint
    ):
        reason = "verification_profile_changed"
    elif replanned:
        reason = "output_binding_or_plan_changed"
    elif digest(prior_receipt.get("inputs")) != digest(receipt_inputs):
        reason = "receipt_inputs_changed"
    elif affected:
        reason = "compiled_output_missing_or_stale"
    else:
        return IncrementalPlan(
            True,
            "effective_inputs_unchanged_and_outputs_current",
            (),
            tuple(reused),
            changed_dependencies,
        )
    return IncrementalPlan(
        False, reason, tuple(affected), tuple(reused), changed_dependencies
    )
