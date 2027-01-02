"""Stage 15 lowering of one behavior contract through ``l9.binding/python-behavior@1``.

One accepted ``l9.behavior-contract/v1`` document becomes one self-contained Python module with one
module-level callable. Every construct of the document is emitted as the binding maps it, and a
construct or a binding text this module does not implement fails closed. The lowering is the same for
every product kind; the target binding that maps ``generated_behavior`` to it decides where a module
is used.

The module is built as ``ast`` nodes and printed by the emitter of ``passes/python_node.py``: every
string of the document becomes an ``ast.Constant``, so no product text is ever interpolated into code.
The fixed helpers a module needs are copied, as ``ast`` nodes, from ``passes/behavior_runtime.py``.

The callable has the shape the binding states: it resolves the port methods, binds and checks the
inputs, runs the steps in order and returns through exactly one outcome. An operator expression that
is part of a constructed value is computed into a local just before it: operators are total and pure
where the document reads them, so only the place of the computation changes.
"""

from __future__ import annotations

import ast
import builtins
import keyword
import operator
import re
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from functools import cache
from importlib import resources
from pathlib import Path
from typing import Any

from ..engine.errors import LoweringUnavailable, RenderFailed
from ..engine.own_stack import deepest_path, own_stack
from .behavior_contract import (
    BEHAVIOR_CONTRACT_SCHEMA,
    BEHAVIOR_CONTRACT_SCHEMA_ARTIFACT,
    CONTINUE,
    RFC8785,
    UNANSWERED_CLASS,
    read_variables,
)
from .python_node import (
    _emit_module,
    _is_identifier,
    binding_text_digest,
    split_coordinate,
)

PYTHON_BEHAVIOR_TARGET = "python-behavior"
PYTHON_BEHAVIOR_BINDING = "l9.binding/python-behavior@1"
# The binding text this module implements: the digest of its ``maps`` and ``rules``. The maps are
# prose, so an amended sentence can change what a construct means while every key stays; a text that
# differs is refused until this lowering is checked against it.
IMPLEMENTED_BEHAVIOR_BINDING_DIGEST = (
    "sha256:a1c8271cb41674a05a2e8be011ea88073d93dec2f1e791c48b6b14a70cca18b7"
)
KEYWORD_RULE = "a_parameter_or_operation_name_that_is_a_python_keyword_is_refused_and_never_renamed"
_RUNTIME = "behavior_runtime.py"
# What Python writes as a chain or inside brackets nests, in its source and in its tree. Past these
# sizes the same value is written flat: a sum as sum((...)), a deep value through a local, and an outcome
# or effect that many sites select as a local function. No smaller document is written differently.
_CHAIN_OPERANDS = 16
_VALUE_BRACKETS = 40
_REPEATED_NODES = 1_000
_COMPARE: dict[str, type[ast.cmpop]] = {
    "eq": ast.Eq,
    "ne": ast.NotEq,
    "lt": ast.Lt,
    "le": ast.LtE,
    "gt": ast.Gt,
    "ge": ast.GtE,
}


def require_behavior_binding(binding: Mapping[str, Any] | None) -> None:
    """Refuse any ``python-behavior`` entry but the one whose text this module implements."""
    if binding is None:
        raise LoweringUnavailable(
            "the binding catalog holds no behavior binding",
            diagnostics={"binding_ref": PYTHON_BEHAVIOR_BINDING},
        )
    observed = binding_text_digest(binding)
    if (
        binding.get("id") != PYTHON_BEHAVIOR_BINDING
        or binding.get("source_ir") != "behavior_contract"
        or binding.get("schema_ref") != BEHAVIOR_CONTRACT_SCHEMA_ARTIFACT
        or observed != IMPLEMENTED_BEHAVIOR_BINDING_DIGEST
    ):
        raise LoweringUnavailable(
            "the behavior binding's maps and rules are not the ones this lowering implements",
            diagnostics={
                "binding_ref": binding.get("id"),
                "implemented": IMPLEMENTED_BEHAVIOR_BINDING_DIGEST,
                "observed": observed,
            },
        )


def returns_only_records(document: Mapping[str, Any]) -> bool:
    """Whether every outcome returns a record or replays a stored one."""
    return all(
        outcome["class"] == "replay" or "record" in outcome["result"]
        for outcome in document["outcomes"]
    )


def adapter_problem(
    repo_root: Path, coordinate: Any, operations: Sequence[Mapping[str, Any]]
) -> str | None:
    """Why the class *coordinate* names cannot answer the generated calls of *operations*, or None.

    Read with ``ast``, never imported. Each operation needs one method in the class body whose
    keyword parameters are exactly the declared ones, plus ``writes`` for a commit. A parameter the
    generated call may leave out needs a default, because a call the method rejects is unanswered.
    """
    path, symbol = split_coordinate(str(coordinate))
    try:
        module = ast.parse((repo_root / path).read_bytes(), filename=path)
    except (OSError, SyntaxError, ValueError):
        return f"adapter source {path} cannot be parsed"
    found = [
        node
        for node in module.body
        if isinstance(node, ast.ClassDef) and node.name == symbol
    ]
    if len(found) != 1:
        return f"adapter {coordinate} names no top-level class"
    for operation in operations:
        problem = _method_problem(found[0], operation)
        if problem is not None:
            return f"adapter {coordinate}: {problem}"
    return None


def _method_problem(cls: ast.ClassDef, operation: Mapping[str, Any]) -> str | None:
    name = operation["operation"]
    methods = [
        node
        for node in cls.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == name
    ]
    if len(methods) != 1:
        return f"the class body defines {len(methods)} methods {name}"
    args = methods[0].args
    if methods[0].decorator_list:
        return f"method {name} is decorated, so its parameters are not determined"
    positional = [a.arg for a in args.args]
    required = len(args.posonlyargs) + len(positional) - len(args.defaults)
    if args.posonlyargs:
        # Only the receiver may be positional-only.
        if len(args.posonlyargs) != 1:
            return f"method {name} takes positional-only parameters"
        required -= 1
    elif positional:
        positional = positional[1:]
        required -= 1
    else:
        return f"method {name} takes no receiver"
    if args.vararg is not None or args.kwarg is not None:
        return f"method {name} takes variable parameters"
    declared = {p["name"]: p["optional"] for p in operation["parameters"]}
    if operation["class"] == "commit":
        declared["writes"] = False
    accepted = {*positional, *(a.arg for a in args.kwonlyargs)}
    if accepted != set(declared):
        return (
            f"method {name} takes {sorted(accepted)}, and the operation declares "
            f"{sorted(declared)}"
        )
    needed = {*positional[:required]} | {
        a.arg
        for a, default in zip(args.kwonlyargs, args.kw_defaults, strict=True)
        if default is None
    }
    missing = sorted(n for n, optional in declared.items() if optional and n in needed)
    if missing:
        return f"method {name} has no default for optional parameters {missing}"
    return None


def lower_python_behavior(
    document: Mapping[str, Any],
    *,
    function: str,
    product_ref: str,
    contract_ref: str,
    contract_digest: str,
) -> dict[str, Any]:
    """The render payload of one behavior module; refuses what the binding refuses."""
    if document.get("schema") != BEHAVIOR_CONTRACT_SCHEMA:
        raise LoweringUnavailable(
            "no Python lowering exists for this behavior-contract kind",
            diagnostics={"schema": document.get("schema")},
        )
    if not _is_identifier(function):
        raise RenderFailed(
            "a generated behavior callable needs a Python identifier",
            diagnostics={"function": function},
        )
    refused = sorted(
        {
            name
            for port in document["ports"]
            for operation in port["operations"]
            for name in (
                operation["operation"],
                *(p["name"] for p in operation["parameters"]),
            )
            if keyword.iskeyword(name)
        }
    )
    if refused:
        raise LoweringUnavailable(
            "a port operation or parameter has the name of a Python keyword",
            diagnostics={
                "contract_ref": contract_ref,
                "rule": KEYWORD_RULE,
                "names": refused,
            },
        )
    return {
        "function": function,
        "product_ref": product_ref,
        "contract_ref": contract_ref,
        "contract_digest": contract_digest,
        "binding_ref": PYTHON_BEHAVIOR_BINDING,
        "document": document,
    }


def callable_parameters(document: Mapping[str, Any]) -> list[str]:
    """The keyword parameters the document's callable takes, in the binding's order."""
    sources = {entry["from"] for entry in document["inputs"]}
    return [
        *(name for name in ("request", "context") if name in sources),
        *(["ports"] if document["ports"] else []),
    ]


_CONSTANT_OPERATORS: Mapping[str, Callable[..., Any]] = {
    "not": operator.not_,
    "eq": operator.eq,
    "ne": operator.ne,
    "lt": operator.lt,
    "le": operator.le,
    "gt": operator.gt,
    "ge": operator.ge,
    "add": lambda *values: sum(values),
    "sub": operator.sub,
    "and": lambda *values: all(values),
    "or": lambda *values: any(values),
    "ite": lambda holds, value, other: value if holds else other,
}


def invalid_input_value(document: Mapping[str, Any]) -> Any:
    """The value of the outcome *document* answers an input with that it does not accept.

    "No variable is defined there" (l9.schema/behavior-contract@1 ``program.invalid_input``), so it is the same for
    every call and known here.
    """

    def value(node: Mapping[str, Any]) -> Any:
        if "const" in node:
            return node["const"]
        if "sym" in node:
            return node["sym"]
        if "record" in node:
            return {name: value(of) for name, of in sorted(node["record"].items())}
        if "list" in node:
            return [value(of) for of in node["list"]]
        if node.get("op") in _CONSTANT_OPERATORS:
            return _CONSTANT_OPERATORS[node["op"]](*map(value, node["args"]))
        raise LoweringUnavailable(
            "the invalid_input outcome reads something no call has there",
            diagnostics={"outcome": document["invalid_input"], "value": dict(node)},
        )

    (outcome,) = (
        o for o in document["outcomes"] if o["id"] == document["invalid_input"]
    )
    return value(outcome["result"])


def lower_node_behaviors(
    ir: Mapping[str, Any], documents: Mapping[str, Any]
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """The generable actions of *ir* lowered: action -> what a composition root needs of it, and
    module name -> render payload.
    """
    return _lower_operations(
        ir,
        documents,
        [
            (a["action_ref"], a["behavior"].get("behavior_contract_ref"))
            for a in ir["interfaces"]["actions"]
            if a["behavior"]["disposition"] == "generable"
        ],
    )


def lower_surface_behaviors(
    ir: Mapping[str, Any], documents: Mapping[str, Any]
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """The public surfaces of a realizable *ir* that name a behavior contract, lowered the same way.

    A surface carries no disposition. In an ImplementationIR without blockers each one that names a
    contract is generable, so one whose document is missing here is refused and never left out.
    """
    contracted = [
        (surface["id"], surface["behavior_contract_ref"])
        for surface in ir["interfaces"].get("public_programmatic_surfaces") or []
        if surface.get("behavior_contract_ref") is not None
    ]
    missing = [ref for _, ref in contracted if ref not in documents]
    if missing:
        raise LoweringUnavailable(
            "a public surface names a behavior contract that is not resolved here",
            diagnostics={"behavior_contracts": missing},
        )
    return _lower_operations(ir, documents, contracted)


def _lower_operations(
    ir: Mapping[str, Any],
    documents: Mapping[str, Any],
    operations: Sequence[tuple[str, Any]],
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """One module and one callable per operation, both named ``behavior_<operation id>``.

    Two ids that give one name are numbered in the ImplementationIR's order.
    """
    digests = {e["ref"]: e["digest"] for e in ir["provenance"]["behavior_contracts"]}
    names = _Names(set())
    described: dict[str, dict[str, Any]] = {}
    modules: dict[str, dict[str, Any]] = {}
    for operation, ref in operations:
        document = documents.get(ref)
        if document is None:
            continue
        slug = re.sub(r"[^0-9a-z]+", "_", operation.lower()).strip("_")
        function = names.fresh(f"behavior_{slug}")
        modules[function] = lower_python_behavior(
            document,
            function=function,
            product_ref=str(ir["subject"]["product_ref"]),
            contract_ref=ref,
            contract_digest=str(digests.get(ref)),
        )
        described[operation] = {
            "action_ref": operation,
            "kind": document["schema"],
            "contract_ref": ref,
            "contract_digest": digests.get(ref),
            "module": function,
            "function": function,
            "parameters": callable_parameters(document),
            "invalid_input": invalid_input_value(document),
            "ports": [
                [p["port_ref"], [o["operation"] for o in p["operations"]]]
                for p in document["ports"]
            ],
        }
    return described, modules


# ─────────────────────────────────────────────────────────────────────────────
# The fixed helpers, as ast nodes
# ─────────────────────────────────────────────────────────────────────────────

_Definition = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Assign


@cache
def _runtime() -> tuple[dict[str, _Definition], dict[str, ast.stmt]]:
    """``behavior_runtime.py`` as name -> definition and imported name -> import statement."""
    source = resources.files(__package__).joinpath(_RUNTIME).read_text("utf-8")
    definitions: dict[str, _Definition] = {}
    imports: dict[str, ast.stmt] = {}
    for node in ast.parse(source).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            definitions[node.name] = node
        elif isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            definitions[node.targets[0].id] = node
        elif isinstance(node, ast.Import):
            for alias in node.names:
                imports[alias.name] = ast.Import(names=[alias])
        elif isinstance(node, ast.ImportFrom) and node.module != "__future__":
            for alias in node.names:
                imports[alias.name] = ast.ImportFrom(
                    module=node.module, names=[alias], level=0
                )
    return definitions, imports


def _loaded(nodes: Sequence[ast.AST]) -> set[str]:
    return {
        node.id
        for root in nodes
        for node in ast.walk(root)
        if isinstance(node, ast.Name)
    }


def _helpers(body: Sequence[ast.stmt]) -> tuple[list[ast.stmt], list[ast.stmt]]:
    """(imports, definitions) of every helper *body* uses, directly or through another helper."""
    definitions, imports = _runtime()
    needed: set[str] = set()
    pending = _loaded(body)
    while pending:
        name = pending.pop()
        if name in definitions and name not in needed:
            needed.add(name)
            pending |= _loaded([definitions[name]])
    used = _loaded([*body, *(definitions[name] for name in needed)])
    modules: dict[str, list[ast.alias]] = {}
    heads: list[ast.stmt] = []
    for name, statement in imports.items():
        if name not in used:
            continue
        if isinstance(statement, ast.ImportFrom):
            modules.setdefault(str(statement.module), []).extend(statement.names)
        else:
            heads.append(statement)
    heads += [
        ast.ImportFrom(module=module, names=names, level=0)
        for module, names in modules.items()
    ]
    return heads, [node for name, node in definitions.items() if name in needed]


# ─────────────────────────────────────────────────────────────────────────────
# ast construction
# ─────────────────────────────────────────────────────────────────────────────


def _load(name: str) -> ast.Name:
    if not _is_identifier(name):
        raise RenderFailed(
            "refusing to render a non-identifier name", diagnostics={"name": name}
        )
    return ast.Name(id=name, ctx=ast.Load())


def _store(name: str) -> ast.Name:
    return ast.Name(id=_load(name).id, ctx=ast.Store())


def _literal(value: Any) -> ast.expr:
    if isinstance(value, int) and not isinstance(value, bool) and value < 0:
        return ast.UnaryOp(op=ast.USub(), operand=ast.Constant(value=-value))
    if value is None or isinstance(value, (bool, int, str)):
        return ast.Constant(value=value)
    if isinstance(value, tuple):
        return ast.Tuple(elts=[_literal(v) for v in value], ctx=ast.Load())
    raise RenderFailed(
        "unsupported constant", diagnostics={"type": type(value).__name__}
    )


def _tuple(*elements: ast.expr) -> ast.Tuple:
    return ast.Tuple(elts=list(elements), ctx=ast.Load())


def _dict(entries: Sequence[tuple[str, ast.expr]]) -> ast.Dict:
    return ast.Dict(
        keys=[ast.Constant(value=name) for name, _ in entries],
        values=[value for _, value in entries],
    )


def _call(function: str, *args: ast.expr, **keywords: ast.expr) -> ast.Call:
    return ast.Call(
        func=_load(function),
        args=list(args),
        keywords=[ast.keyword(arg=k, value=v) for k, v in keywords.items()],
    )


def _set(name: str, value: ast.expr) -> ast.Assign:
    return ast.Assign(targets=[_store(name)], value=value)


def _doc(text: str) -> ast.Expr:
    return ast.Expr(value=ast.Constant(value=text))


def _is(left: ast.expr, right: ast.expr, *, negated: bool = False) -> ast.Compare:
    return ast.Compare(
        left=left, ops=[ast.IsNot() if negated else ast.Is()], comparators=[right]
    )


def _arguments(
    *, args: Sequence[ast.arg] = (), kwonlyargs: Sequence[ast.arg] = ()
) -> ast.arguments:
    return ast.arguments(
        posonlyargs=[],
        args=list(args),
        vararg=None,
        kwonlyargs=list(kwonlyargs),
        kw_defaults=[None] * len(kwonlyargs),
        kwarg=None,
        defaults=[],
    )


class _Names:
    """Python locals for document names: readable, deterministic and never reused."""

    def __init__(self, taken: set[str]) -> None:
        # "l" is a legal document name and an ambiguous Python one (E741).
        self.taken = {*taken, *keyword.kwlist, *dir(builtins), "l"}
        self.counts: dict[str, int] = {}

    def fresh(self, wanted: str) -> str:
        count = self.counts.get(wanted, 1)
        name = wanted if count == 1 else f"{wanted}_{count}"
        while name in self.taken:
            count += 1
            name = f"{wanted}_{count}"
        self.counts[wanted] = count
        self.taken.add(name)
        return name


def _chain_operands(node: Any) -> int:
    """The operands of the chain a left-nested sum would be written as."""
    count = 1
    while isinstance(node, Mapping) and node.get("op") in ("add", "sub"):
        count += len(node["args"]) - 1
        node = node["args"][0]
    return count


def _addends(node: Mapping[str, Any]) -> Iterator[Mapping[str, Any]]:
    """The operands of *node* and of every add among them, in order. Integers add in any grouping."""
    pending = [node]
    while pending:
        current = pending.pop()
        if current.get("op") == "add":
            pending.extend(reversed(current["args"]))
        else:
            yield current


def _size(node: Any) -> int:
    """The nodes of a part of a document. Iterative."""
    count, pending = 0, [node]
    while pending:
        current = pending.pop()
        count += 1
        if isinstance(current, Mapping):
            pending.extend(current.values())
        elif isinstance(current, list):
            pending.extend(current)
    return count


# Names of the callable's own parameters and of the two locals every port call assigns.
_FIXED = ("request", "context", "ports", "answer", "fields")


class _Callable:
    """Builds the module-level tables and the one callable of a document."""

    def __init__(self, document: Mapping[str, Any], function: str) -> None:
        self.document = document
        definitions, imports = _runtime()
        self.names = _Names({function, *definitions, *imports, *_FIXED})
        self.function = function
        self.enums = {e["id"]: tuple(e["values"]) for e in document["enums"]}
        self.sorts: dict[str, str] = {}
        self.tables: list[ast.stmt] = []
        self.effects = {e["id"]: e for e in document["effects"]}
        self.outcomes = {o["id"]: o for o in document["outcomes"]}
        self.operations: dict[tuple[str, str], Mapping[str, Any]] = {}
        self.methods: dict[tuple[str, str], tuple[str, str]] = {}
        self.locals: dict[str, str] = {}
        self.optional: set[str] = set()
        self.read = set(read_variables(self._reading()))
        self.shared = self._repeated()
        # An outcome that reads effect fields is given the ones of the call that selects it.
        self.parameters = {
            key: ["fields"]
            if any(
                v.startswith("effect.")
                for v in read_variables([self.outcomes[key]["result"]])
            )
            else []
            for kind, key in self.shared
            if kind == "outcome"
        }

    def _reading(self) -> list[Any]:
        """Every place of the document that reads a variable."""
        document = self.document
        reading: list[Any] = [o["result"] for o in document["outcomes"]]
        for step in document["steps"]:
            for kind, key in (
                ("derive", "value"),
                ("guard", "require"),
                ("read", "arguments"),
            ):
                if kind in step:
                    reading.append(step[kind][key])
        for effect in document["effects"]:
            reading.append(effect["arguments"])
            reading += [w["fields"] for w in effect.get("writes") or []]
        return reading

    def _repeated(self) -> dict[tuple[str, str], str]:
        """The outcomes and effects written once, as a local function: ("outcome", id) -> its name.

        Each site that selects one normally holds its whole text. Where that text times the sites is
        large the sites call a function instead, so the module grows with the document and not with
        its square.
        """
        document = self.document
        targets: list[Any] = [
            {"outcome": document["invalid_input"]},
            document["finish"],
        ]
        for step in document["steps"]:
            for body in step.values():
                targets += [body.get("otherwise"), body.get("undigestible")]
                targets += (body.get("outcome_map") or {}).values()
        sites: Counter[tuple[str, str]] = Counter(
            next(iter(t.items())) for t in targets if isinstance(t, Mapping)
        )
        shared: dict[tuple[str, str], str] = {}

        def settle(key: tuple[str, str], size: int) -> None:
            if sites[key] > 1 and sites[key] * size > _REPEATED_NODES:
                shared[key] = self.names.fresh("_".join(key))
                sites[key] = 1

        sizes = {o: _size(body["result"]) for o, body in self.outcomes.items()}
        for effect_id, effect in self.effects.items():
            mapped = list(effect["outcome_map"].values())
            own = _size(effect["arguments"]) + _size(effect.get("writes") or [])
            settle(("effect", effect_id), own + sum(sizes[o] for o in mapped))
            for outcome in mapped:
                sites[("outcome", outcome)] += sites[("effect", effect_id)]
        for outcome, size in sizes.items():
            settle(("outcome", outcome), size)
        return shared

    def shared_functions(self) -> list[ast.stmt]:
        """The local functions of :meth:`_repeated`. They read the callable's locals where they are called."""
        functions: list[ast.stmt] = []
        for (kind, key), name in self.shared.items():
            effect = kind == "effect"
            parameters = [] if effect else self.parameters[key]
            self.optional |= {
                f"effect.{f['name']}"
                for operation in self.operations.values()
                for outcome in operation["outcomes"]
                for f in outcome["fields"]
                if f["optional"] and parameters
            }
            body = self.effect(self.effects[key]) if effect else self.written(key)
            function = ast.AsyncFunctionDef if effect else ast.FunctionDef
            functions.append(
                function(
                    name=name,
                    args=_arguments(
                        args=[
                            ast.arg(arg=p, annotation=_load("Any")) for p in parameters
                        ]
                    ),
                    body=body,
                    decorator_list=[],
                    returns=_load("Outcome"),
                )
            )
        return functions

    # Module-level tables.

    def sort(self, sort: str) -> ast.expr:
        """How the helpers name a sort: a built-in name, or the tuple of an enum's values."""
        if sort not in self.enums:
            return ast.Constant(value=sort)
        if sort not in self.sorts:
            name = self.names.fresh(f"_ENUM_{sort.upper()}")
            self.sorts[sort] = name
            self.tables.append(_set(name, _literal(self.enums[sort])))
        return _load(self.sorts[sort])

    def place(self, entry: Mapping[str, Any]) -> list[ast.expr]:
        return [
            self.sort(entry["sort"]),
            ast.Constant(value=entry["optional"]),
            ast.Constant(value=entry["nullable"]),
        ]

    def declare_operations(self) -> list[ast.stmt]:
        """One answer table and one resolved method per declared operation, in declared order."""
        resolved: list[ast.stmt] = []
        for port in self.document["ports"]:
            for operation in port["operations"]:
                name = operation["operation"]
                rows = [
                    (
                        outcome["outcome"],
                        _tuple(
                            *(
                                _tuple(ast.Constant(value=f["name"]), *self.place(f))
                                for f in outcome["fields"]
                            )
                        ),
                    )
                    for outcome in operation["outcomes"]
                ]
                table = self.names.fresh(f"_ANSWERS_{name.upper()}")
                self.tables.append(_set(table, _dict(rows)))
                method = self.names.fresh(f"call_{name}")
                self.operations[(port["port_ref"], name)] = operation
                self.methods[(port["port_ref"], name)] = (method, table)
                resolved.append(
                    _set(
                        method,
                        _call(
                            "_method",
                            _load("ports"),
                            ast.Constant(value=port["port_ref"]),
                            ast.Constant(value=name),
                        ),
                    )
                )
        return resolved

    # Expressions and values.

    def variable(self, name: str) -> ast.expr:
        if name.startswith("effect."):
            return ast.Subscript(
                value=_load("fields"),
                slice=ast.Constant(value=name.removeprefix("effect.")),
                ctx=ast.Load(),
            )
        return _load(self.locals[name])

    def predicate(self, node: Mapping[str, Any], *, negated: bool = False) -> ast.expr:
        variable = self.variable(node["var"])
        if node["op"] == "is_present":
            return _is(variable, _load("_ABSENT"), negated=not negated)
        return _is(variable, ast.Constant(value=None), negated=negated)

    def expression(self, node: Mapping[str, Any]) -> ast.expr:
        if "const" in node:
            return _literal(node["const"])
        if "sym" in node:
            return ast.Constant(value=node["sym"])
        if "op" not in node:
            return self.variable(node["var"])
        operator = node["op"]
        if operator in ("is_present", "is_null"):
            return self.predicate(node)
        args = node["args"]
        if operator == "not":
            return self.negation(args[0])
        if operator in ("and", "or"):
            return ast.BoolOp(
                op=ast.And() if operator == "and" else ast.Or(),
                values=[self.expression(a) for a in args],
            )
        if operator == "ite":
            test, then, other = (self.expression(a) for a in args)
            return ast.IfExp(test=test, body=then, orelse=other)
        if operator == "add" and _chain_operands(node) > _CHAIN_OPERANDS:
            return _call("sum", _tuple(*(self.expression(a) for a in _addends(node))))
        if operator in ("add", "sub"):
            total = self.expression(args[0])
            for argument in args[1:]:
                total = ast.BinOp(
                    left=total,
                    op=ast.Add() if operator == "add" else ast.Sub(),
                    right=self.expression(argument),
                )
            return total
        if operator in _COMPARE:
            return self.comparison(operator, *args)
        raise LoweringUnavailable(
            "the behavior binding maps no such operator",
            diagnostics={"operator": operator},
        )

    def comparison(
        self, operator: str, left: Mapping[str, Any], right: Mapping[str, Any]
    ) -> ast.expr:
        """One comparison. A boolean constant is compared by identity, which is equal for booleans."""
        if operator in ("eq", "ne") and isinstance(left.get("const"), bool):
            left, right = right, left
        if operator in ("eq", "ne") and isinstance(right.get("const"), bool):
            return _is(
                self.expression(left), self.expression(right), negated=operator == "ne"
            )
        return ast.Compare(
            left=self.expression(left),
            ops=[_COMPARE[operator]()],
            comparators=[self.expression(right)],
        )

    def negation(self, node: Mapping[str, Any]) -> ast.expr:
        if node.get("op") in ("is_present", "is_null"):
            return self.predicate(node, negated=True)
        if node.get("op") == "not":
            return self.expression(node["args"][0])
        if node.get("op") in ("eq", "ne") and any(
            isinstance(a.get("const"), bool) for a in node["args"]
        ):
            return self.comparison("ne" if node["op"] == "eq" else "eq", *node["args"])
        return ast.UnaryOp(op=ast.Not(), operand=self.expression(node))

    def value(
        self, node: Mapping[str, Any], before: list[ast.stmt], brackets: int = 0
    ) -> ast.expr:
        """One value; *before* receives the locals its operator expressions are computed into.

        *brackets* is how many enclose the value where it is written. A constructed value under too
        many of them is computed into a local too.
        """
        if brackets >= _VALUE_BRACKETS and ("record" in node or "list" in node):
            name = self.names.fresh("value")
            before.append(_set(name, self.value(node, before)))
            return _load(name)
        if "record" in node:
            # The order of a record's members is not meaning: they are built in code point order.
            return self.members(
                dict(sorted(node["record"].items())), before, brackets=brackets + 2
            )
        if "list" in node:
            elements = [
                self.value(child, before, brackets + 1) for child in node["list"]
            ]
            return ast.List(elts=elements, ctx=ast.Load())
        if "op" in node:
            name = self.names.fresh("value")
            before.append(_set(name, self.expression(node)))
            return _load(name)
        return self.expression(node)

    def members(
        self,
        members: Mapping[str, Any],
        before: list[ast.stmt],
        *,
        call: bool = False,
        brackets: int = 0,
    ) -> ast.expr:
        """A new dict in the given order, without the members that are absent.

        The arguments of a call keep an absent member: ``_call`` leaves it out.
        """
        entries = [
            (name, self.value(child, before, brackets))
            for name, child in members.items()
        ]
        built = _dict(entries)
        bare = (child.get("var") for child in members.values() if "op" not in child)
        if not call and any(name in self.optional for name in bare):
            return _call("_present", built)
        return built

    # Statements.

    def inputs(self) -> list[ast.stmt]:
        lines: list[ast.stmt] = []
        for entry in self.document["inputs"]:
            looked_up = _call(
                "_input",
                _load(entry["from"]),
                _load("dict" if entry["from"] == "request" else "Mapping"),
                _literal(tuple(entry["path"])),
                *self.place(entry),
            )
            name = f"input.{entry['name']}"
            if entry["optional"]:
                self.optional.add(name)
            if name in self.read:
                self.locals[name] = self.names.fresh(f"input_{entry['name']}")
                lines.append(_set(self.locals[name], looked_up))
            else:
                lines.append(ast.Expr(value=looked_up))
        if not lines:
            return []
        return [
            ast.Try(
                body=lines,
                handlers=[
                    ast.ExceptHandler(
                        type=_load("_InvalidInput"),
                        name=None,
                        body=self.returned(self.document["invalid_input"]),
                    )
                ],
                orelse=[],
                finalbody=[],
            )
        ]

    def returned(self, outcome_id: str) -> list[ast.stmt]:
        """Return through one outcome."""
        name = self.shared.get(("outcome", outcome_id))
        if name is None:
            return self.written(outcome_id)
        given = [_load(p) for p in self.parameters[outcome_id]]
        return [ast.Return(value=_call(name, *given))]

    def written(self, outcome_id: str) -> list[ast.stmt]:
        """Build the outcome's value here and return it."""
        outcome = self.outcomes[outcome_id]
        before: list[ast.stmt] = []
        value = self.value(outcome["result"], before)
        return [
            *before,
            ast.Return(
                value=_call(
                    "Outcome",
                    outcome=ast.Constant(value=outcome["id"]),
                    outcome_class=ast.Constant(value=outcome["class"]),
                    reason_code=ast.Constant(value=outcome.get("reason_code")),
                    contract=ast.Constant(value=outcome["contract"]),
                    value=value,
                )
            ),
        ]

    def target(self, target: Mapping[str, str]) -> list[ast.stmt]:
        if "outcome" in target:
            return self.returned(target["outcome"])
        name = self.shared.get(("effect", target["effect"]))
        if name is not None:
            return [ast.Return(value=ast.Await(value=_call(name)))]
        return self.effect(self.effects[target["effect"]])

    def port_call(
        self,
        body: Mapping[str, Any],
        before: list[ast.stmt],
        writes: ast.expr | None = None,
    ) -> ast.Assign:
        key = (body["port_ref"], body["operation"])
        operation = self.operations[key]
        method, table = self.methods[key]
        arguments = self.members(
            {
                p["name"]: body["arguments"][p["name"]]
                for p in operation["parameters"]
                if p["name"] in body["arguments"]
            },
            before,
            call=True,
        )
        if writes is not None and isinstance(arguments, ast.Dict):
            arguments.keys.append(ast.Constant(value="writes"))
            arguments.values.append(writes)
        kind = UNANSWERED_CLASS[operation["class"]]
        unanswered = next(
            o["outcome"] for o in operation["outcomes"] if o["class"] == kind
        )
        return ast.Assign(
            targets=[
                ast.Tuple(elts=[_store("answer"), _store("fields")], ctx=ast.Store())
            ],
            value=ast.Await(
                value=_call(
                    "_call",
                    _load(method),
                    arguments,
                    _load(table),
                    ast.Constant(value=unanswered),
                )
            ),
        )

    @staticmethod
    def answered(outcome: str, body: list[ast.stmt]) -> ast.If:
        return ast.If(
            test=ast.Compare(
                left=_load("answer"),
                ops=[ast.Eq()],
                comparators=[ast.Constant(value=outcome)],
            ),
            body=body,
            orelse=[],
        )

    def effect(self, effect: Mapping[str, Any]) -> list[ast.stmt]:
        """The one port call of the effect, then the outcome its answer selects."""
        before: list[ast.stmt] = []
        operation = self.operations[(effect["port_ref"], effect["operation"])]
        writes = None
        if operation["class"] == "commit":
            pairs = []
            for write, declared in zip(
                effect["writes"], operation["writes"], strict=True
            ):
                ordered = {
                    f["name"]: write["fields"][f["name"]]
                    for f in declared["fields"]
                    if f["name"] in write["fields"]
                }
                record = ast.Constant(value=write["record"])
                pairs.append(_tuple(record, self.members(ordered, before)))
            writes = _tuple(*pairs)
        call = self.port_call(effect, before, writes)
        declared_outcomes = operation["outcomes"]
        kind = UNANSWERED_CLASS[operation["class"]]
        last = next(o for o in declared_outcomes if o["class"] == kind)
        branches: list[ast.stmt] = [
            self.answered(o["outcome"], self.effect_outcome(effect, o))
            for o in declared_outcomes
            if o is not last
        ]
        return [*before, call, *branches, *self.effect_outcome(effect, last)]

    def effect_outcome(
        self, effect: Mapping[str, Any], outcome: Mapping[str, Any]
    ) -> list[ast.stmt]:
        optional = {f"effect.{f['name']}" for f in outcome["fields"] if f["optional"]}
        kept = self.optional
        self.optional = kept | optional
        try:
            return self.returned(effect["outcome_map"][outcome["outcome"]])
        finally:
            self.optional = kept

    def read_step(self, body: Mapping[str, Any]) -> list[ast.stmt]:
        lines: list[ast.stmt] = []
        operation = self.operations[(body["port_ref"], body["operation"])]
        lines.append(self.port_call(body, lines))
        for outcome in operation["outcomes"]:
            target = body["outcome_map"][outcome["outcome"]]
            if target != CONTINUE:
                lines.append(self.answered(outcome["outcome"], self.target(target)))
        for outcome in operation["outcomes"]:
            if body["outcome_map"][outcome["outcome"]] != CONTINUE:
                continue
            for entry in outcome["fields"]:
                name = f"{body['name']}.{entry['name']}"
                if entry["optional"]:
                    self.optional.add(name)
                if name not in self.read:
                    continue
                self.locals[name] = self.names.fresh(f"{body['name']}_{entry['name']}")
                field = ast.Subscript(
                    value=_load("fields"),
                    slice=ast.Constant(value=entry["name"]),
                    ctx=ast.Load(),
                )
                lines.append(_set(self.locals[name], field))
        return lines

    def derive_step(self, body: Mapping[str, Any]) -> list[ast.stmt]:
        node = body["value"]
        lines: list[ast.stmt] = []
        if node.get("op") == "digest":
            value = self.digest(node, body.get("undigestible"), lines)
        else:
            value = self.expression(node)
        unused = f"_unused_{body['name']}".rstrip("_")
        wanted = body["name"] if body["name"] in self.read else unused
        name = self.names.fresh(wanted)
        self.locals[body["name"]] = name
        return [*lines, _set(name, value)]

    def digest(
        self,
        node: Mapping[str, Any],
        undigestible: Mapping[str, str] | None,
        before: list[ast.stmt],
    ) -> ast.expr:
        value = self.value(node["of"], before)
        if not isinstance(value, ast.Name):
            name = self.names.fresh("digested")
            before.append(_set(name, value))
            value = _load(name)
        exact = node["canonicalization"] == RFC8785
        if undigestible is not None:
            before.append(
                ast.If(
                    test=ast.UnaryOp(
                        op=ast.Not(), operand=_call("_has_exact_integers", value)
                    ),
                    body=self.target(undigestible),
                    orelse=[],
                )
            )
        text = _call(
            "_sha256", _call("_rfc8785" if exact else "_canonical_json", value)
        )
        if node["encoding"] == "bare":
            return text
        return ast.BinOp(left=ast.Constant(value="sha256:"), op=ast.Add(), right=text)

    def steps(self) -> Iterator[ast.stmt]:
        for step in self.document["steps"]:
            ((kind, body),) = step.items()
            if kind == "guard":
                yield ast.If(
                    test=self.negation(body["require"]),
                    body=self.target(body["otherwise"]),
                    orelse=[],
                )
            elif kind == "derive":
                yield from self.derive_step(body)
            else:
                yield from self.read_step(body)
        yield from self.target(self.document["finish"])

    def build(self) -> ast.FunctionDef | ast.AsyncFunctionDef:
        document = self.document
        accepted = callable_parameters(document)
        body: list[ast.stmt] = [
            _doc(
                "Run the behavior once. The outcome is returned; only a missing port method raises."
                if document["ports"]
                else "Run the behavior once and return its outcome."
            )
        ]
        body += self.declare_operations()
        steps = [*self.inputs(), *self.steps()]
        # Written last, when every local has its name, and placed before the first use.
        body += [*self.shared_functions(), *steps]
        mapping = ast.Subscript(
            value=_load("Mapping"),
            slice=_tuple(_load("str"), _load("Any")),
            ctx=ast.Load(),
        )
        parameters = [
            ast.arg(arg=name, annotation=_load("Any") if name == "request" else mapping)
            for name in accepted
        ]
        kind = ast.AsyncFunctionDef if document["ports"] else ast.FunctionDef
        return kind(
            name=self.function,
            args=_arguments(kwonlyargs=parameters),
            body=body,
            decorator_list=[],
            returns=_load("Outcome"),
        )


def behavior_module(payload: Mapping[str, Any]) -> ast.Module:
    """The complete module of one lowered behavior."""
    lowering = _Callable(payload["document"], payload["function"])
    function = lowering.build()
    own: list[ast.stmt] = [*lowering.tables, function]
    imports, helpers = _helpers(own)
    constants = [n for n in helpers if isinstance(n, ast.Assign)]
    definitions = [n for n in helpers if not isinstance(n, ast.Assign)]
    return ast.Module(
        body=[
            _doc(
                f"Generated behavior of {payload['document']['operation']['ref']!r} for "
                f"{payload['product_ref']!r}.\n\n"
                "Generated by l9-semantic-compiler Stage 15 (target_artifacts) through "
                f"{payload['binding_ref']}\n"
                f"from {payload['contract_ref']} ({payload['contract_digest']}).\n"
                "Do not edit: regenerate.\n"
            ),
            ast.ImportFrom(
                module="__future__", names=[ast.alias(name="annotations")], level=0
            ),
            *imports,
            _set("BEHAVIOR_CONTRACT", ast.Constant(value=payload["contract_ref"])),
            _set(
                "BEHAVIOR_CONTRACT_DIGEST",
                ast.Constant(value=payload["contract_digest"]),
            ),
            *constants,
            *lowering.tables,
            *definitions,
            function,
        ],
        type_ignores=[],
    )


@own_stack
def render_python_behavior(payload: Mapping[str, Any]) -> bytes:
    """Render one behavior module; the source is compiled before it is returned.

    Whatever this interpreter cannot build, print or compile is a refusal that names the contract and the
    place where its document nests deepest.
    """
    try:
        tree = ast.fix_missing_locations(behavior_module(payload))
        text = _emit_module(tree, frozenset())
        compile(text, "<behavior>", "exec", dont_inherit=True)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        raise RenderFailed(
            "the behavior cannot be rendered as Python source this interpreter compiles",
            diagnostics={
                "contract_ref": payload["contract_ref"],
                "construct": deepest_path(payload["document"]),
                "error": type(exc).__name__,
            },
        ) from exc
    return text.encode("utf-8")


__all__ = [
    "IMPLEMENTED_BEHAVIOR_BINDING_DIGEST",
    "PYTHON_BEHAVIOR_BINDING",
    "PYTHON_BEHAVIOR_TARGET",
    "adapter_problem",
    "behavior_module",
    "callable_parameters",
    "lower_node_behaviors",
    "lower_python_behavior",
    "lower_surface_behaviors",
    "render_python_behavior",
    "require_behavior_binding",
    "returns_only_records",
]
