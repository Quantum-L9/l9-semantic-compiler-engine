from __future__ import annotations

from pathlib import PurePosixPath

from ..engine.canonical import digest
from ..engine.errors import InvalidRequest, OutputPathForbidden
from ..engine.models import ArtifactPlan, ArtifactSpec, TargetIR
from .render import render_target_ir


def construct_artifact_plan(
    target_irs: tuple[TargetIR, ...], outputs: list[dict]
) -> ArtifactPlan:
    specs = []
    seen_paths: set[str] = set()
    seen_refs: set[str] = set()
    for tir, out in zip(target_irs, outputs, strict=True):
        rel = str(out["path"])
        p = PurePosixPath(rel)
        if not rel or rel == "." or p.is_absolute() or ".." in p.parts or "\\" in rel:
            raise OutputPathForbidden(rel)
        artifact_ref = str(out.get("id", rel))
        if rel in seen_paths:
            raise InvalidRequest(
                "duplicate output path", diagnostics={"relative_path": rel}
            )
        if artifact_ref in seen_refs:
            raise InvalidRequest(
                "duplicate output artifact id",
                diagnostics={"artifact_ref": artifact_ref},
            )
        seen_paths.add(rel)
        seen_refs.add(artifact_ref)
        content = render_target_ir(tir)
        specs.append(ArtifactSpec(artifact_ref, rel, tir.target, digest(tir), content))
    return ArtifactPlan("l9.artifact-plan/v1", tuple(specs))
