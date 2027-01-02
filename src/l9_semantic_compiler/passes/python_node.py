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

``l9.binding/python-gate-node@2`` (a candidate, read only under the behavior-contract gate) adds
generated behavior. An action whose behavior contract is lowered by ``passes/python_behavior.py`` is
registered here as a handler that binds the verified packet to that callable and returns its value;
the port objects it calls are injected at the composition root (docs/adr/0019). Before that call the
handler refuses a payload its declared request contract refuses (docs/adr/0039).

Nothing here writes product behavior. An obligation the IR and the product's declared source
coordinates do not determine is refused with the exact missing coordinate, never guessed.
Generated source is built as a structured target payload and rendered through ``ast``: every
product-derived string becomes an ``ast.Constant`` and every import path is validated as a
dotted Python identifier, so no semantic string is ever interpolated into code.
"""

from __future__ import annotations

import ast
import json
import keyword
import re
import sys
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path, PurePosixPath
from typing import Any, NamedTuple

from ..engine.canonical import digest
from ..engine.errors import (
    AmbiguousSemantics,
    InvalidTargetBinding,
    LoweringUnavailable,
    RenderFailed,
    UnresolvedReference,
    UnsatisfiedPrecondition,
)
from .payload_validation import request_judges

PYTHON_TARGET = "python"
# PEP 561: the empty file that tells a type checker to read the annotations of an installed package.
TYPE_MARKER = "py.typed"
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
    """Whether Python reads *name* as written. One it would normalize names something else."""
    return (
        isinstance(name, str)
        and name.isidentifier()
        and not keyword.iskeyword(name)
        and unicodedata.is_normalized("NFKC", name)
    )


def misread_names(names: Iterable[Any]) -> dict[str, str]:
    """The identifiers among *names* that Python reads as another one, and which.

    Python normalizes every identifier to NFKC, so U+FB01 (one letter, fi) before ``nd`` is ``find``. Two
    declared names that normalize to one would silently be one variable.
    """
    return {
        name: unicodedata.normalize("NFKC", name)
        for name in names
        if isinstance(name, str)
        and name.isidentifier()
        and not unicodedata.is_normalized("NFKC", name)
    }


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


# Behavior-contract kinds this lowering can execute: admitted kind -> the binding a target binding must
# map it to. A kind enters this table only together with (a) its admission by the canonical owner and (b)
# a target binding map that determines its Python lowering; an entry without both would generate behavior
# no semantics determine. l9.behavior-contract/v1 is admitted by v3.63.0 (docs/adr/0021).
SUPPORTED_BEHAVIOR_KINDS: Mapping[str, str] = {
    "l9.behavior-contract/v1": "l9.binding/python-behavior@1"
}
# The kinds only a candidate authority adds, for a caller that hands over lowered behaviors. None now.
CANDIDATE_BEHAVIOR_KINDS: Mapping[str, str] = {}
# The text of each target binding whose generated behavior a lowering here composes (this module and
# python_dependency): the digest of its maps and rules. The maps are prose, so a text that differs is refused until it is checked again here.
IMPLEMENTED_BEHAVIOR_TARGETS: Mapping[str, str] = {
    "l9.binding/python-gate-node@2": "sha256:e6d5ad82c4d41f96fe528f9027326a8f8adff997c351a091be45cee377aa2488",
    "l9.binding/python-dependency-package@2": "sha256:5fb5609e5906003729e5ff48f52e1c779bc22150c49d8659744ad65bd2c2e928",
}
# binding_catalog.yaml maps.behavior_context: the packet fields a behavior context may be read from.
_PACKET_FIELDS = frozenset(
    {
        "tenant.org_id",
        "tenant.actor",
        "header.timeout_ms",
        "header.idempotency_key",
    }
)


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
    behaviors: Mapping[str, Mapping[str, Any]] | None,
) -> None:
    """Refuse every generable action behavior whose Python lowering is not determined.

    Generable behavior is lowered only for a behavior-contract kind in ``SUPPORTED_BEHAVIOR_KINDS``,
    or in ``CANDIDATE_BEHAVIOR_KINDS`` when *behaviors* hands over its lowering, and only under a
    target binding that maps generated behavior to that kind's binding. A generable action is never
    re-routed to a bound implementation: the refusal names each action, its contract coordinate and
    digest, the binding, and exactly what is missing, so the owner of the missing semantics is
    identifiable.
    """
    kinds = {
        **SUPPORTED_BEHAVIOR_KINDS,
        **(CANDIDATE_BEHAVIOR_KINDS if behaviors is not None else {}),
    }
    mapped = (binding.get("maps") or {}).get("generated_behavior")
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
        lowered = (behaviors or {}).get(action["action_ref"]) or {}
        if (
            lowered.get("contract_ref") != ref
            or lowered.get("contract_digest") != digests.get(ref)
            or kinds.get(str(lowered.get("kind"))) != mapped
            or mapped is None
        ):
            missing.append("admitted behavior-contract kind with a Python lowering")
        if not missing:
            continue
        refused.append(
            {
                "action_ref": action["action_ref"],
                "behavior_contract_ref": ref,
                "behavior_contract_digest": digests.get(ref),
                "missing": missing,
            }
        )
    if not refused:
        return
    raise LoweringUnavailable(
        "generable action behavior is not determined for this target: no admitted "
        "behavior-contract kind has a Python lowering under this binding, and a generable "
        "action is never satisfied by a bound implementation",
        diagnostics={
            "binding_ref": (ir.get("target") or {}).get("binding_ref"),
            "binding_semantic_profile": (binding.get("target") or {}).get(
                "semantic_profile"
            ),
            "supported_behavior_kinds": sorted(kinds),
            "actions": refused,
        },
    )


def binding_text_digest(binding: Mapping[str, Any]) -> str:
    """The digest of what a target binding states: its maps and its rules."""
    return digest({"maps": binding.get("maps"), "rules": binding.get("rules")})


def require_behavior_target(binding: Mapping[str, Any]) -> None:
    """Refuse a target binding whose text for generated behavior is not the one implemented here."""
    implemented = IMPLEMENTED_BEHAVIOR_TARGETS.get(str(binding.get("id")))
    observed = binding_text_digest(binding)
    if observed != implemented:
        raise LoweringUnavailable(
            "the target binding's maps and rules for generated behavior are not the ones this "
            "lowering implements",
            diagnostics={
                "binding_ref": binding.get("id"),
                "implemented": implemented,
                "observed": observed,
            },
        )


def _behavior_context(binding: Mapping[str, Any]) -> list[list[str]]:
    """``maps.behavior_context`` as [context field, packet field], each a field this lowering reads."""
    declared = (binding.get("maps") or {}).get("behavior_context")
    if (
        not isinstance(declared, Mapping)
        or not set(declared.values()) <= _PACKET_FIELDS
    ):
        raise InvalidTargetBinding(
            "the target binding's behavior context names a packet field this lowering does not read",
            diagnostics={
                "binding_ref": binding.get("id"),
                "behavior_context": declared,
            },
        )
    return [[str(name), str(source)] for name, source in declared.items()]


def _generated_inbound(
    port: Mapping[str, Any],
    routed: Sequence[Mapping[str, Any]],
    adapters: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """One generated inbound port: every routed action is generable and one adapter is generated."""
    if any(a["behavior"].get("disposition") != "generable" for a in routed):
        raise UnsatisfiedPrecondition(
            "a generated inbound port serves an action that is not generable",
            diagnostics={"port_ref": port["port_ref"]},
        )
    generated = [
        a["adapter_ref"]
        for a in adapters
        if a["realizes_port_ref"] == port["port_ref"]
        and a["disposition"] == "generable"
    ]
    if len(generated) != 1:
        raise AmbiguousSemantics(
            "a generated inbound port needs exactly one generated inbound adapter",
            diagnostics={"port_ref": port["port_ref"], "adapters": generated},
        )
    return {
        "port_ref": port["port_ref"],
        "adapter_ref": generated[0],
        "actions": [a["action_ref"] for a in routed],
    }


def _request_contracts(
    actions: Sequence[Mapping[str, Any]],
    schemas: Mapping[str, Mapping[str, Any]] | None,
) -> list[dict[str, Any]]:
    """The request contract each generated handler enforces, or a refusal naming each action without one.

    ``maps.action_request_contract`` has the handler validate the request against its declared contract,
    so a generated handler is never written without the schema (docs/adr/0039).
    """
    found = []
    missing = []
    for action in actions:
        if action["behavior"]["disposition"] != "generable":
            continue
        ref = action["request_contract_ref"]
        entry = (schemas or {}).get(action["action_ref"])
        if entry is None or entry["contract_ref"] != ref:
            missing.append(
                {"action_ref": action["action_ref"], "request_contract_ref": ref}
            )
            continue
        found.append({"action_ref": action["action_ref"], **entry})
    if missing:
        raise LoweringUnavailable(
            "a generated action has no schema of its request contract, so its handler could not "
            "refuse what the contract refuses",
            diagnostics={"actions": missing},
        )
    return found


def _behavior_payload(
    actions: Sequence[Mapping[str, Any]],
    behaviors: Mapping[str, Mapping[str, Any]],
    binding: Mapping[str, Any],
    generated_inbound: Sequence[Mapping[str, Any]],
    request_schemas: Mapping[str, Mapping[str, Any]] | None,
) -> dict[str, Any]:
    """What the composition root needs of the generated behaviors: names, contracts and called ports."""
    require_behavior_target(binding)
    lowered = [
        dict(behaviors[a["action_ref"]])
        for a in actions
        if a["behavior"]["disposition"] == "generable"
    ]
    ports: dict[str, list[str]] = {}
    for entry in lowered:
        for port_ref, operations in entry["ports"]:
            called = ports.setdefault(port_ref, [])
            called += [o for o in operations if o not in called]
    return {
        "behavior": lowered,
        "behavior_context": _behavior_context(binding),
        "behavior_ports": [[ref, names] for ref, names in ports.items()],
        "generated_inbound": [dict(entry) for entry in generated_inbound],
        "request_contracts": [
            {**entry, "refusal": behaviors[entry["action_ref"]]["invalid_input"]}
            for entry in _request_contracts(actions, request_schemas)
        ],
    }


def lower_python_node(
    ir: Mapping[str, Any],
    *,
    binding: Mapping[str, Any],
    repo_root: Path,
    implementation_roots: Sequence[Any],
    ir_digest: str,
    compiler_version: str,
    behaviors: Mapping[str, Mapping[str, Any]] | None = None,
    request_schemas: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict:
    """The structured target payload for one Node package; refuses anything undetermined.

    *ir* must already be the validated, realizable Stage 14 output: this function executes its
    dispositions and never reclassifies them. *behaviors* is the lowering of its generable actions
    (``passes/python_behavior.py``), keyed by action; without it a generable action is refused.
    *request_schemas* is the schema of each such action's request contract
    (``payload_validation.request_schemas``); one without it is refused as well. A node without a
    generable action has exactly the payload it had before generated behavior existed.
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
    _refuse_undetermined_behavior(ir, binding, behavior_contracts, behaviors)
    inbound: list[dict] = []
    generated_inbound: list[dict] = []
    for port_ref in [p["port_ref"] for p in ir["ports"] if p["direction"] == "inbound"]:
        routed = [a for a in actions if a["inbound_port_ref"] == port_ref]
        if not routed:
            continue
        port = ports[port_ref]
        if port["disposition"] == "generable":
            generated_inbound.append(_generated_inbound(port, routed, ir["adapters"]))
            continue
        # A bound port keeps its implementation and adapter for its bound actions only.
        routed = [a for a in routed if a["behavior"].get("disposition") != "generable"]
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
    routed_all = [a for entry in inbound for a in entry["actions"]] + [
        a["action_ref"] for a in actions if a["behavior"]["disposition"] == "generable"
    ]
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
        **(
            _behavior_payload(
                actions, behaviors, binding, generated_inbound, request_schemas
            )
            if behaviors
            else {}
        ),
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


_BOUND_ONLY_NOTE = (
    "Product behavior is bound, not generated: each inbound implementation is injected by "
    "the caller and its Gate handlers are registered by the product's own bound adapter.\n"
)
_GENERATED_NOTE = (
    "The actions GENERATED_BEHAVIOR names run the behavior generated from their contracts; every\n"
    "other action is bound to an injected implementation. The port objects generated behavior\n"
    "calls are injected by the caller.\n"
)


_REQUEST_CONTRACTS = "request_contracts"
_REQUEST_REFUSAL = "request_refusal"


def _handler_name(index: int) -> str:
    return f"_handle_behavior_{index}"


def _dotted_load(name: str, path: str) -> ast.expr:
    """``name.path`` as attribute reads of a local."""
    node: ast.expr = _name(name)
    for part in path.split("."):
        node = ast.Attribute(value=node, attr=part, ctx=ast.Load())
    return node


def _mapping_of_any(name: str) -> ast.expr:
    return ast.Subscript(
        value=_name(name),
        slice=ast.Tuple(elts=[_name("str"), _name("Any")], ctx=ast.Load()),
        ctx=ast.Load(),
    )


def _plain_function(
    kind: type[ast.FunctionDef] | type[ast.AsyncFunctionDef],
    name: str,
    parameters: Sequence[tuple[str, ast.expr]],
    returns: ast.expr,
    body: list[ast.stmt],
) -> ast.FunctionDef | ast.AsyncFunctionDef:
    arguments = _no_args()
    arguments.args = [ast.arg(arg=n, annotation=a) for n, a in parameters]
    return kind(
        name=name, args=arguments, body=body, decorator_list=[], returns=returns
    )


def _packet_field(source: str) -> ast.expr:
    """The packet field a context field is read from, or None where the packet states no value for it.

    The Gate SDK writes the organization as the actor when the caller named none, so an actor that
    equals the organization is no named principal (``behavior_context_rule``).
    """
    value = _dotted_load("packet", source)
    if source != "tenant.actor":
        return value
    return ast.IfExp(
        test=ast.Compare(
            left=_dotted_load("packet", "tenant.actor"),
            ops=[ast.NotEq()],
            comparators=[_dotted_load("packet", "tenant.org_id")],
        ),
        body=value,
        orelse=ast.Constant(value=None),
    )


def _behavior_context_function(payload: Mapping[str, Any]) -> ast.stmt:
    """``_behavior_context(packet)``: each context field from its packet field, absent without a value."""
    fields = ast.Dict(
        keys=[ast.Constant(value=name) for name, _ in payload["behavior_context"]],
        values=[_packet_field(source) for _, source in payload["behavior_context"]],
    )
    present = ast.DictComp(
        key=_name("name"),
        value=_name("value"),
        generators=[
            ast.comprehension(
                target=ast.Tuple(
                    elts=[
                        ast.Name(id="name", ctx=ast.Store()),
                        ast.Name(id="value", ctx=ast.Store()),
                    ],
                    ctx=ast.Store(),
                ),
                iter=ast.Call(
                    func=_dotted_load("fields", "items"), args=[], keywords=[]
                ),
                ifs=[
                    ast.Compare(
                        left=_name("value"),
                        ops=[ast.IsNot()],
                        comparators=[ast.Constant(value=None)],
                    )
                ],
                is_async=0,
            )
        ],
    )
    return _plain_function(
        ast.FunctionDef,
        "_behavior_context",
        [("packet", _name("TransportPacket"))],
        _mapping_of_any("dict"),
        [
            _docstring(
                "The behavior context of a verified packet. A field without a value is absent."
            ),
            ast.Assign(targets=[ast.Name(id="fields", ctx=ast.Store())], value=fields),
            ast.Return(value=present),
        ],
    )


def _behavior_handler(index: int, entry: Mapping[str, Any]) -> ast.stmt:
    """The Gate handler of one generated action: answer a request its contract refuses, else bind the packet,
    run the behavior and return its value."""
    sources = {
        "request": _dotted_load("packet", "payload"),
        "context": _call("_behavior_context", _name("packet")),
        "ports": _name("ports"),
    }
    outcome: ast.expr = _call(
        entry["function"], **{name: sources[name] for name in entry["parameters"]}
    )
    if "ports" in entry["parameters"]:
        outcome = ast.Await(value=outcome)
    return _plain_function(
        ast.AsyncFunctionDef,
        _handler_name(index),
        [
            ("ports", _mapping_of_any("Mapping")),
            ("packet", _name("TransportPacket")),
        ],
        _name("Any"),
        [
            _docstring(
                f"Gate handler of the generated action {entry['action_ref']!r}."
            ),
            ast.Assign(
                targets=[ast.Name(id="refusal", ctx=ast.Store())],
                value=_call(
                    _REQUEST_REFUSAL,
                    ast.Constant(value=entry["action_ref"]),
                    _dotted_load("packet", "payload"),
                ),
            ),
            ast.If(
                test=ast.Compare(
                    left=_name("refusal"),
                    ops=[ast.IsNot()],
                    comparators=[ast.Constant(value=None)],
                ),
                body=[ast.Return(value=_name("refusal"))],
                orelse=[],
            ),
            ast.Assign(
                targets=[ast.Name(id="outcome", ctx=ast.Store())], value=outcome
            ),
            ast.Return(value=_dotted_load("outcome", "value")),
        ],
    )


def _behavior_checks(payload: Mapping[str, Any]) -> list[ast.stmt]:
    """``create_app`` refuses an injected port that lacks a method generated behavior calls."""
    if not payload["behavior_ports"]:
        return []
    method = _call(
        "getattr",
        ast.Call(
            func=_dotted_load("ports", "get"), args=[_name("port_ref")], keywords=[]
        ),
        _name("operation"),
        ast.Constant(value=None),
    )
    return [
        ast.For(
            target=ast.Tuple(
                elts=[
                    ast.Name(id="port_ref", ctx=ast.Store()),
                    ast.Name(id="operations", ctx=ast.Store()),
                ],
                ctx=ast.Store(),
            ),
            iter=_name("BEHAVIOR_PORTS"),
            body=[
                ast.For(
                    target=ast.Name(id="operation", ctx=ast.Store()),
                    iter=_name("operations"),
                    body=[
                        ast.If(
                            test=ast.UnaryOp(
                                op=ast.Not(), operand=_call("callable", method)
                            ),
                            body=[
                                _raise(
                                    "TypeError",
                                    "no injected port has the declared method",
                                    _name("port_ref"),
                                    _name("operation"),
                                )
                            ],
                            orelse=[],
                        )
                    ],
                    orelse=[],
                )
            ],
            orelse=[],
        )
    ]


def _behavior_registrations(payload: Mapping[str, Any]) -> list[ast.stmt]:
    ports = (
        _name("ports") if payload["behavior_ports"] else ast.Dict(keys=[], values=[])
    )
    return [
        ast.Expr(
            value=_call(
                _REGISTER_HANDLER,
                ast.Constant(value=entry["action_ref"]),
                _call("partial", _name(_handler_name(index)), ports),
            )
        )
        for index, entry in enumerate(payload["behavior"])
    ]


def _behavior_imports(payload: Mapping[str, Any]) -> list[ast.stmt]:
    return [
        ast.ImportFrom(
            module="collections.abc", names=[ast.alias(name="Mapping")], level=0
        ),
        ast.ImportFrom(module="functools", names=[ast.alias(name="partial")], level=0),
        ast.ImportFrom(module="typing", names=[ast.alias(name="Any")], level=0),
        *(
            ast.ImportFrom(
                module=_dotted(entry["module"]),
                names=[ast.alias(name=entry["function"])],
                level=1,
            )
            for entry in payload["behavior"]
        ),
        ast.ImportFrom(
            module=_REQUEST_CONTRACTS,
            names=[ast.alias(name=_REQUEST_REFUSAL)],
            level=1,
        ),
    ]


def _request_contracts_module(payload: Mapping[str, Any]) -> ast.Module:
    """The request contract of each generated action and the one check every handler makes first."""
    contracts = payload["request_contracts"]
    schemas = ast.Dict(
        keys=[ast.Constant(value=e["action_ref"]) for e in contracts],
        values=[
            # As text: a schema may nest deeper than the brackets of a Python source may.
            ast.Call(
                func=_dotted_load("json", "loads"),
                args=[ast.Constant(value=json.dumps(e["schema"], sort_keys=True))],
                keywords=[],
            )
            for e in contracts
        ],
    )
    definitions = ast.Call(
        func=_dotted_load("schema", "get"),
        args=[ast.Constant(value="$defs"), ast.Dict(keys=[], values=[])],
        keywords=[],
    )
    refusals = ast.Dict(
        keys=[ast.Constant(value=e["action_ref"]) for e in contracts],
        values=[
            ast.Constant(value=json.dumps(e["refusal"], sort_keys=True))
            for e in contracts
        ],
    )
    judge = _plain_function(
        ast.FunctionDef,
        _REQUEST_REFUSAL,
        [("action", _name("str")), ("payload", _name("Any"))],
        _name("Any"),
        [
            _docstring(
                "None when the payload satisfies the request contract of the action. Otherwise the value of the "
                "outcome its behavior contract names for an input it does not accept."
            ),
            ast.Assign(
                targets=[ast.Name(id="schema", ctx=ast.Store())],
                value=ast.Subscript(
                    value=_name("_SCHEMAS"), slice=_name("action"), ctx=ast.Load()
                ),
            ),
            ast.If(
                test=_call("_accepts", _name("schema"), _name("payload"), definitions),
                body=[ast.Return(value=ast.Constant(value=None))],
                orelse=[],
            ),
            ast.Return(
                value=ast.Call(
                    func=_dotted_load("json", "loads"),
                    args=[
                        ast.Subscript(
                            value=_name("_REFUSALS"),
                            slice=_name("action"),
                            ctx=ast.Load(),
                        )
                    ],
                    keywords=[],
                )
            ),
        ],
    )
    return ast.Module(
        body=[
            _docstring(
                f"Request contracts of the generated actions of {payload['product_ref']!r}. "
                "Do not edit: regenerate."
            ),
            ast.ImportFrom(
                module="__future__", names=[ast.alias(name="annotations")], level=0
            ),
            ast.Import(names=[ast.alias(name="json")]),
            ast.Import(names=[ast.alias(name="re")]),
            ast.ImportFrom(
                module="collections.abc", names=[ast.alias(name="Mapping")], level=0
            ),
            ast.ImportFrom(module="typing", names=[ast.alias(name="Any")], level=0),
            _assign(
                "REQUEST_CONTRACTS",
                [
                    [e["action_ref"], e["contract_ref"], e["contract_digest"]]
                    for e in contracts
                ],
            ),
            ast.AnnAssign(
                target=ast.Name(id="_SCHEMAS", ctx=ast.Store()),
                annotation=ast.Subscript(
                    value=_name("dict"),
                    slice=ast.Tuple(
                        elts=[_name("str"), _mapping_of_any("dict")], ctx=ast.Load()
                    ),
                    ctx=ast.Load(),
                ),
                value=schemas,
                simple=1,
            ),
            # As text too, so that no caller can change what the next one gets.
            ast.AnnAssign(
                target=ast.Name(id="_REFUSALS", ctx=ast.Store()),
                annotation=ast.Subscript(
                    value=_name("dict"),
                    slice=ast.Tuple(elts=[_name("str"), _name("str")], ctx=ast.Load()),
                    ctx=ast.Load(),
                ),
                value=refusals,
                simple=1,
            ),
            *request_judges(),
            judge,
        ],
        type_ignores=[],
    )


def _composition_module(payload: Mapping[str, Any]) -> ast.Module:
    inbound = payload["inbound"]
    behavior = payload.get("behavior") or []
    sdk_names = [
        "LifecycleHook",
        "NodeRuntimeConfig",
        *(["TransportPacket"] if behavior else []),
        "clear_handlers",
        "create_node_app",
        *([_REGISTER_HANDLER] if behavior else []),
        "registered_actions",
    ]
    body: list[ast.stmt] = [
        _docstring(
            f"Gate Node composition root for {payload['product_ref']!r}.\n\n"
            "Generated by l9-semantic-compiler Stage 15 (target_artifacts) through "
            f"{payload['binding_ref']} from ImplementationIR {payload['implementation_ir_digest']}.\n"
            f"Authority: {payload['authority_revision']} (candidate, not admitted). "
            "Do not edit: regenerate.\n\n"
            + (_GENERATED_NOTE if behavior else _BOUND_ONLY_NOTE)
        ),
        ast.ImportFrom(
            module="__future__", names=[ast.alias(name="annotations")], level=0
        ),
        ast.ImportFrom(
            module=GATE_SDK_MODULE,
            names=[ast.alias(name=n) for n in sdk_names],
            level=0,
        ),
        ast.Import(names=[ast.alias(name="fastapi")]),
        *(_behavior_imports(payload) if behavior else []),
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
    if behavior:
        body += [
            _assign(
                "GENERATED_BEHAVIOR",
                [
                    [e["action_ref"], e["contract_ref"], e["contract_digest"]]
                    for e in behavior
                ],
            ),
            _assign("BEHAVIOR_PORTS", payload["behavior_ports"]),
        ]
        if any("context" in e["parameters"] for e in behavior):
            body.append(_behavior_context_function(payload))
        body += [_behavior_handler(i, e) for i, e in enumerate(behavior)]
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
    ports_injected = bool(payload.get("behavior_ports"))
    create_body: list[ast.stmt] = [
        _docstring(
            "Compose the Gate Node: verify what is injected, register the bound and the generated "
            "handlers, verify the registered action surface equals ACTIONS exactly, and build the "
            "app with the binding's runtime configuration."
            if behavior
            else "Compose the Gate Node: verify each injected inbound implementation, register its "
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
    if behavior:
        create_body += _behavior_checks(payload)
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
        *(_behavior_registrations(payload) if behavior else []),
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
                    *(
                        [ast.arg(arg="ports", annotation=_mapping_of_any("Mapping"))]
                        if ports_injected
                        else []
                    ),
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
                kw_defaults=[
                    *([None] if ports_injected else []),
                    None,
                    ast.Constant(None),
                ],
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


class _Construction(NamedTuple):
    """How an entrypoint constructs the objects ``node_birth.resolve_node_runtime`` resolved."""

    untyped: bool  # the module needs ``typing.Any``
    reads_environment: bool  # the module needs ``os``
    imports: list[ast.stmt]
    definitions: list[ast.stmt]
    statements: list[ast.stmt]


def object_construction(runtime: Mapping[str, Any]) -> _Construction:
    """The product imports, the environment reader, and the statements that check every required
    environment variable and then construct the declared objects in declaration order.

    Without a required variable there is no reader and no check: a loop over an empty tuple has no
    element type, which strict type checking refuses."""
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
    check: list[ast.stmt] = [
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
    build: list[ast.stmt] = check if required else []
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
    reader: list[ast.stmt] = [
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
    return _Construction(
        any(untyped),
        bool(required),
        [
            ast.ImportFrom(
                module=module, names=[ast.alias(name=name, asname=alias)], level=0
            )
            for module, name, alias in imports
        ],
        [
            _assign("REQUIRED_ENVIRONMENT", required),
            *(reader if required else []),
        ],
        build,
    )


def _asgi_module(payload: Mapping[str, Any]) -> ast.Module:
    """Server entrypoint: construct the declared objects, then compose through ``create_app``.

    Every constructor, argument and environment name comes from the RepositorySpec ``node_runtime``
    block as resolved by ``node_birth.resolve_node_runtime``; nothing is defaulted.
    """
    runtime = payload["runtime"]
    construction = object_construction(runtime)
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
        *(
            [ast.Import(names=[ast.alias(name="os")])]
            if construction.reads_environment
            else []
        ),
        *(
            [ast.ImportFrom(module="typing", names=[ast.alias(name="Any")], level=0)]
            if construction.untyped
            else []
        ),
        ast.Import(names=[ast.alias(name="fastapi")]),
        ast.ImportFrom(
            module=GATE_SDK_MODULE,
            names=[ast.alias(name="get_runtime_config")],
            level=0,
        ),
        *construction.imports,
        ast.ImportFrom(
            module="composition", names=[ast.alias(name="create_app")], level=1
        ),
        *construction.definitions,
    ]
    build: list[ast.stmt] = [
        _docstring(
            "Construct the declared objects in declaration order and compose the Gate Node app. "
            "Every required environment variable is checked before anything is constructed."
        ),
        *construction.statements,
    ]
    keywords = [ast.keyword(arg="config", value=_call("get_runtime_config"))]
    if runtime.get("behavior_ports"):
        injected = ast.Dict(
            keys=[ast.Constant(value=ref) for ref, _ in runtime["behavior_ports"]],
            values=[_name(f"obj_{obj}") for _, obj in runtime["behavior_ports"]],
        )
        keywords.insert(0, ast.keyword(arg="ports", value=injected))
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
    _REQUEST_CONTRACTS: _request_contracts_module,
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
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
_DEFINITIONS = (*_FUNCTIONS, ast.ClassDef)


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


class _Chain:
    """Operands joined by operators of one precedence, which the formatter splits before each operator.

    A chain is always one whole part list: the content of a bracket, or a value that has none. Printed
    inside brackets every operator starts a line once the content does not fit.
    """

    __slots__ = ("operands", "operators")

    def __init__(self, operands: Sequence[tuple], operators: Sequence[str]) -> None:
        self.operands = tuple(operands)
        self.operators = tuple(operators)

    def parts(self) -> tuple:
        """The segments on one line, with every chain inside an operand opened too."""
        out: list[Any] = []
        for operator, operand in zip(("", *self.operators), self.operands, strict=True):
            out += [f" {operator} "] if operator else []
            for part in operand:
                out += part.parts() if isinstance(part, _Chain) else [part]
        return tuple(out)

    def ends_in_a_bracket(self) -> bool:
        """One operator with a bracket at an end: the formatter splits brackets, not the operator."""
        parts = self.parts()
        return len(self.operators) == 1 and any(
            isinstance(part, _Group) and bool(part.items)
            for part in (parts[0], parts[-1])
        )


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


def _width(text: str) -> int:
    """The columns a line takes, as the formatter counts them: a wide character takes two."""
    if text.isascii():
        return len(text)
    return sum(
        0
        if unicodedata.combining(char)
        else 2
        if unicodedata.east_asian_width(char) in "WF"
        else 1
        for char in text
    )


def _flat(seq: tuple) -> str:
    parts = []
    for part in seq:
        if isinstance(part, _Group):
            body = ", ".join(_flat(item) for item in part.items)
            if part.one_tuple:
                body += ","
            parts.append(body if part.optional else part.opening + body + part.closing)
        elif isinstance(part, _Chain):
            parts.append(_flat(part.parts()))
        else:
            parts.append(part)
    return "".join(parts)


_COMPARE = {
    ast.Eq: "==",
    ast.NotEq: "!=",
    ast.Lt: "<",
    ast.LtE: "<=",
    ast.Gt: ">",
    ast.GtE: ">=",
    ast.Is: "is",
    ast.IsNot: "is not",
    ast.In: "in",
    ast.NotIn: "not in",
}
_ARITHMETIC = {ast.Add: "+", ast.Sub: "-"}


def _operand(node: ast.expr, *enclosed: type[ast.expr]) -> tuple:
    """An operand, in brackets when it is one of the *enclosed* node kinds."""
    if isinstance(node, enclosed) and not (
        isinstance(node, ast.UnaryOp) and not isinstance(node.op, ast.Not)
    ):
        return (_Group("(", [_seq(node)], ")", delimited=False),)
    return _seq(node)


def _arithmetic(node: ast.expr) -> tuple[list[tuple], list[str]]:
    """The operands and operators of a left-nested sum, which needs no brackets."""
    if isinstance(node, ast.BinOp) and type(node.op) in _ARITHMETIC:
        operands, operators = _arithmetic(node.left)
        operands.append(
            _operand(
                node.right, ast.BoolOp, ast.IfExp, ast.Compare, ast.UnaryOp, ast.BinOp
            )
        )
        return operands, [*operators, _ARITHMETIC[type(node.op)]]
    return [_operand(node, ast.BoolOp, ast.IfExp, ast.Compare, ast.UnaryOp)], []


def _operator_seq(node: ast.expr) -> tuple | None:
    """The segments of an operator expression, or None for any other node."""
    if isinstance(node, ast.BoolOp):
        word = "and" if isinstance(node.op, ast.And) else "or"
        operands = [_operand(v, ast.BoolOp, ast.IfExp) for v in node.values]
        return (_Chain(operands, [word] * (len(operands) - 1)),)
    if isinstance(node, ast.IfExp):
        operands = [
            _operand(v, ast.BoolOp, ast.IfExp)
            for v in (node.body, node.test, node.orelse)
        ]
        return (_Chain(operands, ["if", "else"]),)
    if isinstance(node, ast.Compare):
        operands = [
            _operand(v, ast.BoolOp, ast.IfExp, ast.Compare, ast.UnaryOp)
            for v in (node.left, *node.comparators)
        ]
        return (_Chain(operands, [_COMPARE[type(op)] for op in node.ops]),)
    if isinstance(node, ast.BinOp) and type(node.op) in _ARITHMETIC:
        return (_Chain(*_arithmetic(node)),)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return ("-", *_seq(node.operand))
    return None


def _comprehension(head: tuple, generators: Sequence[ast.comprehension]) -> tuple:
    body = head
    for gen in generators:
        body = (*body, " for ", *_target(gen.target), " in ", *_seq(gen.iter))
        for cond in gen.ifs:
            body = (*body, " if ", *_seq(cond))
    return body


def _target(node: ast.expr) -> tuple:
    """An assignment or loop target; a tuple of names is written without brackets."""
    if isinstance(node, ast.Tuple):
        return (", ".join(_flat(_seq(e)) for e in node.elts),)
    return _seq(node)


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
        value = _operand(
            node.value, ast.BoolOp, ast.IfExp, ast.Compare, ast.UnaryOp, ast.BinOp
        )
        return (*value, "." + node.attr)
    if isinstance(node, ast.Call):
        if len(node.args) == 1 and not node.keywords:
            # A generator that is the only argument has the brackets of the call.
            if isinstance(node.args[0], ast.GeneratorExp):
                return (*_seq(node.func), *_seq(node.args[0]))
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
    if isinstance(node, ast.List):
        elements = [_seq(e) for e in node.elts]
        return (_Group("[", elements, "]", collection=True),)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return ("not ", *_operand(node.operand, ast.BoolOp, ast.IfExp, ast.Compare))
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return (*_seq(node.left), " | ", *_seq(node.right))
    operator = _operator_seq(node)
    if operator is not None:
        return operator
    if isinstance(node, ast.Await):
        return ("await ", *_seq(node.value))
    if isinstance(node, ast.Subscript):
        index = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
        return (*_seq(node.value), _Group("[", [_seq(i) for i in index], "]"))
    if isinstance(node, ast.Slice) and node.step is None:
        bounds = [
            _flat(_seq(b)) if b is not None else "" for b in (node.lower, node.upper)
        ]
        return (":".join(bounds),)
    if isinstance(node, (ast.GeneratorExp, ast.ListComp)):
        body = _comprehension(_seq(node.elt), node.generators)
        opening, closing = "()" if isinstance(node, ast.GeneratorExp) else "[]"
        return (_Group(opening, [body], closing, delimited=False),)
    if isinstance(node, ast.DictComp):
        head = (*_seq(node.key), ": ", *_seq(node.value))
        body = _comprehension(head, node.generators)
        return (_Group("{", [body], "}", delimited=False),)
    raise _unsupported(node)


def _lines(seq: tuple, depth: int) -> list[str]:
    """Print one logical line; split at its last bracket (the right-hand split) when too long."""
    pad = _INDENT * depth
    flat = pad + _flat(seq)
    if _width(flat) <= _LINE_LENGTH:
        return [flat]
    if any(isinstance(part, _Chain) for part in seq):
        return _chained(seq, depth)
    index = max((i for i, p in enumerate(seq) if isinstance(p, _Group)), default=None)
    if index is None or not seq[index].items:
        return [flat]
    group = seq[index]
    body = _body(group, depth + 1)
    if group.optional and any(_width(line) > _LINE_LENGTH for line in body):
        return [flat]  # parentheses that would not make the value fit are not added
    head = pad + _flat(seq[:index]) + group.opening
    tail = pad + group.closing + _flat(seq[index + 1 :])
    return [head, *body, tail]


def _chained(seq: tuple, depth: int) -> list[str]:
    """One operand line that is too long and holds a chain: split before its operators."""
    index = next(i for i, part in enumerate(seq) if isinstance(part, _Chain))
    chain = seq[index]
    lead, trail = seq[:index], seq[index + 1 :]
    last = len(chain.operands) - 1
    lines: list[str] = []
    for position, operand in enumerate(chain.operands):
        before = lead if position == 0 else (f"{chain.operators[position - 1]} ",)
        lines += _lines(
            (*before, *operand, *(trail if position == last else ())), depth
        )
    return lines


def _body(group: _Group, depth: int) -> list[str]:
    joined = _INDENT * depth + ", ".join(_flat(item) for item in group.items)
    if group.one_tuple:
        joined += ","
    if not group.delimited:
        item = group.items[0]
        bracketed = group.opening == "(" and not group.optional
        if _width(joined) > _LINE_LENGTH and (
            bracketed or any(isinstance(part, _Chain) for part in item)
        ):
            return _lines(item, depth)
        return [joined]
    explode = group.collection and (len(group.items) > 1 or group.one_tuple)
    if not explode and _width(joined) <= _LINE_LENGTH:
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


def _headed(head: str, value: ast.expr, tail: str, depth: int) -> list[str]:
    """``head value tail`` where the formatter may bracket the value: an assignment, a test, a return."""
    seq = _parenthesizable(value)
    line = (head, *seq, tail) if tail else (head, *seq)
    group = seq[0]
    if (
        _width(_INDENT * depth + _flat(line)) > _LINE_LENGTH
        and isinstance(group, _Group)
        and group.optional
        and isinstance(group.items[0][0], _Chain)
    ):
        chain = group.items[0][0]
        body = _body(group, depth + 1)
        if chain.ends_in_a_bracket():
            lines = _split_brackets(head, chain.parts(), tail, depth)
            # Parentheses that would not make the value fit are not added.
            if _fits(lines) or not _fits(body):
                return lines
        pad = _INDENT * depth
        return [f"{pad}{head}(", *body, f"{pad}){tail}"]
    lines = _lines(line, depth)
    if not _fits(lines[:1]):
        # Not even the opening bracket fits beside the head, so the value moves to its own line.
        body = _lines(seq, depth + 1)
        if _fits(body):
            pad = _INDENT * depth
            return [f"{pad}{head}(", *body, f"{pad}){tail}"]
    return lines


def _fits(lines: Sequence[str]) -> bool:
    return all(_width(text) <= _LINE_LENGTH for text in lines)


def _split_brackets(head: str, parts: tuple, tail: str, depth: int) -> list[str]:
    """Print *parts* on as few lines as fit, left to right, splitting only inside brackets."""
    lines: list[str] = []
    current = _INDENT * depth + head
    for index, part in enumerate(parts):
        if not isinstance(part, _Group) or not part.items:
            current += _flat((part,))
            continue
        following = ""
        for later in parts[index + 1 :]:
            if isinstance(later, _Group) and later.items:
                following += later.opening
                break
            following += _flat((later,))
        else:
            following += tail
        if _width(current + _flat((part,)) + following) <= _LINE_LENGTH:
            current += _flat((part,))
            continue
        lines += [current + part.opening, *_body(part, depth + 1)]
        current = _INDENT * depth + part.closing
    return [*lines, current + tail]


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
        head = _flat(_target(node.targets[0])) + " = "
        return _headed(head, node.value, "", depth)
    if isinstance(node, ast.AnnAssign) and node.value is None:
        return _lines((*_seq(node.target), ": ", *_seq(node.annotation)), depth)
    if isinstance(node, ast.AnnAssign) and node.value is not None:
        head = _flat((*_seq(node.target), ": ", *_seq(node.annotation), " = "))
        return _headed(head, node.value, "", depth)
    if isinstance(node, ast.Return):
        if node.value is None:
            return [_INDENT * depth + "return"]
        return _headed("return ", node.value, "", depth)
    if isinstance(node, ast.Raise) and node.exc is not None and node.cause is None:
        return _lines(("raise ", *_seq(node.exc)), depth)
    if isinstance(node, ast.If):
        return _branches(node, "if ", depth)
    if isinstance(node, (ast.While, ast.For)) and not node.orelse:
        if isinstance(node, ast.While):
            opened = _headed("while ", node.test, ":", depth)
        else:
            head = f"for {_flat(_target(node.target))} in "
            opened = _headed(head, node.iter, ":", depth)
        return [*opened, *_block(node.body, depth + 1)]
    if isinstance(node, ast.Try) and not node.orelse and not node.finalbody:
        lines = [_INDENT * depth + "try:", *_block(node.body, depth + 1)]
        for handler in node.handlers:
            if handler.type is None or handler.name is not None:
                raise _unsupported(node)
            lines += _lines(("except ", *_seq(handler.type), ":"), depth)
            lines += _block(handler.body, depth + 1)
        return lines
    if isinstance(node, ast.Continue):
        return [_INDENT * depth + "continue"]
    if isinstance(node, ast.ClassDef) and not (node.keywords or node.decorator_list):
        bases = (_Group("(", [_seq(b) for b in node.bases], ")"),) if node.bases else ()
        lines = _lines((f"class {node.name}", *bases, ":"), depth)
        body = _block(node.body, depth + 1)
        if (
            len(node.body) > 1
            and _is_docstring(node.body[0])
            # _block already puts a blank line before a method.
            and not isinstance(node.body[1], _FUNCTIONS)
        ):
            documented = len(_block(node.body[:1], depth + 1))
            body.insert(documented, "")
        return [*lines, *body]
    if (
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and not node.decorator_list
    ):
        returns = (" -> ", *_seq(node.returns)) if node.returns is not None else ()
        prefix = "async def " if isinstance(node, ast.AsyncFunctionDef) else "def "
        header = (
            prefix + node.name,
            _Group("(", _parameters(node.args), ")"),
            *returns,
            ":",
        )
        return [*_lines(header, depth), *_block(node.body, depth + 1)]
    raise _unsupported(node)


def _branches(node: ast.If, word: str, depth: int) -> list[str]:
    """``if`` with its ``elif`` and ``else`` branches."""
    lines = [
        *_headed(word, node.test, ":", depth),
        *_block(node.body, depth + 1),
    ]
    if len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If):
        return [*lines, *_branches(node.orelse[0], "elif ", depth)]
    if node.orelse:
        lines += [_INDENT * depth + "else:", *_block(node.orelse, depth + 1)]
    return lines


def _is_docstring(node: ast.stmt) -> bool:
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )


def _block(body: Sequence[ast.stmt], depth: int) -> list[str]:
    lines: list[str] = []
    for position, node in enumerate(body):
        # A nested function stands between blank lines.
        if position and any(
            isinstance(n, _FUNCTIONS) for n in body[position - 1 : position + 1]
        ):
            lines.append("")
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
    if _width(flat) <= _LINE_LENGTH:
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
            compound = isinstance(node, _DEFINITIONS) or isinstance(
                previous, _DEFINITIONS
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
    if kind == TYPE_MARKER:
        return b""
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
    if payload.get("request_contracts"):
        modules.append(
            (
                f"{base}/{_REQUEST_CONTRACTS}.py",
                {"module": _REQUEST_CONTRACTS, "node": dict(payload)},
            )
        )
    modules.append((f"{base}/{TYPE_MARKER}", {"module": TYPE_MARKER}))
    if payload.get("runtime") is not None:
        modules.append((f"{base}/asgi.py", {"module": "asgi", "node": dict(payload)}))
    return modules
