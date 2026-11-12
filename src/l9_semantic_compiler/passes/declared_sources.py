"""Resolve a product's declared semantic coordinate to the exact repository file that carries it.

CANDIDATE PLUMBING for ``conformance.fixture_case_refs[].ref`` and ``conformance.harness_surface_ref``
(``product_topology.schema.yaml`` at the F1 candidate, not admitted). A coordinate resolves only
through the RepositorySpec: exactly one ``source_surfaces.authoritative`` entry must declare it as
its ``coordinate``, and its ``path`` must be one regular file inside the repository, reached through
no symlink. Nothing is inferred from file names, and zero or several declaring entries are refused.

Resolution follows product_topology.schema.yaml#product_file_resolution (F1 candidate v3.40.0): the
entry path is relative to the RepositorySpec directory, is not absolute and never escapes it, and every
refusal carries its typed code in ``diagnostics["refusal"]`` (``product_file_ref_unresolved``,
``product_file_ref_ambiguous``, ``product_file_path_escapes_repository``,
``product_file_digest_mismatch``). A product-authored file binds its raw bytes
(fixture_ir.schema.yaml#digest_bases.product_authored_file); the caller still names the basis
explicitly, and there is no default. A symlink on the path is refused as unresolved.
"""

from __future__ import annotations

import posixpath
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Literal

import yaml

from ..engine.canonical import digest, digest_bytes
from ..engine.errors import AmbiguousSemantics, RevisionMismatch, UnresolvedReference

DigestBasis = Literal["raw_bytes", "semantic"]

UNRESOLVED = "product_file_ref_unresolved"
AMBIGUOUS = "product_file_ref_ambiguous"
ESCAPES = "product_file_path_escapes_repository"
DIGEST_MISMATCH = "product_file_digest_mismatch"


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


def _entry_file(
    entry: Mapping[str, Any], coordinate: str, repo_root: Path
) -> tuple[str, bytes]:
    """The repository-relative POSIX path and raw bytes of one declaring entry; typed refusal otherwise."""
    path = entry.get("path")
    if not isinstance(path, str) or not path or "\\" in path:
        raise UnresolvedReference(
            "declaring source path is not a repository-relative file path",
            diagnostics={"coordinate": coordinate, "path": path, "refusal": UNRESOLVED},
        )
    normalized = posixpath.normpath(path)
    if (
        PurePosixPath(path).is_absolute()
        or normalized == ".."
        or normalized.startswith("../")
    ):
        raise UnresolvedReference(
            "declaring source path escapes the repository",
            diagnostics={"coordinate": coordinate, "path": path, "refusal": ESCAPES},
        )
    posix = PurePosixPath(normalized)
    root = repo_root.resolve()
    candidate = root
    for part in posix.parts:
        candidate = candidate / part
        if candidate.is_symlink():
            raise UnresolvedReference(
                "declaring source is reached through a symlink",
                diagnostics={"path": path, "refusal": UNRESOLVED},
            )
    if not candidate.is_file() or root not in candidate.resolve().parents:
        raise UnresolvedReference(
            "declaring source is not a file in the repository",
            diagnostics={"path": path, "refusal": UNRESOLVED},
        )
    return posix.as_posix(), candidate.read_bytes()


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
            diagnostics={"coordinate": coordinate, "refusal": UNRESOLVED},
        )
    declaring = [
        entry
        for entry in _entries(repository)
        if isinstance(entry, Mapping) and entry.get("coordinate") == coordinate
    ]
    if not declaring:
        raise UnresolvedReference(
            "no RepositorySpec authoritative source declares the coordinate",
            diagnostics={"coordinate": coordinate, "refusal": UNRESOLVED},
        )
    if len(declaring) > 1:
        raise AmbiguousSemantics(
            "several RepositorySpec authoritative sources declare the coordinate",
            diagnostics={
                "coordinate": coordinate,
                "paths": [e.get("path") for e in declaring],
                "refusal": AMBIGUOUS,
            },
        )
    path, content = _entry_file(declaring[0], coordinate, repo_root)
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
                "refusal": DIGEST_MISMATCH,
            },
        )
    return DeclaredSource(coordinate, path, content, observed)


def _confined_directory(entry: Mapping[str, Any], repo_root: Path) -> bool:
    """True when the entry path is a directory inside the repository reached through no symlink."""
    path = entry.get("path")
    if not isinstance(path, str) or not path or "\\" in path:
        return False
    normalized = posixpath.normpath(path)
    if (
        PurePosixPath(path).is_absolute()
        or normalized == ".."
        or normalized.startswith("../")
    ):
        return False
    root = repo_root.resolve()
    candidate = root
    for part in PurePosixPath(normalized).parts:
        candidate = candidate / part
        if candidate.is_symlink():
            return False
    return candidate.is_dir() and (
        candidate.resolve() == root or root in candidate.resolve().parents
    )


def coordinate_contract_index(
    repository: Mapping[str, Any], repo_root: Path
) -> tuple[dict[str, str], list[dict[str, Any]]]:
    """Every coordinate a RepositorySpec authoritative source declares, bound to its raw-bytes digest.

    Coordinator ruling (gap 1): the target-contract index carries every source surface that declares
    a ``coordinate``, whatever its format, through the same resolution as a product file ref. An entry
    that also declares a ``digest`` is verified against it. A coordinate whose path is a directory is
    left out (single-file surfaces only); a non-string or empty coordinate is a typed refusal. Returns the index and the typed refusals
    (each the diagnostics of the refused resolution); any refusal fails the index closed upstream.
    """
    index: dict[str, str] = {}
    refusals: list[dict[str, Any]] = []
    try:
        entries = _entries(repository)
    except UnresolvedReference as exc:
        return {}, [{"refusal": UNRESOLVED, "detail": str(exc)}]
    declared: dict[str, list[Mapping[str, Any]]] = {}
    for entry in entries:
        if not isinstance(entry, Mapping) or "coordinate" not in entry:
            continue
        raw = entry["coordinate"]
        if not isinstance(raw, str) or not raw.strip():
            # T5-B(3): a non-string or empty coordinate is refused, never indexed as str(value).
            refusals.append(
                {
                    "coordinate": repr(raw),
                    "detail": "declared coordinate is not a non-empty string",
                    "refusal": UNRESOLVED,
                }
            )
            continue
        declared.setdefault(raw, []).append(entry)
    for coordinate, declaring in declared.items():
        try:
            if len(declaring) == 1 and _confined_directory(declaring[0], repo_root):
                # T5-B(2): raw-byte indexing applies to single-file surfaces only; a ref to a
                # directory coordinate fails at its point of use, never the global index.
                continue
            if len(declaring) > 1:
                raise AmbiguousSemantics(
                    "several RepositorySpec authoritative sources declare the coordinate",
                    diagnostics={"coordinate": coordinate, "refusal": AMBIGUOUS},
                )
            _, content = _entry_file(declaring[0], coordinate, repo_root)
            observed = digest_bytes(content)
            if "digest" in declaring[0] and declaring[0]["digest"] != observed:
                raise RevisionMismatch(
                    "declared source bytes differ from the declared digest",
                    diagnostics={
                        "coordinate": coordinate,
                        "expected": declaring[0]["digest"],
                        "observed": observed,
                        "refusal": DIGEST_MISMATCH,
                    },
                )
        except (UnresolvedReference, AmbiguousSemantics, RevisionMismatch) as exc:
            refusals.append(
                {
                    "coordinate": coordinate,
                    "detail": str(exc),
                    **(exc.diagnostics or {}),
                }
            )
            continue
        index[coordinate] = observed
    return index, refusals
