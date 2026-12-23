"""Compilation Stage 15 (target_artifacts) for ``l9.binding/python-gate-node@1``.

Lowers one validated ``l9.implementation-ir/v1`` into a Python Gate Node composition package and
renders it deterministically. The binding fixes what is generated; this module only executes it:

* ``composition_root`` -> a generated ``create_app`` over ``constellation_node_sdk.create_node_app``;
* ``inbound_port_implementation`` -> the product's bound class, injected by the caller and
  type-checked, never constructed (its constructor is product-owned and not in the IR);
* ``inbound_interface_action`` -> handlers registered by the product's bound inbound adapter
  callable, statically verified to register exactly the IR's actions through the Gate SDK, and
  verified again at construction against the SDK's own registry;
* ``consequential_operation`` -> the generated runtime configuration requires idempotency for
  exactly the IR's consequential actions;
* ``forbidden_action`` -> never allowed and never registered.

Nothing here writes product behavior. An obligation the IR and the product's declared source
coordinates do not determine is refused with the exact missing coordinate, never guessed.
Generated source is built as a structured target payload and rendered through ``ast``: every
product-derived string becomes an ``ast.Constant`` and every import path is validated as a
dotted Python identifier, so no semantic string is ever interpolated into code.
"""

from __future__ import annotations

import ast
import keyword
import re
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path, PurePosixPath
from typing import Any

from ..engine.errors import (
    AmbiguousSemantics,
    LoweringUnavailable,
    RenderFailed,
    UnresolvedReference,
    UnsatisfiedPrecondition,
)

PYTHON_TARGET = "python"
GATE_SDK_MODULE = "constellation_node_sdk"
# The distribution the generated composition root's SDK import must resolve to, and the owner
# whose policy pins that distribution's immutable commit. node_distribution binds every declared
# runtime dependency to an exact, verifiable artifact identity and, for a moving ref (a branch or
# tag such as ``@v1``), records the owner that must pin it instead of choosing a channel or
# pinning a commit itself; the rehearsal venv fails closed until the pin is declared.
GATE_SDK_DISTRIBUTION = "constellation-node-sdk"
GATE_SDK_OWNER = "Gate_SDK"
TARGET_TECHNOLOGY = "python"
# The Gate SDK transport technology id (technology_capabilities.yaml). Quantum-L9/.github 5a86419
# (F-M161, admitted in Semantic Foundation v3.56.0 and carried by the current pin) renamed it from
# ``gate-sdk`` to ``gate-sdk-transport`` to end the collision with the gate-sdk repository id; the
# technology itself is unchanged. The pre-rename id is read only from a historical-replay binding
# catalog (every catalog is byte-pinned per revision), so a replay keeps lowering as it did.
TRANSPORT_TECHNOLOGY = "gate-sdk-transport"
REPLAY_TRANSPORT_TECHNOLOGIES = frozenset({"gate-sdk"})
_REGISTER_HANDLER = "register_handler"
_COORDINATE_SEPARATOR = "::"


# ─────────────────────────────────────────────────────────────────────────────
# Source coordinates -> importable Python names (verified, never guessed)
# ─────────────────────────────────────────────────────────────────────────────


def _is_identifier(name: Any) -> bool:
    return isinstance(name, str) and name.isidentifier() and not keyword.iskeyword(name)


def split_coordinate(coordinate: str) -> tuple[str, str | None]:
    path, _, symbol = coordinate.partition(_COORDINATE_SEPARATOR)
    return path, (symbol or None)


def module_for_source(
    path: str, repo_root: Path, implementation_roots: Sequence[Any]
) -> str:
    """The one importable module a repository-relative source path names.

    The path must lie under exactly one implementation root the RepositorySpec declares, every
    directory between that root and the file must be a package (``__init__.py``), and every
    segment must be a Python identifier. Anything else is refused: a module name is never
    inferred from a path the product did not declare importable.
    """
    candidates = set()
    posix = PurePosixPath(path)
    if posix.suffix != ".py" or posix.is_absolute() or ".." in posix.parts:
        raise UnresolvedReference(
            "implementation source is not a repository-relative Python file",
            diagnostics={"path": path},
        )
    for root in implementation_roots:
        if not isinstance(root, str):
            continue
        root_parts = tuple(p for p in PurePosixPath(root).parts if p not in ("", "."))
        if posix.parts[: len(root_parts)] != root_parts:
            continue
        parts = list(posix.parts[len(root_parts) :])
        parts[-1] = parts[-1][: -len(".py")]
        if parts[-1] == "__init__":
            parts.pop()
        if not parts or not all(_is_identifier(p) for p in parts):
            continue
        base = repo_root.joinpath(*root_parts)
        packages = [base.joinpath(*parts[: i + 1]) for i in range(len(parts) - 1)]
        if all((pkg / "__init__.py").is_file() for pkg in packages):
            candidates.add(".".join(parts))
    if not candidates:
        raise UnresolvedReference(
            "implementation source is not an importable module under a declared implementation root",
            diagnostics={
                "path": path,
                "implementation_roots": list(implementation_roots),
            },
        )
    if len(candidates) > 1:
        raise AmbiguousSemantics(
            "implementation source is importable under more than one declared root",
            diagnostics={"path": path, "modules": sorted(candidates)},
        )
    return candidates.pop()


def _parse(repo_root: Path, path: str) -> ast.Module:
    try:
        return ast.parse((repo_root / path).read_bytes(), filename=path)
    except (OSError, SyntaxError, ValueError) as exc:
        raise UnresolvedReference(
            "bound implementation source cannot be parsed",
            diagnostics={"path": path, "error": type(exc).__name__},
        ) from exc


def _top_level(module: ast.Module, symbol: str) -> list[ast.stmt]:
    return [
        node
        for node in module.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        and node.name == symbol
    ]


def verify_bound_class(repo_root: Path, coordinate: str) -> str:
    """The class name an inbound port's implementation_ref names; refused unless exactly a class."""
    path, symbol = split_coordinate(coordinate)
    if symbol is None:
        raise UnresolvedReference(
            "inbound port implementation_ref names no class; the composition cannot type-check "
            "the injected implementation without one",
            diagnostics={
                "implementation_ref": coordinate,
                "required_form": "<path>::<Class>",
            },
        )
    found = _top_level(_parse(repo_root, path), symbol)
    if len(found) != 1 or not isinstance(found[0], ast.ClassDef):
        raise UnresolvedReference(
            "inbound port implementation_ref does not name exactly one top-level class",
            diagnostics={"implementation_ref": coordinate},
        )
    return symbol


def _sdk_names(module: ast.Module) -> set[str]:
    """Local names bound to the Gate SDK's register_handler by a module-level import."""
    names = set()
    for node in module.body:
        if (
            isinstance(node, ast.ImportFrom)
            and (node.module or "").split(".")[0] == GATE_SDK_MODULE
        ):
            names |= {
                a.asname or a.name for a in node.names if a.name == _REGISTER_HANDLER
            }
    return names


def _registrations(scope: ast.AST, sdk_names: set[str]) -> list[str | None]:
    """Every action the scope registers through the SDK, in source order; non-literals are None."""
    found: list[str | None] = []
    for node in ast.walk(scope):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in sdk_names
        ):
            first = node.args[0] if node.args else None
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                found.append(first.value.strip().lower())
            else:
                found.append(None)
    return found


def verify_registration_callable(
    repo_root: Path,
    coordinate: str,
    *,
    adapter_ref: str,
    expected: Sequence[str],
    forbidden: Sequence[str],
) -> str:
    """The registration callable an inbound adapter's implementation_ref names, verified.

    It must be one top-level synchronous function taking exactly one required positional
    argument (the injected inbound implementation); every action it registers must be a
    string literal passed to the Gate SDK's ``register_handler``; and the registered set must
    equal the IR's actions for that port exactly, once each, with no forbidden action.
    """
    path, symbol = split_coordinate(coordinate)
    module = _parse(repo_root, path)
    sdk_names = _sdk_names(module)
    if symbol is None:
        holders = sorted(
            node.name
            for node in module.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and _registrations(node, sdk_names)
        )
        raise UnresolvedReference(
            "inbound adapter implementation_ref names a module, not the callable that registers "
            "its Gate handlers; a path-only coordinate does not determine a callable",
            diagnostics={
                "adapter_ref": adapter_ref,
                "implementation_ref": coordinate,
                "required_form": "<path>::<registration callable>",
                "observed_registering_functions": holders,
                "module_level_registrations": len(
                    _registrations(
                        ast.Module(
                            body=[
                                n
                                for n in module.body
                                if not isinstance(
                                    n,
                                    (
                                        ast.FunctionDef,
                                        ast.AsyncFunctionDef,
                                        ast.ClassDef,
                                    ),
                                )
                            ],
                            type_ignores=[],
                        ),
                        sdk_names,
                    )
                ),
            },
        )
    found = _top_level(module, symbol)
    if len(found) != 1 or not isinstance(found[0], ast.FunctionDef):
        raise UnresolvedReference(
            "inbound adapter registration callable is not exactly one synchronous top-level function",
            diagnostics={"adapter_ref": adapter_ref, "implementation_ref": coordinate},
        )
    func = found[0]
    args = func.args
    positional = args.posonlyargs + args.args
    required = len(positional) - len(args.defaults)
    if (
        required != 1
        or args.vararg is not None
        or any(default is None for default in args.kw_defaults)
    ):
        raise UnresolvedReference(
            "inbound adapter registration callable must take exactly one required argument",
            diagnostics={"adapter_ref": adapter_ref, "implementation_ref": coordinate},
        )
    if not sdk_names:
        raise UnresolvedReference(
            "inbound adapter module does not import register_handler from the Gate SDK",
            diagnostics={"adapter_ref": adapter_ref, "implementation_ref": coordinate},
        )
    registered = _registrations(func, sdk_names)
    literal = [a for a in _registrations(func, sdk_names) if a is not None]
    if len(literal) != len(registered):
        raise UnresolvedReference(
            "inbound adapter registers an action that is not a string literal; the registered "
            "surface cannot be verified",
            diagnostics={"adapter_ref": adapter_ref, "implementation_ref": coordinate},
        )
    registered_literal: list[str] = literal
    duplicates = sorted(
        {a for a in registered_literal if registered_literal.count(a) > 1}
    )
    expected_set = {a.strip().lower() for a in expected}
    problems = {
        "registered_twice": duplicates,
        "missing": sorted(expected_set - set(registered_literal)),
        "extra": sorted(set(registered_literal) - expected_set),
        "forbidden": sorted(
            set(registered_literal) & {f.strip().lower() for f in forbidden}
        ),
    }
    if any(problems.values()):
        raise UnsatisfiedPrecondition(
            "inbound adapter does not register exactly the ImplementationIR's actions",
            diagnostics={
                "adapter_ref": adapter_ref,
                "implementation_ref": coordinate,
                **problems,
            },
        )
    return symbol


# ─────────────────────────────────────────────────────────────────────────────
# Lowering: validated ImplementationIR -> structured Python target payload
# ─────────────────────────────────────────────────────────────────────────────


def package_name(product_ref: str) -> str:
    name = re.sub(r"[^0-9A-Za-z]+", "_", product_ref).strip("_").lower()
    name = f"{name}_node" if name else ""
    if not _is_identifier(name):
        raise UnresolvedReference(
            "product identity yields no legal Python package name",
            diagnostics={"product_ref": product_ref},
        )
    return name


# Behavior-contract kinds this lowering can execute, keyed by admitted kind. A kind enters this
# table only together with (a) its admission by the canonical owner and (b) a target binding map
# that determines its Python lowering. At every revision this compiler pins, no behavior-contract
# kind is admitted (Quantum-L9/.github v3.30.0 RELEASE_VALIDATION; ADR-027) and
# l9.binding/python-gate-node@1 maps no behavior construct, so the table is empty by authority,
# not by omission: an entry added without both would generate behavior no semantics determine.
SUPPORTED_BEHAVIOR_KINDS: Mapping[str, Any] = {}


def behavior_dependencies(ir: Mapping[str, Any]) -> list[dict]:
    """The exact behavior-contract dependency closure of *ir*: ``provenance.behavior_contracts``.

    Returned as ``{ref, digest}`` pairs in IR order, so every target artifact can bind the same
    coordinates its ImplementationIR was validated against (semantic_dependency_model.yaml
    ``implementation_ir``: a changed contract digest makes target artifacts stale).
    """
    entries = (ir.get("provenance") or {}).get("behavior_contracts") or []
    return [
        {"ref": e.get("ref"), "digest": e.get("digest")}
        for e in entries
        if isinstance(e, Mapping)
    ]


def _refuse_undetermined_behavior(
    ir: Mapping[str, Any],
    binding: Mapping[str, Any],
    behavior_contracts: Sequence[Mapping[str, Any]],
) -> None:
    """Refuse every generable action behavior whose Python lowering is not determined.

    Generable behavior is lowered only for a behavior-contract kind in
    ``SUPPORTED_BEHAVIOR_KINDS``. A generable action is never re-routed to a bound implementation:
    the refusal names each action, its contract coordinate and digest, the binding, and exactly
    what is missing, so the owner of the missing semantics is identifiable.
    """
    digests = {e["ref"]: e["digest"] for e in behavior_contracts}
    generable = [
        a
        for a in ir["interfaces"]["actions"]
        if a["behavior"]["disposition"] == "generable"
    ]
    if not generable:
        return
    refused = []
    for action in generable:
        ref = action["behavior"].get("behavior_contract_ref")
        missing = []
        if ref is None:
            missing.append("behavior_contract_ref")
        elif ref not in digests:
            missing.append("provenance.behavior_contracts entry")
        missing.append("admitted behavior-contract kind with a Python lowering")
        refused.append(
            {
                "action_ref": action["action_ref"],
                "behavior_contract_ref": ref,
                "behavior_contract_digest": digests.get(ref),
                "missing": missing,
            }
        )
    raise LoweringUnavailable(
        "generable action behavior is not determined for this target: no admitted "
        "behavior-contract kind has a Python lowering under this binding, and a generable "
        "action is never satisfied by a bound implementation",
        diagnostics={
            "binding_ref": (ir.get("target") or {}).get("binding_ref"),
            "binding_semantic_profile": (binding.get("target") or {}).get(
                "semantic_profile"
            ),
            "supported_behavior_kinds": sorted(SUPPORTED_BEHAVIOR_KINDS),
            "actions": refused,
        },
    )


def lower_python_node(
    ir: Mapping[str, Any],
    *,
    binding: Mapping[str, Any],
    repo_root: Path,
    implementation_roots: Sequence[Any],
    ir_digest: str,
    compiler_version: str,
) -> dict:
    """The structured target payload for one Node package; refuses anything undetermined.

    *ir* must already be the validated, realizable Stage 14 output: this function executes its
    dispositions and never reclassifies them.
    """
    target = binding.get("target") or {}
    maps = binding.get("maps") or {}
    if target.get("technology") != TARGET_TECHNOLOGY or target.get(
        "transport_technology"
    ) not in ({TRANSPORT_TECHNOLOGY} | REPLAY_TRANSPORT_TECHNOLOGIES):
        raise LoweringUnavailable(
            "no Python Gate Node lowering exists for this binding's technologies",
            diagnostics={"target": dict(target)},
        )
    for key in (
        "composition_root",
        "inbound_interface_action",
        "consequential_operation",
    ):
        if not maps.get(key):
            raise LoweringUnavailable(
                f"target binding does not map {key}", diagnostics={"map": key}
            )
    product_ref = ir["subject"]["product_ref"]
    actions = ir["interfaces"]["actions"]
    forbidden = list(ir["interfaces"]["forbidden_actions"])
    ports = {p["port_ref"]: p for p in ir["ports"]}
    root = (ir.get("composition") or {}).get("root") or {}
    if root.get("disposition") != "generable":
        raise UnsatisfiedPrecondition(
            "composition root is not generable", diagnostics={"root": dict(root)}
        )
    behavior_contracts = behavior_dependencies(ir)
    _refuse_undetermined_behavior(ir, binding, behavior_contracts)
    inbound: list[dict] = []
    for port_ref in [p["port_ref"] for p in ir["ports"] if p["direction"] == "inbound"]:
        routed = [a for a in actions if a["inbound_port_ref"] == port_ref]
        if not routed:
            continue
        port = ports[port_ref]
        if port["disposition"] != "bound":
            raise UnsatisfiedPrecondition(
                "inbound port routing actions is not bound",
                diagnostics={"port_ref": port_ref},
            )
        for action in routed:
            if (
                action["behavior"].get("disposition") != "bound"
                or action["behavior"].get("implementation_ref")
                != port["implementation_ref"]
            ):
                raise UnsatisfiedPrecondition(
                    "action behavior is not bound to its inbound port implementation",
                    diagnostics={"action_ref": action["action_ref"]},
                )
        adapters = [
            a
            for a in ir["adapters"]
            if a["realizes_port_ref"] == port_ref and a["disposition"] == "bound"
        ]
        if len(adapters) != 1:
            raise AmbiguousSemantics(
                "an inbound port routing actions needs exactly one bound inbound adapter",
                diagnostics={
                    "port_ref": port_ref,
                    "adapters": [a["adapter_ref"] for a in adapters],
                },
            )
        adapter = adapters[0]
        impl_path, _ = split_coordinate(port["implementation_ref"])
        adapter_path, _ = split_coordinate(adapter["implementation_ref"])
        inbound.append(
            {
                "port_ref": port_ref,
                "adapter_ref": adapter["adapter_ref"],
                "implementation_module": module_for_source(
                    impl_path, repo_root, implementation_roots
                ),
                "implementation_class": verify_bound_class(
                    repo_root, port["implementation_ref"]
                ),
                "implementation_ref": port["implementation_ref"],
                "registration_module": module_for_source(
                    adapter_path, repo_root, implementation_roots
                ),
                "registration_callable": verify_registration_callable(
                    repo_root,
                    adapter["implementation_ref"],
                    adapter_ref=adapter["adapter_ref"],
                    expected=[a["action_ref"] for a in routed],
                    forbidden=forbidden,
                ),
                "registration_ref": adapter["implementation_ref"],
                "actions": [a["action_ref"] for a in routed],
            }
        )
    routed_all = [a for entry in inbound for a in entry["actions"]]
    if sorted(routed_all) != sorted(a["action_ref"] for a in actions):
        raise UnsatisfiedPrecondition(
            "not every ImplementationIR action reaches a bound inbound registration",
            diagnostics={
                "actions": [a["action_ref"] for a in actions],
                "routed": routed_all,
            },
        )
    package = package_name(product_ref)
    bound_roots = {
        entry[key].split(".")[0]
        for entry in inbound
        for key in ("implementation_module", "registration_module")
    }
    if package in bound_roots:
        raise AmbiguousSemantics(
            "generated package name collides with a bound product package",
            diagnostics={"package": package},
        )
    return {
        "package": package,
        "product_ref": product_ref,
        "binding_ref": ir["target"]["binding_ref"],
        "authority_revision": ir["authority"]["authority_revision"],
        "implementation_ir_digest": ir_digest,
        "compiler_version": compiler_version,
        "actions": [a["action_ref"] for a in actions],
        "consequential_actions": [
            a["action_ref"] for a in actions if a["consequential"]
        ],
        "forbidden_actions": forbidden,
        "behavior_contracts": behavior_contracts,
        "inbound": inbound,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Rendering: structured payload -> Python source through ast (no string templating of code)
# ─────────────────────────────────────────────────────────────────────────────


def _dotted(name: str) -> str:
    if not all(_is_identifier(part) for part in name.split(".")):
        raise RenderFailed(
            "refusing to render a non-identifier import path",
            diagnostics={"name": name},
        )
    return name


def _name(identifier: str) -> ast.Name:
    if not _is_identifier(identifier):
        raise RenderFailed(
            "refusing to render a non-identifier name", diagnostics={"name": identifier}
        )
    return ast.Name(id=identifier, ctx=ast.Load())


def _const(value: Any) -> ast.expr:
    if isinstance(value, (list, tuple)):
        return ast.Tuple(elts=[_const(v) for v in value], ctx=ast.Load())
    if value is None or isinstance(value, (str, int, bool)):
        return ast.Constant(value=value)
    raise RenderFailed(
        "unsupported constant", diagnostics={"type": type(value).__name__}
    )


def _assign(name: str, value: Any) -> ast.Assign:
    return ast.Assign(targets=[ast.Name(id=name, ctx=ast.Store())], value=_const(value))


def _call(func: str, *args: ast.expr, **kwargs: ast.expr) -> ast.Call:
    return ast.Call(
        func=_name(func),
        args=list(args),
        keywords=[ast.keyword(arg=k, value=v) for k, v in kwargs.items()],
    )


def _raise(exc: str, message: str, *args: ast.expr) -> ast.Raise:
    return ast.Raise(exc=_call(exc, ast.Constant(value=message), *args), cause=None)


def _docstring(text: str) -> ast.Expr:
    return ast.Expr(value=ast.Constant(value=text))


def _composition_module(payload: Mapping[str, Any]) -> ast.Module:
    inbound = payload["inbound"]
    body: list[ast.stmt] = [
        _docstring(
            f"Gate Node composition root for {payload['product_ref']!r}.\n\n"
            "Generated by l9-semantic-compiler Stage 15 (target_artifacts) through "
            f"{payload['binding_ref']} from ImplementationIR {payload['implementation_ir_digest']}.\n"
            f"Authority: {payload['authority_revision']} (candidate, not admitted). "
            "Do not edit: regenerate.\n\n"
            "Product behavior is bound, not generated: each inbound implementation is injected by "
            "the caller and its Gate handlers are registered by the product's own bound adapter.\n"
        ),
        ast.ImportFrom(
            module="__future__", names=[ast.alias(name="annotations")], level=0
        ),
        ast.ImportFrom(
            module=GATE_SDK_MODULE,
            names=[
                ast.alias(name=n)
                for n in (
                    "LifecycleHook",
                    "NodeRuntimeConfig",
                    "clear_handlers",
                    "create_node_app",
                    "registered_actions",
                )
            ],
            level=0,
        ),
        ast.Import(names=[ast.alias(name="fastapi")]),
    ]
    imports = []
    for index, entry in enumerate(inbound):
        imports.append(
            (
                entry["implementation_module"],
                entry["implementation_class"],
                f"_Inbound{index}",
            )
        )
        imports.append(
            (
                entry["registration_module"],
                entry["registration_callable"],
                f"_register_inbound_{index}",
            )
        )
    for module, name, alias in sorted(imports):
        body.append(
            ast.ImportFrom(
                module=_dotted(module),
                names=[ast.alias(name=name, asname=alias)],
                level=0,
            )
        )
    body += [
        _assign("PRODUCT_REF", payload["product_ref"]),
        _assign("TARGET_BINDING", payload["binding_ref"]),
        _assign("IMPLEMENTATION_IR_DIGEST", payload["implementation_ir_digest"]),
        _assign("ACTIONS", payload["actions"]),
        _assign("CONSEQUENTIAL_ACTIONS", payload["consequential_actions"]),
        _assign("FORBIDDEN_ACTIONS", payload["forbidden_actions"]),
        _assign(
            "BOUND_IMPLEMENTATIONS",
            [
                [e["port_ref"], e["implementation_ref"], e["registration_ref"]]
                for e in inbound
            ],
        ),
    ]
    # runtime_config(config): the binding owns the action surface and the idempotency requirement.
    body.append(
        ast.FunctionDef(
            name="runtime_config",
            args=ast.arguments(
                posonlyargs=[],
                args=[ast.arg(arg="config", annotation=_name("NodeRuntimeConfig"))],
                vararg=None,
                kwonlyargs=[],
                kw_defaults=[],
                kwarg=None,
                defaults=[],
            ),
            body=[
                _docstring(
                    "Return *config* with exactly this Node's actions allowed and idempotency "
                    "required for exactly its consequential actions."
                ),
                ast.Return(
                    value=ast.Call(
                        func=ast.Attribute(
                            value=_name("NodeRuntimeConfig"),
                            attr="model_validate",
                            ctx=ast.Load(),
                        ),
                        args=[
                            ast.Dict(
                                keys=[
                                    None,
                                    ast.Constant("allowed_actions"),
                                    ast.Constant("require_idempotency_for_actions"),
                                ],
                                values=[
                                    ast.Call(
                                        func=ast.Attribute(
                                            value=_name("config"),
                                            attr="model_dump",
                                            ctx=ast.Load(),
                                        ),
                                        args=[],
                                        keywords=[],
                                    ),
                                    _name("ACTIONS"),
                                    _name("CONSEQUENTIAL_ACTIONS"),
                                ],
                            )
                        ],
                        keywords=[],
                    )
                ),
            ],
            decorator_list=[],
            returns=_name("NodeRuntimeConfig"),
        )
    )
    params = [
        ast.arg(arg=f"inbound_{i}", annotation=_name(f"_Inbound{i}"))
        for i in range(len(inbound))
    ]
    create_body: list[ast.stmt] = [
        _docstring(
            "Compose the Gate Node: verify each injected inbound implementation, register its "
            "handlers through the product's bound adapter, verify the registered action surface "
            "equals ACTIONS exactly, and build the app with the binding's runtime configuration."
        )
    ]
    for i in range(len(inbound)):
        create_body.append(
            ast.If(
                test=ast.UnaryOp(
                    op=ast.Not(),
                    operand=_call(
                        "isinstance", _name(f"inbound_{i}"), _name(f"_Inbound{i}")
                    ),
                ),
                body=[
                    _raise(
                        "TypeError",
                        f"inbound_{i} must be an instance of the bound implementation",
                    )
                ],
                orelse=[],
            )
        )
    create_body += [
        ast.Assign(
            targets=[ast.Name(id="effective", ctx=ast.Store())],
            value=_call("runtime_config", _name("config")),
        ),
        ast.Expr(value=_call("clear_handlers")),
        *[
            ast.Expr(value=_call(f"_register_inbound_{i}", _name(f"inbound_{i}")))
            for i in range(len(inbound))
        ],
        ast.If(
            test=ast.Compare(
                left=_call("registered_actions"),
                ops=[ast.NotEq()],
                comparators=[_call("tuple", _call("sorted", _name("ACTIONS")))],
            ),
            body=[
                ast.Assign(
                    targets=[ast.Name(id="registered", ctx=ast.Store())],
                    value=_call("registered_actions"),
                ),
                ast.Expr(value=_call("clear_handlers")),
                _raise(
                    "RuntimeError",
                    "registered Gate actions differ from the ImplementationIR actions",
                    _name("registered"),
                ),
            ],
            orelse=[],
        ),
        ast.Return(
            value=_call(
                "create_node_app",
                config=_name("effective"),
                lifecycle_hook=_name("lifecycle_hook"),
            )
        ),
    ]
    body.append(
        ast.FunctionDef(
            name="create_app",
            args=ast.arguments(
                posonlyargs=[],
                args=params,
                vararg=None,
                kwonlyargs=[
                    ast.arg(arg="config", annotation=_name("NodeRuntimeConfig")),
                    ast.arg(
                        arg="lifecycle_hook",
                        annotation=ast.BinOp(
                            left=_name("LifecycleHook"),
                            op=ast.BitOr(),
                            right=ast.Constant(None),
                        ),
                    ),
                ],
                kw_defaults=[None, ast.Constant(None)],
                kwarg=None,
                defaults=[],
            ),
            body=create_body,
            decorator_list=[],
            returns=ast.Attribute(
                value=_name("fastapi"), attr="FastAPI", ctx=ast.Load()
            ),
        )
    )
    return ast.Module(body=body, type_ignores=[])


def _init_module(payload: Mapping[str, Any]) -> ast.Module:
    return ast.Module(
        body=[
            _docstring(
                f"Generated Gate Node package for {payload['product_ref']!r}. Do not edit: regenerate."
            ),
            ast.ImportFrom(
                module="composition",
                names=[
                    ast.alias(name=n)
                    for n in (
                        "ACTIONS",
                        "CONSEQUENTIAL_ACTIONS",
                        "FORBIDDEN_ACTIONS",
                        "create_app",
                        "runtime_config",
                    )
                ],
                level=1,
            ),
            _assign(
                "__all__",
                [
                    "ACTIONS",
                    "CONSEQUENTIAL_ACTIONS",
                    "FORBIDDEN_ACTIONS",
                    "create_app",
                    "runtime_config",
                ],
            ),
        ],
        type_ignores=[],
    )


def _env_get(name: ast.expr) -> ast.Call:
    return ast.Call(
        func=ast.Attribute(
            value=ast.Attribute(value=_name("os"), attr="environ", ctx=ast.Load()),
            attr="get",
            ctx=ast.Load(),
        ),
        args=[name],
        keywords=[],
    )


def _argument(value: Mapping[str, Any]) -> ast.expr:
    if "ref" in value:
        return _name(f"obj_{value['ref']}")
    if "env" in value:
        read = _call("_required_env", ast.Constant(value["env"]))
        if value.get("encoding"):
            return ast.Call(
                func=ast.Attribute(value=read, attr="encode", ctx=ast.Load()),
                args=[ast.Constant(value["encoding"])],
                keywords=[],
            )
        return read
    return _const(value["value"])


def _no_args() -> ast.arguments:
    return ast.arguments(
        posonlyargs=[],
        args=[],
        vararg=None,
        kwonlyargs=[],
        kw_defaults=[],
        kwarg=None,
        defaults=[],
    )


def _asgi_module(payload: Mapping[str, Any]) -> ast.Module:
    """Server entrypoint: construct the declared objects, then compose through ``create_app``.

    Every constructor, argument and environment name comes from the RepositorySpec ``node_runtime``
    block as resolved by ``node_birth.resolve_node_runtime``; nothing is defaulted.
    """
    runtime = payload["runtime"]
    objects = runtime["objects"]
    # Strict type checking rejects a constructed generic object whose type parameters nothing solves,
    # and how many parameters an external class has is not known here. Such an object is declared
    # ``Any``: the entrypoint only passes it on. Every other object keeps its inferred type.
    untyped = [o["kind"] == "external" or o.get("generic", False) for o in objects]
    required = [e["name"] for e in runtime["environment"]]
    imports = sorted(
        (_dotted(o["module"]), o["symbol"], f"_Construct_{o['id']}") for o in objects
    )
    required_env_args = _no_args()
    required_env_args.args = [ast.arg(arg="name", annotation=_name("str"))]
    body: list[ast.stmt] = [
        _docstring(
            f"Gate Node server entrypoint for {payload['product_ref']!r}.\n\n"
            "Generated by l9-semantic-compiler from the RepositorySpec node_runtime declaration "
            f"and ImplementationIR {payload['implementation_ir_digest']}. Do not edit: regenerate.\n\n"
            "Serve with an ASGI server in factory mode, naming build_app in this module.\n"
        ),
        ast.ImportFrom(
            module="__future__", names=[ast.alias(name="annotations")], level=0
        ),
        ast.Import(names=[ast.alias(name="os")]),
        *(
            [ast.ImportFrom(module="typing", names=[ast.alias(name="Any")], level=0)]
            if any(untyped)
            else []
        ),
        ast.Import(names=[ast.alias(name="fastapi")]),
        ast.ImportFrom(
            module=GATE_SDK_MODULE,
            names=[ast.alias(name="get_runtime_config")],
            level=0,
        ),
        *[
            ast.ImportFrom(
                module=module, names=[ast.alias(name=name, asname=alias)], level=0
            )
            for module, name, alias in imports
        ],
        ast.ImportFrom(
            module="composition", names=[ast.alias(name="create_app")], level=1
        ),
        _assign("REQUIRED_ENVIRONMENT", required),
        ast.FunctionDef(
            name="_required_env",
            args=required_env_args,
            body=[
                ast.Assign(
                    targets=[ast.Name(id="value", ctx=ast.Store())],
                    value=_env_get(_name("name")),
                ),
                ast.If(
                    test=ast.UnaryOp(op=ast.Not(), operand=_name("value")),
                    body=[
                        _raise(
                            "RuntimeError",
                            "required environment variable is not set",
                            _name("name"),
                        )
                    ],
                    orelse=[],
                ),
                ast.Return(value=_name("value")),
            ],
            decorator_list=[],
            returns=_name("str"),
        ),
    ]
    build: list[ast.stmt] = [
        _docstring(
            "Construct the declared objects in declaration order and compose the Gate Node app. "
            "Every required environment variable is checked before anything is constructed."
        ),
        ast.Assign(
            targets=[ast.Name(id="missing", ctx=ast.Store())],
            value=ast.ListComp(
                elt=_name("name"),
                generators=[
                    ast.comprehension(
                        target=ast.Name(id="name", ctx=ast.Store()),
                        iter=_name("REQUIRED_ENVIRONMENT"),
                        ifs=[
                            ast.UnaryOp(op=ast.Not(), operand=_env_get(_name("name")))
                        ],
                        is_async=0,
                    )
                ],
            ),
        ),
        ast.If(
            test=_name("missing"),
            body=[
                _raise(
                    "RuntimeError",
                    "required environment variables are not set",
                    _name("missing"),
                )
            ],
            orelse=[],
        ),
    ]
    for obj, is_untyped in zip(objects, untyped, strict=True):
        target = ast.Name(id=f"obj_{obj['id']}", ctx=ast.Store())
        constructed = ast.Call(
            func=_name(f"_Construct_{obj['id']}"),
            args=[_argument(a) for a in obj["args"]],
            keywords=[ast.keyword(arg=k, value=_argument(v)) for k, v in obj["kwargs"]],
        )
        build.append(
            ast.AnnAssign(
                target=target, annotation=_name("Any"), value=constructed, simple=1
            )
            if is_untyped
            else ast.Assign(targets=[target], value=constructed)
        )
    keywords = [ast.keyword(arg="config", value=_call("get_runtime_config"))]
    if runtime.get("lifecycle"):
        # The product declares its own startup object; the compiler only knows it is the hook.
        keywords.append(
            ast.keyword(
                arg="lifecycle_hook", value=_name(f"obj_{runtime['lifecycle']}")
            )
        )
    build.append(
        ast.Return(
            value=ast.Call(
                func=_name("create_app"),
                args=[_name(f"obj_{root}") for root in runtime["inbound"]],
                keywords=keywords,
            )
        )
    )
    body.append(
        ast.FunctionDef(
            name="build_app",
            args=_no_args(),
            body=build,
            decorator_list=[],
            returns=ast.Attribute(
                value=_name("fastapi"), attr="FastAPI", ctx=ast.Load()
            ),
        )
    )
    return ast.Module(body=body, type_ignores=[])


_MODULES = {
    "composition": _composition_module,
    "__init__": _init_module,
    "asgi": _asgi_module,
}


# ─────────────────────────────────────────────────────────────────────────────
# Emission: ast -> source text that the organization lint preset accepts unchanged
# ─────────────────────────────────────────────────────────────────────────────
#
# The generated package is committed into the consumer repository, whose ``make check`` runs
# ``ruff check`` and ``ruff format --check`` under the Core python-tooling preset (l9-ci-core
# ``presets/python-tooling/ruff.toml``: line-length 100, lint E, F, B, I and UP). ``ast.unparse``
# is not formatter-stable (single quotes, no wrapping, no import sections), so the modules are
# printed by this emitter instead: isort sections and order, double quotes, the formatter's
# right-hand split with a trailing comma when a bracket is exploded, and its blank-line rules.
# It prints exactly the ast the builders return, so only layout and import order differ from
# ``ast.unparse``; every name, constant and digest is the same node, and ``render_python`` still
# compiles the result before returning it. No formatter is run.
_LINE_LENGTH = 100
_INDENT = "    "
_ImportNode = ast.Import | ast.ImportFrom


class _Group:
    """A bracketed, comma-delimited sequence; ``optional`` brackets print only when split.

    ``collection`` marks a literal (tuple, dict): once split, a literal with a comma is exploded one
    item per line even when its items would fit on one line, as the formatter does for a bracket
    that opens an atom. Call arguments and parameters are not literals and stay on one line when
    they fit.
    """

    __slots__ = (
        "opening",
        "items",
        "closing",
        "one_tuple",
        "optional",
        "delimited",
        "collection",
    )

    def __init__(
        self,
        opening: str,
        items: Sequence[tuple],
        closing: str,
        *,
        one_tuple: bool = False,
        optional: bool = False,
        delimited: bool = True,
        collection: bool = False,
    ) -> None:
        self.opening = opening
        self.items = tuple(items)
        self.closing = closing
        self.one_tuple = one_tuple
        self.optional = optional
        self.delimited = delimited
        self.collection = collection


def _unsupported(node: ast.AST) -> RenderFailed:
    return RenderFailed(
        "the emitter has no layout for this node",
        diagnostics={"node": type(node).__name__},
    )


def _string(value: str) -> str:
    """A string literal in the formatter's preferred quotes (double unless that adds escapes)."""
    quote = "'" if value.count('"') > value.count("'") else '"'
    out = []
    for ch in value:
        if ch == "\\":
            out.append("\\\\")
        elif ch == quote:
            out.append("\\" + ch)
        elif ch in "\n\r\t":
            out.append({"\n": "\\n", "\r": "\\r", "\t": "\\t"}[ch])
        elif not ch.isprintable():
            out.append(repr(ch)[1:-1])
        else:
            out.append(ch)
    return quote + "".join(out) + quote


def _flat(seq: tuple) -> str:
    parts = []
    for part in seq:
        if isinstance(part, _Group):
            body = ", ".join(_flat(item) for item in part.items)
            if part.one_tuple:
                body += ","
            parts.append(body if part.optional else part.opening + body + part.closing)
        else:
            parts.append(part)
    return "".join(parts)


def _seq(node: ast.expr) -> tuple:
    """The segments of one expression: text and the bracket groups the formatter may split."""
    if isinstance(node, ast.Constant):
        if isinstance(node.value, str):
            return (_string(node.value),)
        if node.value is None or isinstance(node.value, (bool, int)):
            return (repr(node.value),)
        raise _unsupported(node)
    if isinstance(node, ast.Name):
        return (node.id,)
    if isinstance(node, ast.Attribute):
        return (*_seq(node.value), "." + node.attr)
    if isinstance(node, ast.Call):
        items = [_seq(arg) for arg in node.args]
        for kw in node.keywords:
            items.append(
                ("**", *_seq(kw.value))
                if kw.arg is None
                else (kw.arg + "=", *_seq(kw.value))
            )
        return (*_seq(node.func), _Group("(", items, ")"))
    if isinstance(node, ast.Tuple):
        return (
            _Group(
                "(",
                [_seq(e) for e in node.elts],
                ")",
                one_tuple=len(node.elts) == 1,
                collection=True,
            ),
        )
    if isinstance(node, ast.Dict):
        items = [
            ("**", *_seq(v)) if k is None else (*_seq(k), ": ", *_seq(v))
            for k, v in zip(node.keys, node.values, strict=True)
        ]
        return (_Group("{", items, "}", collection=True),)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return ("not ", *_seq(node.operand))
    if (
        isinstance(node, ast.Compare)
        and len(node.ops) == 1
        and isinstance(node.ops[0], ast.NotEq)
    ):
        return (*_seq(node.left), " != ", *_seq(node.comparators[0]))
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return (*_seq(node.left), " | ", *_seq(node.right))
    if isinstance(node, ast.ListComp) and len(node.generators) == 1:
        gen = node.generators[0]
        body: tuple = (
            *_seq(node.elt),
            " for ",
            *_seq(gen.target),
            " in ",
            *_seq(gen.iter),
        )
        for cond in gen.ifs:
            body = (*body, " if ", *_seq(cond))
        return (_Group("[", [body], "]", delimited=False),)
    raise _unsupported(node)


def _lines(seq: tuple, depth: int) -> list[str]:
    """Print one logical line; split at its last bracket (the right-hand split) when too long."""
    pad = _INDENT * depth
    flat = pad + _flat(seq)
    if len(flat) <= _LINE_LENGTH:
        return [flat]
    index = max((i for i, p in enumerate(seq) if isinstance(p, _Group)), default=None)
    if index is None or not seq[index].items:
        return [flat]
    group = seq[index]
    body = _body(group, depth + 1)
    if group.optional and any(len(line) > _LINE_LENGTH for line in body):
        return [flat]  # parentheses that would not make the value fit are not added
    head = pad + _flat(seq[:index]) + group.opening
    tail = pad + group.closing + _flat(seq[index + 1 :])
    return [head, *body, tail]


def _body(group: _Group, depth: int) -> list[str]:
    joined = _INDENT * depth + ", ".join(_flat(item) for item in group.items)
    if group.one_tuple:
        joined += ","
    if not group.delimited:
        return [joined]
    explode = group.collection and (len(group.items) > 1 or group.one_tuple)
    if not explode and len(joined) <= _LINE_LENGTH:
        return [joined]
    if len(group.items) == 1 and not group.one_tuple:
        return _lines(
            group.items[0], depth
        )  # no delimiter to split at: split the item itself
    lines: list[str] = []
    for item in group.items:
        lines += _lines((*item, ","), depth)
    return lines


def _parenthesizable(value: ast.expr) -> tuple:
    """A value the formatter may wrap in parentheses when it has no bracket of its own to split."""
    seq = _seq(value)
    if isinstance(seq[-1], _Group):
        return seq
    return (_Group("(", [seq], ")", optional=True, delimited=False),)


def _docstring_lines(text: str, depth: int) -> list[str]:
    pad = _INDENT * depth
    body = text.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
    body = "\n".join(line.rstrip() for line in body.split("\n"))
    if "\n" not in body.rstrip("\n"):
        body = body.rstrip(
            "\n"
        )  # one line of content: the closing quotes stay on that line
    if body.endswith('"'):
        body += " "
    parts = body.split("\n")
    lines = []
    for index, part in enumerate(parts):
        content = (
            ('"""' if index == 0 else "")
            + part
            + ('"""' if index == len(parts) - 1 else "")
        )
        lines.append(pad + content if content else "")
    return lines


def _parameters(args: ast.arguments) -> list[tuple]:
    if args.posonlyargs or args.vararg or args.kwarg:
        raise RenderFailed(
            "the emitter has no layout for this signature", diagnostics={}
        )

    def one(arg: ast.arg, default: ast.expr | None) -> tuple:
        if arg.annotation is None:
            head: tuple = (arg.arg,)
            return head if default is None else (*head, "=", *_seq(default))
        head = (arg.arg, ": ", *_seq(arg.annotation))
        return head if default is None else (*head, " = ", *_seq(default))

    positional = args.args
    defaults = [None] * (len(positional) - len(args.defaults)) + list(args.defaults)
    params = [one(a, d) for a, d in zip(positional, defaults, strict=True)]
    if args.kwonlyargs:
        params.append(("*",))
        params += [
            one(a, d) for a, d in zip(args.kwonlyargs, args.kw_defaults, strict=True)
        ]
    return params


def _statement(node: ast.stmt, depth: int) -> list[str]:
    if isinstance(node, ast.Expr):
        return _lines(_seq(node.value), depth)
    if isinstance(node, ast.Assign) and len(node.targets) == 1:
        return _lines(
            (*_seq(node.targets[0]), " = ", *_parenthesizable(node.value)), depth
        )
    if isinstance(node, ast.AnnAssign) and node.value is not None:
        left = (*_seq(node.target), ": ", *_seq(node.annotation), " = ")
        return _lines((*left, *_parenthesizable(node.value)), depth)
    if isinstance(node, ast.Return):
        if node.value is None:
            return [_INDENT * depth + "return"]
        return _lines(("return ", *_parenthesizable(node.value)), depth)
    if isinstance(node, ast.Raise) and node.exc is not None and node.cause is None:
        return _lines(("raise ", *_seq(node.exc)), depth)
    if isinstance(node, ast.If) and not node.orelse:
        return [
            *_lines(("if ", *_seq(node.test), ":"), depth),
            *_block(node.body, depth + 1),
        ]
    if isinstance(node, ast.FunctionDef) and not node.decorator_list:
        returns = (" -> ", *_seq(node.returns)) if node.returns is not None else ()
        header = (
            "def " + node.name,
            _Group("(", _parameters(node.args), ")"),
            *returns,
            ":",
        )
        return [*_lines(header, depth), *_block(node.body, depth + 1)]
    raise _unsupported(node)


def _is_docstring(node: ast.stmt) -> bool:
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )


def _block(body: Sequence[ast.stmt], depth: int) -> list[str]:
    lines: list[str] = []
    for position, node in enumerate(body):
        if position == 0 and _is_docstring(node):
            lines += _docstring_lines(node.value.value, depth)  # type: ignore[attr-defined]
        else:
            lines += _statement(node, depth)
    return lines


def _natural(text: str) -> tuple:
    return tuple(
        (0, int(part), "") if part.isdigit() else (1, 0, part)
        for part in re.split(r"(\d+)", text)
        if part
    )


def _member_key(alias: ast.alias) -> tuple:
    """isort's member order: CONSTANTS, then Classes, then everything else; case-insensitive."""
    name = alias.name
    if name.isupper() and len(name) > 1:
        rank = 0
    elif name[:1].isupper():
        rank = 1
    else:
        rank = 2
    return (rank, _natural(name.lower()), _natural(name), alias.asname or "")


def _import_section(node: _ImportNode, first_party: frozenset[str]) -> int:
    if isinstance(node, ast.ImportFrom) and node.level:
        return 4  # local folder
    module = node.module if isinstance(node, ast.ImportFrom) else node.names[0].name
    top = (module or "").split(".")[0]
    if top == "__future__":
        return 0
    if top in sys.stdlib_module_names:
        return 1
    if top in first_party:
        return 3
    return 2  # third party


def _import_lines(node: _ImportNode) -> list[str]:
    def alias(a: ast.alias) -> str:
        return a.name if a.asname is None else f"{a.name} as {a.asname}"

    if isinstance(node, ast.Import):
        return [f"import {alias(a)}" for a in node.names]
    module = "." * node.level + (node.module or "")
    names = sorted(node.names, key=_member_key)
    flat = f"from {module} import " + ", ".join(alias(a) for a in names)
    if len(flat) <= _LINE_LENGTH:
        return [flat]
    return [
        f"from {module} import (",
        *[f"{_INDENT}{alias(a)}," for a in names],
        ")",
    ]


def _import_block(
    imports: Sequence[_ImportNode], first_party: frozenset[str]
) -> list[str]:
    """isort's layout: sections in order, straight imports before from-imports, sorted by module."""
    sections: dict[int, list[_ImportNode]] = {}
    for node in imports:
        if isinstance(node, ast.Import) and len(node.names) != 1:
            raise _unsupported(node)
        sections.setdefault(_import_section(node, first_party), []).append(node)

    def key(node: _ImportNode) -> tuple:
        if isinstance(node, ast.Import):
            return (0, _natural(node.names[0].name.lower()), "", ())
        module = "." * node.level + (node.module or "")
        first = min((_member_key(a) for a in node.names), default=())
        return (1, _natural(module.lower()), module, first)

    lines: list[str] = []
    for section in sorted(sections):
        if lines:
            lines.append("")
        for node in sorted(sections[section], key=key):
            lines += _import_lines(node)
    return lines


def _emit_module(tree: ast.Module, first_party: frozenset[str]) -> str:
    """The module's source in the formatter's layout, with its imports in isort's order."""
    body = list(tree.body)
    lines: list[str] = []
    if body and _is_docstring(body[0]):
        lines += _docstring_lines(body.pop(0).value.value, 0)  # type: ignore[attr-defined]
    imports: list[_ImportNode] = []
    while body:
        head = body[0]
        if not isinstance(head, (ast.Import, ast.ImportFrom)):
            break
        imports.append(head)
        body.pop(0)
    if any(isinstance(n, (ast.Import, ast.ImportFrom)) for n in body):
        raise RenderFailed("imports must lead the generated module", diagnostics={})
    if imports:
        if lines:
            lines.append("")
        lines += _import_block(imports, first_party)
    previous: ast.stmt | None = None
    for node in body:
        if lines:
            compound = isinstance(node, ast.FunctionDef) or isinstance(
                previous, ast.FunctionDef
            )
            lines += [""] * (2 if compound else (1 if previous is None else 0))
        lines += _statement(node, 0)
        previous = node
    return "\n".join(lines) + "\n"


def _first_party(node: Mapping[str, Any]) -> frozenset[str]:
    """Top-level packages the node distribution ships: the generated package and bound sources."""
    tops = {node["package"]}
    for entry in node.get("inbound") or []:
        for key in ("implementation_module", "registration_module"):
            tops.add(entry[key].split(".")[0])
    runtime = node.get("runtime") or {}
    for obj in runtime.get("objects") or []:
        if obj.get("kind") == "product":
            tops.add(obj["module"].split(".")[0])
    return frozenset(tops)


def render_python(payload: Mapping[str, Any]) -> bytes:
    """Render one module of a lowered Node package; the source is re-parsed before it is returned."""
    kind = payload.get("module")
    builder = _MODULES.get(kind) if isinstance(kind, str) else None
    if builder is None:
        raise RenderFailed("unknown Python module kind", diagnostics={"module": kind})
    tree = ast.fix_missing_locations(builder(payload["node"]))
    text = _emit_module(tree, _first_party(payload["node"]))
    try:
        compile(text, f"<{kind}>", "exec", dont_inherit=True)
    except SyntaxError as exc:
        raise RenderFailed(
            "rendered Python is not valid source",
            diagnostics={"module": kind, "line": exc.lineno},
        ) from exc
    return text.encode("utf-8")


def node_modules(payload: Mapping[str, Any]) -> list[tuple[str, dict]]:
    """(relative path, render payload) for every generated module, in a stable order."""
    base = f"src/{payload['package']}"
    modules = [
        (f"{base}/__init__.py", {"module": "__init__", "node": dict(payload)}),
        (f"{base}/composition.py", {"module": "composition", "node": dict(payload)}),
    ]
    if payload.get("runtime") is not None:
        modules.append((f"{base}/asgi.py", {"module": "asgi", "node": dict(payload)}))
    return modules
