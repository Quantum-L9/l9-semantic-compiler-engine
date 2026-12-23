"""Conformance driver factory: an explicit rehearsal input (coordinator ruling on D2/D3).

The product owns composition and call conventions. It provides one factory, ``module:factory``,
returning an object with the pytest/v2 driver methods (``fresh_subject``, ``interface_action``,
``harness_control``, ``harness_observation``, ``port_fixture``, ``result_contract``). The
compiler never composes product internals and never maps call shapes by hand.

l9.harness-surface/v1 has no field naming the factory (finding: an F1 successor declares the
conformance driver factory in the harness surface), so the rehearsal takes it as an input and checks
it here, statically. Nothing is imported: the module is located and parsed (AST) only; the factory is
imported in the rehearsal subprocess alone (``tools/run_conformance_suite.py``).

Checks, each a typed refusal:

* ``driver_factory_malformed`` -- not ``dotted.module:identifier``;
* ``driver_import_root_not_declared`` -- the RepositorySpec declares no
  ``packaging.build_system.package_dir[""]`` (the import root the subprocess puts on ``PYTHONPATH``);
* ``driver_harness_roots_not_declared`` -- no ``repository_structure.conformance_harness_roots``;
* ``driver_module_unresolved`` -- not exactly one regular file (``<module>.py`` or
  ``<module>/__init__.py``) under the import root, or a symlink on its path;
* ``driver_module_outside_harness_roots`` -- the module file is under no declared harness root;
* ``driver_factory_not_defined`` -- the module defines no top-level function or class of that name.

The record carries the module path, its harness root, the import root and the raw-bytes digest of the
module file, for the rehearsal receipt.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Mapping
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

from ..engine.canonical import digest_bytes
from ..engine.errors import (
    InvalidSpec,
    OutputPathForbidden,
    SemanticCompilerError,
    UnresolvedReference,
)
from .declared_sources import resolve_declared_source
from .harness_roots import declared_harness_roots, harness_root_of
from .harness_surface import (
    HARNESS_SURFACE_SCHEMA_V2,
    data_file_problem,
    declared_data_files,
)

# G1-C: a harness may read product files outside its harness root. Only admitted declarations name
# them (today ``conformance.harness_surface_ref``); everything else a driver reads is undeclared and
# is recorded as this typed unknown, never inferred from the driver's source.
DATA_FILES_UNDECLARED = "harness_data_files_undeclared"
_DECLARED_DATA_FILE_FIELDS = ("harness_surface_ref",)

_SPEC = re.compile(r"^([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*):([A-Za-z_]\w*)\Z")


def _refusal(code: str, detail: str) -> dict[str, str]:
    return {"code": code, "detail": detail}


def _import_root(repository: Mapping[str, Any]) -> str | None:
    packaging = repository.get("packaging")
    build = packaging.get("build_system") if isinstance(packaging, Mapping) else None
    package_dir = build.get("package_dir") if isinstance(build, Mapping) else None
    root = package_dir.get("") if isinstance(package_dir, Mapping) else None
    if not isinstance(root, str) or not root or root.startswith("/") or "\\" in root:
        return None
    parts = PurePosixPath(root).parts
    if any(p in (".", "..") for p in parts):
        return None
    return PurePosixPath(*parts).as_posix()


def _regular_file(repo_root: Path, rel: str) -> bool:
    candidate = repo_root
    for part in PurePosixPath(rel).parts:
        candidate = candidate / part
        if candidate.is_symlink():
            return False
    return candidate.is_file()


def resolve_driver_factory(
    driver: Any, repository: Mapping[str, Any], repo_root: Path
) -> tuple[dict[str, str] | None, list[dict[str, str]]]:
    """The checked factory record, or None and the typed refusals."""
    match = _SPEC.match(driver) if isinstance(driver, str) else None
    if match is None:
        return None, [
            _refusal("driver_factory_malformed", f"{driver!r} is not module:factory")
        ]
    module, factory = match.groups()
    import_root = _import_root(repository)
    if import_root is None:
        return None, [
            _refusal(
                "driver_import_root_not_declared",
                'packaging.build_system.package_dir[""] is not a relative path',
            )
        ]
    structure = repository.get("repository_structure")
    try:
        roots = declared_harness_roots(
            structure if isinstance(structure, Mapping) else {}
        )
    except InvalidSpec as exc:
        roots = None
        detail = str(exc)
    else:
        detail = "repository_structure.conformance_harness_roots is not declared"
    if not roots:
        return None, [_refusal("driver_harness_roots_not_declared", detail)]
    stem = PurePosixPath(import_root, *module.split("."))
    candidates = [
        rel
        for rel in (f"{stem}.py", f"{stem}/__init__.py")
        if _regular_file(repo_root, rel)
    ]
    if len(candidates) != 1:
        return None, [
            _refusal(
                "driver_module_unresolved",
                f"{module} resolves to {len(candidates)} regular files under {import_root}/",
            )
        ]
    path = candidates[0]
    root = harness_root_of(path, roots)
    if root is None:
        return None, [
            _refusal(
                "driver_module_outside_harness_roots",
                f"{path} is under no declared conformance harness root",
            )
        ]
    content = (repo_root / path).read_bytes()
    try:
        tree = ast.parse(content, filename=path)
    except SyntaxError as exc:
        return None, [_refusal("driver_factory_not_defined", f"{path}: {exc.msg}")]
    defined = {
        node.name
        for node in tree.body
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
    }
    if factory not in defined:
        return None, [
            _refusal(
                "driver_factory_not_defined",
                f"{path} defines no top-level function or class {factory}",
            )
        ]
    return {
        "driver": driver,
        "module_path": path,
        "harness_root": root,
        "import_root": import_root,
        "digest": digest_bytes(content),
    }, []


def _declared_surface(
    conformance: Mapping[str, Any], repository: Mapping[str, Any], repo_root: Path
) -> Mapping[str, Any] | None:
    """The harness surface document when it is v2, else None (v1 declares no data files)."""
    ref = conformance.get("harness_surface_ref")
    if not isinstance(ref, Mapping):
        return None
    try:
        source = resolve_declared_source(
            repository,
            repo_root,
            ref.get("ref"),
            expected_digest=ref.get("digest"),
            basis="raw_bytes",
        )
    except SemanticCompilerError:
        return None
    doc = yaml.safe_load(source.content)
    if isinstance(doc, Mapping) and doc.get("schema") == HARNESS_SURFACE_SCHEMA_V2:
        return doc
    return None


def _declared_data_file_bytes(
    repo_root: Path, path: Any, harness: PurePosixPath
) -> bytes:
    """Raw bytes of one declared data file, or a typed refusal; never a skipped entry."""
    problem = data_file_problem(path)
    if problem is not None:
        raise OutputPathForbidden(str(path), diagnostics={"detail": problem})
    posix = PurePosixPath(path)
    if posix == harness or harness in posix.parents:
        raise InvalidSpec(
            f"declared data file {path} lies inside the harness root {harness}",
            diagnostics={"field": "data_files", "path": path},
        )
    root = repo_root.resolve()
    candidate = root
    for part in posix.parts:
        candidate = candidate / part
        if candidate.is_symlink():
            raise InvalidSpec(
                f"declared data file {path} is reached through a symlink",
                diagnostics={"field": "data_files", "path": path},
            )
    if not candidate.is_file() or root not in candidate.resolve().parents:
        raise UnresolvedReference(
            f"declared data file {path} is not a regular file in the product repository",
            diagnostics={"field": "data_files", "path": path},
        )
    return candidate.read_bytes()


def declared_harness_data_files(
    topology: Mapping[str, Any],
    repository: Mapping[str, Any],
    repo_root: Path,
    harness_root: str,
) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    """The closure's ``driver_factory.data_files`` and the unknown that bounds them (G1-C).

    Entries are the admitted declared product files (``conformance.harness_surface_ref``),
    resolved through the RepositorySpec's authoritative ``source_surfaces`` on raw bytes
    (``product_file_resolution``: contained, no symlink on the path, digest verified). Each entry
    is ``{path, sha256}``: a product-relative path outside *harness_root* (files inside it are
    bound with the harness itself) and ``sha256:<hex>`` of the raw bytes. A declaration that does
    not resolve yields no entry; the rehearsal stage already reports it as a typed refusal.
    Entries are sorted by path and unique; none means the closure omits the field.

    No admitted declaration names any other file a harness reads, so one
    ``harness_data_files_undeclared`` unknown is always returned. It names only what was
    declared: the compiler never reads a driver's source to infer its inputs.
    """
    conformance = topology.get("conformance")
    conformance = conformance if isinstance(conformance, Mapping) else {}
    harness = PurePosixPath(harness_root)
    entries: dict[str, dict[str, str]] = {}
    for field in _DECLARED_DATA_FILE_FIELDS:
        ref = conformance.get(field)
        if not isinstance(ref, Mapping):
            continue
        try:
            source = resolve_declared_source(
                repository,
                repo_root,
                ref.get("ref"),
                expected_digest=ref.get("digest"),
                basis="raw_bytes",
            )
        except SemanticCompilerError:
            continue
        path = PurePosixPath(source.path)
        if path == harness or harness in path.parents:
            continue
        entries[path.as_posix()] = {
            "path": path.as_posix(),
            "sha256": digest_bytes(source.content),
        }
    surface_doc = _declared_surface(conformance, repository, repo_root)
    if surface_doc is not None:
        # l9.harness-surface/v2 (candidate, Quantum-L9/.github#306): the product declares the
        # files its harness reads. Exactly those are emitted, each bound by its raw bytes; nothing
        # is inferred, and the declaration closes the undeclared-files unknown.
        for data_file in declared_data_files(surface_doc):
            entries[str(data_file)] = {
                "path": str(data_file),
                "sha256": digest_bytes(
                    _declared_data_file_bytes(repo_root, data_file, harness)
                ),
            }
        return [entries[p] for p in sorted(entries)], []
    declared = sorted(entries)
    unknown = {
        "code": DATA_FILES_UNDECLARED,
        "field": "driver_factory.data_files",
        "declared": declared,
        "detail": (
            "no admitted product declaration names the files a conformance harness reads; "
            "data_files carries only the admitted declared files "
            f"({', '.join('conformance.' + f for f in _DECLARED_DATA_FILE_FIELDS)}), and any "
            "other file the driver reads is undeclared and is not laid out by the runner"
        ),
    }
    return [entries[p] for p in declared], [unknown]
