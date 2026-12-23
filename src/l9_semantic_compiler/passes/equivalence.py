from __future__ import annotations

from typing import Any

from ..engine.canonical import digest, normalize
from ..engine.errors import SemanticDivergence
from ..engine.models import ArtifactPlan, TargetObservationSet
from .observe import UNDECIDED_BLOCKERS, project_artifact_plan

EQUIVALENCE_MODES = frozenset({"EXACT", "SET", "SEQUENCE", "STRUCTURAL"})


def _path_key(path: str, key: Any) -> str:
    if isinstance(key, int):
        return f"{path}[{key}]"
    return f"{path}.{key}" if path != "$" else f"$.{key}"


def _first_divergence(
    expected: Any, observed: Any, path: str = "$"
) -> dict[str, Any] | None:
    if type(expected) is not type(observed):
        return {
            "path": path,
            "kind": "type_mismatch",
            "expected_type": type(expected).__name__,
            "observed_type": type(observed).__name__,
            "expected": expected,
            "observed": observed,
        }
    if isinstance(expected, dict):
        expected_keys = sorted(expected)
        observed_keys = sorted(observed)
        for key in expected_keys:
            if key not in observed:
                return {
                    "path": _path_key(path, key),
                    "kind": "missing_key",
                    "expected": expected[key],
                    "observed": None,
                }
        for key in observed_keys:
            if key not in expected:
                return {
                    "path": _path_key(path, key),
                    "kind": "unexpected_key",
                    "expected": None,
                    "observed": observed[key],
                }
        for key in expected_keys:
            found = _first_divergence(
                expected[key], observed[key], _path_key(path, key)
            )
            if found:
                return found
        return None
    if isinstance(expected, list):
        common = min(len(expected), len(observed))
        for idx in range(common):
            found = _first_divergence(
                expected[idx], observed[idx], _path_key(path, idx)
            )
            if found:
                return found
        if len(expected) != len(observed):
            return {
                "path": path,
                "kind": "sequence_length_mismatch",
                "expected_length": len(expected),
                "observed_length": len(observed),
            }
        return None
    if expected != observed:
        return {
            "path": path,
            "kind": "value_mismatch",
            "expected": expected,
            "observed": observed,
        }
    return None


def _set_divergence(expected: Any, observed: Any) -> dict[str, Any] | None:
    if not isinstance(expected, list) or not isinstance(observed, list):
        return _first_divergence(expected, observed)
    expected_map = {digest(normalize(item)): item for item in expected}
    observed_map = {digest(normalize(item)): item for item in observed}
    missing = sorted(set(expected_map) - set(observed_map))
    extra = sorted(set(observed_map) - set(expected_map))
    if missing:
        key = missing[0]
        return {
            "path": "$",
            "kind": "set_member_missing",
            "expected": expected_map[key],
            "observed": None,
            "member_digest": key,
        }
    if extra:
        key = extra[0]
        return {
            "path": "$",
            "kind": "set_member_unexpected",
            "expected": None,
            "observed": observed_map[key],
            "member_digest": key,
        }
    return None


def canonical_equivalence_mode(mode: Any) -> str:
    """The mode a comparison runs in, or a refusal; one older spelling is kept."""
    canonical_mode = "STRUCTURAL" if mode == "STRUCTURLL" else mode
    if not isinstance(mode, str) or canonical_mode not in EQUIVALENCE_MODES:
        raise SemanticDivergence(
            f"unsupported equivalence mode {mode}",
            diagnostics={"equivalence_mode": mode},
        )
    return canonical_mode


def compare_observations(
    reference: Any,
    observations: TargetObservationSet,
    *,
    mode: str = "STRUCTURAL",
) -> dict[str, Any]:
    canonical_mode = canonical_equivalence_mode(mode)
    evaluated: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    expectations = None
    if isinstance(reference, dict) and "$artifact_expectations" in reference:
        expectations = reference["$artifact_expectations"]
    for observation in observations.observations:
        if not observation.semantics_available:
            skipped.append(
                {
                    "artifact_ref": observation.artifact_ref,
                    "relative_path": observation.relative_path,
                    "target": observation.target,
                    "reason": observation.semantic_projection_blocker
                    or "semantic_projection_unavailable",
                    "observed_content_digest": observation.observed_content_digest,
                }
            )
            continue
        observed = observation.observed_semantics
        expected = (
            expectations.get(observation.artifact_ref)
            if expectations is not None
            else reference
        )
        if expectations is not None and observation.artifact_ref not in expectations:
            raise SemanticDivergence(
                f"missing reference expectation for {observation.artifact_ref}",
                diagnostics={"artifact_ref": observation.artifact_ref},
            )
        divergence = (
            _set_divergence(expected, observed)
            if canonical_mode == "SET"
            else _first_divergence(expected, observed)
        )
        if divergence:
            report = {
                "artifact_ref": observation.artifact_ref,
                "relative_path": observation.relative_path,
                "target": observation.target,
                "equivalence_mode": canonical_mode,
                "observation_mode": observation.observation_mode,
                "observer": observation.observer,
                "observed_content_digest": observation.observed_content_digest,
                **divergence,
            }
            raise SemanticDivergence(
                f"{observation.relative_path} diverged at {divergence.get('path', '$')}",
                diagnostics={
                    "artifact_ref": observation.artifact_ref,
                    "relative_path": observation.relative_path,
                    "target": observation.target,
                    "equivalence_mode": canonical_mode,
                    "observation_mode": observation.observation_mode,
                    "observer": observation.observer,
                    "observed_content_digest": observation.observed_content_digest,
                },
                first_divergence=report,
            )
        evaluated.append(
            {
                "artifact_ref": observation.artifact_ref,
                "relative_path": observation.relative_path,
                "target": observation.target,
                "observation_mode": observation.observation_mode,
                "observer": observation.observer,
                "observed_content_digest": observation.observed_content_digest,
                "result": "PASS",
            }
        )
    # An undecided artifact never passes, alone or beside artifacts that do.
    undecided = any(item["reason"] in UNDECIDED_BLOCKERS for item in skipped)
    return {
        "result": "UNRESOLVED" if undecided else "PASS",
        "equivalence_mode": canonical_mode,
        "observation_mode": observations.mode,
        "runtime_observation_executed": observations.runtime_observation_executed,
        "evaluated_artifacts": evaluated,
        "skipped_artifacts": skipped,
    }


def compare(reference: Any, plan: ArtifactPlan, *, mode: str = "STRUCTURAL") -> str:
    """Backward-compatible plan comparison using the P14 projected fallback."""
    report = compare_observations(reference, project_artifact_plan(plan), mode=mode)
    return report["result"]
