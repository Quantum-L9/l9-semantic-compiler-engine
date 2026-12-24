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
_INTEGER_BOUND = 18446744073709551616
_MAX_EXACT_INTEGER = 9007199254740991
_INPUT_LIMITS = (128, 1000000)
_ANSWER_LIMITS = (1024, 16000000)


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
    if not isinstance(value, str):
        return False
    return value.isascii() or not any("\ud800" <= char <= "\udfff" for char in value)


def _is_integer(value: Any) -> bool:
    """An integer below the bound every received integer has."""
    return isinstance(value, int) and abs(value) < _INTEGER_BOUND


def _is_json(value: Any, limits: Any) -> bool:
    """A finite JSON value within a nesting and a size, which also refuse a cycle. Iterative."""
    max_depth, max_values = limits
    count = 1
    pending = [iter((value,))]
    while pending:
        item = next(pending[-1], _ABSENT)
        if item is _ABSENT:
            pending.pop()
        elif isinstance(item, list | dict):
            count = count + len(item)
            if len(pending) > max_depth or count > max_values:
                return False
            if isinstance(item, dict):
                if not all(_is_text(key) for key in item):
                    return False
                item = item.values()
            pending.append(iter(item))
        elif isinstance(item, float):
            if not math.isfinite(item):
                return False
        elif item is not None and not _is_integer(item) and not _is_text(item):
            return False
    return True


def _has_sort(value: Any, sort: Any, limits: Any) -> bool:
    """Whether a value is of a sort: the name of a built-in one or the values of an enum."""
    if isinstance(sort, tuple):
        return _is_text(value) and value in sort
    if sort == "bool":
        return isinstance(value, bool)
    if sort == "int":
        return _is_integer(value) and not isinstance(value, bool)
    if sort == "string":
        return _is_text(value)
    if sort == "digest":
        return isinstance(value, str) and _DIGEST.fullmatch(value) is not None
    return _is_json(value, limits)


def _accepts(
    value: Any, sort: Any, optional: bool, nullable: bool, limits: Any
) -> bool:
    """Whether a declared place accepts a value, an absence or a null."""
    if value is _ABSENT:
        return optional
    if value is None:
        return nullable
    return _has_sort(value, sort, limits)


def _input(
    source: Any, kind: Any, path: Any, sort: Any, optional: bool, nullable: bool
) -> Any:
    """One input, looked up along its path in a dict, or in the Mapping a context is, and checked."""
    value = source
    for segment in path:
        if value is None or value is _ABSENT:
            value = _ABSENT
        elif isinstance(value, kind):
            value = value.get(segment, _ABSENT)
        else:
            raise _InvalidInput
    if not _accepts(value, sort, optional, nullable, _INPUT_LIMITS):
        raise _InvalidInput
    return value


def _method(ports: Mapping[str, Any], port_ref: str, operation: str) -> Any:
    """The injected method of one declared operation. No port has been called yet."""
    try:
        method = getattr(ports.get(port_ref), operation)
    except Exception:
        method = None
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
        if not _accepts(value, sort, optional, nullable, _ANSWER_LIMITS):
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


def _key(index: int, name: str) -> str:
    """The text of one member before its value."""
    return ("," if index else "") + json.dumps(name, ensure_ascii=False) + ":"


def _entries(item: Any, order: Any) -> Any:
    """The members of a list or dict, each with the text before it. No text is built ahead."""
    if isinstance(item, list):
        return (("," if index else "", member) for index, member in enumerate(item))
    names = sorted(item, key=order)
    return ((_key(index, name), item[name]) for index, name in enumerate(names))


def _serialized(value: Any, order: Any, number: Any) -> bytes:
    """A JSON value without spaces, its keys in *order*, as UTF-8. Iterative, so depth raises nothing."""
    parts = []
    pending = [(iter((("", value),)), "")]
    while pending:
        entries, closing = pending[-1]
        entry = next(entries, None)
        if entry is None:
            parts.append(closing)
            pending.pop()
            continue
        before, item = entry
        parts.append(before)
        if isinstance(item, dict):
            parts.append("{")
            pending.append((_entries(item, order), "}"))
        elif isinstance(item, list):
            parts.append("[")
            pending.append((_entries(item, order), "]"))
        elif isinstance(item, float):
            parts.append(number(item))
        else:
            parts.append(json.dumps(item, ensure_ascii=False))
    return "".join(parts).encode("utf-8")


def _canonical_json(value: Any) -> bytes:
    """The canonical_json form of projection_engine_contract.yaml: the bytes json.dumps gives."""
    return _serialized(value, None, json.dumps)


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
    """The RFC 8785 form of a JSON value."""
    return _serialized(value, _utf16, _number)
