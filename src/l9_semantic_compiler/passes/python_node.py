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
TARGET_TECHNOLOGY = "python"
TRANSPORT_TECHNOLOGY = "gate-sdk"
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
    if not (repo_root / path).is_file():
        # Absent source is a different owner action from unparsable source: say which.
        raise UnresolvedReference(
            "bound implementation source names no existing file",
            diagnostics={"path": path, "missing": "file"},
        )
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


REQUEST_CONTRACT_MAP = "action_request_contract"


def _schema_refs(value: Any) -> set[str]:
    """Every ``$ref`` string a JSON Schema document carries, at any depth."""
    if isinstance(value, Mapping):
        found = {value["$ref"]} if isinstance(value.get("$ref"), str) else set()
        for child in value.values():
            found |= _schema_refs(child)
        return found
    if isinstance(value, list):
        return (
            set().union(*(_schema_refs(child) for child in value)) if value else set()
        )
    return set()


def lower_request_contracts(
    actions: Sequence[Mapping[str, Any]],
    maps: Mapping[str, Any],
    contract_schemas: Mapping[str, Mapping[str, Any]] | None,
) -> tuple[list[list[str]], list[Mapping[str, Any]], bool]:
    """The binding's ``action_request_contract`` map: validate each request against its contract.

    Determined only where the action's declared request contract is a target-owned JSON Schema
    document (its own ``$id``, verified by the target-contract closure) whose every ``$ref``
    resolves inside that verified set. Then validation is the schema's own semantics and nothing
    is invented. A contract in any other form names no validation semantics this binding can
    execute, so every such action is refused together, naming the contract, rather than built
    without the validation the binding requires. Returns ``(action, contract)`` pairs, the
    schema closure ordered by ``$id``, and whether any cross-document ``$ref`` needs a registry.
    """
    if not maps.get(REQUEST_CONTRACT_MAP):
        return [], [], False
    schemas = contract_schemas or {}
    pairs: list[list[str]] = []
    closure: dict[str, Mapping[str, Any]] = {}
    refused: list[dict[str, Any]] = []
    cross_document = False
    for action in actions:
        ref = action["request_contract_ref"]
        if ref not in schemas:
            refused.append(
                {
                    "action_ref": action["action_ref"],
                    "request_contract_ref": ref,
                    "missing": "a target-owned JSON Schema document whose $id is this contract",
                }
            )
            continue
        pairs.append([action["action_ref"], ref])
        pending = [ref]
        while pending:
            current = pending.pop()
            if current in closure:
                continue
            closure[current] = schemas[current]
            for target in sorted(_schema_refs(schemas[current])):
                document = target.split("#", 1)[0]
                if not document:
                    continue
                if document not in schemas:
                    refused.append(
                        {
                            "action_ref": action["action_ref"],
                            "request_contract_ref": ref,
                            "missing": f"$ref {target!r} resolves to no verified target contract",
                        }
                    )
                    continue
                cross_document = True
                pending.append(document)
    if refused:
        raise LoweringUnavailable(
            "request contract validation is not determined for this target: the binding "
            "requires every action request to be validated against its declared contract, and "
            "these contracts carry no validation semantics the binding can execute",
            diagnostics={
                "binding_map": REQUEST_CONTRACT_MAP,
                "binding_map_meaning": maps.get(REQUEST_CONTRACT_MAP),
                "actions": refused,
                "owner": "each contract's semantic owner (declare it as a JSON Schema with its "
                "$id), or Quantum-L9/.github (admit validation semantics for its format)",
            },
        )
    return pairs, [closure[k] for k in sorted(closure)], cross_document


def lower_python_node(
    ir: Mapping[str, Any],
    *,
    binding: Mapping[str, Any],
    repo_root: Path,
    implementation_roots: Sequence[Any],
    ir_digest: str,
    compiler_version: str,
    contract_schemas: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict:
    """The structured target payload for one Node package; refuses anything undetermined.

    *ir* must already be the validated, realizable Stage 14 output: this function executes its
    dispositions and never reclassifies them.
    """
    target = binding.get("target") or {}
    maps = binding.get("maps") or {}
    if (target.get("technology"), target.get("transport_technology")) != (
        TARGET_TECHNOLOGY,
        TRANSPORT_TECHNOLOGY,
    ):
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
    request_contracts, contract_closure, contract_registry = lower_request_contracts(
        actions, maps, contract_schemas
    )
    return {
        "request_contracts": request_contracts,
        "contract_schemas": contract_closure,
        "contract_registry": contract_registry,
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


def _json_const(value: Any) -> ast.expr:
    """A JSON value as a Python literal with its JSON types intact: arrays stay lists."""
    if isinstance(value, Mapping):
        if not all(isinstance(k, str) for k in value):
            raise RenderFailed("refusing to render a non-string JSON object key")
        return ast.Dict(
            keys=[ast.Constant(value=k) for k in value],
            values=[_json_const(v) for v in value.values()],
        )
    if isinstance(value, list):
        return ast.List(elts=[_json_const(v) for v in value], ctx=ast.Load())
    if value is None or isinstance(value, (str, int, float, bool)):
        return ast.Constant(value=value)
    raise RenderFailed(
        "unsupported JSON constant", diagnostics={"type": type(value).__name__}
    )


# Compiler-owned runtime for the binding's ``action_request_contract`` map. It carries no product
# string: contracts reach it only as the ``REQUEST_CONTRACTS`` / ``CONTRACT_SCHEMAS`` literals.
# A wrapper keeps the SDK's dispatch unchanged: ``functools.wraps`` exposes the bound handler's own
# signature, from whose arity constellation_node_sdk chooses ``(packet)`` or ``(org, payload, ...)``.
# A violation raises RequestContractViolation (a ValueError) before the bound handler runs. On the
# SDK's /v1/execute path it is returned as a ``failure`` packet naming that error type; how a
# violation is *rendered* to the caller is not determined by the binding map (see ADR-0011).
_REQUEST_VALIDATION_SOURCE = '''
class RequestContractViolation(ValueError):
    """A Gate request payload does not satisfy its action's declared request contract."""

    def __init__(self, action: str, contract_ref: str, errors: list[str]) -> None:
        super().__init__(
            f"request for {action!r} violates {contract_ref}: " + "; ".join(errors)
        )
        self.action = action
        self.contract_ref = contract_ref
        self.errors = errors


def _request_validator(contract_ref: str) -> Any:
    schema = _SCHEMAS[contract_ref]
    cls = jsonschema.validators.validator_for(
        schema, default=jsonschema.Draft202012Validator
    )
    cls.check_schema(schema)
    return cls(schema, **_REGISTRY)


def _validated(action: str, contract_ref: str, handler: Callable[..., Any]) -> Callable[..., Any]:
    arity = len(inspect.signature(handler).parameters)
    if arity == 0:
        raise TypeError(
            f"the handler for {action!r} accepts no request, so its declared request "
            f"contract {contract_ref} cannot be enforced"
        )
    validator = _request_validator(contract_ref)

    @functools.wraps(handler)
    def validated(*args: Any) -> Any:
        payload = args[0].payload if arity == 1 else args[1]
        errors = sorted(
            "/".join(str(part) for part in error.absolute_path) + ": " + error.message
            for error in validator.iter_errors(payload)
        )
        if errors:
            raise RequestContractViolation(action, contract_ref, errors)
        return handler(*args)

    return validated
'''

_REGISTRY_SOURCE = """
_REGISTRY: dict[str, Any] = {
    "registry": referencing.Registry().with_resources(
        (
            schema["$id"],
            referencing.Resource.from_contents(
                schema, default_specification=referencing.jsonschema.DRAFT202012
            ),
        )
        for schema in CONTRACT_SCHEMAS
    )
}
"""


def _request_validation_body(
    payload: Mapping[str, Any],
) -> tuple[list[ast.stmt], list[ast.stmt]]:
    """``(imports, definitions)`` realizing request validation; empty when none is required."""
    if not payload.get("request_contracts"):
        return [], []
    imports: list[ast.stmt] = [
        ast.Import(names=[ast.alias(name="functools")]),
        ast.Import(names=[ast.alias(name="inspect")]),
        ast.ImportFrom(
            module="collections.abc", names=[ast.alias(name="Callable")], level=0
        ),
        ast.ImportFrom(module="typing", names=[ast.alias(name="Any")], level=0),
        ast.Import(names=[ast.alias(name="jsonschema")]),
    ]
    if payload["contract_registry"]:
        imports += [
            ast.Import(names=[ast.alias(name="referencing")]),
            ast.Import(names=[ast.alias(name="referencing.jsonschema")]),
        ]
    data: list[ast.stmt] = [
        _assign("REQUEST_CONTRACTS", payload["request_contracts"]),
        ast.Assign(
            targets=[ast.Name(id="CONTRACT_SCHEMAS", ctx=ast.Store())],
            value=_json_const(list(payload["contract_schemas"])),
        ),
        *ast.parse(
            "_SCHEMAS: dict[str, Any] = {s['$id']: s for s in CONTRACT_SCHEMAS}"
        ).body,
    ]
    registry = (
        ast.parse(_REGISTRY_SOURCE).body
        if payload["contract_registry"]
        else ast.parse("_REGISTRY: dict[str, Any] = {}").body
    )
    return imports, [*data, *registry, *ast.parse(_REQUEST_VALIDATION_SOURCE).body]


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
    validation_imports, validation_defs = _request_validation_body(payload)
    sdk_names = [
        "LifecycleHook",
        "NodeRuntimeConfig",
        "clear_handlers",
        "create_node_app",
        "registered_actions",
    ]
    if validation_defs:
        sdk_names += ["get_handler", "register_handler"]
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
            names=[ast.alias(name=n) for n in sorted(sdk_names)],
            level=0,
        ),
        ast.Import(names=[ast.alias(name="fastapi")]),
        *validation_imports,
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
        *validation_defs,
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
        # action_request_contract: every registered handler validates its request first.
        *(
            ast.parse(
                "for _action, _contract in REQUEST_CONTRACTS:\n"
                "    register_handler(_action, _validated(_action, _contract, get_handler(_action)))\n"
            ).body
            if validation_defs
            else []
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
                f"Generated Gate Node package for {payload['product_ref']!r}. Do not edit: regenerate.\n"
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
    for obj in objects:
        build.append(
            ast.Assign(
                targets=[ast.Name(id=f"obj_{obj['id']}", ctx=ast.Store())],
                value=ast.Call(
                    func=_name(f"_Construct_{obj['id']}"),
                    args=[_argument(a) for a in obj["args"]],
                    keywords=[
                        ast.keyword(arg=k, value=_argument(v)) for k, v in obj["kwargs"]
                    ],
                ),
            )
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


def render_python(payload: Mapping[str, Any]) -> bytes:
    """Render one module of a lowered Node package; the source is re-parsed before it is returned."""
    kind = payload.get("module")
    builder = _MODULES.get(kind) if isinstance(kind, str) else None
    if builder is None:
        raise RenderFailed("unknown Python module kind", diagnostics={"module": kind})
    tree = ast.fix_missing_locations(builder(payload["node"]))
    text = ast.unparse(tree) + "\n"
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
