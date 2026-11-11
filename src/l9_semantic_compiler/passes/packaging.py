"""Packaging boundary for a compiled node: which product bytes the node package carries.

CANDIDATE PLUMBING. Two modes exist and neither is a default: the operator chooses. Under
``INCLUDE_VERIFIED_BOUND_SOURCE`` the product's bound source files are copied byte for byte from
their declared repository coordinates, each file's digest is recorded, and nothing is edited,
renamed or regenerated (``l9.binding/python-gate-node@1``: implementations are bound and
"verified not regenerated"). An included path that collides with a generated path is refused, so
a generated package never shadows the product package.
"""

from __future__ import annotations

import fnmatch
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from ..engine.canonical import digest, digest_bytes
from ..engine.errors import (
    InvalidRequest,
    LoweringUnavailable,
    OutputPathForbidden,
    RevisionMismatch,
    UnresolvedReference,
    UnsatisfiedPrecondition,
)
from ..engine.models import ArtifactSpec

INCLUDE_VERIFIED_BOUND_SOURCE = "INCLUDE_VERIFIED_BOUND_SOURCE"
DEPEND_ON_PRODUCT_WHEEL = "DEPEND_ON_PRODUCT_WHEEL"
PACKAGING_MODES = frozenset({INCLUDE_VERIFIED_BOUND_SOURCE, DEPEND_ON_PRODUCT_WHEEL})
BOUND_SOURCE_TARGET = "bound-source"


@dataclass(frozen=True)
class IncludedSource:
    path: str
    content: bytes
    digest: str


def require_packaging_mode(mode: Any) -> str:
    """The explicitly chosen mode; there is no default and no fallback."""
    if mode not in PACKAGING_MODES:
        raise UnsatisfiedPrecondition(
            "packaging mode is not chosen",
            diagnostics={"mode": mode, "allowed": sorted(PACKAGING_MODES)},
        )
    if mode == DEPEND_ON_PRODUCT_WHEEL:
        raise LoweringUnavailable(
            "DEPEND_ON_PRODUCT_WHEEL needs an authoritative product wheel coordinate; none is bound",
            diagnostics={"mode": mode},
        )
    return str(mode)


def _relative(path: Any) -> PurePosixPath:
    if not isinstance(path, str) or not path or "\\" in path:
        raise OutputPathForbidden(str(path))
    posix = PurePosixPath(path)
    if (
        posix.is_absolute()
        or ".." in posix.parts
        or "." in posix.parts
        or str(posix) != path
    ):
        raise OutputPathForbidden(path)
    return posix


def _collides(a: PurePosixPath, b: PurePosixPath) -> bool:
    return a == b or a in b.parents or b in a.parents


def collect_bound_sources(
    repo_root: Path,
    paths: Iterable[str],
    *,
    generated_paths: Iterable[str],
    expected_digests: Mapping[str, str] | None = None,
) -> tuple[IncludedSource, ...]:
    """Read each declared source file unchanged; refuse anything unverifiable.

    Every path is repository-relative, a regular file reached through no symlink and inside
    *repo_root*. When *expected_digests* is given (the digests verified upstream), the bytes read
    now must match them exactly.
    """
    root = repo_root.resolve()
    generated = [_relative(p) for p in generated_paths]
    seen: set[str] = set()
    out: list[IncludedSource] = []
    for raw in sorted(paths):
        rel = _relative(raw)
        if raw in seen:
            raise InvalidRequest("duplicate included path", diagnostics={"path": raw})
        seen.add(raw)
        clash = [str(g) for g in generated if _collides(rel, g)]
        if clash:
            raise InvalidRequest(
                "included bound source collides with a generated path",
                diagnostics={"path": raw, "generated": clash},
            )
        candidate = root
        for part in rel.parts:
            candidate = candidate / part
            if candidate.is_symlink():
                raise UnresolvedReference(
                    "bound source is reached through a symlink",
                    diagnostics={"path": raw},
                )
        if not candidate.is_file() or root not in candidate.resolve().parents:
            raise UnresolvedReference(
                "bound source is not a file in the repository",
                diagnostics={"path": raw},
            )
        content = candidate.read_bytes()
        observed = digest_bytes(content)
        if expected_digests is not None and expected_digests.get(raw) != observed:
            raise RevisionMismatch(
                "bound source bytes differ from the verified coordinate",
                diagnostics={
                    "path": raw,
                    "expected": expected_digests.get(raw),
                    "observed": observed,
                },
            )
        out.append(IncludedSource(raw, content, observed))
    return tuple(out)


def bound_source_artifacts(
    included: Sequence[IncludedSource], binding_ref: str
) -> tuple[ArtifactSpec, ...]:
    """Artifact specs that write the included bytes unchanged."""
    return tuple(
        ArtifactSpec(
            f"{binding_ref}#bound:{s.path}",
            s.path,
            BOUND_SOURCE_TARGET,
            digest({"path": s.path, "digest": s.digest}),
            s.content,
        )
        for s in included
    )


def included_manifest_entries(
    included: Sequence[IncludedSource],
) -> list[dict[str, str]]:
    return [{"path": s.path, "digest": s.digest} for s in included]


def verify_included_sources(
    output_dir: Path, entries: Iterable[Mapping[str, Any]]
) -> None:
    """Every included file still has exactly the bytes its manifest entry records."""
    for entry in entries:
        rel = _relative(entry.get("path"))
        path = output_dir / Path(*rel.parts)
        raw = path.read_bytes() if path.is_file() and not path.is_symlink() else None
        if raw is None or digest_bytes(raw) != entry.get("digest"):
            raise RevisionMismatch(
                "included bound source does not match its recorded digest",
                diagnostics={"path": str(rel)},
            )


def _excluded(rel: PurePosixPath, patterns: Sequence[str]) -> bool:
    text = rel.as_posix()
    for pattern in patterns:
        if pattern.endswith("/"):
            if any(part == pattern.rstrip("/") for part in rel.parts[:-1]):
                return True
        elif fnmatch.fnmatchcase(text, pattern) or fnmatch.fnmatchcase(
            text, f"*/{pattern}"
        ):
            return True
    return False


def bound_package_closure(
    repo_root: Path,
    coordinates: Iterable[str],
    *,
    implementation_roots: Sequence[Any],
    excluded: Sequence[str] = (),
) -> tuple[str, ...]:
    """Every file of the product package(s) that contain the bound coordinates.

    For each bound ``path::symbol`` coordinate, the containing top-level package under exactly one
    declared implementation root is included whole (its original namespace is kept), or the single
    module when the file sits directly under the root. ``__pycache__`` / ``*.pyc`` are build residue
    and never included; RepositorySpec runtime-content exclusions are honored. Nothing is inferred
    from imports.
    """
    roots = []
    for root in implementation_roots:
        if not isinstance(root, str) or not root.strip("/"):
            raise UnresolvedReference(
                "implementation root is not a relative path", diagnostics={"root": root}
            )
        roots.append(_relative(root.rstrip("/")))
    base = repo_root.resolve()
    units: set[PurePosixPath] = set()
    for coordinate in coordinates:
        path = _relative(str(coordinate).partition("::")[0])
        owners = [r for r in roots if r in path.parents]
        if len(owners) != 1:
            raise UnresolvedReference(
                "bound source is not under exactly one implementation root",
                diagnostics={"path": str(path), "roots": [str(r) for r in owners]},
            )
        (owner,) = owners
        depth = len(owner.parts)
        units.add(
            path
            if len(path.parts) == depth + 1
            else PurePosixPath(*path.parts[: depth + 1])
        )
    files: set[str] = set()
    for unit in sorted(units):
        absolute = base / Path(*unit.parts)
        if absolute.is_symlink():
            raise UnresolvedReference(
                "bound source is reached through a symlink",
                diagnostics={"path": str(unit)},
            )
        if absolute.is_file():
            candidates = [absolute]
        elif (absolute / "__init__.py").is_file():
            candidates = sorted(
                p for p in absolute.rglob("*") if p.is_file() or p.is_symlink()
            )
        else:
            raise UnresolvedReference(
                "bound source package is not an importable package",
                diagnostics={"path": str(unit)},
            )
        for candidate in candidates:
            rel = PurePosixPath(candidate.relative_to(base).as_posix())
            if "__pycache__" in rel.parts or rel.suffix == ".pyc":
                continue
            if _excluded(rel, excluded):
                continue
            files.add(rel.as_posix())
    return tuple(sorted(files))
