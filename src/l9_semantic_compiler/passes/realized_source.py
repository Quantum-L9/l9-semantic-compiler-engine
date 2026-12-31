"""Whether the code an ``implementation_ref`` names realizes anything (docs/adr/0039).

A class whose every method ends in ``raise`` answers no call, whatever it raises. Counted as a bound
implementation it would let a product be built, and be reported ready, with nothing behind its ports.
Such code is judged by its structure only. That a port has no provider on purpose is a decision of the
product, so it is read from the product's declaration (``l9.unbound-port/v1``) and never from the name
of an exception, a comment or a message.

The source is parsed, never imported. What cannot be decided from it is accepted as before: a method
that can return on some path, a class that inherits from code this module cannot find, and a name that
is no class and no function.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator, Mapping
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
_SCOPES = (*_FUNCTIONS, ast.ClassDef, ast.Lambda)
# Bases that hold no method of the port.
_EMPTY_BASES = frozenset({"object", "ABC", "Protocol", "Generic"})
_Definition = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef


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
    """Whether no call of the code *coordinate* names can return.

    *coordinate* is one ``verify_source_coordinate`` accepts. Without a symbol the whole module is
    judged: its functions and its classes that have methods.
    """
    path, _, symbol = coordinate.partition("::")
    source = repo_root / path
    if source.suffix != ".py":
        return False
    module = _parsed(source)
    if module is None:
        return False
    definitions = _definitions(module)
    if symbol:
        found = definitions.get(symbol)
        return (
            found is not None and _placeholder(found, source, module, repo_root) is True
        )
    verdicts = [
        _placeholder(node, source, module, repo_root) for node in definitions.values()
    ]
    judged = [verdict for verdict in verdicts if verdict is not None]
    return bool(judged) and all(judged)


def answers_none_of(
    coordinate: str, repo_root: Path, operations: Iterable[str]
) -> bool:
    """Whether the class *coordinate* names defines each of *operations* and none of them can return.

    Other methods do not count: closing a connection that was never opened realizes no operation.
    """
    path, _, symbol = coordinate.partition("::")
    module = _parsed(repo_root / path)
    found = _definitions(module).get(symbol) if module is not None else None
    if not isinstance(found, ast.ClassDef):
        return False
    methods = {item.name: item for item in found.body if isinstance(item, _FUNCTIONS)}
    called = [methods.get(name) for name in operations]
    return bool(called) and all(m is not None and _never_returns(m) for m in called)


def _parsed(source: Path) -> ast.Module | None:
    try:
        return ast.parse(source.read_bytes())
    except (OSError, SyntaxError, ValueError):
        return None


def _definitions(module: ast.Module) -> dict[str, _Definition]:
    return {
        node.name: node
        for node in module.body
        if isinstance(node, (*_FUNCTIONS, ast.ClassDef)) and not _is_overload(node)
    }


def _is_overload(node: _Definition) -> bool:
    names = {
        d.attr if isinstance(d, ast.Attribute) else getattr(d, "id", None)
        for d in node.decorator_list
    }
    return "overload" in names


def _within(body: list[ast.stmt]) -> Iterator[ast.AST]:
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


def _never_returns(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """The body ends in ``raise`` and holds no other way out: no return and no yield."""
    return isinstance(node.body[-1], ast.Raise) and not any(
        isinstance(inner, (ast.Return, ast.Yield, ast.YieldFrom))
        for inner in _within(node.body)
    )


def _placeholder(
    node: _Definition,
    source: Path,
    module: ast.Module,
    repo_root: Path,
    seen: frozenset[tuple[Path, str]] = frozenset(),
) -> bool | None:
    """True: nothing of it can return. False: something can. None: it holds nothing to judge."""
    if not isinstance(node, ast.ClassDef):
        return _never_returns(node)
    methods = [
        item
        for item in node.body
        if isinstance(item, _FUNCTIONS)
        and (item.name == "__call__" or not item.name.startswith("__"))
        and not _is_overload(item)
        and not _states_nothing(item.body)
    ]
    if not all(_never_returns(method) for method in methods):
        return False
    verdicts = [
        _base(base, source, module, repo_root, seen | {(source, node.name)})
        for base in node.bases
    ]
    if any(verdict is False for verdict in verdicts):
        return False
    return True if methods or True in verdicts else None


def _base(
    base: ast.expr,
    source: Path,
    module: ast.Module,
    repo_root: Path,
    seen: frozenset[tuple[Path, str]],
) -> bool | None:
    """The verdict of one base class; a base that cannot be found may realize everything (False)."""
    if isinstance(base, ast.Subscript):
        base = base.value
    name = base.attr if isinstance(base, ast.Attribute) else getattr(base, "id", None)
    if name in _EMPTY_BASES:
        return None
    if not isinstance(base, ast.Name):
        return False
    found = _definitions(module).get(base.id)
    if found is None:
        imported = _imported(base.id, source, module, repo_root)
        if imported is None:
            return False
        source, module, found = imported
    if not isinstance(found, ast.ClassDef) or (source, found.name) in seen:
        return False
    return _placeholder(found, source, module, repo_root, seen)


def _imported(
    name: str, source: Path, module: ast.Module, repo_root: Path
) -> tuple[Path, ast.Module, _Definition] | None:
    """The definition ``from ... import name`` brings in, when a file of the repository holds it."""
    for node in module.body:
        if not isinstance(node, ast.ImportFrom):
            continue
        original = next(
            (a.name for a in node.names if (a.asname or a.name) == name), None
        )
        if original is None:
            continue
        parts = (node.module or "").split(".") if node.module else []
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
                other = _parsed(path)
                found = _definitions(other).get(original) if other is not None else None
                if other is not None and found is not None:
                    return path, other, found
        return None
    return None


__all__ = ["ONLY_RAISES", "answers_none_of", "declared_unavailable", "only_raises"]
