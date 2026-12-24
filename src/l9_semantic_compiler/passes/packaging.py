"""Packaging boundary for a compiled node: which product bytes the node package carries.

CANDIDATE PLUMBING. Two modes exist and neither is a default: the operator chooses. Under
``INCLUDE_VERIFIED_BOUND_SOURCE`` the product's bound source files are copied byte for byte from
their declared repository coordinates, each file's digest is recorded, and nothing is edited,
renamed or regenerated (``l9.binding/python-gate-node@1``: implementations are bound and
"verified not regenerated"). An included path that collides with a generated path is refused, so
a generated package never shadows the product package.
"""

from __future__ import annotations

import ast
import unicodedata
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


@dataclass(frozen=True)
class ImportClosure:
    files: tuple[str, ...]
    external_modules: tuple[str, ...]


@dataclass(frozen=True)
class PackageLayout:
    """The import namespace of an installable artifact, in place of the implementation roots.

    ``directories`` maps every declared package to its repository-relative directory, so a module
    outside them does not exist in the artifact. ``generated`` holds the content of the files the
    build itself emits; each stands for the source file at its path.
    """

    directories: Mapping[str, str]
    generated: Mapping[str, bytes]

    def file(self, base: Path, dotted: str) -> PurePosixPath | None:
        parent, _, stem = dotted.rpartition(".")
        candidates = [
            PurePosixPath(self.directories[package], name)
            for package, name in ((parent, f"{stem}.py"), (dotted, "__init__.py"))
            if package in self.directories
        ]
        found = [
            c
            for c in candidates
            if str(c) in self.generated or (base / Path(*c.parts)).is_file()
        ]
        if len(found) > 1:
            raise UnresolvedReference(
                "module resolves to more than one source file",
                diagnostics={"module": dotted, "files": [str(f) for f in found]},
            )
        return found[0] if found else None

    def module(self, path: PurePosixPath) -> str:
        owners = [
            package
            for package, directory in self.directories.items()
            if PurePosixPath(directory) == path.parent
        ]
        if len(owners) != 1 or not path.stem.isidentifier() or path.suffix != ".py":
            raise UnresolvedReference(
                "bound source is not a module of exactly one declared package",
                diagnostics={"path": str(path), "packages": owners},
            )
        return owners[0] if path.stem == "__init__" else f"{owners[0]}.{path.stem}"


def _module_file(
    base: Path, roots: Sequence[PurePosixPath], dotted: str
) -> PurePosixPath | None:
    """The single repository file a dotted module name resolves to under the roots, if any."""
    parts = dotted.split(".")
    found = []
    for root in roots:
        stem = PurePosixPath(*root.parts, *parts)
        for candidate in (stem.with_suffix(".py"), stem / "__init__.py"):
            if (base / Path(*candidate.parts)).is_file():
                found.append(candidate)
    if len(found) > 1:
        raise UnresolvedReference(
            "module resolves to more than one source file",
            diagnostics={"module": dotted, "files": [str(f) for f in found]},
        )
    return found[0] if found else None


def _module_name(
    path: PurePosixPath, roots: Sequence[PurePosixPath]
) -> tuple[PurePosixPath, str]:
    owners = [r for r in roots if r in path.parents]
    if len(owners) != 1:
        raise UnresolvedReference(
            "bound source is not under exactly one implementation root",
            diagnostics={"path": str(path), "roots": [str(r) for r in owners]},
        )
    (root,) = owners
    rel = path.relative_to(root)
    parts = list(rel.with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    # Python normalizes a module name in source to NFKC and would look for another file.
    if not parts or not all(
        p.isidentifier() and unicodedata.is_normalized("NFKC", p) for p in parts
    ):
        raise UnresolvedReference(
            "bound source path is not an importable module",
            diagnostics={"path": str(path)},
        )
    return root, ".".join(parts)


def _is_dynamic_import(
    call: ast.Call, importlib_aliases: set[str], import_module_aliases: set[str]
) -> bool:
    func = call.func
    if isinstance(func, ast.Name):
        return func.id == "__import__" or func.id in import_module_aliases
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        return func.value.id in importlib_aliases and func.attr in {
            "import_module",
            "__import__",
        }
    return False


def _imports(
    tree: ast.Module, module: str, is_package: bool, path: str
) -> list[tuple[str, tuple[str, ...]]]:
    """(absolute module, imported names) for every static import; dynamic imports are refused."""
    importlib_aliases: set[str] = set()
    import_module_aliases: set[str] = set()
    found: list[tuple[str, tuple[str, ...]]] = []
    package = module if is_package else module.rpartition(".")[0]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.append((alias.name, ()))
                if alias.name == "importlib":
                    importlib_aliases.add(alias.asname or "importlib")
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base_parts = package.split(".") if package else []
                if node.level - 1 >= len(base_parts):
                    raise UnresolvedReference(
                        "relative import escapes the implementation root",
                        diagnostics={
                            "path": path,
                            "level": node.level,
                            "module": node.module,
                        },
                    )
                anchor = base_parts[: len(base_parts) - (node.level - 1)]
                target = ".".join(anchor + ([node.module] if node.module else []))
            else:
                target = node.module or ""
            names = tuple(a.name for a in node.names if a.name != "*")
            found.append((target, names))
            if target == "importlib":
                import_module_aliases.update(
                    a.asname or a.name
                    for a in node.names
                    if a.name in {"import_module", "__import__"}
                )
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _is_dynamic_import(
            node, importlib_aliases, import_module_aliases
        ):
            arg = node.args[0] if node.args else None
            if not (isinstance(arg, ast.Constant) and isinstance(arg.value, str)) or (
                len(node.args) > 1 and not isinstance(node.func, ast.Name)
            ):
                raise UnresolvedReference(
                    "dynamic import cannot be resolved statically",
                    diagnostics={"path": path, "line": node.lineno},
                )
            # A relative literal, a package or level argument (positional or keyword, e.g.
            # import_module(".x", "pkg") or __import__("x", None, None, (), 1)) depends on the
            # caller's package at runtime: refused, never read as an absolute module name.
            if arg.value.startswith(".") or node.keywords or len(node.args) != 1:
                raise UnresolvedReference(
                    "dynamic import with a relative name or keyword arguments is refused",
                    diagnostics={"path": path, "line": node.lineno},
                )
            found.append((arg.value, ()))
    return found


def bound_import_closure(
    repo_root: Path,
    coordinates: Iterable[str],
    *,
    implementation_roots: Sequence[Any],
    excluded_roots: Sequence[tuple[str, ...]] = (),
    harness_seeds: Iterable[str] = (),
    layout: PackageLayout | None = None,
) -> ImportClosure:
    """The bound files plus every product module statically importable from them (operator D-CLOSURE).

    Imports are followed transitively through the AST, including the ``__init__.py`` of every
    package on the path of an included module (importing a module executes them). Only modules
    resolving to files under the declared implementation roots are product source; every other
    top-level module is an external dependency and is reported, never included. A dynamic import
    with a non-literal name, a relative import escaping the root, or a product-namespace module
    with no source file is refused. A module resolving under an ``excluded_roots`` path (a declared
    conformance harness root) is refused, naming the module that imports it.

    ``harness_seeds`` are harness-root source files (the declared conformance driver) whose product
    imports the node must carry: the harness runs against the node, so every product module it reaches
    is part of the closure. Harness files are traversed but never included, may import each other,
    and contribute no external modules (harness-only dependencies are not node dependencies). A
    harness seed not under a declared harness root, or a product module the harness imports that has
    no source file, is refused -- never silently omitted.

    With a *layout*, modules resolve in the declared packages of an installable artifact instead of
    under *implementation_roots*. A generated file is followed like source and is part of the
    returned files at its own path; a parent that is not a declared package has no ``__init__``.
    """
    roots = []
    for root in implementation_roots:
        if not isinstance(root, str) or not root.strip("/"):
            raise UnresolvedReference(
                "implementation root is not a relative path", diagnostics={"root": root}
            )
        roots.append(_relative(root.rstrip("/")))
    base = repo_root.resolve()
    product_tops = (
        {package.partition(".")[0] for package in layout.directories}
        if layout is not None
        else {
            p.name if p.is_dir() else p.stem
            for r in roots
            if (base / Path(*r.parts)).is_dir()
            for p in (base / Path(*r.parts)).iterdir()
            if (p.is_dir() and (p / "__init__.py").is_file()) or p.suffix == ".py"
        }
    )
    generated = layout.generated if layout is not None else {}
    files: set[PurePosixPath] = set()
    harness_files: set[PurePosixPath] = set()
    external: set[str] = set()
    pending: list[PurePosixPath] = []

    def file_of(dotted: str) -> PurePosixPath | None:
        if layout is not None:
            return layout.file(base, dotted)
        return _module_file(base, roots, dotted)

    def name_of(path: PurePosixPath) -> str:
        if layout is not None:
            return layout.module(path)
        return _module_name(path, roots)[1]

    def in_harness(path: PurePosixPath) -> bool:
        return any(path.parts[: len(r)] == r for r in excluded_roots)

    def admit(
        path: PurePosixPath, dotted: str, importer: str, from_harness: bool
    ) -> None:
        if in_harness(path):
            if not from_harness:
                raise UnresolvedReference(
                    "import closure enters a conformance harness root",
                    diagnostics={
                        "module": dotted,
                        "path": str(path),
                        "importer": importer,
                    },
                )
            if path not in harness_files:
                harness_files.add(path)
                pending.append(path)
        elif path not in files:
            files.add(path)
            pending.append(path)

    def add_module(
        dotted: str, *, required: bool, importer: str, from_harness: bool = False
    ) -> bool:
        resolved = file_of(dotted)
        if resolved is None:
            if required:
                raise UnresolvedReference(
                    "product module has no source file",
                    diagnostics={"module": dotted, "importer": importer},
                )
            return False
        admit(resolved, dotted, importer, from_harness)
        parts = dotted.split(".")
        for i in range(1, len(parts)):
            if layout is not None and ".".join(parts[:i]) not in layout.directories:
                continue
            parent = file_of(".".join(parts[:i]))
            if parent is None or parent.name != "__init__.py":
                raise UnresolvedReference(
                    "package on the import path has no __init__.py",
                    diagnostics={"module": ".".join(parts[:i])},
                )
            admit(parent, ".".join(parts[:i]), importer, from_harness)
        return True

    for coordinate in coordinates:
        path = _relative(str(coordinate).partition("::")[0])
        if not (base / Path(*path.parts)).is_file():
            raise UnresolvedReference(
                "bound source is not a file", diagnostics={"path": str(path)}
            )
        add_module(
            name_of(path), required=True, importer=f"<bound coordinate {coordinate}>"
        )
    for seed in harness_seeds:
        path = _relative(str(seed).partition("::")[0])
        if not in_harness(path):
            raise UnresolvedReference(
                "conformance driver seed is not under a declared conformance harness root",
                diagnostics={"path": str(path)},
            )
        if not (base / Path(*path.parts)).is_file():
            raise UnresolvedReference(
                "conformance driver seed is not a file", diagnostics={"path": str(path)}
            )
        add_module(
            name_of(path),
            required=True,
            importer=f"<conformance driver {seed}>",
            from_harness=True,
        )
    while pending:
        current = pending.pop()
        absolute = base / Path(*current.parts)
        if absolute.is_symlink() and str(current) not in generated:
            raise UnresolvedReference(
                "bound source is reached through a symlink",
                diagnostics={"path": str(current)},
            )
        module = name_of(current)
        from_harness = current in harness_files
        try:
            content = generated.get(str(current))
            tree = ast.parse(
                absolute.read_bytes() if content is None else content,
                filename=str(current),
            )
        except SyntaxError as exc:
            raise UnresolvedReference(
                "bound source does not parse", diagnostics={"path": str(current)}
            ) from exc
        for target, names in _imports(
            tree, module, current.name == "__init__.py", str(current)
        ):
            top = target.partition(".")[0]
            if top not in product_tops:
                if top and not from_harness:
                    external.add(top)
                continue
            add_module(
                target, required=True, importer=module, from_harness=from_harness
            )
            for name in names:
                add_module(
                    f"{target}.{name}",
                    required=False,
                    importer=module,
                    from_harness=from_harness,
                )
    return ImportClosure(
        tuple(sorted(p.as_posix() for p in files)), tuple(sorted(external))
    )
