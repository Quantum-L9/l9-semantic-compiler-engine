"""Node distribution: the installable package metadata of a compiled Gate Node, from declared intent.

CANDIDATE PLUMBING (R5). A product declares its packaging intent in its RepositorySpec ``packaging``
block, including a ``node_distribution`` distinct from its library distribution (operator decision
D-DIST). Nothing here is inferred: every value is copied from a declared field, an absent required
field fails closed with that field's path, and an absent ``packaging`` block means the node declares
no distribution at all (it is built, but not installable).

Import coverage (coordinator ruling F-M2-1): every non-stdlib top-level module the node imports,
from the bound product source or the generated package, must be covered by a dependency the product
declares, in its base dependencies or in an extra the node distribution declares it carries
(``node_distribution.extras``; nothing is carried by default). Provision through another package's
dependencies does not count. A module is covered by a requirement whose normalized distribution
name equals the module name; no other import-name mapping is supported, so any other spelling is
refused, naming the module.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from ..engine.errors import LoweringUnavailable, UnresolvedReference
from .python_node import GATE_SDK_DISTRIBUTION, GATE_SDK_OWNER, TYPE_MARKER

NOT_DECLARED = "not_declared"
DECLARED = "declared"
PYPROJECT_FILE = "pyproject.toml"
# The only declared version source this compiler realizes: the product distribution version.
_VERSION_SOURCES = {"packaging.version": "version"}
_STDLIB = frozenset(sys.stdlib_module_names)
_REQUIREMENT_NAME = re.compile(r"^\s*([A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)")
# A direct-URL requirement's ref must be an immutable 40-hex commit, never a moving ref (branch or
# tag). This compiler never chooses an SDK channel or pins the commit itself: a moving ref is
# recorded with the owner that must pin it, and the rehearsal venv fails closed until it is pinned.
_COMMIT_REF = re.compile(r"@([0-9a-f]{40})\Z")


def _normalized(name: str) -> str:
    return re.sub(r"[-_.]+", "_", name).lower()


def requirement_module(requirement: Any) -> str:
    """The import name a requirement covers: its PEP 503-normalized name with ``-`` as ``_``."""
    match = (
        _REQUIREMENT_NAME.match(requirement) if isinstance(requirement, str) else None
    )
    if match is None:
        raise UnresolvedReference(
            "declared dependency is not a requirement string",
            diagnostics={"requirement": requirement},
        )
    return _normalized(match.group(1))


def _index(requirements: Iterable[Any]) -> dict[str, str]:
    return {requirement_module(r): r for r in requirements}


def dependency_identity(requirement: Any) -> dict[str, Any]:
    """The artifact identity one declared runtime dependency binds to, exact where determinable.

    An index requirement (``name`` plus optional specifier) is its own declared identity: the
    index resolves it and the rehearsal receipt attests the installed hashes. A direct-URL
    requirement (``name @ URL``) binds to its immutable 40-hex commit. A moving ref (branch or
    tag, e.g. ``@v1``) is recorded with no commit and the owner that must pin it — the Gate
    SDK's owner when the requirement is ``constellation-node-sdk``. Nothing here is guessed,
    re-channelled or pinned: the exact identity a moving ref hides is resolved by the named
    owner's policy, and the rehearsal venv fails closed until it is.
    """
    if not isinstance(requirement, str) or not requirement.strip():
        raise UnresolvedReference(
            "declared runtime dependency is not a requirement string",
            diagnostics={"requirement": requirement},
        )
    name = requirement_module(requirement)
    if " @ " not in requirement:
        return {
            "name": name,
            "requirement": requirement,
            "kind": "index",
            "commit": None,
            "owner": None,
        }
    commit = _COMMIT_REF.search(requirement)
    if commit is None:
        return {
            "name": name,
            "requirement": requirement,
            "kind": "direct",
            "commit": None,
            "owner": (
                GATE_SDK_OWNER
                if name == _normalized(GATE_SDK_DISTRIBUTION)
                else "product_owner"
            ),
        }
    return {
        "name": name,
        "requirement": requirement,
        "kind": "direct",
        "commit": commit.group(1),
        "owner": None,
    }


def import_coverage(
    modules: Iterable[str],
    *,
    runtime: Iterable[Any],
    extras: Mapping[str, Iterable[Any]],
) -> dict[str, dict[str, Any]]:
    """Per non-stdlib module, the declared dependency group(s) that cover it; refuses an uncovered one."""
    base = _index(runtime)
    by_extra = {name: _index(reqs) for name, reqs in extras.items()}
    coverage: dict[str, dict[str, Any]] = {}
    for module in sorted(set(modules)):
        if module in _STDLIB:
            continue
        key = _normalized(module)
        if key in base:
            coverage[module] = {"group": "base", "requirement": base[key]}
            continue
        covering = sorted(name for name, index in by_extra.items() if key in index)
        if not covering:
            raise UnresolvedReference(
                "imported module is not covered by a declared dependency",
                diagnostics={
                    "module": module,
                    "rule": "every_non_stdlib_import_is_a_declared_dependency_transitive_provision_does_not_count",
                },
            )
        coverage[module] = {
            "group": "extra",
            "extras": covering,
            "requirements": [by_extra[name][key] for name in covering],
        }
    return coverage


def package_layout(python_paths: Collection[str]) -> dict[str, Any]:
    """Explicit setuptools layout (F-M2-2): one source root and every package listed by name.

    Every Python file must sit inside a package (a directory with ``__init__.py``, recursively up to
    the root) under exactly one shared source root; anything else is not realized here.
    """
    # The type marker stands beside the modules it speaks for and is no module.
    paths = sorted({p for p in python_paths if not p.endswith(f"/{TYPE_MARKER}")})
    roots = {p.split("/", 1)[0] for p in paths if "/" in p}
    if not paths or len(roots) != 1 or any("/" not in p for p in paths):
        raise LoweringUnavailable(
            "node python files do not share exactly one source root",
            diagnostics={"roots": sorted(roots)},
        )
    (root,) = roots
    package_dirs = {p.rsplit("/", 1)[0] for p in paths if p.endswith("/__init__.py")}
    packages: set[str] = set()
    for path in paths:
        directory = path.rsplit("/", 1)[0]
        if directory == root:
            raise LoweringUnavailable(
                "a top-level module outside any package is not realized",
                diagnostics={"path": path},
            )
        parts = directory.split("/")[1:]
        for depth in range(1, len(parts) + 1):
            package_dir = "/".join([root, *parts[:depth]])
            if package_dir not in package_dirs:
                raise LoweringUnavailable(
                    "python file is not inside a package chain",
                    diagnostics={"path": path, "missing": f"{package_dir}/__init__.py"},
                )
        packages.add(".".join(parts))
    marked = sorted(
        ".".join(p.split("/")[1:-1])
        for p in set(python_paths)
        if p.endswith(f"/{TYPE_MARKER}")
    )
    return {
        "package_dir": {"": root},
        "packages": sorted(packages),
        **({"type_marked": marked} if marked else {}),
    }


def with_type_marker(document: Mapping[str, Any], *packages: str) -> dict[str, Any]:
    """The pyproject *document* with the type marker of each of *packages* as package data.

    setuptools installs the marker by itself only since 69; a product may declare an older one.
    """
    if not packages:
        return dict(document)
    tool = document["tool"]
    data = {package: [TYPE_MARKER] for package in packages}
    setuptools = {**tool["setuptools"], "package-data": data}
    return {**document, "tool": {**tool, "setuptools": setuptools}}


@dataclass(frozen=True)
class NodeDistribution:
    resolved: dict[str, Any]
    record: dict[str, Any]
    type_marked: tuple[str, ...] = ()

    def complete(self, document: Mapping[str, Any]) -> dict[str, Any]:
        """The lowered pyproject *document* with the package data the binding's fields have no place for."""
        return with_type_marker(document, *self.type_marked)


def _field(mapping: Mapping[str, Any], key: str, path: str) -> Any:
    value = mapping.get(key)
    if value is None:
        raise UnresolvedReference(
            "required packaging field is not declared", diagnostics={"field": path}
        )
    return value


def node_distribution(
    repository: Mapping[str, Any],
    *,
    layout: Mapping[str, Any],
    modules: Iterable[str],
) -> NodeDistribution | None:
    """The pyproject inputs and the manifest record of the node distribution, or ``None`` if undeclared."""
    packaging = repository.get("packaging")
    if packaging is None:
        return None
    if not isinstance(packaging, Mapping):
        raise UnresolvedReference(
            "RepositorySpec packaging is not a mapping",
            diagnostics={"field": "packaging"},
        )
    node = _field(packaging, "node_distribution", "packaging.node_distribution")
    if not isinstance(node, Mapping):
        raise UnresolvedReference(
            "node distribution is not a mapping",
            diagnostics={"field": "packaging.node_distribution"},
        )
    name = _field(node, "name", "packaging.node_distribution.name")
    library = packaging.get("distribution_name")
    if isinstance(name, str) and isinstance(library, str):
        if _normalized(name) == _normalized(library):
            raise UnresolvedReference(
                "node distribution name equals the product library distribution name",
                diagnostics={"field": "packaging.node_distribution.name"},
            )
    source = _field(
        node, "version_source", "packaging.node_distribution.version_source"
    )
    source_ref = source.get("ref") if isinstance(source, Mapping) else None
    if not isinstance(source_ref, str) or source_ref not in _VERSION_SOURCES:
        raise UnresolvedReference(
            "node version source is not a declared, realizable field reference",
            diagnostics={
                "field": "packaging.node_distribution.version_source.ref",
                "observed": source_ref,
                "supported": sorted(_VERSION_SOURCES),
            },
        )
    version = _field(
        packaging,
        _VERSION_SOURCES[source_ref],
        f"packaging.{_VERSION_SOURCES[source_ref]}",
    )
    build = _field(packaging, "build_system", "packaging.build_system")
    runtime = _field(
        packaging, "runtime_dependencies", "packaging.runtime_dependencies"
    )
    extras = packaging.get("optional_dependencies") or {}
    if not isinstance(build, Mapping) or not isinstance(extras, Mapping):
        raise UnresolvedReference(
            "packaging build system or optional dependencies are malformed",
            diagnostics={"field": "packaging"},
        )
    if not isinstance(runtime, list) or not all(
        isinstance(v, list) for v in extras.values()
    ):
        raise UnresolvedReference(
            "declared dependencies are not lists",
            diagnostics={"field": "packaging.runtime_dependencies"},
        )
    # The node carries exactly the extras the product declares for it (coordinator ruling): no
    # library extra (e.g. `dev`) is carried by default, and only carried extras cover imports.
    carried = _field(node, "extras", "packaging.node_distribution.extras")
    if (
        not isinstance(carried, list)
        or not all(isinstance(e, str) and e in extras for e in carried)
        or len(carried) != len(set(carried))
    ):
        raise UnresolvedReference(
            "node extras are not distinct names of declared optional dependency groups",
            diagnostics={
                "field": "packaging.node_distribution.extras",
                "observed": carried,
                "declared": sorted(extras),
            },
        )
    node_extras = {e: list(extras[e]) for e in sorted(carried)}
    identities = [dependency_identity(r) for r in runtime]
    extra_identities = {
        e: [dependency_identity(r) for r in reqs] for e, reqs in node_extras.items()
    }
    coverage = import_coverage(modules, runtime=runtime, extras=node_extras)
    resolved = {
        "package_identity": name,
        "version_declaration": version,
        "python_runtime_constraint": packaging.get("requires_python"),
        "dependency_intent": list(runtime),
        "build_system": {
            "requires": build.get("requires"),
            "build-backend": build.get("backend"),
        },
        "package_layout": {
            "package_dir": dict(layout["package_dir"]),
            "packages": list(layout["packages"]),
        },
    }
    if node_extras:
        resolved["optional_dependency_groups"] = node_extras
    record = {
        "status": DECLARED,
        "name": name,
        "name_status": node.get("status"),
        "version": version,
        "version_source": source_ref,
        "version_source_status": source.get("status"),
        "extras": sorted(carried),
        "packages": list(layout["packages"]),
        "import_coverage": coverage,
        "dependency_identities": identities,
    }
    if extra_identities:
        record["optional_dependency_identities"] = extra_identities
    return NodeDistribution(resolved, record, tuple(layout.get("type_marked") or ()))
