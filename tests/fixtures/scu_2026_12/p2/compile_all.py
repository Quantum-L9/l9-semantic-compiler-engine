"""Compile every projection and composition profile of an authority tree; report output digests.

Shared by ``tests/test_scu_p2_computed_closure.py`` (the byte-identity regression) and by the
one-off baseline capture recorded in ``FIXTURE.yaml#baseline``. It reads the fixture archive,
commits it into a temporary repository with a fixed identity and fixed dates (so the authority
revision, and therefore every receipt, is reproducible), and compiles with whatever compiler is
importable. It never mutates the fixture.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
REPOSITORY = "Quantum-L9/.github"
_GIT_ENV = {
    "GIT_AUTHOR_NAME": "scu-p2-fixture",
    "GIT_AUTHOR_EMAIL": "scu-p2-fixture@invalid",
    "GIT_COMMITTER_NAME": "scu-p2-fixture",
    "GIT_COMMITTER_EMAIL": "scu-p2-fixture@invalid",
    "GIT_AUTHOR_DATE": "2000-01-01T00:00:00+0000",
    "GIT_COMMITTER_DATE": "2000-01-01T00:00:00+0000",
}


def git(root: Path, *args: str) -> str:
    env = {**os.environ, **_GIT_ENV}
    return subprocess.run(
        ["git", "-C", str(root), "-c", "commit.gpgsign=false", *args],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    ).stdout.strip()


def members(archive: Path) -> dict[str, bytes]:
    """Regular-file members of the archive; the archive is never extracted in place."""
    found: dict[str, bytes] = {}
    with tarfile.open(archive, "r:gz") as tar:
        for info in tar.getmembers():
            if not info.isfile():
                raise ValueError(f"non-file archive member: {info.name}")
            data = tar.extractfile(info)
            if data is None:
                raise ValueError(f"unreadable archive member: {info.name}")
            found[info.name] = data.read()
    return found


def materialize(archive: Path, root: Path) -> str:
    """Write the archive bytes under ``root``, commit them reproducibly, return the revision."""
    for path, data in members(archive).items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    git(root, "init", "-q")
    git(root, "add", "--", "semantics")
    git(root, "commit", "-q", "-m", "scu-p2 fixture")
    return git(root, "rev-parse", "HEAD")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _failure(exc: BaseException) -> dict[str, Any]:
    code = getattr(exc, "code", None) or type(exc).__name__
    return {"failure": str(code)}


def _profiles(root: Path, catalog: str, key: str) -> list[str]:
    document = yaml.safe_load((root / "semantics" / catalog).read_text("utf-8"))
    return [
        p["id"] for p in document.get(key) or [] if isinstance(p, dict) and "id" in p
    ]


def compile_all(root: Path, revision: str, out: Path) -> dict[str, Any]:
    """Project every projection profile, then compose every composition profile.

    Returns, per profile ref, either the typed failure or, per emitted artifact, the sha256 of
    the artifact bytes, its envelope digest, and the sha256 of its receipt bytes.
    """
    from l9_semantic_compiler.engine.compiler import (
        CompositionRequest,
        ProjectionRequest,
        SemanticCompiler,
    )
    from l9_semantic_compiler.engine.registry import CanonicalAuthority
    from l9_semantic_compiler.passes import projection as projection_pass

    authority_spec = {"repository": REPOSITORY, "root": str(root), "revision": revision}
    report: dict[str, Any] = {"projection": {}, "composition": {}}
    projected: dict[str, list[Path]] = {}
    for ref in _profiles(root, "projection_profiles.yaml", "projection_profiles"):
        target = out / "projection" / ref.replace("/", "_")
        try:
            pins = projection_pass.projection_coordinates(
                CanonicalAuthority(root, revision, repository=REPOSITORY), ref
            )
            result = SemanticCompiler().project(
                ProjectionRequest.from_dict(
                    {
                        "schema": "l9.semantic-projection-request/v1",
                        "authority": authority_spec,
                        "projection_profile": pins["projection_profile"],
                        "sources": pins["sources"],
                        "output_root": str(target),
                    }
                )
            )
        except Exception as exc:  # noqa: BLE001 - the typed failure is the recorded outcome
            report["projection"][ref] = _failure(exc)
            continue
        entry: dict[str, Any] = {"result": result.result, "artifacts": {}}
        for emitted in result.artifacts:
            entry["artifacts"][emitted.ref] = {
                "artifact_sha256": _sha(emitted.path),
                "digest": emitted.digest,
                "receipt_sha256": _sha(emitted.receipt_path),
            }
        report["projection"][ref] = entry
        projected[ref] = [e.path for e in result.artifacts]
    for ref in _profiles(root, "composition_profiles.yaml", "profiles"):
        target = out / "composition" / ref.replace("/", "_")
        try:
            resolved = CanonicalAuthority(
                root, revision, repository=REPOSITORY
            ).resolve_profile(ref)
            component = (resolved.record.get("composes") or {}).get(
                "projection_profile"
            )
            components = projected.get(component)
            if not components:
                report["composition"][ref] = {
                    "failure": "no_component_projection",
                    "component": component,
                }
                continue
            result = SemanticCompiler().compose(
                CompositionRequest.from_dict(
                    {
                        "schema": "l9.semantic-composition-request/v1",
                        "authority": authority_spec,
                        "composition_profile": {
                            "ref": resolved.ref,
                            "digest": resolved.digest,
                        },
                        "components": [str(c) for c in components],
                        "output_root": str(target),
                    }
                )
            )
        except Exception as exc:  # noqa: BLE001 - the typed failure is the recorded outcome
            report["composition"][ref] = _failure(exc)
            continue
        entry = {"result": result.result, "artifacts": {}}
        for emitted in result.artifacts:
            entry["artifacts"][emitted.ref] = {
                "artifact_sha256": _sha(emitted.path),
                "digest": emitted.digest,
                "receipt_sha256": _sha(emitted.receipt_path),
            }
        report["composition"][ref] = entry
    return report


def main(argv: list[str]) -> int:
    """``compile_all.py <archive> <workdir>``: print the report as canonical JSON."""
    archive, work = Path(argv[0]), Path(argv[1])
    root = work / "authority"
    root.mkdir(parents=True)
    revision = materialize(archive, root)
    report = compile_all(root, revision, work / "out")
    sys.stdout.write(
        json.dumps({"revision": revision, **report}, indent=1, sort_keys=True)
    )
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))


__all__ = ["compile_all", "git", "materialize", "members"]
