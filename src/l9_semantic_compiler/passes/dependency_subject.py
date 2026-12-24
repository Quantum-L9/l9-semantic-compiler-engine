"""The Dependency subject of a conformance closure: bound importable source, and its evidence.

Contract: l9-conformance ADR-002 (Proposed). The subject is a tree holding exactly the files of
``l9-conformance/source-subject-manifest@0``, every one inside a declared top-level package. It is
composed from two sources and nothing else:

* the product's own source: the Python modules of the packages the RepositorySpec's declared layout
  names, copied byte for byte;
* the files of that layout the Stage 15 package build generated.

The manifest schema has no field for where a file came from, so :func:`evidence` states it: every
file of the tree is ``compiler_generated`` or ``product_authored``, every file found beside them
that the declared layout does not ship is listed, and so is every generated file that is not
importable source. The evidence is a compiler-owned record bound by digest to the manifest; it is
not part of the closure contract.

Fails closed: a symlink, a layout with no single source directory, a missing package initializer, a
missing residual file, or product source sitting at a generated path with other bytes is a typed
refusal, never a partial subject.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

from ..engine.canonical import digest, digest_bytes
from .fixture_lowering import Refusal
from .python_dependency import package_directory

SUBJECT_MANIFEST_SCHEMA = "l9-conformance/source-subject-manifest@0"
EVIDENCE_SCHEMA = "l9.semantic-compiler.dependency-subject-evidence/v1"
EVIDENCE_STATUS = "compiler_owned_not_admitted"
GENERATED = "compiler_generated"
PRODUCT_AUTHORED = "product_authored"
_INIT = "__init__.py"
# Bytecode caches are a by-product of running the source, never source; they are not listed.
_BYTECODE_DIR = "__pycache__"


@dataclass(frozen=True)
class DependencySubject:
    """The subject tree (path -> bytes), its manifest bytes and how each file is accounted for."""

    files: dict[str, bytes]
    manifest: bytes
    packages: tuple[str, ...]
    # subject path -> repository-relative path of the same file
    source_paths: dict[str, str]
    accounted: list[dict[str, Any]] = field(default_factory=list)
    outside_layout: list[dict[str, str]] = field(default_factory=list)

    @property
    def manifest_digest(self) -> str:
        return digest_bytes(self.manifest)


def _refuse(
    code: str, where: str, detail: str
) -> tuple[DependencySubject | None, list[Refusal]]:
    return None, [Refusal(code, where, detail)]


def _source_path(layout: Mapping[str, Any]) -> str | None:
    """The one directory every declared package lies under in import layout, or None."""
    root = (layout.get("package_dir") or {}).get("")
    if not isinstance(root, str):
        return None
    posix = PurePosixPath(root)
    if posix.is_absolute() or ".." in posix.parts or posix.as_posix() == ".":
        return None
    source = posix.as_posix()
    same = all(
        PurePosixPath(package_directory(package, layout["package_dir"])).as_posix()
        == f"{source}/{package.replace('.', '/')}"
        for package in layout["packages"]
    )
    return source if same else None


def _symlinked(path: Path, repo_root: Path) -> bool:
    current = repo_root
    for part in path.relative_to(repo_root).parts:
        current = current / part
        if current.is_symlink():
            return True
    return False


def compose_subject(
    emission: Mapping[str, Any],
    generated: Mapping[str, bytes],
    *,
    repo_root: Path,
    source_revision: str,
    provenanced: Mapping[str, Mapping[str, str]],
    source_subtree: str = "",
) -> tuple[DependencySubject | None, list[Refusal]]:
    """The subject of one built package, or typed refusals.

    *emission* is the package build's emission record, *generated* its generated files by
    repository-relative path. *provenanced* holds the ``product_authored_source`` records
    (``passes/product_authored_source.py``) by path: a product file without one is still bound, and
    the evidence says it is unattested. *source_subtree* is the product's directory in the commit
    *source_revision* names, empty when it is the top.
    """
    layout = emission["package_layout"]
    where = "packaging.build_system"
    source = _source_path(layout)
    if source is None:
        return _refuse(
            "subject_source_directory_ambiguous",
            f"{where}.package_dir",
            "the declared layout does not place every package under one source directory",
        )
    root = repo_root.resolve()
    packages = tuple(sorted({p.split(".")[0] for p in layout["packages"]}))
    directories = {f"{source}/{p.replace('.', '/')}" for p in layout["packages"]}
    by_path = {str(a["path"]): a for a in emission["artifacts"]}
    refusals: list[Refusal] = []
    files: dict[str, bytes] = {}
    source_paths: dict[str, str] = {}
    accounted: list[dict[str, Any]] = []
    outside: list[dict[str, str]] = []

    def bind(path: str, content: bytes, record: dict[str, Any]) -> None:
        subject_path = PurePosixPath(path).relative_to(source).as_posix()
        files[subject_path] = content
        source_paths[subject_path] = path
        accounted.append(
            {
                "path": subject_path,
                "source_path": path,
                "sha256": digest_bytes(content),
                **record,
            }
        )

    for path, content in sorted(generated.items()):
        if PurePosixPath(path).parent.as_posix() not in directories:
            continue
        on_disk = root / path
        if on_disk.exists() and (
            _symlinked(on_disk, root)
            or not on_disk.is_file()
            or on_disk.read_bytes() != content
        ):
            refusals.append(
                Refusal(
                    "generated_path_holds_other_source",
                    path,
                    "the repository holds bytes other than this package build generates there. If "
                    "it is an earlier generated file, commit the product source, run package-build, "
                    f"which writes the current one to package/{path} under its output directory, "
                    "then install and commit that file. Product source at this path must move",
                )
            )
        artifact = by_path[path]
        bind(
            path,
            content,
            {
                "origin": GENERATED,
                "artifact_ref": artifact["artifact_ref"],
                "binding": artifact["binding"],
            },
        )
    for package in packages:
        base = root / source / package
        if _symlinked(base, root):
            return _refuse(
                "subject_symlink", f"{source}/{package}", "a package path is a symlink"
            )
        for found in sorted(base.rglob("*")) if base.is_dir() else []:
            path = found.relative_to(root).as_posix()
            if _BYTECODE_DIR in found.relative_to(base).parts:
                continue
            if found.is_symlink():
                refusals.append(Refusal("subject_symlink", path, "a symlink"))
                continue
            if not found.is_file() or path in generated:
                continue
            content = found.read_bytes()
            if (
                found.suffix != ".py"
                or PurePosixPath(path).parent.as_posix() not in directories
            ):
                outside.append(
                    {
                        "source_path": path,
                        "sha256": digest_bytes(content),
                        "reason": "data_file_not_in_declared_layout"
                        if found.suffix != ".py"
                        else "module_of_undeclared_package",
                    }
                )
                continue
            record = provenanced.get(path)
            bind(
                path,
                content,
                {
                    "origin": PRODUCT_AUTHORED,
                    "provenance": record["class"] if record else "unattested",
                },
            )
    present = set(source_paths.values())
    refusals.extend(
        Refusal(
            "residual_source_missing",
            str(entry["path"]),
            f"the package needs product-owned source here ({entry['kind']}) and there is none",
        )
        for entry in emission["residual"]
        if entry["path"] not in present
    )
    refusals.extend(
        Refusal(
            "subject_package_without_initializer",
            f"{source}/{package}/{_INIT}",
            "a top-level package of the subject has no initializer",
        )
        for package in packages
        if f"{package}/{_INIT}" not in files
        and f"{source}/{package}/{_INIT}" not in {r.field for r in refusals}
    )
    if refusals:
        return None, refusals
    manifest = {
        "schema": SUBJECT_MANIFEST_SCHEMA,
        "source_revision": source_revision,
        "source_path": f"{source_subtree}/{source}" if source_subtree else source,
        "packages": list(packages),
        "files": [
            {"path": path, "sha256": digest_bytes(content)}
            for path, content in sorted(files.items())
        ],
    }
    return (
        DependencySubject(
            files=dict(sorted(files.items())),
            manifest=yaml.safe_dump(
                manifest, sort_keys=True, allow_unicode=True
            ).encode(),
            packages=packages,
            source_paths=source_paths,
            accounted=sorted(accounted, key=lambda r: r["path"]),
            outside_layout=outside,
        ),
        [],
    )


def evidence(
    subject: DependencySubject,
    emission: Mapping[str, Any],
    *,
    source_revision: str,
    package_manifest_digest: str,
    source_subtree: str = "",
) -> dict[str, Any]:
    """Where every file came from, bound to the subject manifest and the package build."""
    bound = set(subject.source_paths.values())
    record: dict[str, Any] = {
        "schema": EVIDENCE_SCHEMA,
        "status": EVIDENCE_STATUS,
        "product_ref": emission["product_ref"],
        "source_revision": source_revision,
        **({"source_subtree": source_subtree} if source_subtree else {}),
        "subject_manifest": {
            "schema": SUBJECT_MANIFEST_SCHEMA,
            "digest": subject.manifest_digest,
        },
        "package_manifest_digest": package_manifest_digest,
        "files": subject.accounted,
        "generated_outside_subject": [
            {
                "path": artifact["path"],
                "sha256": artifact["digest"],
                "reason": "not_importable_source",
            }
            for artifact in emission["artifacts"]
            if artifact["path"] not in bound
        ],
        "source_outside_declared_layout": subject.outside_layout,
    }
    record["record_digest"] = digest(record)
    return record


__all__ = [
    "DependencySubject",
    "EVIDENCE_SCHEMA",
    "GENERATED",
    "PRODUCT_AUTHORED",
    "SUBJECT_MANIFEST_SCHEMA",
    "compose_subject",
    "evidence",
]
