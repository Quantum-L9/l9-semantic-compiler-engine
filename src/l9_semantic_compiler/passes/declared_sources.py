"""Resolve a product's declared semantic coordinate to the exact repository file that carries it.

CANDIDATE PLUMBING for ``conformance.fixture_case_refs[].ref`` and ``conformance.harness_surface_ref``
(``product_topology.schema.yaml`` at the F1 candidate, not admitted). A coordinate resolves only
through the RepositorySpec: exactly one ``source_surfaces.authoritative`` entry must declare it as
its ``coordinate``, and its ``path`` must be one regular file inside the repository, reached through
no symlink. Nothing is inferred from file names, and zero or several declaring entries are refused.

The digest basis is an open owner decision (raw file bytes versus a canonical semantic digest of the
parsed document), so the caller names it explicitly; there is no default.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Literal

import yaml

from ..engine.canonical import digest, digest_bytes
from ..engine.errors import AmbiguousSemantics, RevisionMismatch, UnresolvedReference

DigestBasis = Literal["raw_bytes", "semantic"]


@dataclass(frozen=True)
class DeclaredSource:
    coordinate: str
    path: str
    content: bytes
    digest: str


def _entries(repository: Mapping[str, Any]) -> list[Any]:
    surfaces = repository.get("source_surfaces")
    if surfaces is None:
        return []
    authoritative = (
        surfaces.get("authoritative") if isinstance(surfaces, Mapping) else None
    )
    if authoritative is None:
        return []
    if not isinstance(authoritative, Mapping) or not all(
        isinstance(group, list) for group in authoritative.values()
    ):
        raise UnresolvedReference("RepositorySpec authoritative sources are malformed")
    return [entry for group in authoritative.values() for entry in group]


def resolve_declared_source(
    repository: Mapping[str, Any],
    repo_root: Path,
    coordinate: Any,
    *,
    expected_digest: Any,
    basis: DigestBasis,
) -> DeclaredSource:
    """The one file that declares *coordinate*, with its bytes verified against *expected_digest*."""
    if not isinstance(coordinate, str) or not coordinate.strip():
        raise UnresolvedReference(
            "declared coordinate is not a semantic ref",
            diagnostics={"coordinate": coordinate},
        )
    declaring = [
        entry
        for entry in _entries(repository)
        if isinstance(entry, Mapping) and entry.get("coordinate") == coordinate
    ]
    if not declaring:
        raise UnresolvedReference(
            "no RepositorySpec authoritative source declares the coordinate",
            diagnostics={"coordinate": coordinate},
        )
    if len(declaring) > 1:
        raise AmbiguousSemantics(
            "several RepositorySpec authoritative sources declare the coordinate",
            diagnostics={
                "coordinate": coordinate,
                "paths": [e.get("path") for e in declaring],
            },
        )
    path = declaring[0].get("path")
    posix = PurePosixPath(path) if isinstance(path, str) else None
    if (
        posix is None
        or not path
        or posix.is_absolute()
        or ".." in posix.parts
        or str(posix) != path
    ):
        raise UnresolvedReference(
            "declaring source path is not a repository-relative file path",
            diagnostics={"coordinate": coordinate, "path": path},
        )
    root = repo_root.resolve()
    candidate = root
    for part in posix.parts:
        candidate = candidate / part
        if candidate.is_symlink():
            raise UnresolvedReference(
                "declaring source is reached through a symlink",
                diagnostics={"path": path},
            )
    if not candidate.is_file() or root not in candidate.resolve().parents:
        raise UnresolvedReference(
            "declaring source is not a file in the repository",
            diagnostics={"path": path},
        )
    content = candidate.read_bytes()
    if basis == "raw_bytes":
        observed = digest_bytes(content)
    elif basis == "semantic":
        observed = digest(yaml.safe_load(content))
    else:
        raise UnresolvedReference(
            "digest basis is not chosen", diagnostics={"basis": basis}
        )
    if observed != expected_digest:
        raise RevisionMismatch(
            "declared source bytes differ from the declared digest",
            diagnostics={
                "coordinate": coordinate,
                "expected": expected_digest,
                "observed": observed,
            },
        )
    return DeclaredSource(coordinate, path, content, observed)
