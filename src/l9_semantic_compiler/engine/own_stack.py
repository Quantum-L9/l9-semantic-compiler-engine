"""A depth budget that does not depend on the caller.

A document may nest as deep as its schema allows, and reading, checking, lowering and printing one recurse
with that nesting. Python counts frames for each thread, so a thread of its own gives such a function the whole
default limit whoever calls it. The limit itself is never raised. What still does not fit is a typed
refusal, never a raw ``RecursionError``.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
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
        returned: list[_Result] = []
        raised: list[BaseException] = []

        def call() -> None:
            # nosemgrep: l9.baseline.python.broad-except -- the caller gets every error of the thread
            try:
                returned.append(function(*args, **kwargs))
            except RecursionError as exc:
                refused = LoweringUnavailable(
                    "the input nests deeper than this interpreter's recursion limit holds",
                    diagnostics={"stage": function.__name__},
                )
                refused.__cause__ = exc
                raised.append(refused)
            except BaseException as exc:
                raised.append(exc)

        thread = threading.Thread(target=call, name=function.__name__)
        thread.start()
        thread.join()
        if raised:
            raise raised[0]
        return returned[0]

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
