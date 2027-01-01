"""Compilation Stage 15 (target_artifacts) for a consumer-composed Python dependency package.

Lowers one validated, realizable ``l9.implementation-ir/v2`` into the installable Python package
surface a dependency target binding determines, and renders it deterministically. The binding fixes
what is generated; this module only executes it:

* ``installable_artifact`` -> ``pyproject.toml``, only through the existing distribution plan
  (``passes/distribution_plan.py``) and ``l9.binding/repository-operations-pyproject@1``, and only
  when the binding's own declared selection resolved the Python ecosystem;
* ``public_programmatic_surface`` -> the declared import package's ``__init__`` module, whose
  public names declare exactly the ImplementationIR ``interfaces.public_programmatic_surfaces``,
  entry for entry and in order;
* ``inbound_port_implementation``, ``outbound_port``, ``adapter_requirement`` -> bound references:
  each ``implementation_ref`` is verified against the product source and against the declared
  package layout, then recorded. It is never regenerated, imported or executed here.

Binding-neutral and product-neutral: a binding is recognized by what it declares (its target
technology, its maps and its consumer-lifecycle rule), never by an id, and nothing here names a
product, a kind or an archetype.

Nothing here writes product behavior, and nothing is emitted for a composition root, a process
entrypoint, a transport, a registration or a service: the consumer owns the process lifecycle.
What the semantics do not determine is left as a bounded residual seam and recorded:

* product source at the exact bound coordinates (``residual`` kind ``bound_implementation``);
* every other product module those files import, transitively (``residual`` kind
  ``imported_module``), by the import closure ``node-build`` packages with; an import that no
  declared package supplies is refused;
* the ``__init__`` module of every declared package other than the generated import package
  (``residual`` kind ``package_initializer``): the layout promises those packages exist, and their
  content is product-owned;
* which implementation realizes a public surface. ``l9.schema/implementation-ir@2`` carries no
  surface-to-implementation field (its ``witness.item_shape``), so no callable is exported, none is
  inferred from a shared contract ref, and each surface is recorded as an unresolved realization
  owned by the semantic authority.

Refusals are typed compiler errors and leave nothing emitted. Generated source is built as a
structured payload and rendered through ``ast`` by the node emitter's layout, so no semantic string
is ever interpolated into code.
"""

from __future__ import annotations

import ast
import re
import unicodedata
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from ..engine.canonical import digest, digest_bytes
from ..engine.errors import (
    AmbiguousSemantics,
    LoweringUnavailable,
    RenderFailed,
    UnresolvedReference,
    UnsatisfiedPrecondition,
)
from ..engine.models import ArtifactSpec, TargetIR
from .declared_selection import SELECTED, ecosystem_resolution
from .distribution_plan import (
    PYPROJECT_PATH,
    RESOLVED,
    TARGET_DIGEST_BASIS_UNKNOWN,
    UNRESOLVED,
    distribution_plan,
)
from .implementation import (
    BEHAVIOR_CONTRACT_REF,
    COMPOSITION_ROOT_MAP,
    CONSUMER_LIFECYCLE_RULE,
    CONSUMER_OWNED,
    GENERATED_BEHAVIOR_MAP,
    IMPLEMENTATION_IR_V2_SCHEMA,
    IMPLEMENTATION_IR_V3_SCHEMA,
    IMPLEMENTATION_IR_V4_SCHEMA,
    PUBLIC_PROGRAMMATIC_SURFACES,
    PUBLIC_SURFACE_KEYS,
    binding_consumes_ir_v3,
    realization_blockers,
    verify_source_coordinate,
)
from .node_distribution import with_type_marker
from .packaging import PackageLayout, bound_import_closure
from .python_behavior import (
    PYTHON_BEHAVIOR_BINDING,
    PYTHON_BEHAVIOR_TARGET,
    adapter_problem,
    lower_surface_behaviors,
    render_python_behavior,
)
from .python_node import (
    TYPE_MARKER,
    _assign,
    _docstring,
    _emit_module,
    _is_identifier,
    misread_names,
    require_behavior_target,
    split_coordinate,
)
from .repository_operations import PYPROJECT_BINDING, render_pyproject

EMISSION_SCHEMA = "l9.semantic-compiler.python-dependency-package/v1"
# The TargetIR target of a generated module of this package (render dispatch key).
PYTHON_DEPENDENCY_TARGET = "python-dependency"
TOML_TARGET = "toml"
TARGET_IR_SCHEMA = "l9.target-ir/v1"
TARGET_TECHNOLOGY = "python"
SURFACE_MAP = "public_programmatic_surface"
INSTALLABLE_MAP = "installable_artifact"
# ImplementationIR port direction (or adapter) -> the binding map that determines its realization.
PORT_MAPS: Mapping[str, str] = {
    "inbound": "inbound_port_implementation",
    "outbound": "outbound_port",
}
ADAPTER_MAP = "adapter_requirement"
# Binding rules under which a built package is never reported realized by this stage.
REALIZATION_RULES = (
    "selection_is_not_realization_and_no_operational_realization_is_claimed_before_independent_conformance",
    "final_conformance_is_required_before_generated_artifacts_count_as_realized",
)
# l9.schema/implementation-ir@2 witness.item_shape: a surface entry carries no implementation_ref
# and no surface-to-port cross-reference, so which implementation realizes it is not semantics.
SURFACE_IMPLEMENTATION_UNADMITTED = "public_surface_implementation_link_unadmitted"
SEMANTIC_AUTHORITY = "Quantum-L9/.github"
GENERATED = "generated"
# Where a package carries the behavior documents its manifest attests.
BEHAVIOR_CONTRACT_DIRECTORY = "evidence/behavior-contracts"
YAML_TARGET = "yaml"
RESIDUAL_BOUND = "bound_implementation"
RESIDUAL_INITIALIZER = "package_initializer"
RESIDUAL_IMPORTED = "imported_module"
_INIT = "__init__"
_SURFACES_NAME = "PUBLIC_PROGRAMMATIC_SURFACES"
_SURFACE_FIELDS_NAME = "PUBLIC_PROGRAMMATIC_SURFACE_FIELDS"
# Only in a package with generated behavior (docs/adr/0020).
_BEHAVIOR_NAME = "GENERATED_BEHAVIOR"
_BEHAVIOR_PORTS_NAME = "BEHAVIOR_PORTS"
SURFACE_ID_RULE = "every_generable_public_programmatic_surface_is_exported_as_one_generated_callable_named_by_its_id_and_an_id_that_is_not_a_python_identifier_or_is_a_python_keyword_or_differs_from_its_nfkc_form_is_refused"
ONE_NFKC_FORM_RULE = "two_public_programmatic_surface_ids_with_one_nfkc_form_are_refused_when_either_surface_is_generable"
# The oldest interpreter every construct of a generated behavior module runs on.
_BEHAVIOR_MINIMUM_MINOR = 10
_AT_LEAST = re.compile(r"\s*(?:>=|~=|==)\s*3\.(\d+)(?:\.(?:\d+|\*))*\s*")


@dataclass(frozen=True)
class DependencyPackage:
    """One emitted dependency package: its lowered payload, its artifacts and its record."""

    payload: Mapping[str, Any]
    artifacts: tuple[ArtifactSpec, ...]
    record: Mapping[str, Any]


# ─────────────────────────────────────────────────────────────────────────────
# Binding and ImplementationIR admission (nothing is defaulted)
# ─────────────────────────────────────────────────────────────────────────────


def applies(binding: Mapping[str, Any] | None) -> bool:
    """True when *binding* declares the consumer-composed Python dependency-package lowering."""
    if not isinstance(binding, Mapping):
        return False
    target = binding.get("target") or {}
    maps = binding.get("maps") or {}
    return (
        isinstance(target, Mapping)
        and isinstance(maps, Mapping)
        and target.get("technology") == TARGET_TECHNOLOGY
        and target.get("transport_technology") is None
        and bool(maps.get(SURFACE_MAP))
        and maps.get(INSTALLABLE_MAP) == PYPROJECT_BINDING
        and COMPOSITION_ROOT_MAP not in maps
        and CONSUMER_LIFECYCLE_RULE in (binding.get("rules") or ())
    )


@dataclass(frozen=True)
class PackageHost:
    """What a target binding other than a dependency package puts around the same generated behavior.

    Everything else of the emission is shared: distribution, bound references, behavior modules, carried
    documents and the record. ``python_http_service`` is the one host.
    """

    admit: Callable[[Mapping[str, Any], Mapping[str, Any]], None]
    # (binding, admission) -> the ecosystem resolution of a binding that declares no ``selection``.
    ecosystem: Callable[[Mapping[str, Any], str], Mapping[str, Any]]
    # The payload of the shared lowering, completed.
    complete: Callable[[dict[str, Any]], dict[str, Any]]
    # The modules it adds to the import package, by name.
    module_names: tuple[str, ...]
    # (path, target name, target payload, bytes) of every module that is not a behavior.
    modules: Callable[[Mapping[str, Any]], list[tuple[str, str, Any, bytes]]]


def _admit(ir: Mapping[str, Any], binding: Mapping[str, Any]) -> None:
    if not applies(binding):
        raise LoweringUnavailable(
            "no Python dependency-package lowering exists for this binding",
            diagnostics={
                "binding": binding.get("id") if isinstance(binding, Mapping) else None,
                "requires": {
                    "target.technology": TARGET_TECHNOLOGY,
                    "target.transport_technology": None,
                    f"maps.{SURFACE_MAP}": "declared",
                    f"maps.{INSTALLABLE_MAP}": PYPROJECT_BINDING,
                    f"maps.{COMPOSITION_ROOT_MAP}": "absent",
                    "rules": CONSUMER_LIFECYCLE_RULE,
                },
            },
        )
    # The ImplementationIR this binding's own rules declare: v2 unless they name v3.
    consumed = (
        IMPLEMENTATION_IR_V3_SCHEMA
        if binding_consumes_ir_v3(binding)
        else IMPLEMENTATION_IR_V2_SCHEMA
    )
    if ir.get("schema") != consumed:
        raise UnsatisfiedPrecondition(
            f"a dependency package is lowered only from {consumed}",
            diagnostics={"schema": ir.get("schema")},
        )
    target = ir.get("target") or {}
    subject = ir.get("subject") or {}
    kind = (binding.get("applies_to") or {}).get("product_kind")
    if (
        target.get("binding_ref") != binding.get("id")
        or target.get("technology") != TARGET_TECHNOLOGY
        or target.get("transport_technology") is not None
        or kind is None
        or subject.get("product_kind") != kind
    ):
        raise UnsatisfiedPrecondition(
            "ImplementationIR was not lowered for this binding and product kind",
            diagnostics={
                "binding": binding.get("id"),
                "binding_product_kind": kind,
                "ir_target": dict(target),
                "ir_product_kind": subject.get("product_kind"),
            },
        )
    root = (ir.get("composition") or {}).get("root") or {}
    if root.get("disposition") != CONSUMER_OWNED:
        raise UnsatisfiedPrecondition(
            "composition root is not consumer-owned; this lowering emits no composition root",
            diagnostics={"root": dict(root)},
        )
    blockers = realization_blockers(ir)
    if blockers:
        raise UnsatisfiedPrecondition(
            "ImplementationIR records unresolved required obligations; nothing is realized",
            diagnostics={"blockers": [b.get("obligation_ref") for b in blockers]},
        )
    contracts = (ir.get("provenance") or {}).get("behavior_contracts") or []
    if (binding.get("maps") or {}).get(GENERATED_BEHAVIOR_MAP):
        require_behavior_target(binding)
    elif contracts:
        # The binding maps no behavior construct.
        raise LoweringUnavailable(
            "no dependency-package lowering exists for a behavior contract",
            diagnostics={"behavior_contracts": [c.get("ref") for c in contracts]},
        )


def _surfaces(ir: Mapping[str, Any]) -> list[dict[str, str]]:
    """The IR's public programmatic surfaces, exactly; refused unless declared and well formed."""
    # l9.implementation-ir/v3 and v4 admit a behavior_contract_ref in an entry.
    admitted = [set(PUBLIC_SURFACE_KEYS)]
    if ir.get("schema") in (IMPLEMENTATION_IR_V3_SCHEMA, IMPLEMENTATION_IR_V4_SCHEMA):
        admitted.append({*PUBLIC_SURFACE_KEYS, BEHAVIOR_CONTRACT_REF})
    declared = (ir.get("interfaces") or {}).get(PUBLIC_PROGRAMMATIC_SURFACES)
    if not isinstance(declared, list) or not declared:
        raise UnsatisfiedPrecondition(
            "ImplementationIR declares no public programmatic surface; the package public API "
            "surface has nothing to be lowered from",
            diagnostics={"field": f"interfaces.{PUBLIC_PROGRAMMATIC_SURFACES}"},
        )
    surfaces: list[dict[str, str]] = []
    for index, entry in enumerate(declared):
        if (
            not isinstance(entry, Mapping)
            or set(entry) not in admitted
            or not all(isinstance(entry[k], str) and entry[k] for k in entry)
        ):
            raise UnresolvedReference(
                "a public programmatic surface entry is not the admitted item shape",
                diagnostics={"index": index, "keys": list(PUBLIC_SURFACE_KEYS)},
            )
        surfaces.append(
            {
                key: entry[key]
                for key in (*PUBLIC_SURFACE_KEYS, BEHAVIOR_CONTRACT_REF)
                if key in entry
            }
        )
    ids = [s["id"] for s in surfaces]
    if len(ids) != len(set(ids)):
        raise AmbiguousSemantics(
            "public programmatic surface ids are not unique",
            diagnostics={"ids": ids},
        )
    return surfaces


# ─────────────────────────────────────────────────────────────────────────────
# Installable artifact: the existing distribution plan, never a second pyproject path
# ─────────────────────────────────────────────────────────────────────────────


def _distribution(
    binding: Mapping[str, Any],
    *,
    binding_catalog: Mapping[str, Any] | None,
    repository: Mapping[str, Any],
    selection: Mapping[str, Any] | None,
    admission: str,
    host: PackageHost | None = None,
) -> dict[str, Any]:
    if host is None and (
        not isinstance(selection, Mapping)
        or selection.get("result") != SELECTED
        or selection.get("binding") != binding.get("id")
    ):
        raise UnsatisfiedPrecondition(
            "the binding's declared selection did not select it for this product",
            diagnostics={"binding": binding.get("id")},
        )
    plan = distribution_plan(
        repository=repository,
        binding_catalog=binding_catalog,
        # None unless the binding's own python_ecosystem predicate resolved (never inferred here).
        ecosystem_resolution=(
            ecosystem_resolution(selection, admission=admission)
            if host is None
            else host.ecosystem(binding, admission)
        ),
    )
    if plan.get("status") != RESOLVED:
        raise UnsatisfiedPrecondition(
            "installable artifact is an unresolved realization",
            diagnostics={
                "binding": plan.get("binding"),
                "ecosystem": plan.get("ecosystem"),
                "unresolved": plan.get("unresolved"),
            },
        )
    return plan


def package_directory(package: str, package_dir: Mapping[str, str]) -> str:
    """The repository-relative directory of *package* under an explicit ``package_dir`` mapping.

    The longest declared package prefix wins and applies to its subpackages; the empty key is the
    root of every package no other key covers.
    """
    parts = package.split(".")
    for cut in range(len(parts), 0, -1):
        prefix = ".".join(parts[:cut])
        if prefix in package_dir:
            return "/".join([package_dir[prefix], *parts[cut:]])
    if "" in package_dir:
        return "/".join([package_dir[""], *parts])
    return "/".join(parts)


# ─────────────────────────────────────────────────────────────────────────────
# Bound references: verified against source and layout, never regenerated
# ─────────────────────────────────────────────────────────────────────────────


def layout_module(path: str, layout: Mapping[str, Any]) -> str | None:
    """The module *path* is inside the declared package layout, or None when it ships nowhere.

    Read from the declared layout alone: the installable artifact ships exactly the declared
    packages, so a module is importable from it only as a member of one of them.
    """
    directory, _, filename = path.rpartition("/")
    stem = filename[: -len(".py")]
    if not filename.endswith(".py") or not _is_identifier(stem):
        return None
    packages = [
        package
        for package in layout["packages"]
        if package_directory(package, layout["package_dir"]) == directory
    ]
    if len(packages) > 1:
        raise AmbiguousSemantics(
            "more than one declared package maps to the same directory",
            diagnostics={"directory": directory, "packages": packages},
        )
    if not packages:
        return None
    return packages[0] if stem == _INIT else f"{packages[0]}.{stem}"


def _bound_reference(
    obligation: Mapping[str, Any],
    *,
    ref_key: str,
    binding_map: str,
    repo_root: Path,
    layout: Mapping[str, Any],
) -> dict[str, Any]:
    """The verified reference of one bound port or adapter, or a typed refusal."""
    obligation_ref = obligation.get(ref_key)
    coordinate = obligation.get("implementation_ref")
    if obligation.get("disposition") != "bound" or not isinstance(coordinate, str):
        raise UnsatisfiedPrecondition(
            "a required obligation is not bound to an implementation_ref",
            diagnostics={"obligation_ref": obligation_ref},
        )
    failure = verify_source_coordinate(coordinate, repo_root)
    if failure is not None:
        raise UnresolvedReference(
            "bound implementation_ref does not name existing product source",
            diagnostics={
                "obligation_ref": obligation_ref,
                "implementation_ref": coordinate,
                "result": failure[0],
                "reason": failure[1],
            },
        )
    path, symbol = split_coordinate(coordinate)
    module = layout_module(path, layout)
    if module is None:
        # A bound implementation outside the declared packages would not be in the installable
        # artifact this binding realizes.
        raise UnsatisfiedPrecondition(
            "bound implementation is not inside the declared package layout",
            diagnostics={
                "obligation_ref": obligation_ref,
                "implementation_ref": coordinate,
                "declared_packages": list(layout["packages"]),
            },
        )
    return {
        "obligation_ref": obligation_ref,
        "binding_map": binding_map,
        "implementation_ref": coordinate,
        "path": path,
        "module": module,
        "symbol": symbol,
    }


def _bound_references(
    ir: Mapping[str, Any],
    maps: Mapping[str, Any],
    *,
    repo_root: Path,
    layout: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Every bound port and adapter reference, in IR order, and the optional ports left alone."""
    bound: list[dict[str, Any]] = []
    unrealized: list[str] = []
    for port in ir.get("ports") or []:
        if not port.get("required") and port.get("disposition") != "bound":
            # An optional port without a declared adapter is never given an invented one.
            unrealized.append(port.get("port_ref"))
            continue
        if port.get("disposition") == "generable":
            # An inbound port whose every surface is generated is those exported callables.
            continue
        binding_map = PORT_MAPS.get(port.get("direction"))
        if binding_map is None or not maps.get(binding_map):
            raise LoweringUnavailable(
                "target binding maps no realization for this port direction",
                diagnostics={
                    "port_ref": port.get("port_ref"),
                    "direction": port.get("direction"),
                },
            )
        bound.append(
            _bound_reference(
                port,
                ref_key="port_ref",
                binding_map=binding_map,
                repo_root=repo_root,
                layout=layout,
            )
        )
    for adapter in ir.get("adapters") or []:
        if adapter.get("disposition") == "generable":
            # A host's own module (docs/adr/0031); a dependency has no such adapter.
            continue
        if not maps.get(ADAPTER_MAP):
            raise LoweringUnavailable(
                "target binding maps no realization for an adapter",
                diagnostics={"adapter_ref": adapter.get("adapter_ref")},
            )
        bound.append(
            _bound_reference(
                adapter,
                ref_key="adapter_ref",
                binding_map=ADAPTER_MAP,
                repo_root=repo_root,
                layout=layout,
            )
        )
    port_refs = {
        b["obligation_ref"]: b["implementation_ref"]
        for b in bound
        if b["binding_map"] == PORT_MAPS["inbound"]
    }
    for action in (ir.get("interfaces") or {}).get("actions") or []:
        behavior = action.get("behavior") or {}
        if (
            behavior.get("disposition") != "bound"
            or port_refs.get(action.get("inbound_port_ref")) is None
            or behavior.get("implementation_ref")
            != port_refs[action.get("inbound_port_ref")]
        ):
            raise UnsatisfiedPrecondition(
                "action behavior is not bound to its inbound port implementation",
                diagnostics={"action_ref": action.get("action_ref")},
            )
    return bound, unrealized


# ─────────────────────────────────────────────────────────────────────────────
# Lowering: validated ImplementationIR -> structured dependency-package payload
# ─────────────────────────────────────────────────────────────────────────────


def _importable_names(directory: Path) -> set[str]:
    """The module and subpackage names product source already has directly in *directory*."""
    if not directory.is_dir():
        return set()
    return {
        found.stem if found.is_file() else found.name
        for found in directory.iterdir()
        if (found.is_file() and found.suffix == ".py")
        or (found.is_dir() and found.name != "__pycache__")
    }


def _replacing_files(directory: Path, generated: Collection[str]) -> list[str]:
    """What product code has in *directory* that takes the place of a module in *generated*.

    Python imports a package or an extension before ``<module>.py``, and a file system that folds case
    holds only one of two names that differ in it. Generated module names are lower-case ASCII, so no
    two of them do. The module's own path is judged by its content, where it is written.
    """
    if not directory.is_dir():
        return []
    return sorted(
        found.name
        for found in directory.iterdir()
        if (found.is_dir() or found.suffix in (".py", ".pyc", ".so", ".pyd"))
        and found.name.split(".")[0].casefold() in generated
        and found.name not in {f"{module}.py" for module in generated}
    )


def _requires_minimum_python(declared: Any) -> bool:
    """Whether the declared ``requires_python`` itself excludes every older interpreter."""
    clauses = declared.split(",") if isinstance(declared, str) else []
    return any(
        found and int(found.group(1)) >= _BEHAVIOR_MINIMUM_MINOR
        for found in map(_AT_LEAST.fullmatch, clauses)
    )


def _offered(
    ir: Mapping[str, Any],
    port_ref: str,
    operations: Sequence[Mapping[str, Any]],
    repo_root: Path,
) -> list[dict[str, Any]]:
    """The bound adapters of a port generated behavior calls. Offered to the consumer, never built.

    ``problem`` says why an adapter's class cannot answer the generated call, or is None.
    """
    return [
        {
            "adapter_ref": adapter["adapter_ref"],
            "implementation_ref": adapter["implementation_ref"],
            "problem": adapter_problem(
                repo_root, adapter["implementation_ref"], operations
            ),
        }
        for adapter in ir.get("adapters") or []
        if adapter.get("realizes_port_ref") == port_ref
        and adapter.get("disposition") == "bound"
    ]


def _ids_read_as(name: str, ir: Mapping[str, Any]) -> set[str]:
    """The ids of all public surfaces, bound and generated, that Python reads as *name*."""
    return {
        surface["id"]
        for surface in ir["interfaces"].get("public_programmatic_surfaces") or []
        if unicodedata.normalize("NFKC", surface["id"]) == name
    }


def _require_exportable(
    ids: Sequence[str],
    ir: Mapping[str, Any],
    *,
    generated: Collection[str],
    layout: Mapping[str, Any],
    import_package: str,
    directory: Path,
) -> None:
    """Refuse surface ids that Python cannot export from the import package under exactly that name."""
    misread = misread_names(ids)
    if misread:
        raise LoweringUnavailable(
            "a generated public surface is exported by its id, and Python would read this id as another",
            diagnostics={
                "rule": SURFACE_ID_RULE,
                "surfaces": list(misread),
                "read_as": misread,
            },
        )
    read_as = {
        name: sorted(same) for name in ids if len(same := _ids_read_as(name, ir)) > 1
    }
    if read_as:
        raise AmbiguousSemantics(
            "Python would read the id of a public surface as the name of a generated one",
            diagnostics={"rule": ONE_NFKC_FORM_RULE, "read_as": read_as},
        )
    unusable = [i for i in ids if not _is_identifier(i)]
    if unusable:
        raise LoweringUnavailable(
            "a generated public surface is exported by its id, and this id is no Python identifier",
            diagnostics={"rule": SURFACE_ID_RULE, "surfaces": unusable},
        )
    prefix = f"{import_package}."
    taken = {
        _SURFACES_NAME,
        _SURFACE_FIELDS_NAME,
        _BEHAVIOR_NAME,
        _BEHAVIOR_PORTS_NAME,
        *generated,
        *(
            p.removeprefix(prefix).split(".")[0]
            for p in layout["packages"]
            if p.startswith(prefix)
        ),
        *_importable_names(directory),
    }
    colliding = [i for i in ids if i in taken or (i[:2] == i[-2:] == "__")]
    if colliding:
        raise AmbiguousSemantics(
            "a generated public surface has the name of another member of the import package",
            diagnostics={"package": import_package, "surfaces": colliding},
        )


def _generated_behaviors(
    ir: Mapping[str, Any],
    documents: Mapping[str, Any],
    *,
    layout: Mapping[str, Any],
    import_package: str,
    repository: Mapping[str, Any],
    repo_root: Path,
    host: PackageHost | None = None,
) -> list[dict[str, Any]]:
    """Every public surface with a behavior contract: its module, its export and its ports."""
    described, modules = lower_surface_behaviors(ir, documents)
    if not described:
        return []
    directory = package_directory(import_package, layout["package_dir"])
    generated = {described[i]["module"] for i in described}
    if host is None:
        _require_exportable(
            list(described),
            ir,
            generated=generated,
            layout=layout,
            import_package=import_package,
            directory=repo_root / directory,
        )
    else:
        generated |= set(host.module_names)
    replacing = _replacing_files(repo_root / directory, generated)
    if replacing:
        raise AmbiguousSemantics(
            "product code would be imported instead of a generated behavior module",
            diagnostics={"paths": [f"{directory}/{name}" for name in replacing]},
        )
    requires = (repository.get("packaging") or {}).get("requires_python")
    if not _requires_minimum_python(requires):
        raise UnsatisfiedPrecondition(
            f"generated behavior needs Python 3.{_BEHAVIOR_MINIMUM_MINOR}, and "
            "packaging.requires_python does not exclude an older one",
            diagnostics={"field": "/packaging/requires_python", "declared": requires},
        )
    return [
        {
            "surface": surface,
            "behavior_contract_ref": entry["contract_ref"],
            "behavior_contract_digest": entry["contract_digest"],
            "module": entry["module"],
            "function": entry["function"],
            "path": f"{directory}/{entry['module']}.py",
            # The document itself, for a consumer that reads its outcomes (docs/adr/0029).
            "behavior_contract_path": f"{BEHAVIOR_CONTRACT_DIRECTORY}/{entry['module']}.yaml",
            "contract": documents[entry["contract_ref"]],
            "exported_as": f"{import_package}:{surface}",
            "parameters": entry["parameters"],
            "awaitable": bool(entry["ports"]),
            "ports": [
                {
                    "port_ref": port["port_ref"],
                    "operations": [o["operation"] for o in port["operations"]],
                    "supplied_by": "consumer",
                    "offered": _offered(
                        ir, port["port_ref"], port["operations"], repo_root
                    ),
                }
                for port in modules[entry["module"]]["document"]["ports"]
            ],
            "payload": modules[entry["module"]],
        }
        for surface, entry in described.items()
    ]


def lower_python_dependency(
    ir: Mapping[str, Any],
    *,
    binding: Mapping[str, Any],
    binding_catalog: Mapping[str, Any] | None,
    repository: Mapping[str, Any],
    selection: Mapping[str, Any] | None,
    admission: str,
    repo_root: Path,
    ir_digest: str,
    compiler_version: str,
    behavior_contracts: Mapping[str, Any] | None = None,
    host: PackageHost | None = None,
) -> dict[str, Any]:
    """The structured payload of one dependency package; refuses anything undetermined.

    *ir* must already be the validated Stage 14 output for *binding*; its dispositions are executed
    and never reclassified. *repository* is the RepositorySpec payload (only ``packaging`` is
    read). *selection* is the outcome of the binding's own declared
    selection over the product manifest (``declared_selection.evaluate_selection``), and
    *admission* (``admitted`` or ``pending_admission``) is the authority status of the binding
    that outcome was evaluated from; the caller states it, this pass never assumes it.
    *behavior_contracts* are the resolved documents by ref, for a binding that maps generated behavior.
    """
    (_admit if host is None else host.admit)(ir, binding)
    surfaces = _surfaces(ir)
    plan = _distribution(
        binding,
        binding_catalog=binding_catalog,
        repository=repository,
        selection=selection,
        admission=admission,
        host=host,
    )
    layout = plan["fields"]["package_layout"]["value"]
    import_package = (repository.get("packaging") or {}).get("import_package")
    if not isinstance(import_package, str) or import_package not in layout["packages"]:
        # A resolved plan already holds this; restated so nothing below reads an unresolved name.
        raise UnsatisfiedPrecondition(
            "import package is not resolved in the declared package layout",
            diagnostics={"field": "/packaging/import_package"},
        )
    bound, unrealized = _bound_references(
        ir, binding.get("maps") or {}, repo_root=repo_root, layout=layout
    )
    surface_path = (
        f"{package_directory(import_package, layout['package_dir'])}/{_INIT}.py"
    )
    collisions = [b["obligation_ref"] for b in bound if b["path"] == surface_path]
    if collisions:
        raise AmbiguousSemantics(
            "a bound implementation collides with the generated package surface module",
            diagnostics={"path": surface_path, "obligations": collisions},
        )
    behaviors = _generated_behaviors(
        ir,
        behavior_contracts or {},
        layout=layout,
        import_package=import_package,
        repository=repository,
        repo_root=repo_root,
        host=host,
    )
    payload = {
        "product_ref": ir["subject"]["product_ref"],
        "binding_ref": binding["id"],
        "authority_revision": ir["authority"]["authority_revision"],
        "implementation_ir_digest": ir_digest,
        "compiler_version": compiler_version,
        "import_package": import_package,
        "surface_path": surface_path,
        "surfaces": surfaces,
        "layout": {
            "package_dir": dict(layout["package_dir"]),
            "packages": list(layout["packages"]),
        },
        "bound": bound,
        "optional_ports_unrealized": unrealized,
        "distribution_plan": plan,
        "selection": {
            key: selection[key]
            for key in ("predicates", "carried", "unresolved_realizations")
            if isinstance(selection, Mapping) and key in selection
        },
        "realization_rules": [
            rule for rule in REALIZATION_RULES if rule in (binding.get("rules") or ())
        ],
        # Only for a package with generated behavior, so every other payload is unchanged.
        **(
            {
                "behaviors": behaviors,
                "generated_inbound_ports": [
                    port["port_ref"]
                    for port in ir.get("ports") or []
                    if port.get("disposition") == "generable"
                    and port.get("direction") == "inbound"
                ],
            }
            if behaviors
            else {}
        ),
    }
    return payload if host is None else host.complete(payload)


# ─────────────────────────────────────────────────────────────────────────────
# Rendering: structured payload -> Python source through ast (no string templating of code)
# ─────────────────────────────────────────────────────────────────────────────


def _surface_module(payload: Mapping[str, Any]) -> ast.Module:
    surfaces = payload["surfaces"]
    behaviors = payload.get("behaviors") or []
    behavior = (
        "The behavior of every surface GENERATED_BEHAVIOR names is generated from its contract and "
        "exported here by the surface id; product behavior of any other surface is bound, not "
        "generated. The consumer supplies each port object BEHAVIOR_PORTS names at the call; none "
        "is constructed here.\n"
        if behaviors
        else "Product behavior is bound, not "
        "generated; it lives at the product's own implementation coordinates.\n"
    )
    ports = [
        [b["surface"], [[p["port_ref"], p["operations"]] for p in b["ports"]]]
        for b in behaviors
        if b["ports"]
    ]
    tables: list[tuple[str, Any]] = [
        (_SURFACE_FIELDS_NAME, list(PUBLIC_SURFACE_KEYS)),
        (_SURFACES_NAME, [[s[key] for key in PUBLIC_SURFACE_KEYS] for s in surfaces]),
    ]
    if behaviors:
        tables += [
            (
                _BEHAVIOR_NAME,
                [
                    [
                        b["surface"],
                        b["behavior_contract_ref"],
                        b["behavior_contract_digest"],
                    ]
                    for b in behaviors
                ],
            ),
            (_BEHAVIOR_PORTS_NAME, ports),
        ]
    return ast.Module(
        body=[
            _docstring(
                f"Public programmatic surface of {payload['product_ref']!r}.\n\n"
                "Generated by l9-semantic-compiler Stage 15 (target_artifacts) through "
                f"{payload['binding_ref']} from ImplementationIR "
                f"{payload['implementation_ir_digest']}.\n"
                f"Authority: {payload['authority_revision']}. Do not edit: regenerate.\n\n"
                "The consumer owns the process lifecycle: this package has no composition "
                f"root, entrypoint, transport or registration. {behavior}"
            ),
            *(
                ast.ImportFrom(
                    module=b["module"],
                    names=[ast.alias(name=b["function"], asname=b["surface"])],
                    level=1,
                )
                for b in behaviors
            ),
            *(_assign(name, value) for name, value in tables),
            _assign(
                "__all__",
                [name for name, _ in tables] + [b["surface"] for b in behaviors],
            ),
        ],
        type_ignores=[],
    )


_MODULES = {_INIT: _surface_module}


def render_python_dependency(payload: Mapping[str, Any]) -> bytes:
    """Render one generated module of a dependency package; re-parsed before it is returned."""
    kind = payload.get("module")
    builder = _MODULES.get(kind) if isinstance(kind, str) else None
    if builder is None:
        raise RenderFailed(
            "unknown dependency-package module kind", diagnostics={"module": kind}
        )
    package = payload["package"]
    if not all(_is_identifier(p) for p in str(package["import_package"]).split(".")):
        raise RenderFailed(
            "import package is not a dotted Python identifier",
            diagnostics={"import_package": package["import_package"]},
        )
    tree = ast.fix_missing_locations(builder(package))
    text = _emit_module(tree, frozenset({package["import_package"].split(".")[0]}))
    try:
        compile(text, f"<{kind}>", "exec", dont_inherit=True)
    except SyntaxError as exc:
        raise RenderFailed(
            "rendered Python is not valid source",
            diagnostics={"module": kind, "line": exc.lineno},
        ) from exc
    return text.encode("utf-8")


def dependency_modules(payload: Mapping[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """(relative path, render payload) for every generated module, in a stable order."""
    package = {
        key: payload[key]
        for key in (
            "product_ref",
            "binding_ref",
            "authority_revision",
            "implementation_ir_digest",
            "import_package",
            "surfaces",
        )
    }
    if "behaviors" in payload:
        package["behaviors"] = [
            {
                k: v
                for k, v in b.items()
                if k not in ("payload", "contract", "behavior_contract_path")
            }
            for b in payload["behaviors"]
        ]
    return [(payload["surface_path"], {"module": _INIT, "package": package})]


# ─────────────────────────────────────────────────────────────────────────────
# Emission: the artifacts and the record that binds them to their inputs
# ─────────────────────────────────────────────────────────────────────────────


def _residual(
    payload: Mapping[str, Any], repo_root: Path, generated: Mapping[str, bytes]
) -> list[dict[str, Any]]:
    """What the product supplies: bound source, the initializer of every other package, and every
    module the bound source imports from the declared packages."""
    layout = payload["layout"]
    initializers = [
        {
            "kind": RESIDUAL_INITIALIZER,
            "package": package,
            "path": f"{package_directory(package, layout['package_dir'])}/{_INIT}.py",
        }
        for package in layout["packages"]
        if package != payload["import_package"]
    ]
    bound = [{"kind": RESIDUAL_BOUND, **entry} for entry in payload["bound"]]
    closure = bound_import_closure(
        repo_root,
        [
            *(entry["implementation_ref"] for entry in payload["bound"]),
            *payload.get("entrypoint_seeds", ()),
        ],
        implementation_roots=(),
        layout=PackageLayout(
            {
                package: package_directory(package, layout["package_dir"])
                for package in layout["packages"]
            },
            generated,
        ),
    )
    named = {entry["path"] for entry in (*initializers, *bound)} | set(generated)
    imported = [
        {
            "kind": RESIDUAL_IMPORTED,
            "path": path,
            "module": layout_module(path, layout),
        }
        for path in closure.files
        if path not in named
    ]
    return [*initializers, *bound, *imported]


def _unresolved_realizations(payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    selection = payload["selection"]
    carried = [
        {"source": "binding_selection", **dict(entry)}
        for key in ("carried", "unresolved_realizations")
        for entry in selection.get(key) or []
    ] + [dict(entry) for entry in payload.get("host_unresolved", ())]
    predicates = [
        {"source": "binding_selection", "predicate": name, **dict(record)}
        for name, record in (selection.get("predicates") or {}).items()
        if isinstance(record, Mapping) and record.get("status") != RESOLVED
    ]
    surfaces = [
        {
            "realization": SURFACE_MAP,
            "surface": surface["id"],
            "status": UNRESOLVED,
            "reason": SURFACE_IMPLEMENTATION_UNADMITTED,
            "owner": SEMANTIC_AUTHORITY,
        }
        for surface in payload["surfaces"]
        # A surface whose behavior is generated is realized by its generated callable.
        if BEHAVIOR_CONTRACT_REF not in surface
    ]
    return [*carried, *predicates, *surfaces]


def _marked_package(import_package: str, packages: Sequence[str]) -> str:
    """The package that holds the type marker: the outermost one of *import_package* that is distributed.

    A type checker reads the marker of the top package for everything below it. Above a distributed package
    there can only be a namespace, which has no files of its own.
    """
    parts = import_package.split(".")
    names = [".".join(parts[: n + 1]) for n in range(len(parts))]
    return next(name for name in names if name in packages)


def emit_python_dependency_package(
    ir: Mapping[str, Any],
    *,
    binding: Mapping[str, Any],
    binding_catalog: Mapping[str, Any] | None,
    repository: Mapping[str, Any],
    selection: Mapping[str, Any] | None,
    admission: str,
    repo_root: Path,
    ir_digest: str,
    compiler_version: str,
    behavior_contracts: Mapping[str, Any] | None = None,
    host: PackageHost | None = None,
) -> DependencyPackage:
    """Lower and render one dependency package: its artifacts, residual seams and record.

    Deterministic: the same inputs yield the same bytes and the same record. The record never
    reports the package realized; the binding's own rules reserve that for final conformance.
    """
    payload = lower_python_dependency(
        ir,
        binding=binding,
        binding_catalog=binding_catalog,
        repository=repository,
        selection=selection,
        admission=admission,
        repo_root=repo_root,
        ir_digest=ir_digest,
        compiler_version=compiler_version,
        behavior_contracts=behavior_contracts,
        host=host,
    )
    binding_ref = payload["binding_ref"]
    product_ref = str(payload["product_ref"])

    def target(kind: str, body: Any, chain: tuple[str, ...]) -> TargetIR:
        return TargetIR(TARGET_IR_SCHEMA, product_ref, ir_digest, chain, kind, body)

    planned = [
        (
            f"{binding_ref}#{path}",
            path,
            target(kind, body, (binding_ref,)),
            content,
            binding_ref,
        )
        for path, kind, body, content in (
            [
                (p, PYTHON_DEPENDENCY_TARGET, b, render_python_dependency(b))
                for p, b in dependency_modules(payload)
            ]
            if host is None
            else host.modules(payload)
        )
    ]
    behaviors = payload.get("behaviors") or []
    planned += [
        (
            f"{PYTHON_BEHAVIOR_BINDING}#{b['path']}",
            b["path"],
            target(
                PYTHON_BEHAVIOR_TARGET,
                b["payload"],
                (binding_ref, PYTHON_BEHAVIOR_BINDING),
            ),
            render_python_behavior(b["payload"]),
            PYTHON_BEHAVIOR_BINDING,
        )
        for b in behaviors
    ]
    planned += [
        (
            f"{PYTHON_BEHAVIOR_BINDING}#{b['behavior_contract_path']}",
            b["behavior_contract_path"],
            target(YAML_TARGET, contract, (binding_ref, PYTHON_BEHAVIOR_BINDING)),
            yaml.safe_dump(contract, sort_keys=True, allow_unicode=True).encode(),
            PYTHON_BEHAVIOR_BINDING,
        )
        for b in behaviors
        for contract in [dict(b["contract"])]
    ]
    held = [
        path
        for _, path, _, content, _ in planned
        if path != payload["surface_path"]
        if (repo_root / path).exists()
        and not (
            (repo_root / path).is_file() and (repo_root / path).read_bytes() == content
        )
    ]
    if held:
        raise AmbiguousSemantics(
            "product source stands at the path of a generated behavior module",
            diagnostics={"paths": held},
        )
    marked = _marked_package(payload["import_package"], payload["layout"]["packages"])
    marker = (
        f"{package_directory(marked, payload['layout']['package_dir'])}/{TYPE_MARKER}"
    )
    if not (repo_root / marker).exists() or (repo_root / marker).read_bytes() == b"":
        # A marker with content of its own is the product's.
        planned.append(
            (
                f"{binding_ref}#{marker}",
                marker,
                target(planned[0][2].target, {"module": TYPE_MARKER}, (binding_ref,)),
                b"",
                binding_ref,
            )
        )
    document = with_type_marker(
        payload["distribution_plan"]["pyproject"]["document"], marked
    )
    planned.append(
        (
            f"{PYPROJECT_BINDING}#{PYPROJECT_PATH}",
            PYPROJECT_PATH,
            target(TOML_TARGET, document, (binding_ref, PYPROJECT_BINDING)),
            render_pyproject(document),
            PYPROJECT_BINDING,
        )
    )
    planned.sort(key=lambda item: item[1])
    artifacts = tuple(
        ArtifactSpec(ref, path, tir.target, digest(tir), content)
        for ref, path, tir, content, _ in planned
    )
    generated = [
        {
            "path": art.relative_path,
            "classification": GENERATED,
            "artifact_ref": art.artifact_ref,
            "binding": owner,
            "target": art.target,
            "target_ir_digest": art.target_ir_digest,
            "digest": digest_bytes(art.content),
            # Master ruling U-07: the target-artifact digest basis is an UNKNOWN owned by the
            # semantic authority; ``digest`` is the digest of these exact bytes and claims no more.
            "digest_basis": {
                "status": UNRESOLVED,
                "unknown": TARGET_DIGEST_BASIS_UNKNOWN,
            },
        }
        for art, (_, _, _, _, owner) in zip(artifacts, planned, strict=True)
    ]
    plan = payload["distribution_plan"]
    record: dict[str, Any] = {
        "schema": EMISSION_SCHEMA,
        "product_ref": product_ref,
        "binding": binding_ref,
        "authority_revision": payload["authority_revision"],
        "implementation_ir_digest": ir_digest,
        "compiler_version": compiler_version,
        "import_package": payload["import_package"],
        "package_layout": payload["layout"],
        "ecosystem": plan["ecosystem"],
        "installable_artifact": {
            "binding": plan["binding"],
            "path": PYPROJECT_PATH,
            "fields": plan["fields"],
        },
        "public_programmatic_surfaces": payload["surfaces"],
        "artifacts": generated,
        "residual": _residual(
            payload, repo_root, {a.relative_path: a.content for a in artifacts}
        ),
        "optional_ports_unrealized": payload["optional_ports_unrealized"],
        "unresolved_realizations": _unresolved_realizations(payload),
        "realization": {
            "status": "not_claimed",
            "rules": payload["realization_rules"],
        },
    }
    if behaviors:
        record["generated_behavior"] = [
            {k: v for k, v in b.items() if k not in ("payload", "function", "contract")}
            for b in behaviors
        ]
        record["generated_inbound_ports"] = payload["generated_inbound_ports"]
    if payload.get("generated_adapters"):
        record["generated_outbound_adapters"] = [
            {
                k: a[k]
                for k in (
                    "adapter_ref",
                    "port_ref",
                    "product_ref",
                    "package_manifest_digest",
                    "path",
                )
            }
            for a in payload["generated_adapters"]
        ]
    if "sign_in_ports" in payload:
        # A service only (docs/adr/0047). None says that it is not determined.
        record["sign_in_ports"] = payload["sign_in_ports"]
    record["record_digest"] = digest(record)
    return DependencyPackage(payload, artifacts, record)
