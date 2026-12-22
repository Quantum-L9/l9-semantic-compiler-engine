"""Python distribution plan for a product whose kind law requires an installable artifact (RG-03).

scu-2026-12 W2-RG03. The node path realizes its distribution through ``python-gate-node@1``
(``product/compiler.py`` ``_node_distribution_plan``). Products of a kind whose admitted law
requires ``installable_artifact`` had none. This pass gives them one through the EXISTING admitted
``l9.binding/repository-operations-pyproject@1`` and the EXISTING ``lower_pyproject``: nothing here
adds a binding, a field mapping or a default.

Product-kind neutral: the plan is selected by the governing kind entry's ``requires`` (kind law),
never by a product, kind or archetype name. Every binding field is read only from the RepositorySpec
``/packaging`` block, at the pointer recorded in the plan:

==========================  ==========================================================
binding field               declared source
==========================  ==========================================================
package_identity            ``/packaging/distribution_name``
version_declaration         ``/packaging/version``
python_runtime_constraint   ``/packaging/requires_python``
dependency_intent           ``/packaging/runtime_dependencies``
optional_dependency_groups  ``/packaging/optional_dependencies`` (optional)
build_system                ``/packaging/build_system`` ``{backend, requires}``
package_layout              ``/packaging/build_system`` ``{package_dir, packages}``, every package
                            at or under ``/packaging/import_package``
==========================  ==========================================================

``description`` and ``cli_entrypoints`` have no declared source in ``/packaging`` and are recorded
as ``not_declared`` (both are optional in the binding).

The Python ecosystem (binding rule ``applies_only_when_python_ecosystem_is_resolved``,
``binding_catalog.yaml:122`` at ``95015fcb``) is never resolved by this pass. No admitted law says
how it resolves; the Foundation owns that (candidate ``Quantum-L9/.github#316``), CTO ruling E-135.
The plan lowers only when an admitted, or explicitly opted-in pending-admission, binding has already
resolved it and the caller passes that resolution (``ecosystem_resolution``). Otherwise the plan is
``unresolved`` with reason ``python_ecosystem_unresolved`` and that owner: not refused, not
defaulted. The declared ``/packaging/requires_python`` is carried as data (``python_runtime_constraint``)
and decides nothing about the ecosystem. The node path is unaffected: ``python-gate-node@1`` resolves
the ecosystem there.

A resolution is supplied by a binding whose own declared ``selection`` resolves its
``python_ecosystem`` predicate over the product manifest: ``declared_selection.ecosystem_resolution``
builds it from that outcome, and ``passes/python_dependency.py`` passes it here when it lowers a
dependency package. Nothing else resolves the ecosystem.

Fail closed, never default: an absent required field is ``not_declared``; a declared ``unknown`` is
``declared_unknown``; a malformed value is ``malformed``. Each yields an ``unresolved`` plan that
names the exact field, and no pyproject is rendered. ``package_layout`` needs an explicit package
list (the binding's explicit-layout rule, F-M2-2): ``import_package`` alone does not enumerate its
subpackages, so it is never widened into a layout.

Every artifact of the plan is classified as one of ``generated``, ``bound``, ``residual`` or
``unresolved``.

No digest basis is claimed for a generated artifact. The digest basis of generated repository files
and build outputs (Stage 15 ``target_artifacts``) is a typed UNKNOWN owned by the semantic authority
(master ruling U-07), so each generated artifact records ``digest_basis`` as unresolved on U-07.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..engine.errors import SemanticCompilerError
from .repository_operations import PYPROJECT_BINDING, lower_pyproject

PLAN_SCHEMA = "l9.semantic-compiler.python-distribution-plan/v1"
KIND_REQUIREMENT = "installable_artifact"
PYPROJECT_PATH = "pyproject.toml"
RESOLVED = "resolved"
UNRESOLVED = "unresolved"
NOT_DECLARED = "not_declared"
DECLARED_UNKNOWN = "declared_unknown"
MALFORMED = "malformed"
ARTIFACT_CLASSES = ("generated", "bound", "residual", "unresolved")
# Master ruling U-07: the target-artifact digest basis is an UNKNOWN owned by the semantic authority.
TARGET_DIGEST_BASIS_UNKNOWN = "U-07"

# CTO ruling E-135: the ecosystem is resolved only by an admitted, or explicitly opted-in
# pending-admission, binding; its resolution law is owned by the Foundation.
ECOSYSTEM_UNRESOLVED = "python_ecosystem_unresolved"
ECOSYSTEM_OWNER = {
    "repository": "Quantum-L9/.github",
    "candidate": "Quantum-L9/.github#316",
}
ECOSYSTEM_ADMISSION_STATES = ("admitted", "pending_admission")

# Binding fields the plan never resolves from /packaging (optional in the binding).
_UNSOURCED_OPTIONAL = ("description", "cli_entrypoints")


def applies(governing_kind_entry: Mapping[str, Any] | None) -> bool:
    """True when the governing kind law requires an installable artifact."""
    if not isinstance(governing_kind_entry, Mapping):
        return False
    return KIND_REQUIREMENT in (governing_kind_entry.get("requires") or [])


def _unknown(value: Any) -> bool:
    return isinstance(value, str) and value.strip().lower() == "unknown"


def _resolution(value: Any, pointer: str, *, valid: bool) -> dict[str, Any]:
    if value is None:
        return {"status": NOT_DECLARED, "source": pointer}
    if _unknown(value):
        return {"status": DECLARED_UNKNOWN, "source": pointer}
    if not valid:
        return {"status": MALFORMED, "source": pointer}
    return {"status": RESOLVED, "source": pointer, "value": value}


def _string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _string_list(value: Any) -> bool:
    return isinstance(value, list) and all(_string(v) for v in value)


def _build_system(build: Any) -> dict[str, Any]:
    pointer = "/packaging/build_system"
    if build is None or _unknown(build):
        return _resolution(build, pointer, valid=False)
    if not isinstance(build, Mapping):
        return {"status": MALFORMED, "source": pointer}
    # Declared YAML values: typed Any, validated below before use.
    backend: Any = build.get("backend")
    requires: Any = build.get("requires")
    for key, value, valid in (
        ("backend", backend, _string(backend)),
        ("requires", requires, _string_list(requires)),
    ):
        part = _resolution(value, f"{pointer}/{key}", valid=valid)
        if part["status"] != RESOLVED:
            return part
    return {
        "status": RESOLVED,
        "source": pointer,
        "value": {"requires": list(requires), "build-backend": backend},
    }


def _package_layout(build: Any, import_package: Any) -> dict[str, Any]:
    root = _resolution(
        import_package, "/packaging/import_package", valid=_string(import_package)
    )
    if root["status"] != RESOLVED:
        return root
    if not isinstance(build, Mapping):
        # The layout lives in the build system block; its own status is reported there.
        return _resolution(build, "/packaging/build_system", valid=False)
    package_dir: Any = build.get("package_dir")
    packages: Any = build.get("packages")
    part = _resolution(
        package_dir,
        "/packaging/build_system/package_dir",
        valid=isinstance(package_dir, Mapping)
        and bool(package_dir)
        and all(_string(v) for v in package_dir.values()),
    )
    if part["status"] != RESOLVED:
        return part
    part = _resolution(
        packages,
        "/packaging/build_system/packages",
        valid=_string_list(packages)
        and import_package in packages
        and all(
            p == import_package or p.startswith(import_package + ".") for p in packages
        ),
    )
    if part["status"] != RESOLVED:
        return part
    return {
        "status": RESOLVED,
        "source": "/packaging/build_system",
        "value": {
            "package_dir": {str(k): package_dir[k] for k in sorted(package_dir)},
            "packages": sorted(packages),
        },
    }


def resolve_fields(packaging: Any) -> dict[str, dict[str, Any]]:
    """Per binding field, its declared source and status (never a default)."""
    if packaging is None or not isinstance(packaging, Mapping):
        status = NOT_DECLARED if packaging is None else MALFORMED
        return {"packaging": {"status": status, "source": "/packaging"}}
    get = packaging.get
    fields: dict[str, dict[str, Any]] = {
        "package_identity": _resolution(
            get("distribution_name"),
            "/packaging/distribution_name",
            valid=_string(get("distribution_name")),
        ),
        "version_declaration": _resolution(
            get("version"), "/packaging/version", valid=_string(get("version"))
        ),
        "python_runtime_constraint": _resolution(
            get("requires_python"),
            "/packaging/requires_python",
            valid=_string(get("requires_python")),
        ),
        "dependency_intent": _resolution(
            get("runtime_dependencies"),
            "/packaging/runtime_dependencies",
            valid=_string_list(get("runtime_dependencies")),
        ),
        "build_system": _build_system(get("build_system")),
        "package_layout": _package_layout(get("build_system"), get("import_package")),
    }
    groups = get("optional_dependencies")
    if groups is not None:
        fields["optional_dependency_groups"] = _resolution(
            groups,
            "/packaging/optional_dependencies",
            valid=isinstance(groups, Mapping)
            and all(_string_list(v) for v in groups.values()),
        )
    for name in _UNSOURCED_OPTIONAL:
        fields[name] = {"status": NOT_DECLARED, "source": None}
    return fields


def _ecosystem(resolution: Any) -> dict[str, Any]:
    """The ecosystem record: resolved only from a binding resolution the caller supplies."""
    if resolution is None:
        return {
            "status": UNRESOLVED,
            "reason": ECOSYSTEM_UNRESOLVED,
            "owner": dict(ECOSYSTEM_OWNER),
            "detail": "no admitted or opted-in pending-admission binding resolved the Python ecosystem",
        }
    if (
        not isinstance(resolution, Mapping)
        or not _string(resolution.get("binding"))
        or resolution.get("ecosystem") != "python"
        or resolution.get("admission") not in ECOSYSTEM_ADMISSION_STATES
    ):
        return {
            "status": UNRESOLVED,
            "reason": ECOSYSTEM_UNRESOLVED,
            "owner": dict(ECOSYSTEM_OWNER),
            "detail": "the supplied ecosystem resolution is malformed",
        }
    return {
        "status": RESOLVED,
        "ecosystem": "python",
        "binding": resolution["binding"],
        "admission": resolution["admission"],
    }


def _required(binding: Mapping[str, Any]) -> list[str]:
    # The binding's required fields, as lower_pyproject enforces them; the optional ones are the
    # rest of its maps.
    optional = {"description", "optional_dependency_groups", "cli_entrypoints"}
    return [k for k in (binding.get("maps") or {}) if k not in optional]


def distribution_plan(
    *,
    repository: Mapping[str, Any],
    binding_catalog: Mapping[str, Any] | None,
    ecosystem_resolution: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The deterministic Python distribution plan, resolved or unresolved with the exact fields."""
    plan: dict[str, Any] = {
        "schema": PLAN_SCHEMA,
        "binding": PYPROJECT_BINDING,
        "applies_because": {"kind_requires": KIND_REQUIREMENT},
    }
    bindings = [
        b
        for b in ((binding_catalog or {}).get("bindings") or [])
        if isinstance(b, Mapping) and b.get("id") == PYPROJECT_BINDING
    ]
    if len(bindings) != 1:
        return {
            **plan,
            "status": UNRESOLVED,
            "unresolved": [
                {
                    "field": PYPROJECT_BINDING,
                    "reason": "admitted_binding_not_exactly_once_in_pinned_catalog",
                }
            ],
            "artifacts": [{"path": PYPROJECT_PATH, "classification": "unresolved"}],
        }
    (binding,) = bindings
    fields = resolve_fields(repository.get("packaging"))
    plan["fields"] = fields
    ecosystem = _ecosystem(ecosystem_resolution)
    plan["ecosystem"] = ecosystem
    required = ["packaging"] if "packaging" in fields else _required(binding)
    unresolved = (
        []
        if ecosystem["status"] == RESOLVED
        else [
            {
                "binding_field": None,
                "field": "ecosystem",
                "reason": ECOSYSTEM_UNRESOLVED,
                "owner": dict(ECOSYSTEM_OWNER),
            }
        ]
    )
    unresolved += [
        {
            "binding_field": name,
            "field": fields[name]["source"],
            "reason": fields[name]["status"],
        }
        for name in required
        if fields[name]["status"] != RESOLVED
    ]
    unresolved += [
        {"binding_field": name, "field": record["source"], "reason": record["status"]}
        for name, record in fields.items()
        if name == "optional_dependency_groups" and record["status"] != RESOLVED
    ]
    if unresolved:
        return {
            **plan,
            "status": UNRESOLVED,
            "unresolved": unresolved,
            "artifacts": [{"path": PYPROJECT_PATH, "classification": "unresolved"}],
        }
    resolved = {
        name: record["value"]
        for name, record in fields.items()
        if record["status"] == RESOLVED
    }
    try:
        # Reached only when a supplied binding resolution resolved the ecosystem (E-135).
        document = lower_pyproject(binding, resolved, ecosystem=ecosystem["ecosystem"])
    except SemanticCompilerError as error:
        return {
            **plan,
            "status": UNRESOLVED,
            "unresolved": [
                {
                    "binding_field": None,
                    "field": "/packaging",
                    "reason": "binding_lowering_refused",
                    "refusal": type(error).__name__,
                    "message": str(error),
                    "diagnostics": dict(getattr(error, "diagnostics", None) or {}),
                }
            ],
            "artifacts": [{"path": PYPROJECT_PATH, "classification": "unresolved"}],
        }
    return {
        **plan,
        "status": RESOLVED,
        "pyproject": {"path": PYPROJECT_PATH, "document": document},
        "artifacts": [
            {
                "path": PYPROJECT_PATH,
                "classification": "generated",
                "binding": PYPROJECT_BINDING,
                "digest_basis": {
                    "status": UNRESOLVED,
                    "unknown": TARGET_DIGEST_BASIS_UNKNOWN,
                },
            }
        ],
    }
