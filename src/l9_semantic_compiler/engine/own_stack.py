"""A depth budget that does not depend on the caller.

A document may nest as deep as its schema allows, and reading, checking, lowering and printing one recurse
with that nesting. Python counts frames for each thread, so a thread of its own gives such a function the whole
default limit whoever calls it. The limit itself is never raised. What still does not fit is a typed
refusal, never a raw ``RecursionError``.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import wraps
from typing import Any, ParamSpec, TypeVar

from .errors import LoweringUnavailable

_Arguments = ParamSpec("_Arguments")
_Result = TypeVar("_Result")


def own_stack(
    function: Callable[_Arguments, _Result],
) -> Callable[_Arguments, _Result]:
    """*function*, run to its end on a new thread while the caller waits."""

    @wraps(function)
    def run(*args: _Arguments.args, **kwargs: _Arguments.kwargs) -> _Result:
        def call() -> _Result:
            try:
                return function(*args, **kwargs)
            except RecursionError as exc:
                raise LoweringUnavailable(
                    "the input nests deeper than this interpreter's recursion limit holds",
                    diagnostics={"stage": function.__name__},
                ) from exc

        with ThreadPoolExecutor(max_workers=1) as fresh:
            return fresh.submit(call).result()

    return run


def deepest_path(value: Any) -> str:
    """Where *value* nests deepest, as a path. Iterative."""
    best = (0, "$")
    pending = [(value, 0, "$")]
    while pending:
        node, depth, path = pending.pop()
        if depth > best[0]:
            best = (depth, path)
        if isinstance(node, dict):
            pending += [(v, depth + 1, f"{path}.{k}") for k, v in node.items()]
        elif isinstance(node, list):
            pending += [(v, depth + 1, f"{path}[{i}]") for i, v in enumerate(node)]
    return best[1]


__all__ = ["deepest_path", "own_stack"]
