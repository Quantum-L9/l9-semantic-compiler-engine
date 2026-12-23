"""The fixed Python every generated behavior module carries, as real, tested source.

``passes/python_behavior.py`` parses this file, copies the definitions a module needs (and the imports
they use) as ``ast`` nodes and prints them with the module. Nothing here is a template and nothing
depends on a document. Each definition realizes one map of ``l9.binding/python-behavior@1``; the
compiler itself never calls a port, reads an input or digests a value with them.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import math
import re
from collections.abc import Mapping
from typing import Any, NamedTuple

_ABSENT = object()
_DIGEST = re.compile(r"(?:sha256:)?[0-9a-f]{64}")
_MAX_EXACT_INTEGER = 9007199254740991


class Outcome(NamedTuple):
    """One document outcome and its value."""

    outcome: str
    outcome_class: str
    reason_code: str | None
    contract: str
    value: Any


class _InvalidInput(Exception):
    """An input the document does not accept."""


def _is_text(value: Any) -> bool:
    """A string without a lone surrogate."""
    return isinstance(value, str) and not any(
        "\ud800" <= char <= "\udfff" for char in value
    )


def _is_json(value: Any) -> bool:
    """A finite JSON value. Iterative, so depth raises nothing; a cycle is refused."""
    entered = set()
    left = set()
    pending = [(value, False)]
    while pending:
        item, leaving = pending.pop()
        if leaving:
            left.add(id(item))
        elif isinstance(item, list | dict):
            if id(item) in left:
                continue
            if id(item) in entered:
                return False
            entered.add(id(item))
            pending.append((item, True))
            if isinstance(item, dict):
                if not all(_is_text(key) for key in item):
                    return False
                item = item.values()
            pending.extend((member, False) for member in item)
        elif isinstance(item, float):
            if not math.isfinite(item):
                return False
        elif item is not None and not isinstance(item, int) and not _is_text(item):
            return False
    return True


def _has_sort(value: Any, sort: Any) -> bool:
    """Whether a value is of a sort: the name of a built-in one or the values of an enum."""
    if isinstance(sort, tuple):
        return _is_text(value) and value in sort
    if sort == "bool":
        return isinstance(value, bool)
    if sort == "int":
        return isinstance(value, int) and not isinstance(value, bool)
    if sort == "string":
        return _is_text(value)
    if sort == "digest":
        return isinstance(value, str) and _DIGEST.fullmatch(value) is not None
    return _is_json(value)


def _accepts(value: Any, sort: Any, optional: bool, nullable: bool) -> bool:
    """Whether a declared place accepts a value, an absence or a null."""
    if value is _ABSENT:
        return optional
    if value is None:
        return nullable
    return _has_sort(value, sort)


def _input(source: Any, path: Any, sort: Any, optional: bool, nullable: bool) -> Any:
    """One input, looked up along its path and checked."""
    value = source
    for segment in path:
        if value is None or value is _ABSENT:
            value = _ABSENT
        elif isinstance(value, dict):
            value = value.get(segment, _ABSENT)
        else:
            raise _InvalidInput
    if not _accepts(value, sort, optional, nullable):
        raise _InvalidInput
    return value


def _method(ports: Mapping[str, Any], port_ref: str, operation: str) -> Any:
    """The injected method of one declared operation. No port has been called yet."""
    method = getattr(ports.get(port_ref), operation, None)
    if not callable(method):
        raise TypeError("no injected port has the declared method", port_ref, operation)
    return method


def _present(members: dict[str, Any]) -> dict[str, Any]:
    """The members that are not absent, in their order."""
    return {name: value for name, value in members.items() if value is not _ABSENT}


def _answered(answer: Any, outcomes: dict[str, Any]) -> Any:
    """The outcome and declared fields of an answered call, or None."""
    if not isinstance(answer, tuple) or len(answer) != 2:
        return None
    outcome, values = answer
    if not isinstance(outcome, str) or outcome not in outcomes:
        return None
    if not isinstance(values, dict):
        return None
    fields = {}
    for name, sort, optional, nullable in outcomes[outcome]:
        value = values.get(name, _ABSENT)
        if not _accepts(value, sort, optional, nullable):
            return None
        fields[name] = value
    return (outcome, fields)


async def _call(
    method: Any, arguments: dict[str, Any], outcomes: dict[str, Any], unanswered: str
) -> Any:
    """One call of one port method. An unanswered call has the named outcome and no fields."""
    try:
        answer = method(**_present(arguments))
        if inspect.isawaitable(answer):
            answer = await answer
        answered = _answered(answer, outcomes)
    except Exception:
        answered = None
    if answered is None:
        return (unanswered, {})
    return answered


def _sha256(data: bytes) -> str:
    """The lowercase hex SHA-256 of the bytes."""
    return hashlib.sha256(data).hexdigest()


def _canonical_json(value: Any) -> bytes:
    """The canonical_json form of projection_engine_contract.yaml."""
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return text.encode("utf-8")


def _has_exact_integers(value: Any) -> bool:
    """Whether RFC 8785 accepts every integer of the value, at any depth."""
    pending = [value]
    while pending:
        item = pending.pop()
        if isinstance(item, dict):
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)
        elif isinstance(item, int) and abs(item) > _MAX_EXACT_INTEGER:
            return False
    return True


def _utf16(name: str) -> bytes:
    """The UTF-16 code units of a key, which order the members of an RFC 8785 object."""
    return name.encode("utf-16-be")


def _number(value: float) -> str:
    """The ECMAScript form of a finite number (RFC 8785 section 3.2.2.3)."""
    if value == 0:
        return "0"
    sign = "-" if value < 0 else ""
    mantissa, _, exponent = repr(abs(value)).partition("e")
    whole, _, fraction = mantissa.partition(".")
    digits = (whole + fraction).lstrip("0")
    point = len(whole) + int(exponent or "0") - len(whole + fraction) + len(digits)
    digits = digits.rstrip("0")
    if 0 < point <= 21:
        if len(digits) <= point:
            return sign + digits.ljust(point, "0")
        return sign + digits[:point] + "." + digits[point:]
    if -6 < point <= 0:
        return sign + "0." + digits.rjust(len(digits) - point, "0")
    if len(digits) > 1:
        digits = digits[:1] + "." + digits[1:]
    return sign + digits + ("e+" if point > 0 else "e-") + str(abs(point - 1))


def _rfc8785(value: Any) -> bytes:
    """The RFC 8785 form of a JSON value. Iterative, so depth raises nothing."""
    parts = []
    pending = [(False, value)]
    while pending:
        written, item = pending.pop()
        if written:
            parts.append(item)
        elif isinstance(item, dict):
            names = sorted(item, key=_utf16, reverse=True)
            parts.append("{")
            pending.append((True, "}"))
            for name in names:
                separator = "" if name is names[-1] else ","
                pending.append((False, item[name]))
                pending.append(
                    (True, separator + json.dumps(name, ensure_ascii=False) + ":")
                )
        elif isinstance(item, list):
            parts.append("[")
            pending.append((True, "]"))
            for index in range(len(item) - 1, -1, -1):
                pending.append((False, item[index]))
                if index > 0:
                    pending.append((True, ","))
        elif isinstance(item, float):
            parts.append(_number(item))
        else:
            parts.append(json.dumps(item, ensure_ascii=False))
    return "".join(parts).encode("utf-8")
