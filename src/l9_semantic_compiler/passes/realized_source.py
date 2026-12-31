"""Whether the code an ``implementation_ref`` names realizes anything (docs/adr/0039).

A class whose every method ends in ``raise`` answers no call, whatever it raises. Counted as a bound
implementation it would let a product be built, and be reported ready, with nothing behind its ports.
Such code is judged by its structure only. That a port has no provider on purpose is a decision of the
product, so it is read from the product's declaration (``l9.unbound-port/v1``) and never from the name
of an exception, a comment or a message.

The source is parsed, never imported. Only what is certain from the files that define the code counts: it is
a placeholder when every other way to answer is seen to be absent. An operation can also be given in the
constructor, assigned in the class body or from outside, inherited, passed on by ``__getattr__`` or supplied
by a decorator. Wherever one of these is possible the code is accepted as before.
"""

from __future__ import annotations

import ast
import builtins
from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any

import yaml

from ..engine.errors import SemanticCompilerError
from .declared_sources import _entry_file

ONLY_RAISES = (
    "implementation_ref names code that only raises, and no declared port realization says that "
    "the port has no provider"
)
_REALIZATIONS = "port_realizations"
_UNBOUND_PORT = "l9.unbound-port/v1"
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
_DEFINITIONS = (*_FUNCTIONS, ast.ClassDef)
_SCOPES = (*_DEFINITIONS, ast.Lambda)
_Function = ast.FunctionDef | ast.AsyncFunctionDef
_Definition = _Function | ast.ClassDef

_TYPING = ("typing", "typing_extensions")
_PROTOCOLS = frozenset(f"{module}.Protocol" for module in _TYPING)
# Bases that hold no method of the port.
_EMPTY_BASES = _PROTOCOLS | {
    "builtins.object",
    "abc.ABC",
    *(f"{module}.Generic" for module in _TYPING),
}
_OVERLOADS = frozenset(f"{module}.overload" for module in _TYPING)
_DATACLASS = "dataclasses.dataclass"
_ABSTRACT = "abc.abstractmethod"
_STATIC = "builtins.staticmethod"
# Decorators that leave a call of what they decorate as it is written.
_PASSIVE_DECORATORS = frozenset(
    {
        _STATIC,
        "builtins.classmethod",
        "builtins.property",
        _ABSTRACT,
        _DATACLASS,
        *(
            f"{module}.{name}"
            for module in _TYPING
            for name in ("final", "override", "runtime_checkable")
        ),
    }
)
# Special methods that a call of an operation does not reach. Every other one is judged like a method.
_NO_OPERATION = frozenset(
    {
        "__init__",
        "__post_init__",
        "__del__",
        "__repr__",
        "__str__",
        "__eq__",
        "__ne__",
        "__hash__",
        "__bool__",
        "__exit__",
        "__aexit__",
    }
)
# Special methods that can replace an operation the class defines, and names that can assign one unseen.
_REDIRECTS = frozenset({"__getattribute__", "__new__", "__init_subclass__"})
_UNSEEN = frozenset({"setattr", "vars", "__dict__", "__setattr__"})
# Built-ins that take an object and assign nothing to it.
_READS = frozenset(
    f"builtins.{name}"
    for name in ("repr", "str", "id", "isinstance", "issubclass", "super")
)
_NOT_CALLABLE = (
    ast.Constant,
    ast.List,
    ast.Tuple,
    ast.Set,
    ast.Dict,
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
    ast.JoinedStr,
    ast.Compare,
)
_PLAIN_TYPES = frozenset(
    f"builtins.{name}" for name in ("str", "int", "float", "bool", "bytes")
)


def declared_unavailable(
    repository: Mapping[str, Any], repo_root: Path
) -> frozenset[str]:
    """The implementation_refs the product declares to have no provider.

    Read from the documents ``port_realizations`` lists. One that does not read is left to
    ``passes/port_realization.py``, which judges the declaration itself.
    """
    declared = repository.get(_REALIZATIONS)
    names = declared.get("documents") if isinstance(declared, Mapping) else None
    found: set[str] = set()
    for name in names if isinstance(names, list) else []:
        try:
            _, raw = _entry_file({"path": name}, _REALIZATIONS, repo_root)
            document = yaml.safe_load(raw)
        except (SemanticCompilerError, OSError, yaml.YAMLError):
            continue
        if (
            isinstance(document, dict)
            and document.get("schema") == _UNBOUND_PORT
            and isinstance(document.get("implementation_ref"), str)
        ):
            found.add(document["implementation_ref"])
    return frozenset(found)


def only_raises(coordinate: str, repo_root: Path) -> bool:
    """Whether it is certain that no call of the code *coordinate* names can return.

    *coordinate* is one ``verify_source_coordinate`` accepts. Without a symbol the whole module is
    judged: its functions and its classes that have methods.
    """
    path, _, symbol = coordinate.partition("::")
    module = _Module.read(repo_root / path, repo_root)
    if module is None:
        return False
    if symbol:
        found = module.definitions.get(symbol)
        return found is not None and _placeholder(found, module) is True
    if module.offers_another_name():
        return False
    verdicts = [_placeholder(node, module) for node in module.definitions.values()]
    judged = [verdict for verdict in verdicts if verdict is not None]
    return bool(judged) and all(judged)


def answers_none_of(
    coordinate: str, repo_root: Path, operations: Iterable[str]
) -> bool:
    """Whether the class *coordinate* names defines each of *operations* and certainly none can return.

    Other methods do not count: closing a connection that was never opened realizes no operation.
    """
    path, _, symbol = coordinate.partition("::")
    module = _Module.read(repo_root / path, repo_root)
    found = module.definitions.get(symbol) if module is not None else None
    called = frozenset(operations)
    if module is None or not called or not isinstance(found, ast.ClassDef):
        return False
    methods = [
        item
        for item in found.body
        if isinstance(item, _FUNCTIONS)
        and item.name in called
        and not module.is_overload(item)
    ]
    return (
        {method.name for method in methods} == called
        and all(_never_returns(method, module) for method in methods)
        and not _may_supply(found, module, called)
    )


# ── one source file ──────────────────────────────────────────────────────────


@dataclass(frozen=True)
class _Module:
    source: Path
    tree: ast.Module
    repo_root: Path

    @classmethod
    def read(cls, source: Path, repo_root: Path) -> _Module | None:
        if source.suffix != ".py":
            return None
        try:
            return cls(source, ast.parse(source.read_bytes()), repo_root)
        except (OSError, SyntaxError, ValueError):
            return None

    @cached_property
    def definitions(self) -> dict[str, _Definition]:
        return {
            node.name: node
            for node in self.tree.body
            if isinstance(node, _DEFINITIONS) and not self.is_overload(node)
        }

    @cached_property
    def _bindings(self) -> dict[str, list[str | None]]:
        """Every name bound outside the functions and classes, once per binding: its origin if imported."""
        found: dict[str, list[str | None]] = {}
        for node in _within(self.tree.body):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.partition(".")[0]
                    origin = alias.name if alias.asname else top
                    found.setdefault(alias.asname or top, []).append(origin)
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    source = None if node.level else f"{node.module}.{alias.name}"
                    found.setdefault(alias.asname or alias.name, []).append(source)
            elif isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
                found.setdefault(node.id, []).append(None)
            elif isinstance(node, _DEFINITIONS) and not self.is_overload(node):
                found.setdefault(node.name, []).append(None)
        return found

    @cached_property
    def _parents(self) -> dict[ast.AST, ast.AST]:
        return {
            child: node
            for node in ast.walk(self.tree)
            for child in ast.iter_child_nodes(node)
        }

    @cached_property
    def _annotations(self) -> set[ast.AST]:
        return {
            inner
            for node in ast.walk(self.tree)
            for field in ("annotation", "returns")
            if isinstance(root := getattr(node, field, None), ast.AST)
            for inner in ast.walk(root)
        }

    def is_overload(self, node: ast.AST) -> bool:
        """Read without ``origin``, which needs the bindings this decides."""
        return isinstance(node, _DEFINITIONS) and any(
            (d.attr if isinstance(d, ast.Attribute) else getattr(d, "id", None))
            == "overload"
            for d in node.decorator_list
        )

    def origin(self, node: ast.AST) -> str | None:
        """What an import or the built-ins say *node* is, dotted; None when they do not say it."""
        if isinstance(node, ast.Attribute):
            held = self.origin(node.value)
            return f"{held}.{node.attr}" if held else None
        if not isinstance(node, ast.Name):
            return None
        bound = self._bindings.get(node.id)
        if bound is not None:
            return bound[0] if len(set(bound)) == 1 else None
        known = "*" not in self._bindings and hasattr(builtins, node.id)
        return f"builtins.{node.id}" if known else None

    def may_be_replaced(self, node: _Definition) -> bool:
        """Whether *node* may be bound again, assigned to, or handed to code that assigns to it."""
        name = node.name
        if len(self._bindings[name]) != 1 or "*" in self._bindings:
            return True
        return any(
            (isinstance(n, ast.Global) and name in n.names)
            or (
                isinstance(n, ast.Name)
                and n.id == name
                and n not in self._annotations
                and self._hands_over(n, isinstance(node, ast.ClassDef))
            )
            for n in ast.walk(self.tree)
        )

    def _hands_over(self, name: ast.Name, is_class: bool) -> bool:
        parent = self._parents[name]
        if isinstance(parent, ast.Call):
            # Calling it assigns nothing to it.
            return parent.func is not name and self.origin(parent.func) not in _READS
        if isinstance(parent, ast.ClassDef):
            return name not in parent.bases
        if isinstance(parent, ast.Attribute):
            # Of a function every attribute counts: `register` adds a case to it.
            return not (is_class and isinstance(parent.ctx, ast.Load))
        return True

    def lets_go(self, method: _Function, name: str) -> bool:
        """Whether *method* hands its object *name*, or the class of it, to code that may assign to it."""
        for node in ast.walk(method):
            held: ast.AST = node
            if isinstance(node, ast.Attribute) and node.attr == "__class__":
                parent = self._parents[node]
            elif isinstance(node, ast.Name) and node.id == name:
                parent = self._parents[node]
                if (
                    isinstance(parent, ast.Call)
                    and self.origin(parent.func) == "builtins.type"
                ):
                    held, parent = parent, self._parents[parent]
            else:
                continue
            if not (
                isinstance(parent, (ast.Attribute, ast.FormattedValue))
                or (
                    isinstance(parent, ast.Call)
                    and parent.func is not held
                    and self.origin(parent.func) in _READS
                )
            ):
                return True
        return False

    def offers_another_name(self) -> bool:
        """Whether the module may offer an operation that is no definition of its own."""
        used = {n.id for n in ast.walk(self.tree) if isinstance(n, ast.Name)}
        for node in self.tree.body:
            if isinstance(node, _DEFINITIONS):
                continue
            if isinstance(node, ast.ImportFrom) and node.module == "__future__":
                continue
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                # An import nothing here uses is there for others.
                names = {a.asname or a.name.partition(".")[0] for a in node.names}
                if not names <= used:
                    return True
            elif _binds_an_operation(node, None):
                return True
        return False


# ── what can answer ──────────────────────────────────────────────────────────


def _within(body: Iterable[ast.stmt]) -> Iterator[ast.AST]:
    """Every node of *body* outside the functions and classes defined in it."""
    pending: list[ast.AST] = list(body)
    while pending:
        node = pending.pop()
        yield node
        if not isinstance(node, _SCOPES):
            pending.extend(ast.iter_child_nodes(node))


def _states_nothing(body: list[ast.stmt]) -> bool:
    return all(
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and (node.value.value is Ellipsis or isinstance(node.value.value, str))
        for node in body
    )


def _decorated_as(node: _Definition, module: _Module) -> list[str | None]:
    """The origin of each decorator; only the one of a dataclass may be called with arguments."""
    found = []
    for decorator in node.decorator_list:
        origin = module.origin(decorator)
        if isinstance(decorator, ast.Call):
            called = module.origin(decorator.func)
            origin = called if called == _DATACLASS else None
        found.append(origin)
    return found


def _never_returns(node: _Function, module: _Module) -> bool:
    """The body ends in ``raise`` and holds no other way out, and no decorator may replace it."""
    return (
        isinstance(node.body[-1], ast.Raise)
        and _PASSIVE_DECORATORS.issuperset(_decorated_as(node, module))
        and not any(
            isinstance(inner, (ast.Return, ast.Yield, ast.YieldFrom))
            for inner in _within(node.body)
        )
    )


def _is_operation(name: str, operations: Collection[str] | None) -> bool:
    """Whether binding *name* may give an operation: one of *operations*, or any name that is not private."""
    special = name.startswith("__") and name.endswith("__")
    if operations is not None:
        return name in operations or name in _REDIRECTS
    return special or not name.startswith("_")


def _targets(node: ast.Assign | ast.AnnAssign) -> list[ast.expr]:
    return node.targets if isinstance(node, ast.Assign) else [node.target]


def _binds_an_operation(
    statement: ast.stmt, operations: Collection[str] | None
) -> bool:
    """Whether a statement of a class or module body, no definition, may bind something that answers."""
    if isinstance(statement, ast.Pass) or _states_nothing([statement]):
        return False
    if isinstance(statement, (ast.Assign, ast.AnnAssign)):
        if statement.value is None or isinstance(statement.value, _NOT_CALLABLE):
            return False
        targets = _targets(statement)
        return any(
            not isinstance(target, ast.Name) or _is_operation(target.id, operations)
            for target in targets
        )
    return True


def _is_given(
    node: ast.ClassDef, module: _Module, operations: Collection[str] | None
) -> bool:
    """Whether the constructor a dataclass generates may be given an operation."""
    return _DATACLASS in _decorated_as(node, module) and any(
        isinstance(item, ast.AnnAssign)
        and isinstance(item.target, ast.Name)
        and _is_operation(item.target.id, operations)
        and module.origin(item.annotation) not in _PLAIN_TYPES
        for item in node.body
    )


def _assigns(
    method: _Function, module: _Module, operations: Collection[str] | None
) -> bool:
    """Whether *method* may give its object, or its class, an operation."""
    arguments = [*method.args.posonlyargs, *method.args.args]
    if (
        arguments
        and _STATIC not in _decorated_as(method, module)
        and module.lets_go(method, arguments[0].arg)
    ):
        return True
    harmless = {
        target
        for node in ast.walk(method)
        if isinstance(node, (ast.Assign, ast.AnnAssign))
        and isinstance(node.value, _NOT_CALLABLE)
        for target in _targets(node)
    }
    return any(
        (isinstance(node, ast.Name) and node.id in _UNSEEN)
        or (
            isinstance(node, ast.Attribute)
            and (
                node.attr in _UNSEEN
                or (
                    isinstance(node.ctx, ast.Store)
                    and node not in harmless
                    and _is_operation(node.attr, operations)
                )
            )
        )
        for node in ast.walk(method)
    )


def _may_supply(
    node: ast.ClassDef,
    module: _Module,
    operations: Collection[str] | None,
    seen: frozenset[tuple[Path, str]] = frozenset(),
) -> bool:
    """Whether the class may get one of *operations* (None: any) from elsewhere than its methods.

    When it may not, every base is one this module found.
    """
    here = (module.source, node.name)
    if (
        here in seen
        or not _PASSIVE_DECORATORS.issuperset(_decorated_as(node, module))
        or module.may_be_replaced(node)
        or _is_given(node, module, operations)
        or any(
            keyword.arg != "metaclass" or module.origin(keyword.value) != "abc.ABCMeta"
            for keyword in node.keywords
        )
    ):
        return True
    # A method the class defines is found before __getattr__ is asked.
    redirects = _REDIRECTS if operations is not None else _REDIRECTS | {"__getattr__"}
    for item in node.body:
        if isinstance(item, _FUNCTIONS):
            if item.name in redirects or _assigns(item, module, operations):
                return True
        elif _binds_an_operation(item, operations):
            return True
    for base in _bases(node, module):
        if base is None or _may_supply(*base, operations, seen | {here}):
            return True
    return False


def _placeholder(node: _Definition, module: _Module) -> bool | None:
    """True: certainly nothing of it returns. False: something may. None: it holds nothing to judge."""
    if not isinstance(node, ast.ClassDef):
        return _never_returns(node, module) and not module.may_be_replaced(node)
    if _may_supply(node, module, None):
        return False
    methods = list(_judged(node, module))
    if not all(_never_returns(method, place) for method, place in methods):
        return False
    return True if methods else None


def _judged(node: ast.ClassDef, module: _Module) -> Iterator[tuple[_Function, _Module]]:
    """The methods of the class and of its bases that a caller of the port may reach.

    A method without a body answers None, except where it only names an operation: in a protocol, or
    marked abstract.
    """
    declares = any(module.origin(_plain(base)) in _PROTOCOLS for base in node.bases)
    for item in node.body:
        if not isinstance(item, _FUNCTIONS) or item.name in _NO_OPERATION:
            continue
        names_only = declares or _ABSTRACT in _decorated_as(item, module)
        if module.is_overload(item) or (names_only and _states_nothing(item.body)):
            continue
        yield item, module
    for base in _bases(node, module):
        if base is not None:
            yield from _judged(*base)


def _plain(base: ast.expr) -> ast.expr:
    return base.value if isinstance(base, ast.Subscript) else base


def _bases(
    node: ast.ClassDef, module: _Module
) -> Iterator[tuple[ast.ClassDef, _Module] | None]:
    """Every base that can hold a method, with its module; None for one that is not found."""
    for base in map(_plain, node.bases):
        if module.origin(base) in _EMPTY_BASES:
            continue
        name = base.id if isinstance(base, ast.Name) else ""
        local = module.definitions.get(name)
        found = (local, module) if local is not None else _imported(name, module)
        if found is not None and isinstance(found[0], ast.ClassDef):
            yield found[0], found[1]
        else:
            yield None


def _imported(name: str, module: _Module) -> tuple[_Definition, _Module] | None:
    """The definition ``from ... import name`` brings in, when a file of the repository holds it."""
    source, repo_root = module.source, module.repo_root
    for node in module.tree.body:
        if not isinstance(node, ast.ImportFrom):
            continue
        original = next(
            (a.name for a in node.names if (a.asname or a.name) == name), None
        )
        if original is None:
            continue
        parts = node.module.split(".") if node.module else []
        if node.level:
            places = (
                [source.parents[node.level - 1]]
                if node.level <= len(source.parents)
                else []
            )
        else:
            places = [
                p for p in source.parents if p == repo_root or repo_root in p.parents
            ]
        for place in places:
            stem = place.joinpath(*parts)
            for path in (stem.with_suffix(".py"), stem / "__init__.py"):
                if repo_root not in path.parents or not path.is_file():
                    continue
                other = _Module.read(path, repo_root)
                found = other.definitions.get(original) if other is not None else None
                if other is not None and found is not None:
                    return found, other
        return None
    return None


__all__ = ["ONLY_RAISES", "answers_none_of", "declared_unavailable", "only_raises"]
