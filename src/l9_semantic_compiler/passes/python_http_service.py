"""Compilation Stage 15 for an HTTP service: ``l9.binding/python-http-service@1`` (docs/adr/0030).

A service is the package of generated behavior that ``passes/python_dependency.py`` already emits, with an
HTTP side around it instead of an exported API. This module is only that side, as the
:class:`~.python_dependency.PackageHost` of the shared emission:

* ``__init__`` - the initializer of the import package. It imports and constructs nothing;
* ``adapter_<n>`` - one class for each outbound adapter the ImplementationIR gives a composition: it calls the
  surface of the consumed package the composition names and states no condition of its own (docs/adr/0031);
* ``http_service`` - the route, operation and status tables, and ``create_app``, the composition root;
* ``http_service_runtime`` - the fixed ASGI application, the same bytes in every service;
* ``asgi`` - ``build_app``, the entrypoint without parameters, from the construction graph the
  RepositorySpec declares as ``node_runtime``. Without that declaration it is an unresolved realization.

It decides who may call nothing. A surface is routed only when its behavior contract itself asks the
product's authentication port first (:func:`boundary_problems`); otherwise the package is refused.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Callable, Collection, Mapping, Sequence
from functools import partial
from importlib import resources
from pathlib import Path
from typing import Any

from ..engine.canonical import digest_bytes
from ..engine.errors import (
    AmbiguousSemantics,
    LoweringUnavailable,
    UnresolvedReference,
    UnsatisfiedPrecondition,
)
from .adapter_composition import Composed
from .distribution_plan import UNRESOLVED
from .implementation import (
    AUTHENTICATION_CONTRACT_REFS,
    IMPLEMENTATION_IR_V4_SCHEMA,
    PUBLIC_PROGRAMMATIC_SURFACES,
    RUNTIME_IDENTITY_REF,
    realization_blockers,
)
from .node_birth import ASGI_FACTORY, resolve_node_runtime, runtime_seeds
from .port_realization import Realization
from .python_dependency import PackageHost, layout_module, package_directory
from .python_node import (
    _assign,
    _call,
    _const,
    _docstring,
    _emit_module,
    _is_identifier,
    _mapping_of_any,
    _name,
    _no_args,
    binding_text_digest,
    object_construction,
)
from .sign_in_ports import SIGN_IN_PORTS, sign_in_ports

HTTP_SERVICE_BINDING = "l9.binding/python-http-service@1"
HTTP_SERVICE_TARGET = "python-http-service"
# The maps and rules this lowering implements (l9.binding-catalog/global@1 at the current pin).
_IMPLEMENTED = "sha256:15581002c1101653ad5ecbf40ea015bffa788eb01c5460a710e773ac78061c0f"
_RUNTIME = "http_service_runtime"
_SERVICE = "http_service"
ENTRYPOINT_MODULE = "asgi"
_INIT = "__init__"
MODULES = (_INIT, _SERVICE, _RUNTIME, ENTRYPOINT_MODULE)
_LETS_IN = ("success", "replay")
_SEGMENT = re.compile(r"[A-Za-z0-9._~-]+")
# ``.`` and ``..`` are removed from a path before it is requested (RFC 3986 section 5.2.4).
_NO_SEGMENT = frozenset({".", ".."})
_RESERVED = frozenset({"health", "ready"})
SURFACE_ID_RULE = "a_surface_id_that_is_not_one_rfc_3986_path_segment_of_unreserved_characters_or_equals_health_or_ready_is_refused_and_never_renamed"
BOUNDARY_RULE = (
    "a_surface_whose_behavior_does_not_meet_the_authentication_boundary_is_refused"
)
REQUIRED_RULE = "an_implementation_ir_without_authentication_contract_refs_or_runtime_identity_ref_is_refused"


def applies(binding: Mapping[str, Any] | None) -> bool:
    """True when *binding* is the HTTP service binding."""
    return isinstance(binding, Mapping) and binding.get("id") == HTTP_SERVICE_BINDING


# ─────────────────────────────────────────────────────────────────────────────
# maps.authentication_boundary
# ─────────────────────────────────────────────────────────────────────────────


def _requires_field(require: Any, read: str) -> bool:
    """*require* is one field of *read*, or an ``and`` that has it as a member."""
    if set(require) == {"var"}:
        return str(require["var"]).startswith(f"{read}.")
    return require.get("op") == "and" and any(
        _requires_field(member, read) for member in require["args"]
    )


def _from_request(value: Mapping[str, Any]) -> bool:
    return set(value) == {"var"} and str(value["var"]).startswith("input.")


def boundary_problems(
    document: Mapping[str, Any],
    port_contracts: Mapping[str, Sequence[str]],
    authentication_refs: Sequence[str],
) -> list[str]:
    """Why the surface of *document* may not be routed; empty when its boundary is closed.

    *document* is a resolved behavior contract, *port_contracts* the contract refs of every outbound port.
    """
    found = set()
    if not authentication_refs:
        found.add("authentication_contract_missing")
    if any(entry["from"] == "context" for entry in document["inputs"]):
        found.add("context_input_unsupported")
    classes = {outcome["id"]: outcome["class"] for outcome in document["outcomes"]}
    # Every way out of the behavior before the verdict was checked.
    before: list[Any] = [{"outcome": document["invalid_input"]}]
    read: Mapping[str, Any] | None = None
    checked = False
    for step in document["steps"]:
        ((kind, body),) = step.items()
        if kind == "guard":
            before.append(body["otherwise"])
            if read is not None and _requires_field(body["require"], read["name"]):
                checked = True
                break
        elif kind == "derive":
            before.append(body.get("undigestible"))
        elif read is not None:
            break
        else:
            read = body
            before += [t for t in body["outcome_map"].values() if t != "continue"]
    if read is None or not set(port_contracts.get(read["port_ref"], ())) & set(
        authentication_refs
    ):
        found.add("authentication_read_missing")
    else:
        if not any(map(_from_request, read["arguments"].values())):
            found.add("authentication_credential_missing")
        if not checked:
            found.add("authentication_verdict_unchecked")
    if any(
        "effect" in target or classes.get(target.get("outcome")) in _LETS_IN
        for target in before
        if target is not None
    ):
        found.add("authentication_bypassed")
    return sorted(found)


# ─────────────────────────────────────────────────────────────────────────────
# Admission and lowering
# ─────────────────────────────────────────────────────────────────────────────


def _admit(ir: Mapping[str, Any], binding: Mapping[str, Any]) -> None:
    observed = binding_text_digest(binding)
    if not applies(binding) or observed != _IMPLEMENTED:
        raise LoweringUnavailable(
            "the target binding's maps and rules are not the ones this HTTP service lowering implements",
            diagnostics={
                "binding_ref": binding.get("id"),
                "implemented": _IMPLEMENTED,
                "observed": observed,
            },
        )
    subject, target = ir.get("subject") or {}, ir.get("target") or {}
    declared = binding["target"]
    if (
        ir.get("schema") != IMPLEMENTATION_IR_V4_SCHEMA
        or target.get("binding_ref") != binding["id"]
        or any(
            target.get(k) != declared[k] for k in ("technology", "transport_technology")
        )
        or subject.get("product_kind") != binding["applies_to"]["product_kind"]
    ):
        raise UnsatisfiedPrecondition(
            "ImplementationIR was not lowered for this binding and product kind",
            diagnostics={
                "binding_ref": binding["id"],
                "schema": ir.get("schema"),
                "ir_target": dict(target),
                "ir_product_kind": subject.get("product_kind"),
            },
        )
    interfaces = ir.get("interfaces") or {}
    missing = [
        path
        for path, value in (
            (
                "security.authentication_contract_refs",
                interfaces.get(AUTHENTICATION_CONTRACT_REFS),
            ),
            (
                "identity.dimensions.runtime.identity_ref",
                subject.get(RUNTIME_IDENTITY_REF),
            ),
        )
        if not value
    ]
    if missing:
        raise UnsatisfiedPrecondition(
            "an HTTP service needs an authentication contract and a runtime identity, and the "
            "ProductTopology does not declare all of it",
            diagnostics={"rule": REQUIRED_RULE, "missing": missing},
        )
    blockers = realization_blockers(ir)
    if blockers:
        raise UnsatisfiedPrecondition(
            "ImplementationIR records unresolved required obligations; nothing is realized",
            diagnostics={"blockers": [b.get("obligation_ref") for b in blockers]},
        )
    unusable = [
        surface["id"]
        for surface in interfaces.get(PUBLIC_PROGRAMMATIC_SURFACES) or []
        if not _SEGMENT.fullmatch(surface["id"])
        or surface["id"] in _RESERVED | _NO_SEGMENT
    ]
    if unusable:
        raise LoweringUnavailable(
            "a surface is routed by its id, and this id is no usable path segment",
            diagnostics={"rule": SURFACE_ID_RULE, "surfaces": unusable},
        )


def _ecosystem(binding: Mapping[str, Any], admission: str) -> dict[str, Any]:
    """The binding declares no ``selection``: it is named explicitly and its own target is Python."""
    return {
        "binding": binding["id"],
        "ecosystem": binding["target"]["technology"],
        "admission": admission,
    }


def _open(realization: str, reason: str, owner: Any, **more: Any) -> dict[str, Any]:
    return {
        "source": "target_binding",
        "realization": realization,
        "status": UNRESOLVED,
        "reason": reason,
        "owner": owner,
        **more,
    }


def _runtime_text() -> bytes:
    source = resources.files("l9_semantic_compiler.resources")
    return source.joinpath(f"{_RUNTIME}.py.txt").read_bytes()


def http_service_host(
    ir: Mapping[str, Any],
    *,
    binding: Mapping[str, Any],
    manifest: Mapping[str, Any],
    repository: Mapping[str, Any],
    repo_root: Path,
    compositions: Mapping[str, Composed] | None = None,
    realizations: Sequence[Realization] = (),
) -> PackageHost:
    """The HTTP side of the product *ir* was lowered from, for the shared package emission."""

    def complete(payload: dict[str, Any]) -> dict[str, Any]:
        behaviors = payload.get("behaviors") or []
        if not behaviors:
            raise UnsatisfiedPrecondition(
                "no public programmatic surface has generated behavior, so the service has no route",
                diagnostics={"field": f"interfaces.{PUBLIC_PROGRAMMATIC_SURFACES}"},
            )
        authentication = ir["interfaces"][AUTHENTICATION_CONTRACT_REFS]
        contracts = {
            port["port_ref"]: port["contract_refs"]
            for port in ir["ports"]
            if port["direction"] == "outbound"
        }
        open_routes = {
            b["surface"]: problems
            for b in behaviors
            if (problems := boundary_problems(b["contract"], contracts, authentication))
        }
        if open_routes:
            raise UnsatisfiedPrecondition(
                "a surface is routed only when its behavior asks the product's authentication port "
                "before anything else",
                diagnostics={"rule": BOUNDARY_RULE, "surfaces": open_routes},
            )
        operations: dict[str, list[str]] = {}
        for behavior in behaviors:
            for port in behavior["ports"]:
                known = operations.setdefault(port["port_ref"], [])
                known += [o for o in port["operations"] if o not in known]
        generated = _generated_adapters(ir, operations, behaviors, compositions or {})
        given = [ref for ref in operations if ref not in generated]
        runtime = _construction_graph(payload["layout"], given, list(generated))
        directory = package_directory(
            payload["import_package"], payload["layout"]["package_dir"]
        )
        owner = (manifest.get("identity") or {}).get("semantic_owner")
        asked, undetermined = sign_in_ports(
            authentication=authentication,
            contracts=contracts,
            behaviors=[b["contract"] for b in behaviors],
            realizations=realizations,
            composed=list(generated),
            runtime=runtime,
        )
        declared = manifest.get("runtime") or {}
        packaging = repository.get("packaging") or {}
        unresolved = [
            _open(
                "open_paths",
                "not_checked_that_the_authentication_contract_names_both_paths_as_public",
                owner,
                contract_refs=list(authentication),
                paths=[binding["maps"][k]["path"] for k in ("health", "readiness")],
            ),
            _open(
                "authentication_port",
                "not_checked_that_the_port_conforms_to_the_authentication_contract",
                owner,
                port_refs=sorted(
                    p for p, refs in contracts.items() if {*refs} & {*authentication}
                ),
            ),
            *(
                _open(
                    name,
                    "not_checked_that_the_contract_asks_for_no_more_than_the_mapped_answer",
                    owner,
                    contract_refs=list(declared[key]),
                )
                for name, key in (
                    ("health", "health_contract_refs"),
                    ("readiness", "readiness_contract_refs"),
                )
                if declared.get(key)
            ),
            *(
                []
                if runtime is not None
                else [
                    _open(
                        "process_entrypoint",
                        "the_repository_spec_declares_no_node_runtime_construction_graph",
                        owner,
                    )
                ]
            ),
            *(
                []
                if packaging.get("runtime_dependencies")
                else [_open("asgi_server", "no_runtime_dependency_is_declared", owner)]
            ),
            *(
                _open(SIGN_IN_PORTS, item.pop("reason"), owner, **item)
                for item in undetermined
            ),
        ]
        for behavior in behaviors:
            # A route, not an export of the package.
            del behavior["exported_as"]
            behavior["route"] = f"POST /{behavior['surface']}"
            for port in behavior["ports"]:
                port["supplied_by"] = (
                    "generated_adapter"
                    if port["port_ref"] in generated
                    else "composition_root"
                )
        return {
            **payload,
            "directory": directory,
            "operations": [[ref, names] for ref, names in operations.items()],
            "statuses": dict(binding["maps"]["http"]["status_of_outcome_class"]),
            "runtime_identity_ref": ir["subject"][RUNTIME_IDENTITY_REF],
            "distribution": packaging["distribution_name"],
            "runtime": runtime,
            "entrypoint_seeds": runtime_seeds(runtime),
            "host_unresolved": unresolved,
            SIGN_IN_PORTS: asked,
            "generated_adapters": [
                {**a, "path": f"{directory}/{a['module']}.py"}
                for a in generated.values()
            ],
        }

    def _construction_graph(
        layout: Mapping[str, Any], ports: Sequence[str], generated: Sequence[str]
    ) -> dict[str, Any] | None:
        def module_of(path: str) -> str:
            module = layout_module(path, layout)
            if module is None:
                raise UnresolvedReference(
                    "a constructed object is not in a package the RepositorySpec declares",
                    diagnostics={"path": path, "packages": list(layout["packages"])},
                )
            return module

        runtime = resolve_node_runtime(
            repository,
            ir,
            (),
            repo_root=repo_root,
            implementation_roots=(),
            behavior_ports=ports,
            module_of=module_of,
            generated_ports=generated,
        )
        tops = {package.split(".")[0] for package in layout["packages"]}
        for obj in runtime["objects"] if runtime is not None else ():
            if obj["kind"] == "external" and obj["module"].split(".")[0] in tops:
                raise AmbiguousSemantics(
                    "a product module must be named by its <path>::<Symbol> coordinate",
                    diagnostics={"call": obj["coordinate"]},
                )
        return runtime

    return PackageHost(
        admit=_admit,
        ecosystem=_ecosystem,
        complete=complete,
        module_names=MODULES,
        modules=_modules,
    )


def _generated_adapters(
    ir: Mapping[str, Any],
    operations: Mapping[str, Sequence[str]],
    behaviors: Sequence[Mapping[str, Any]],
    compositions: Mapping[str, Composed],
) -> dict[str, dict[str, Any]]:
    """Port ref -> what its generated adapter calls, for every called port whose adapter is generable.

    The callable is the one the provider's package manifest attests.
    """
    # A port operation is declared alike by every behavior that calls it (adapter_composition_resolution).
    parameters = {
        (port["port_ref"], operation["operation"]): [
            [p["name"], p["optional"]] for p in operation["parameters"]
        ]
        for behavior in behaviors
        for port in behavior["contract"]["ports"]
        for operation in port["operations"]
    }
    found: dict[str, dict[str, Any]] = {}
    for adapter in ir["adapters"]:
        port_ref = adapter["realizes_port_ref"]
        if adapter["disposition"] != "generable" or port_ref not in operations:
            continue
        composition = adapter["composition"]
        provider = composition["product_ref"]
        exports = compositions[adapter["adapter_ref"]].exports
        unusable = [
            name
            for operation in composition["operations"]
            for name in (
                operation["operation"],
                *(p for p, _ in parameters[(port_ref, operation["operation"])]),
                *str(exports[operation["surface"]]).replace(":", ".").split("."),
            )
            if not _is_identifier(name) or name == "self"
        ]
        if unusable:
            raise LoweringUnavailable(
                "a generated adapter names its methods, parameters and callables, and Python cannot",
                diagnostics={"adapter_ref": adapter["adapter_ref"], "names": unusable},
            )
        found[port_ref] = {
            "module": f"adapter_{len(found) + 1}",
            "adapter_ref": adapter["adapter_ref"],
            "port_ref": port_ref,
            "product_ref": provider,
            "package_manifest_digest": composition["package_manifest_digest"],
            "operations": [
                {
                    **operation,
                    "exported_as": exports[operation["surface"]],
                    "parameters": parameters[(port_ref, operation["operation"])],
                }
                for operation in composition["operations"]
            ],
        }
    return found


# ─────────────────────────────────────────────────────────────────────────────
# Rendering
# ─────────────────────────────────────────────────────────────────────────────


def _origin(payload: Mapping[str, Any]) -> str:
    return (
        f"Generated by l9-semantic-compiler through {payload['binding_ref']} from ImplementationIR "
        f"{payload['implementation_ir_digest']}.\n"
        f"Authority: {payload['authority_revision']}. Do not edit: regenerate.\n"
    )


def _import(module: str, *names: str, level: int = 0) -> ast.ImportFrom:
    return ast.ImportFrom(
        module=module, names=[ast.alias(name=n) for n in names], level=level
    )


def _table(name: str, entries: Sequence[tuple[str, ast.expr]]) -> ast.Assign:
    return ast.Assign(
        targets=[ast.Name(id=name, ctx=ast.Store())],
        value=ast.Dict(
            keys=[ast.Constant(value=key) for key, _ in entries],
            values=[value for _, value in entries],
        ),
    )


def _init_module(payload: Mapping[str, Any]) -> ast.Module:
    return ast.Module(
        body=[
            _docstring(
                f"The HTTP service {payload['product_ref']!r}.\n\n{_origin(payload)}\n"
                "Importing this package constructs nothing. create_app in http_service composes the "
                "application over the port objects it is given.\n"
            )
        ],
        type_ignores=[],
    )


def _service_module(payload: Mapping[str, Any]) -> ast.Module:
    startup = _const(())
    arguments = _no_args()
    arguments.args = [
        ast.arg(arg="ports", annotation=_mapping_of_any("Mapping")),
        ast.arg(
            arg="startup",
            annotation=ast.Subscript(
                value=_name("Sequence"), slice=_name("Any"), ctx=ast.Load()
            ),
        ),
    ]
    arguments.defaults = [startup]
    return ast.Module(
        body=[
            _docstring(
                f"The routes and the composition root of {payload['product_ref']!r}.\n\n"
                f"{_origin(payload)}\n"
                "Every route is POST and closed: its behavior asks the product's authentication port "
                "before anything else. Only /health and /ready answer without it.\n"
            ),
            _import("__future__", "annotations"),
            _import("collections.abc", "Mapping", "Sequence"),
            _import("typing", "Any"),
            *(
                _import(b["module"], b["function"], level=1)
                for b in payload["behaviors"]
            ),
            _import(_RUNTIME, "Application", "compose", level=1),
            *(
                ast.ImportFrom(
                    module=a["module"],
                    names=[ast.alias(name="Adapter", asname=f"_{a['module'].title()}")],
                    level=1,
                )
                for a in payload["generated_adapters"]
            ),
            _table(
                "SURFACES",
                [(b["surface"], _name(b["function"])) for b in payload["behaviors"]],
            ),
            _table(
                "PORT_OPERATIONS",
                [(ref, _const(names)) for ref, names in payload["operations"]],
            ),
            _table(
                "STATUS_OF_OUTCOME_CLASS",
                [(name, _const(code)) for name, code in payload["statuses"].items()],
            ),
            _table(
                "GENERATED_ADAPTERS",
                [
                    (a["port_ref"], _name(f"_{a['module'].title()}"))
                    for a in payload["generated_adapters"]
                ],
            )
            if payload["generated_adapters"]
            # An empty table has no type a checker could infer.
            else ast.AnnAssign(
                target=ast.Name(id="GENERATED_ADAPTERS", ctx=ast.Store()),
                annotation=_mapping_of_any("dict"),
                value=ast.Dict(keys=[], values=[]),
                simple=1,
            ),
            _assign("PRODUCT_REF", payload["product_ref"]),
            _assign("RUNTIME_IDENTITY_REF", payload["runtime_identity_ref"]),
            _assign("DISTRIBUTION", payload["distribution"]),
            ast.FunctionDef(
                name="create_app",
                args=arguments,
                body=[
                    _docstring(
                        "The ASGI application over one object for each port PORT_OPERATIONS names and "
                        "GENERATED_ADAPTERS does not. "
                        "A missing, extra or incomplete object raises TypeError. Each startup object "
                        "has async startup and shutdown methods."
                    ),
                    ast.Return(
                        value=_call(
                            "compose",
                            surfaces=_name("SURFACES"),
                            operations=_name("PORT_OPERATIONS"),
                            statuses=_name("STATUS_OF_OUTCOME_CLASS"),
                            product_ref=_name("PRODUCT_REF"),
                            runtime_identity_ref=_name("RUNTIME_IDENTITY_REF"),
                            distribution=_name("DISTRIBUTION"),
                            generated=_name("GENERATED_ADAPTERS"),
                            ports=_name("ports"),
                            startup=_name("startup"),
                        )
                    ),
                ],
                decorator_list=[],
                returns=_name("Application"),
            ),
        ],
        type_ignores=[],
    )


_ADAPTER_HELPERS = """
_ABSENT: Any = object()


def _present(values: dict[str, Any]) -> dict[str, Any]:
    return {name: value for name, value in values.items() if value is not _ABSENT}


def _member(value: Any, path: Sequence[str]) -> Any:
    for name in path:
        if not isinstance(value, dict) or name not in value:
            return _ABSENT
        value = value[name]
    return value
"""


def _request(value: Mapping[str, Any], optional: Collection[str]) -> ast.expr:
    """The request value of a composition; a record that may lack a member is built through ``_present``."""
    ((kind, body),) = value.items()
    if kind == "parameter":
        return _name(body)
    if kind == "const":
        return _const(body)
    built = ast.Dict(
        keys=[ast.Constant(value=name) for name in body],
        values=[_request(inner, optional) for inner in body.values()],
    )
    lacks = any(inner.get("parameter") in optional for inner in body.values())
    return _call("_present", built) if lacks else built


def _answer(entry: Mapping[str, Any]) -> ast.stmt:
    """Return the port outcome of *entry* when the provider's outcome is one it names."""
    given = _name("given")
    fields = ast.Dict(
        keys=[ast.Constant(value=name) for name in entry.get("fields", {})],
        values=[
            _const(value["const"])
            if "const" in value
            else _call(
                "_member",
                ast.Attribute(value=given, attr="value", ctx=ast.Load()),
                _const(value["member"]),
            )
            for value in entry.get("fields", {}).values()
        ],
    )
    return ast.If(
        test=ast.Compare(
            left=ast.Attribute(value=given, attr="outcome", ctx=ast.Load()),
            ops=[ast.In()],
            comparators=[_const(list(entry["provider_outcomes"]))],
        ),
        body=[
            ast.Return(
                value=ast.Tuple(
                    elts=[
                        ast.Constant(value=entry["outcome"]),
                        _call("_present", fields),
                    ],
                    ctx=ast.Load(),
                )
            )
        ],
        orelse=[],
    )


def _adapter_method(operation: Mapping[str, Any], call: str) -> ast.AsyncFunctionDef:
    arguments = _no_args()
    arguments.args = [ast.arg(arg="self")]
    arguments.kwonlyargs = [
        ast.arg(arg=name, annotation=_name("Any"))
        for name, _ in operation["parameters"]
    ]
    arguments.kw_defaults = [
        _name("_ABSENT") if optional else None
        for _, optional in operation["parameters"]
    ]
    optional = {name for name, absent in operation["parameters"] if absent}
    return ast.AsyncFunctionDef(
        name=operation["operation"],
        args=arguments,
        body=[
            ast.Assign(
                targets=[ast.Name(id="given", ctx=ast.Store())],
                value=_call(call, request=_request(operation["request"], optional)),
            ),
            *(_answer(entry) for entry in operation["outcomes"]),
            ast.Raise(
                exc=_call(
                    "LookupError",
                    ast.Attribute(value=_name("given"), attr="outcome", ctx=ast.Load()),
                ),
                cause=None,
            ),
        ],
        decorator_list=[],
        returns=ast.Subscript(
            value=_name("tuple"),
            slice=ast.Tuple(
                elts=[_name("str"), _mapping_of_any("dict")], ctx=ast.Load()
            ),
            ctx=ast.Load(),
        ),
    )


def _adapter_module(
    adapter: Mapping[str, Any], payload: Mapping[str, Any]
) -> ast.Module:
    calls = {
        operation["exported_as"]: f"_provided_{index}"
        for index, operation in enumerate(adapter["operations"])
    }
    return ast.Module(
        body=[
            _docstring(
                f"The outbound adapter {adapter['adapter_ref']!r} for {adapter['port_ref']!r}.\n\n"
                f"{_origin(payload)}\n"
                f"It calls {adapter['product_ref']!r}, package {adapter['package_manifest_digest']}, as "
                "the composition states, and adds no condition, default, retry or outcome.\n"
            ),
            _import("__future__", "annotations"),
            _import("collections.abc", "Sequence"),
            _import("typing", "Any"),
            *(
                ast.ImportFrom(
                    module=exported.partition(":")[0],
                    names=[ast.alias(name=exported.partition(":")[2], asname=alias)],
                    level=0,
                )
                for exported, alias in calls.items()
            ),
            *ast.parse(_ADAPTER_HELPERS).body,
            ast.ClassDef(
                name="Adapter",
                bases=[],
                keywords=[],
                body=[
                    _docstring("One method for each operation; without state."),
                    *(
                        _adapter_method(operation, calls[operation["exported_as"]])
                        for operation in adapter["operations"]
                    ),
                ],
                decorator_list=[],
            ),
        ],
        type_ignores=[],
    )


def _entrypoint_module(payload: Mapping[str, Any]) -> ast.Module:
    runtime = payload["runtime"]
    construction = object_construction(runtime)
    keywords: dict[str, ast.expr] = {
        "ports": ast.Dict(
            keys=[ast.Constant(value=ref) for ref, _ in runtime["behavior_ports"]],
            values=[_name(f"obj_{obj}") for _, obj in runtime["behavior_ports"]],
        )
    }
    if runtime["lifecycle"]:
        keywords["startup"] = ast.Tuple(
            elts=[_name(f"obj_{runtime['lifecycle']}")], ctx=ast.Load()
        )
    return ast.Module(
        body=[
            _docstring(
                f"The process entrypoint of {payload['product_ref']!r}.\n\n{_origin(payload)}\n"
                "Serve with an ASGI server in factory mode, naming build_app in this module.\n"
            ),
            _import("__future__", "annotations"),
            *(
                [ast.Import(names=[ast.alias(name="os")])]
                if construction.reads_environment
                else []
            ),
            *([_import("typing", "Any")] if construction.untyped else []),
            *construction.imports,
            _import(_SERVICE, "create_app", level=1),
            _import(_RUNTIME, "Application", level=1),
            *construction.definitions,
            ast.FunctionDef(
                name=ASGI_FACTORY,
                args=_no_args(),
                body=[
                    _docstring(
                        "Construct the declared objects in declaration order and compose the service. "
                        "Every required environment variable is checked before anything is constructed."
                    ),
                    *construction.statements,
                    ast.Return(value=_call("create_app", **keywords)),
                ],
                decorator_list=[],
                returns=_name("Application"),
            ),
        ],
        type_ignores=[],
    )


def _modules(payload: Mapping[str, Any]) -> list[tuple[str, str, Any, bytes]]:
    """(path, target, target payload, bytes) of the initializer and the HTTP side."""
    first_party = frozenset({payload["import_package"].split(".")[0]})
    facts = {
        key: payload[key]
        for key in (
            "product_ref",
            "binding_ref",
            "authority_revision",
            "implementation_ir_digest",
            "operations",
            "statuses",
            "runtime_identity_ref",
            "distribution",
            "runtime",
            "generated_adapters",
        )
    }
    facts["behaviors"] = [
        {k: b[k] for k in ("surface", "module", "function")}
        for b in payload["behaviors"]
    ]
    built: dict[str, Callable[[Mapping[str, Any]], ast.Module]] = {
        _INIT: _init_module,
        _SERVICE: _service_module,
    }
    if payload["runtime"] is not None:
        built[ENTRYPOINT_MODULE] = _entrypoint_module
    for adapter in payload["generated_adapters"]:
        built[adapter["module"]] = partial(_adapter_module, adapter)
    out: list[tuple[str, str, Any, bytes]] = []
    for name, build in built.items():
        text = _emit_module(ast.fix_missing_locations(build(facts)), first_party)
        compile(text, f"<{name}>", "exec", dont_inherit=True)
        body = {"module": name, "service": facts}
        out.append((name, HTTP_SERVICE_TARGET, body, text.encode("utf-8")))
    fixed = _runtime_text()
    body = {"module": _RUNTIME, "content": digest_bytes(fixed)}
    out.append((_RUNTIME, HTTP_SERVICE_TARGET, body, fixed))
    return [
        (f"{payload['directory']}/{name}.py", kind, target, content)
        for name, kind, target, content in out
    ]


__all__ = [
    "HTTP_SERVICE_BINDING",
    "HTTP_SERVICE_TARGET",
    "applies",
    "boundary_problems",
    "http_service_host",
]
