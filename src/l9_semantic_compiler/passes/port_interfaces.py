"""Port interfaces generated from port-interface declaration contracts (candidate, ADR-0012).

A product may declare a port's in-process interface as a target-owned JSON Schema contract whose
properties fix, by ``const``, the port it describes and every method of it: name, call kind,
parameters (name, annotation, kind, optional default) and return annotation. State's port
contracts are exactly this ("a normalized declaration of the ... in-process Python Protocol").
Such a contract completely determines a ``typing.Protocol``, so this pass renders one, and nothing
else: no implementation, no adapter, no behavior.

Two limits are kept visible rather than papered over:

* an annotation can name a type the contract does not define (``StoredRevision``). The generated
  module never guesses an import for it: each such name becomes an explicit ``Any`` alias and is
  listed as ``unresolved_annotation_names``, owned by whoever owns the type's contract;
* ``l9.binding/python-gate-node@1`` binds ports by ``implementation_ref`` and forbids regenerating
  them. This output is therefore candidate evidence (``candidate_not_admitted``): it does not
  discharge the binding's port obligation, and node-build does not consume it, until
  ``Quantum-L9/.github`` admits a binding that maps ports to generated interfaces (ADR-0011 §3).

The pass is generic: it reads declarations by shape and names no product, port or method.
"""

from __future__ import annotations

import ast
import keyword
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..engine.canonical import digest, digest_bytes
from ..engine.errors import InvalidSpec, RenderFailed

PORT_INTERFACES_SCHEMA = "l9.semantic-compiler.port-interfaces/v1"
AUTHORITY_STATUS = "candidate_not_admitted"
CALL_KINDS = ("async", "sync")
PARAMETER_KINDS = ("positional_only", "positional_or_keyword", "keyword_only")
# Names an annotation may use without a type contract: Python builtins and typing.Any.
_BUILTIN_TYPES = frozenset(
    {
        "str",
        "int",
        "float",
        "bool",
        "bytes",
        "dict",
        "list",
        "tuple",
        "set",
        "frozenset",
    }
    | {"object", "type", "None", "Any"}
)
_COORDINATE_SEPARATOR = "::"


@dataclass(frozen=True)
class PortInterface:
    port_ref: str
    class_name: str
    contract_ref: str
    contract_digest: str
    methods: tuple[dict[str, Any], ...]


def _const(schema: Mapping[str, Any], *path: str) -> Any:
    node: Any = schema
    for key in path:
        node = node.get(key) if isinstance(node, Mapping) else None
    return node.get("const") if isinstance(node, Mapping) else None


def is_port_interface_declaration(schema: Mapping[str, Any]) -> bool:
    """True when the contract's shape declares a port and its methods by ``const``."""
    methods = (schema.get("properties") or {}).get("methods")
    return (
        isinstance(_const(schema, "properties", "port_ref"), str)
        and isinstance(methods, Mapping)
        and isinstance(methods.get("properties"), Mapping)
    )


def _expression(text: Any, field: str) -> ast.expr:
    if not isinstance(text, str) or not text.strip():
        raise InvalidSpec(
            "declared annotation is not a string", diagnostics={"field": field}
        )
    try:
        return ast.parse(text, mode="eval").body
    except SyntaxError as exc:
        raise InvalidSpec(
            "declared annotation is not a Python expression",
            diagnostics={"field": field, "annotation": text},
        ) from exc


def _default(text: Any, field: str) -> ast.expr:
    node = _expression(text, field)
    literal = isinstance(node, ast.Constant) or (
        isinstance(node, ast.UnaryOp) and isinstance(node.operand, ast.Constant)
    )
    if not literal:
        raise InvalidSpec(
            "declared default is not a literal",
            diagnostics={"field": field, "default": text},
        )
    return node


def _names(node: ast.expr) -> set[str]:
    found: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Name):
            found.add(child.id)
        elif isinstance(child, ast.Attribute):
            root: ast.expr = child
            while isinstance(root, ast.Attribute):
                root = root.value
            if isinstance(root, ast.Name):
                raise InvalidSpec(
                    "a dotted annotation names a module this contract does not bind",
                    diagnostics={"annotation": ast.unparse(child)},
                )
    return found


def _method(name: str, declared: Any, field: str) -> dict[str, Any]:
    if not (
        isinstance(name, str) and name.isidentifier() and not keyword.iskeyword(name)
    ):
        raise InvalidSpec(
            "declared method name is not an identifier", diagnostics={"field": field}
        )
    if not isinstance(declared, Mapping) or declared.get("call_kind") not in CALL_KINDS:
        raise InvalidSpec(
            "declared method has no call_kind in " + "/".join(CALL_KINDS),
            diagnostics={"field": field},
        )
    parameters = declared.get("parameters")
    if not isinstance(parameters, list):
        raise InvalidSpec(
            "declared parameters are not a list", diagnostics={"field": field}
        )
    seen: set[str] = set()
    last_kind, defaulted = 0, False
    out = []
    for index, raw in enumerate(parameters):
        where = f"{field}.parameters[{index}]"
        pname = raw.get("name") if isinstance(raw, Mapping) else None
        if (
            not isinstance(pname, str)
            or not pname.isidentifier()
            or keyword.iskeyword(pname)
            or pname == "self"
            or pname in seen
        ):
            raise InvalidSpec(
                "declared parameter name is invalid", diagnostics={"field": where}
            )
        seen.add(pname)
        kind = raw.get("kind")
        if kind not in PARAMETER_KINDS or PARAMETER_KINDS.index(kind) < last_kind:
            raise InvalidSpec(
                "declared parameter kind is unknown or out of order",
                diagnostics={"field": where},
            )
        last_kind = PARAMETER_KINDS.index(kind)
        entry = {
            "name": pname,
            "kind": kind,
            "annotation": _expression(raw.get("annotation"), f"{where}.annotation"),
        }
        if "default" in raw:
            entry["default"] = _default(raw["default"], f"{where}.default")
            defaulted = defaulted or kind != "keyword_only"
        elif defaulted and kind != "keyword_only":
            raise InvalidSpec(
                "a parameter without a default follows one with a default",
                diagnostics={"field": where},
            )
        out.append(entry)
    return {
        "name": name,
        "call_kind": declared["call_kind"],
        "parameters": out,
        "returns": _expression(declared.get("returns"), f"{field}.returns"),
    }


def _class_name(schema: Mapping[str, Any], port_ref: str) -> str:
    coordinate = _const(schema, "properties", "implementation_ref")
    if isinstance(coordinate, str) and _COORDINATE_SEPARATOR in coordinate:
        symbol = coordinate.rpartition(_COORDINATE_SEPARATOR)[2]
        if symbol.isidentifier() and not keyword.iskeyword(symbol):
            return symbol
    parts = port_ref.split(":")
    segment = parts[-2] if len(parts) >= 2 else ""
    if not segment.isidentifier():
        raise InvalidSpec(
            "no class name is determined for the port",
            diagnostics={"port_ref": port_ref},
        )
    return f"{segment}Port"


def declared_port_interfaces(
    ports: Sequence[Mapping[str, Any]], schemas: Mapping[str, Mapping[str, Any]]
) -> tuple[list[PortInterface], list[dict[str, str]]]:
    """Every port whose contract is an interface declaration, and every port that is not, with why."""
    interfaces: list[PortInterface] = []
    skipped: list[dict[str, str]] = []
    for port in ports:
        port_ref = port.get("port_ref") or port.get("id")
        declarations = [
            ref
            for ref in port.get("contract_refs") or []
            if ref in schemas and is_port_interface_declaration(schemas[ref])
        ]
        if not declarations:
            skipped.append(
                {
                    "port_ref": str(port_ref),
                    "reason": "no contract_ref is a target-owned port-interface declaration",
                }
            )
            continue
        if len(declarations) > 1:
            raise InvalidSpec(
                "a port has more than one interface declaration",
                diagnostics={"port_ref": port_ref, "contract_refs": declarations},
            )
        (ref,) = declarations
        schema = schemas[ref]
        if _const(schema, "properties", "port_ref") != port_ref:
            raise InvalidSpec(
                "the interface declaration names a different port",
                diagnostics={"port_ref": port_ref, "contract_ref": ref},
            )
        declared = schema["properties"]["methods"]["properties"]
        required = (schema["properties"]["methods"].get("required")) or []
        if sorted(required) != sorted(declared):
            raise InvalidSpec(
                "declared methods and required methods differ",
                diagnostics={
                    "contract_ref": ref,
                    "declared": sorted(declared),
                    "required": sorted(required),
                },
            )
        methods = tuple(
            _method(name, (body or {}).get("const"), f"{ref}#methods.{name}")
            for name, body in declared.items()
        )
        interfaces.append(
            PortInterface(
                str(port_ref),
                _class_name(schema, str(port_ref)),
                ref,
                digest(schema),
                methods,
            )
        )
    names = [i.class_name for i in interfaces]
    if len(names) != len(set(names)):
        raise InvalidSpec(
            "two ports render to one class name", diagnostics={"classes": names}
        )
    return interfaces, skipped


def _arguments(method: Mapping[str, Any]) -> ast.arguments:
    groups: dict[str, list[ast.arg]] = {k: [] for k in PARAMETER_KINDS}
    defaults: list[ast.expr] = []
    kw_defaults: list[ast.expr | None] = []
    for p in method["parameters"]:
        groups[p["kind"]].append(ast.arg(arg=p["name"], annotation=p["annotation"]))
        if p["kind"] == "keyword_only":
            kw_defaults.append(p.get("default"))
        elif "default" in p:
            defaults.append(p["default"])
    # ``self`` is positional-only only when the declaration itself has positional-only
    # parameters; otherwise it is an ordinary first parameter, exactly as an authored method is.
    self_arg = ast.arg(arg="self")
    positional_only = groups["positional_only"]
    return ast.arguments(
        posonlyargs=[self_arg, *positional_only] if positional_only else [],
        args=groups["positional_or_keyword"]
        if positional_only
        else [self_arg, *groups["positional_or_keyword"]],
        vararg=None,
        kwonlyargs=groups["keyword_only"],
        kw_defaults=kw_defaults,
        kwarg=None,
        defaults=defaults,
    )


def render_port_interfaces(
    interfaces: Sequence[PortInterface],
) -> tuple[bytes, list[str]]:
    """The deterministic Python module, and the annotation names no contract defines."""
    used: set[str] = set()
    for interface in interfaces:
        for m in interface.methods:
            used |= _names(m["returns"])
            for p in m["parameters"]:
                used |= _names(p["annotation"])
    unresolved = sorted(used - _BUILTIN_TYPES)
    body: list[ast.stmt] = [
        ast.Expr(
            value=ast.Constant(
                "Port interfaces generated from port-interface declaration contracts.\n\n"
                f"Authority status: {AUTHORITY_STATUS}. Do not edit: regenerate.\n"
            )
        ),
        ast.ImportFrom(
            module="__future__", names=[ast.alias(name="annotations")], level=0
        ),
        ast.ImportFrom(
            module="typing",
            names=[ast.alias(name="Any"), ast.alias(name="Protocol")],
            level=0,
        ),
    ]
    for name in unresolved:
        if not name.isidentifier():
            raise RenderFailed(
                "refusing to alias a non-identifier", diagnostics={"name": name}
            )
        # No contract defines this type: an explicit Any alias, never a guessed import.
        body.append(
            ast.Assign(
                targets=[ast.Name(id=name, ctx=ast.Store())],
                value=ast.Name(id="Any", ctx=ast.Load()),
            )
        )
    for interface in interfaces:
        methods: list[ast.stmt] = [
            ast.Expr(
                value=ast.Constant(
                    f"{interface.port_ref}, declared by {interface.contract_ref}."
                )
            )
        ]
        for m in interface.methods:
            make = (
                ast.AsyncFunctionDef if m["call_kind"] == "async" else ast.FunctionDef
            )
            methods.append(
                make(
                    name=m["name"],
                    args=_arguments(m),
                    body=[ast.Expr(value=ast.Constant(value=Ellipsis))],
                    decorator_list=[],
                    returns=m["returns"],
                )
            )
        body.append(
            ast.ClassDef(
                name=interface.class_name,
                bases=[ast.Name(id="Protocol", ctx=ast.Load())],
                keywords=[],
                body=methods,
                decorator_list=[],
            )
        )
    module = ast.fix_missing_locations(ast.Module(body=body, type_ignores=[]))
    source = ast.unparse(module) + "\n"
    compile(source, "ports.py", "exec", dont_inherit=True)
    return source.encode(), unresolved


def port_interfaces_report(
    interfaces: Sequence[PortInterface],
    skipped: Sequence[Mapping[str, str]],
    unresolved: Sequence[str],
    module: bytes,
) -> dict[str, Any]:
    """The evidence record written beside the module."""
    return {
        "schema": PORT_INTERFACES_SCHEMA,
        "authority_status": AUTHORITY_STATUS,
        "binding_note": "python-gate-node@1 binds ports by implementation_ref; this candidate "
        "output does not discharge that obligation (ADR-0011 §3, ADR-0012)",
        "generated": [
            {
                "port_ref": i.port_ref,
                "class": i.class_name,
                "contract_ref": i.contract_ref,
                "contract_digest": i.contract_digest,
                "methods": [m["name"] for m in i.methods],
            }
            for i in interfaces
        ],
        "not_generated": list(skipped),
        "unresolved_annotation_names": list(unresolved),
        "module_digest": digest_bytes(module),
    }
