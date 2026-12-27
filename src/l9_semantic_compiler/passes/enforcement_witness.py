"""Producer self-check: does the rendered schema enforce each construct of its source (ADR-0018)?

For every construct of a structural-requirements document this derives a *decisive* instance, one
whose verdict changes when that construct alone is taken out of the document, and a counterpart with
the opposite verdict that the construct's shape also decides. One is accepted and one is refused by
the document, and ``jsonschema`` must agree with the document on both. Verdicts of the document come
from :func:`holds`, which reads the grammar and never the rendering.

A construct for which no such pair is derived is reported ``not_witnessed`` with the reason, never
proven. It runs in the compiler that produced the schema, so it is a self-check and no conformance
evidence.

The work is counted, not timed, so one document has one report on every machine. A document may state
any bound, any number of shapes and any pattern of the dialect; what the budget does not reach is
not witnessed, and that never makes a valid document fail.
"""

from __future__ import annotations

import calendar
import functools
import json
import re
from collections import deque
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from importlib.metadata import version
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.validators import extend

from ..engine.canonical import canonical_json, digest
from ..engine.errors import SemanticDivergence
from .structural_requirements import Path, children, location, normal_form

SELF_CHECK_ROLE = "producer_self_check"
# The budget, in steps. One step is one shape judged against one value; the rest is stated in steps
# of about the same time. The whole document may take the first half, each shape by itself the rest.
WORK_STEPS = 6_000_000
CONSTRUCT_STEPS = 250_000
_KEYWORD_STEPS = 4  # one jsonschema keyword
_COPIED = 16  # entries of a container copied in one step
# The largest derived instance, in values, and the longest derived text, in characters.
MAX_NODES = 12_000
MAX_TEXT = 12_000
# Steps a backtracking matcher may take for one pattern and one text.
MAX_MATCHING = 20_000
_MATCHING_STEP = 2
MAX_VALUES = 80
_ANCHORS = 12
_DEPTH = 4
_DEEP = 60  # steps of a path past which values are derived from the bottom up

NO_INSTANCE = "no_deciding_instance"
OVER_SIZE = "instance_over_size_bound"
OVER_BUDGET = "work_budget_spent"
OVER_MATCHING = "pattern_work_unbounded"
OVER_NESTING = "nesting_over_stack_depth"

_ANY: dict[str, Any] = {"type": "any"}
_FOREIGN: tuple[Any, ...] = ("a", 1, 1.5, True, None, [], {}, ["a"], {"a": 1})
_DATE_TIME = re.compile(
    r"([0-9]{4})-([0-9]{2})-([0-9]{2})[Tt]([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.[0-9]+)?"
    r"(?:[Zz]|[+-]([0-9]{2}):([0-9]{2}))"
)
# An escape, a class or a bare $; only the last is the end of the text.
_DOLLAR = re.compile(r"\\.|\[(?:\\.|[^\]\\])*\]|\$", re.DOTALL)
_DATE_TIMES = (
    "2024-02-29T23:59:59Z",
    "2023-02-29T23:59:59Z",
    "2024-02-29T23:59:60Z",
    "2024-02-29T23:59:59Z\n",
    "2024-02-29",
)


class _OutOfReach(Exception):
    """The check stops here for one construct; the reason is what it reports."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class _Budget:
    """The steps that are left, and the share one attempt may take of them."""

    def __init__(self, steps: int) -> None:
        self.left, self._floor = steps, 0

    def spend(self, steps: int) -> None:
        if self.left - steps < self._floor:
            raise _OutOfReach(OVER_BUDGET)
        self.left -= steps

    @contextmanager
    def share(self, steps: int) -> Iterator[None]:
        before = self._floor
        self._floor = max(before, self.left - steps)
        try:
            yield
        finally:
            self._floor = before


# --- the meaning of a shape ------------------------------------------------------------------
def json_equal(left: Any, right: Any) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return left is right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return left == right
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(map(json_equal, left, right))
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(
            json_equal(value, right[name]) for name, value in left.items()
        )
    return type(left) is type(right) and left == right


def _is_date_time(text: str) -> bool:
    found = _DATE_TIME.fullmatch(text)
    if not found:
        return False
    year, month, day, hour, minute, second = map(int, found.groups()[:6])
    offset_hour, offset_minute = (int(part or 0) for part in found.groups()[6:])
    return (
        1 <= month <= 12
        and 1 <= day <= calendar.monthrange(year or 400, month)[1]
        and max(hour, offset_hour) <= 23
        and max(minute, offset_minute, second) <= 59
    )


def _counted(shape: Mapping[str, Any], size: int, unit: str) -> bool:
    low, high = shape.get(f"min_{unit}", 0), shape.get(f"max_{unit}", size)
    return low <= size <= high


def _typed(
    shape: Mapping[str, Any],
    value: Any,
    named: Mapping[str, Any],
    budget: _Budget | None,
) -> bool:
    kind = shape["type"]
    if kind == "any":
        return True
    if kind == "null":
        return value is None
    if kind == "boolean":
        return isinstance(value, bool)
    if kind in ("integer", "number"):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False
        return (
            (kind == "number" or value == int(value))
            and value >= shape.get("minimum", value)
            and value <= shape.get("maximum", value)
            and ("exclusive_minimum" not in shape or value > shape["exclusive_minimum"])
            and ("exclusive_maximum" not in shape or value < shape["exclusive_maximum"])
        )
    if kind == "array":
        return (
            isinstance(value, list)
            and _counted(shape, len(value), "items")
            and all(holds(shape["items"], item, named, budget) for item in value)
            and not (shape.get("unique_items") and _repeats(value, budget))
        )
    if kind == "object":
        return isinstance(value, dict) and _object(shape, value, named, budget)
    if not isinstance(value, str):
        return False
    if kind == "semantic_digest":
        return re.fullmatch(r"sha256:[0-9a-f]{64}", value) is not None
    if kind == "reference":
        return len(value) >= 1
    if not _counted(shape, len(value), "length"):
        return False
    if "format" in shape:
        return _is_date_time(value)
    if "pattern" not in shape:
        return True
    if budget is not None:
        _spend_matching(shape["pattern"], value, budget)
    return _judge(shape["pattern"]).search(value) is not None


@functools.lru_cache(maxsize=1024)
def _judge(pattern: str) -> re.Pattern[str]:
    """The pattern as Python must spell it; read here apart from how the binding renders it."""
    return re.compile(_DOLLAR.sub(lambda m: r"\Z" if m[0] == "$" else m[0], pattern))


def _repeats(items: list[Any], budget: _Budget | None) -> bool:
    seen: set[bytes] = set()
    for item in items:
        if budget is not None:
            budget.spend(2 * _size(item))
        # 1 and 1.0 are one value; canonical text would tell them apart.
        text = canonical_json(_whole_numbers(item))
        if text in seen:
            return True
        seen.add(text)
    return False


def _whole_numbers(value: Any) -> Any:
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, list):
        return [_whole_numbers(item) for item in value]
    if isinstance(value, dict):
        return {name: _whole_numbers(item) for name, item in value.items()}
    return value


def _object(
    shape: Mapping[str, Any],
    value: dict,
    named: Mapping[str, Any],
    budget: _Budget | None,
) -> bool:
    properties, additional = shape["properties"], shape["additional_properties"]
    if not _counted(shape, len(value), "properties"):
        return False
    if any(name not in value for name in shape["required"]):
        return False
    for name, item in value.items():
        if "property_names" in shape and not holds(
            shape["property_names"], name, named, budget
        ):
            return False
        if name in properties:
            if not holds(properties[name], item, named, budget):
                return False
        elif additional is False or (
            additional is not True and not holds(additional, item, named, budget)
        ):
            return False
    return True


def holds(
    shape: Mapping[str, Any],
    value: Any,
    definitions: Mapping[str, Any],
    budget: _Budget | None = None,
) -> bool:
    """Whether *shape* holds of *value*, as ``l9.schema/structural-requirements-ir@1`` states it."""
    if budget is not None:
        budget.spend(1)

    def inner(other: Mapping[str, Any]) -> bool:
        return holds(other, value, definitions, budget)

    if "type" in shape:
        return _typed(shape, value, definitions, budget)
    if "const" in shape:
        return json_equal(value, shape["const"])
    if "enum" in shape:
        if budget is not None:
            budget.spend(len(shape["enum"]) // 4)
        return any(json_equal(value, literal) for literal in shape["enum"])
    if "definition" in shape:
        return inner(definitions[shape["definition"]])
    if "all_of" in shape:
        return all(inner(member) for member in shape["all_of"])
    if "any_of" in shape:
        return any(inner(member) for member in shape["any_of"])
    if "one_of" in shape:
        return sum(inner(member) for member in shape["one_of"]) == 1
    if "not" in shape:
        return not inner(shape["not"])
    branch = "then" if inner(shape["when"]) else "else"
    return branch not in shape or inner(shape[branch])


# --- patterns: the texts that match, and the work of matching --------------------------------
_ATOM = re.compile(r"\\(?:x..|u....|.)|\[(?:\\.|[^\]\\])*\]|\(\?[:=!]|.", re.DOTALL)
_QUANTIFIER = re.compile(r"(?:([*+?])|\{(\d+)(,(\d*))?\})(\??)")
_UNBOUNDED = 2**31


@dataclass(frozen=True)
class _Piece:
    """One repeated part of a pattern: a character, class or assertion as written, or a group."""

    text: str
    least: int = 1
    most: int = 1
    lazy: bool = False
    branches: tuple[tuple[_Piece, ...], ...] = ()

    @property
    def asserts(self) -> bool:
        return self.text in ("^", "$", "(?=", "(?!")


@functools.lru_cache(maxsize=1024)
def _parsed(pattern: str) -> _Piece:
    """A dialect pattern as one group."""
    open_groups: list[tuple[str, list[list[_Piece]]]] = [("(", [[]])]
    index = 0
    while index < len(pattern):
        found = _ATOM.match(pattern, index)
        assert found is not None
        text, index = found[0], found.end()
        if text in ("(", "(?:", "(?=", "(?!"):
            open_groups.append((text, [[]]))
            continue
        if text == "|":
            open_groups[-1][1].append([])
            continue
        branches: list[list[_Piece]] = []
        if text == ")":
            text, branches = open_groups.pop()
        least, most, lazy = 1, 1, False
        if repeat := _QUANTIFIER.match(pattern, index):
            index, lazy = repeat.end(), bool(repeat[5])
            if repeat[1]:
                least = 1 if repeat[1] == "+" else 0
                most = 1 if repeat[1] == "?" else _UNBOUNDED
            else:
                least = most = int(repeat[2])
                if repeat[3]:
                    most = int(repeat[4]) if repeat[4] else _UNBOUNDED
        inner = tuple(map(tuple, branches))
        open_groups[-1][1][-1].append(_Piece(text, least, most, lazy, inner))
    return _Piece("(", branches=tuple(map(tuple, open_groups[0][1])))


@functools.lru_cache(maxsize=1024)
def _character(atom: str) -> str:
    """One character an atom matches, found by asking the atom itself."""
    judge = re.compile(atom)
    if atom[0] == "\\" and len(atom) > 2:
        return chr(int(atom[2:], 16))
    for code in (97, 65, 48, *range(33, 127), 32, 233, *range(9, 14), 0x4E2D):
        if judge.fullmatch(chr(code)):
            return chr(code)
    return "a"


def _spell(group: _Piece, pick: int, repeat: int) -> str:
    """A text the group matches, by one of its alternatives and about *repeat* repetitions."""
    out: list[str] = []
    for piece in group.branches[pick % len(group.branches)]:
        if piece.asserts:
            continue
        text = _spell(piece, pick, repeat) if piece.branches else _character(piece.text)
        # Never longer than one text past the bound, whatever the counts multiply to.
        room = MAX_TEXT // max(len(text), 1) + 1
        out.append(text * min(piece.most, max(piece.least, repeat), room))
        if sum(map(len, out)) > MAX_TEXT:
            break
    return "".join(out)[:MAX_TEXT]


@functools.lru_cache(maxsize=1024)
def _run_of(atom: str, most: int) -> re.Pattern[str]:
    return re.compile(f"(?:{atom}){{0,{most}}}")


# What is left to match and the position in the text. What is left is a chain, first part first:
# (branch, index, rest) inside an alternative, or (group, repetitions, last position, rest).
_Left = tuple[Any, ...] | None
_State = tuple[_Left, int]


class _Matching:
    """The walk of a backtracking matcher over one text, counted.

    It tries what ``re`` tries, in the same order, so the steps it takes bound the steps ``re`` takes.
    The verdict stays with ``re``; this only says whether asking is affordable.
    """

    def __init__(self, text: str) -> None:
        self.text, self.steps = text, 0

    def walk(self, group: _Piece, start: int) -> bool:
        """Whether *group* matches from *start*; gives up past the limit."""
        first: _State = ((group, 0, -1, None), start)
        waiting: list[Iterator[_State]] = [iter([first])]
        while waiting:
            state = next(waiting[-1], None)
            if state is None:
                waiting.pop()
                continue
            self.steps += 1
            if self.steps > MAX_MATCHING:
                raise _OutOfReach(OVER_MATCHING)
            if state[0] is None:
                return True
            waiting.append(self._after(*state))
        return False

    def _after(self, left: Any, at: int) -> Iterator[_State]:
        if isinstance(left[0], _Piece):
            yield from self._again(left, at)
            return
        branch, index, rest = left
        if index == len(branch):
            yield rest, at
            return
        piece, then = branch[index], (branch, index + 1, rest)
        if piece.text == "^" or piece.text == "$":
            if at == (0 if piece.text == "^" else len(self.text)):
                yield then, at
        elif piece.asserts:
            once = _Piece("(", branches=piece.branches)
            if self.walk(once, at) is (piece.text == "(?="):
                yield then, at
        elif piece.branches:
            yield (piece, 0, -1, then), at
        else:
            run = _run_of(piece.text, piece.most).match(self.text, at)
            reached = run.end() if run else at
            self.steps += (reached - at) // 64
            ends = range(at + piece.least, reached + 1)
            yield from ((then, end) for end in (ends if piece.lazy else ends[::-1]))

    def _again(self, left: Any, at: int) -> Iterator[_State]:
        piece, count, last, rest = left
        done = count >= piece.least
        if done and piece.lazy:
            yield rest, at
        # A repetition that matched nothing is not tried again once enough are there.
        if count < piece.most and not (done and at == last):
            for branch in piece.branches:
                yield (branch, 0, (piece, count + 1, at, rest)), at
        if done and not piece.lazy:
            yield rest, at


@functools.lru_cache(maxsize=4096)
def _matching_steps(pattern: str, text: str) -> int | None:
    """Steps a search for *pattern* in *text* takes, or None past the limit."""
    group, matching = _parsed(pattern), _Matching(text)
    anchored = all(b and b[0].text == "^" for b in group.branches)
    try:
        for start in range(1 if anchored else len(text) + 1):
            if matching.walk(group, start):
                break
    except _OutOfReach:
        return None
    return matching.steps


def _spend_matching(pattern: str, text: str, budget: _Budget) -> None:
    """Pay for one search, or refuse one whose work the length of the text does not bound."""
    steps = _matching_steps(pattern, text)
    budget.spend(_MATCHING_STEP * (MAX_MATCHING if steps is None else steps))
    if steps is None:
        raise _OutOfReach(OVER_MATCHING)


# --- values around a shape -------------------------------------------------------------------
@dataclass
class _Search:
    """One document under check: its shapes, the work left and the values derived from it."""

    definitions: Mapping[str, Any]
    budget: _Budget
    memo: dict[tuple[int, int], list[Any]] = field(default_factory=dict)
    # Why values of a shape are missing, when it is not that none was thought of.
    limits: dict[int, str] = field(default_factory=dict)
    # Shapes made during the check. The memo is keyed by identity, so they must outlive it.
    keep: list[Any] = field(default_factory=list)

    def holds(self, shape: Mapping[str, Any], value: Any) -> bool | None:
        """The verdict, or None when matching a pattern would be the unbounded part of it."""
        try:
            return holds(shape, value, self.definitions, self.budget)
        except _OutOfReach as stop:
            if stop.reason != OVER_MATCHING:
                raise
            self.limits[id(shape)] = stop.reason
            return None

    def values(self, shape: Mapping[str, Any], depth: int = _DEPTH) -> list[Any]:
        """Values that hold of *shape* first, then values that miss it narrowly."""
        key = (id(shape), depth)
        if key not in self.memo:
            self.memo[key] = []  # a definition cycle met again yields nothing new
            try:
                self.memo[key] = self._found(shape, depth)
            except (_OutOfReach, RecursionError):
                del self.memo[key]
                raise
        return self.memo[key]

    def _found(self, shape: Mapping[str, Any], depth: int) -> list[Any]:
        found: dict[bytes, Any] = {}
        for value in self._derive(shape, depth):
            size = _size(value)
            self.budget.spend(2 * size)
            if size > MAX_NODES:
                self.limits[id(shape)] = OVER_SIZE
            else:
                found.setdefault(canonical_json(value), value)
            if len(found) >= MAX_VALUES:
                break
        for value in _FOREIGN:  # one of every kind, whatever the shape
            found.setdefault(canonical_json(value), value)
        verdicts = [(value, self.holds(shape, value)) for value in found.values()]
        return [
            value for wanted in (True, False) for value, v in verdicts if v is wanted
        ]

    def good(self, shape: Mapping[str, Any], depth: int, count: int = 1) -> list[Any]:
        """Up to *count* different values that hold of *shape*."""
        found = [v for v in self.values(shape, depth)[:count] if self.holds(shape, v)]
        if len(found) >= count or not found:
            return found
        seen = {canonical_json(value) for value in found}
        for value in self._vary(shape, found[0], count * 2, depth):
            self.budget.spend(2 * _size(value))
            text = canonical_json(value)
            if text not in seen and self.holds(shape, value):
                seen.add(text)
                found.append(value)
                if len(found) >= count:
                    break
        return found

    def _texts(self, shape: Mapping[str, Any]) -> Iterator[str]:
        low, high = shape.get("min_length", 0), shape.get("max_length", 0)
        lengths = (low - 1, low, high, high + 1, 1, 2)
        wanted = [n for n in lengths if 0 <= n <= MAX_TEXT]
        if max(lengths) > MAX_TEXT:
            self.limits[id(shape)] = OVER_SIZE
        if "format" in shape:
            yield from _DATE_TIMES
            return
        if "pattern" not in shape:
            yield from ("a" * n for n in dict.fromkeys(wanted))
            return

        def matches(text: str) -> bool | None:
            try:
                _spend_matching(shape["pattern"], text, self.budget)
            except _OutOfReach as stop:
                if stop.reason != OVER_MATCHING:
                    raise
                self.limits[id(shape)] = stop.reason
                return None
            return _judge(shape["pattern"]).search(text) is not None

        tree = _parsed(shape["pattern"])
        found: dict[str, None] = {}
        near = [n - k for n in wanted for k in range(3) if n >= k]
        for pick in range(min(len(tree.branches) + 1, 4)):
            for repeat in (0, 1, 2, *near):
                text = _spell(tree, pick, repeat)
                if len(text) >= MAX_TEXT:
                    self.limits[id(shape)] = OVER_SIZE
                elif matches(text):
                    found[text] = None
        yield from found
        for text in list(found)[:3]:
            for other in (
                *(text + "\n", text + "!", "!" + text, text[:-1], text[1:]),
                *("", "!"),
            ):
                if matches(other) is False:
                    yield other

    def _vary(
        self, shape: Mapping[str, Any], value: Any, count: int, depth: int
    ) -> Iterator[Any]:
        """Neighbours of a value that holds, enough of them to fill a list of distinct items."""
        while "definition" in shape:
            shape = self.definitions[shape["definition"]]
        if isinstance(value, bool) or value is None:
            return
        if isinstance(value, int):
            yield from (value + step for step in range(1, count + 1))
            yield from (value - step for step in range(1, count + 1))
        elif isinstance(value, str) and "pattern" in shape:
            tree = _parsed(shape["pattern"])
            yield from (_spell(tree, 0, repeat) for repeat in range(min(count, 200)))
        elif isinstance(value, str):
            yield from (value + str(step) for step in range(count))
        elif isinstance(value, dict) and depth > 0:
            for name, child in (shape.get("properties") or {}).items():
                if name in value:
                    for other in self._vary(child, value[name], count, depth - 1):
                        yield {**value, name: other}

    def _derive(self, shape: Mapping[str, Any], depth: int) -> Iterator[Any]:
        if "const" in shape or "enum" in shape:
            literals = shape["enum"] if "enum" in shape else [shape["const"]]
            yield from literals
            yield from (f"{literal}x" for literal in literals[:1])
            return
        if "definition" in shape:
            # No cycle returns to the same value, so only descending costs depth.
            yield from self.values(self.definitions[shape["definition"]], depth)
            return
        if "type" not in shape:
            yield from self._combined(shape, depth)
            return
        kind = shape["type"]
        if kind in ("integer", "number"):
            bounds = [
                shape[b]
                for b in (
                    "minimum",
                    "exclusive_minimum",
                    "maximum",
                    "exclusive_maximum",
                )
                if b in shape
            ]
            for bound in (*bounds, 0):
                yield from (bound, bound + 1, bound - 1, bound + 0.5)
        elif kind == "string":
            yield from self._texts(shape)
        elif kind == "semantic_digest":
            text = "sha256:" + "a" * 64
            yield from (text, text + "\n", text[:-1], text.upper(), text[7:])
        elif kind == "reference":
            yield from ("a", "")
        elif kind == "array" and depth > 0:
            yield from self._lists(shape, depth - 1)
        elif kind == "object" and depth > 0:
            yield from self._objects(shape, depth - 1)

    def _lists(self, shape: Mapping[str, Any], depth: int) -> Iterator[Any]:
        low, high = shape.get("min_items", 0), shape.get("max_items")
        items, unique = shape["items"], shape.get("unique_items", False)
        ends = (low, 1, 2, low - 1, *(() if high is None else (high, high + 1)))
        sizes = [n for n in dict.fromkeys(ends) if 0 <= n <= MAX_NODES]
        if max(ends) > MAX_NODES:
            self.limits[id(shape)] = OVER_SIZE
        good = self.good(items, depth, max(sizes) if unique else 2)
        for size in sizes:
            if good and (not unique or size <= len(good)):
                yield [good[i] if unique else good[i % len(good)] for i in range(size)]
        if low > MAX_NODES:
            return
        if good:
            fill = max(low, 2)
            yield (good[:1] + good)[:fill] if unique else good[:1] * fill
        rest = (good * (1 if unique else low))[: max(low - 1, 0)]
        for value in self.values(items, depth):
            if self.holds(items, value) is False:
                yield [value, *rest]

    def _objects(self, shape: Mapping[str, Any], depth: int) -> Iterator[Any]:
        properties, additional = shape["properties"], shape["additional_properties"]
        best = {
            name: found[0]
            for name, child in properties.items()
            if (found := self.good(child, depth))
        }
        least = {n: best[n] for n in shape["required"] if n in best}
        low, high = shape.get("min_properties", 0), shape.get("max_properties")
        if max(low, high or 0) >= MAX_NODES:
            self.limits[id(shape)] = OVER_SIZE
        extra = self._names(shape, depth, min(low, MAX_NODES) + 4)
        fill = (
            []
            if additional is False
            else self.good(_ANY if additional is True else additional, depth)
        )
        while fill and extra and len(least) < low:
            least[extra.pop(0)] = fill[0]
        full = dict(best)
        if fill and additional is not True:
            full |= {name: fill[0] for name in extra[:1]}
        if len(least) >= low:
            yield from (full, best, least)
        # Every stated literal of a property, on both objects: a condition usually turns on one.
        for name, child in properties.items():
            if "enum" in child or "const" in child:
                for literal in child.get("enum", [child.get("const")]):
                    yield from ({**least, name: literal}, {**best, name: literal})
        for name in shape["required"]:
            yield {n: v for n, v in best.items() if n != name}
            yield {n: v for n, v in least.items() if n != name}
        for name in (*best, *({} if best else least)):
            yield {n: v for n, v in best.items() if n != name}
            if name in best:
                yield {**least, name: best[name]}
        for name in extra[:2]:
            values = self.values(_ANY if additional is True else additional or _ANY)
            for value in (*fill, *values[:3], *values[-3:]):
                yield {**least, name: value}
        if "property_names" in shape:
            for name in self.values(shape["property_names"], depth):
                if isinstance(name, str) and name not in properties:
                    yield from ({**least, name: value} for value in fill or ["a"])
        if high is not None and high < MAX_NODES:
            many = self._names(shape, depth, high + 2)
            for size in (high, high + 1):
                wide = dict(best)
                for name in many:
                    if len(wide) >= size or not fill:
                        break
                    wide[name] = fill[0]
                yield dict(list(wide.items())[:size])
        if low:
            yield dict(list(least.items())[: low - 1])

    def _names(self, shape: Mapping[str, Any], depth: int, count: int = 4) -> list[str]:
        """Names the object does not state, allowed by ``property_names`` where it can be met."""
        names = [f"unlisted{i}" for i in range(count)]
        if "property_names" in shape:
            allowed = self.good(shape["property_names"], depth, count)
            names = [name for name in allowed if isinstance(name, str)]
        return [name for name in names if name not in shape["properties"]]

    def _combined(self, shape: Mapping[str, Any], depth: int) -> Iterator[Any]:
        parts = [child for _, child, _ in children(shape)]
        pools = [self.values(part, depth) for part in parts]
        yield from (value for pool in zip(*(p[:6] for p in pools)) for value in pool)
        # One object can carry what several members ask for, or what one asks and another forbids.
        objects = [[v for v in pool if isinstance(v, dict)] for pool in pools]
        objects = [[*found[:6], *found[-6:]] for found in objects]
        merged = list(objects[0])
        for others in objects[1:]:
            entries = sum(map(len, others)) + sum(map(len, merged[:8]))
            self.budget.spend(1 + entries)
            merged += [{**left, **right} for left in merged[:8] for right in others]
            merged += [{**right, **left} for left in merged[:3] for right in others]
        yield from merged
        yield from (value for pool in pools for value in pool)


def _size(value: Any) -> int:
    """Values in *value*, a long text counted by its length; stops past the bound."""
    count, stack = 0, [value]
    while stack and count <= MAX_NODES:
        node = stack.pop()
        count += 1
        if isinstance(node, str):
            count += len(node) // _COPIED
        elif isinstance(node, dict):
            stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
    return count


# --- constructs, and the shape without one of them -------------------------------------------
@dataclass(frozen=True)
class _Construct:
    name: str
    # Makes the shape without the construct; None when the construct constrains nothing.
    without: Callable[[], dict[str, Any]] | None
    keyword: str | None = None  # the field of a typed shape that states it
    child: Path = ()  # the child shape whose values decide it
    dropped: str | None = None  # the property whose absence decides it


def _constructs(shape: Mapping[str, Any]) -> Iterator[_Construct]:
    if "type" in shape:
        yield from _typed_constructs(shape)
    elif "when" in shape:
        yield _Construct("when", lambda: {"all_of": [shape["then"], _ANY]})
        yield _Construct("then", lambda: {**shape, "then": _ANY}, child=("then",))
        if "else" in shape:
            yield _Construct("else", lambda: _but(shape, "else"), child=("else",))
    else:
        kind = next(iter(shape))
        yield _Construct(kind, lambda: _ANY)
        if kind in ("any_of", "one_of"):
            members = shape[kind]

            def others(index: int) -> dict[str, Any]:
                return {kind: [*members[:index], *members[index + 1 :]]}

            for index in range(len(members)):
                yield _Construct(
                    f"{kind}[{index}]",
                    functools.partial(others, index),
                    child=(kind, index),
                )
        if kind == "one_of":
            yield _Construct("one_of exclusivity", lambda: {"any_of": shape["one_of"]})


def _but(mapping: Mapping[str, Any], name: str) -> dict[str, Any]:
    return {k: v for k, v in mapping.items() if k != name}


def _bare(kind: str) -> dict[str, Any]:
    if kind == "object":
        openly = {"properties": {}, "required": [], "additional_properties": True}
        return {"type": kind, **openly}
    return {"type": kind, "items": _ANY} if kind == "array" else {"type": kind}


def _typed_constructs(shape: Mapping[str, Any]) -> Iterator[_Construct]:
    kind = shape["type"]
    if kind == "any":
        yield _Construct("type", None)
        return
    yield _Construct(
        "type", lambda: {"any_of": [{"not": _bare(kind)}, dict(shape)]}, "type"
    )
    if kind == "integer":
        yield _Construct("whole number", lambda: {**shape, "type": "number"}, "type")
    for name, value in shape.items():
        less: Callable[[], dict[str, Any]] | None = functools.partial(_but, shape, name)
        if name in ("type", "properties", "required"):
            continue
        if name == "additional_properties":
            less = None if value is True else lambda: {**shape, name: True}
        elif name == "items":
            less = None if value == _ANY else lambda: {**shape, "items": _ANY}
        elif name.startswith("min_") and value == 0:
            less = None
        yield _Construct(name, less, name)
    if kind != "object":
        return
    properties, required = shape["properties"], shape["required"]

    def optional(name: str) -> dict[str, Any]:
        return {**shape, "required": [n for n in required if n != name]}

    def unconstrained(name: str) -> dict[str, Any]:
        return {**shape, "properties": {**properties, name: _ANY}}

    def unnamed(name: str) -> dict[str, Any]:
        return {**optional(name), "properties": _but(properties, name)}

    for name in required:
        yield _Construct(
            f"required[{name}]",
            functools.partial(optional, name),
            "required",
            dropped=name,
        )
    for name, child in properties.items():
        less = None
        if child != _ANY:
            less = functools.partial(unconstrained, name)
        elif shape["additional_properties"] is not True:
            less = functools.partial(unnamed, name)
        yield _Construct(
            f"properties[{name}]", less, "properties", ("properties", name)
        )


def _replace(node: Any, path: Path, new: Any, budget: _Budget) -> Any:
    if not path:
        return new
    budget.spend(1 + len(node) // _COPIED)
    head, rest = path[0], path[1:]
    if isinstance(node, list):
        index = int(head)
        inner = _replace(node[index], rest, new, budget)
        return [*node[:index], inner, *node[index + 1 :]]
    return {**node, head: _replace(node[head], rest, new, budget)}


def _at(node: Any, path: Path) -> Any:
    for key in path:
        node = node[key]
    return node


Shapes = dict[str, Any]  # {"root": shape, "definitions": {name: shape}}


def _nodes(shapes: Shapes) -> Iterator[tuple[Path, dict[str, Any]]]:
    queue: deque[tuple[Path, dict[str, Any]]] = deque([(("root",), shapes["root"])])
    queue.extend((("definitions", n), s) for n, s in shapes["definitions"].items())
    while queue:
        path, shape = queue.popleft()
        yield path, shape
        queue.extend(((*path, *step), child) for step, child, _ in children(shape))


# Where a shape judges a part of an instance; True for a property name.
Place = tuple[Path, bool]


def _places(shapes: Shapes, value: Any, budget: _Budget) -> dict[Path, list[Place]]:
    """For every shape, the first parts of *value* it judges."""
    found: dict[Path, list[Place]] = {}
    stack: list[tuple[Path, Any, Path]] = [(("root",), value, ())]
    while stack:
        path, part, at = stack.pop()
        budget.spend(1 + len(path) // 4)
        shape = _at(shapes, path)
        places = found.setdefault(path, [])
        if len(places) >= 3:
            continue
        places.append((at, False))
        if "definition" in shape:
            stack.append((("definitions", shape["definition"]), part, at))
        budget.spend(len(shape.get("properties", ())) // 4)
        for step, _, inner in children(shape):
            below = (*path, *step)
            if not inner:
                stack.append((below, part, at))
            elif step[0] == "items" and isinstance(part, list):
                stack.extend((below, v, (*at, i)) for i, v in enumerate(part[:2]))
            elif isinstance(part, dict):
                if step[0] == "properties" and step[1] in part:
                    stack.append((below, part[step[1]], (*at, step[1])))
                elif step[0] == "additional_properties":
                    stack.extend(
                        (below, v, (*at, n))
                        for n, v in list(part.items())[:6]
                        if n not in shape["properties"]
                    )
                elif step[0] == "property_names":
                    found.setdefault(below, []).extend(
                        ((*at, n), True) for n in list(part)[:2]
                    )
    return found


def _put(instance: Any, place: Place, new: Any, budget: _Budget) -> Any:
    at, is_name = place
    if not is_name:
        return _replace(instance, at, new, budget)
    if not isinstance(new, str):
        return instance
    parent = _at(instance, at[:-1])
    renamed = {(new if n == at[-1] else n): v for n, v in parent.items()}
    return _replace(instance, at[:-1], renamed, budget)


# --- the check -------------------------------------------------------------------------------
# Keywords whose work grows with what they list; a member that is refused makes an error object.
_MEMBER_STEPS = {"required": 1, "enum": 1, "properties": 8}
_MEMBER_STEPS |= dict.fromkeys(("allOf", "anyOf", "oneOf"), 16)
# Keywords whose work grows with the instance.
_ITERATING = {"items", "additionalProperties", "propertyNames", "uniqueItems"}


def _counting_validator(budget: _Budget) -> Any:
    """``Draft202012Validator`` that spends the budget; every verdict stays its own."""

    def counted(name: str, judge: Any) -> Any:
        def run(validator: Any, value: Any, instance: Any, schema: Any) -> Any:
            steps = _KEYWORD_STEPS
            if name in _MEMBER_STEPS:
                steps += _MEMBER_STEPS[name] * len(value)
            elif name in _ITERATING and isinstance(instance, (list, dict)):
                steps *= 1 + len(instance)
                if name == "uniqueItems" and not all(
                    isinstance(item, str) for item in instance
                ):
                    steps += len(instance) ** 2
            budget.spend(steps)
            if name == "pattern" and isinstance(instance, str):
                _spend_matching(value, instance, budget)
            return judge(validator, value, instance, schema)

        return run

    keywords = Draft202012Validator.VALIDATORS
    return extend(Draft202012Validator, {n: counted(n, f) for n, f in keywords.items()})


class _Scope:
    """One schema judged against one source: the whole document, one shape of it, or one construct."""

    def __init__(
        self, search: _Search, judge: Any, shapes: Shapes, schema: Mapping[str, Any]
    ) -> None:
        self.search, self.shapes = search, shapes
        self.validator = judge(schema)
        self.judged: list[tuple[Any, bool]] = []
        self.anchors: list[tuple[Any, bool]] = []
        self.places: list[dict[Path, list[Place]]] = []
        self.stopped: str | None = None

    def open(self, name: str) -> None:
        """Judge every value derived for the root and keep some of each verdict as anchors."""
        kept = {True: 0, False: 0}
        for value in self.search.values(self.shapes["root"]):
            try:
                expected = self.judge(value, name)
            except _OutOfReach as stop:
                if stop.reason == OVER_BUDGET:
                    raise
                continue
            self.judged.append((value, expected))
            kept[expected] += 1
            if kept[expected] <= _ANCHORS:
                self.anchors.append((value, expected))
        self.anchors.sort(key=lambda anchor: not anchor[1])
        self.places = [
            _places(self.shapes, value, self.search.budget) for value, _ in self.anchors
        ]

    def verdict(self, value: Any, given: Shapes | None = None) -> bool:
        given = given or self.shapes
        return holds(given["root"], value, given["definitions"], self.search.budget)

    def judge(self, value: Any, name: str) -> bool:
        expected = self.verdict(value)
        try:
            accepted = self.validator.is_valid(value)
        except RecursionError as exc:
            raise _OutOfReach(OVER_NESTING) from exc
        if accepted is not expected:
            raise SemanticDivergence(
                f"the rendered schema does not enforce its source at {name}",
                diagnostics={"construct": name},
                first_divergence={
                    "path": name,
                    "kind": "enforcement_mismatch",
                    "instance": value,
                    "source_accepts": expected,
                    "schema_accepts": accepted,
                },
            )
        return expected

    def _exchanged(self, path: Path, values: list[Any]) -> Iterator[Any]:
        """Each anchor with one part the shape at *path* judges exchanged for one of *values*."""
        for (anchor, _), found in zip(self.anchors, self.places, strict=True):
            for place in found.get(path, []):
                for value in values:
                    yield _put(anchor, place, value, self.search.budget)

    @staticmethod
    def _without(part: dict, name: str) -> Iterator[dict]:
        if name in part:
            yield _but(part, name)

    @staticmethod
    def _with_unlisted(part: dict) -> Iterator[dict]:
        yield from ({**part, "unlisted0": value} for value in _FOREIGN)

    def _deciding(self, path: Path, construct: _Construct, given: Shapes) -> Iterator:
        """Instances that may turn on *construct*, the likeliest first."""
        budget, shape = self.search.budget, _at(self.shapes, path)
        edits: list[Callable[[dict], Iterator[dict]]] = []
        if construct.dropped is not None:
            edits = [lambda part: self._without(part, str(construct.dropped))]
        elif construct.keyword == "additional_properties":
            edits = [self._with_unlisted]
        for edit in edits:
            for (anchor, _), found in zip(self.anchors, self.places, strict=True):
                for place in found.get(path, []):
                    part = None if place[1] else _at(anchor, place[0])
                    if isinstance(part, dict):
                        budget.spend(1 + len(part) // _COPIED)
                        for changed in edit(part):
                            yield _put(anchor, place, changed, budget)
        if construct.child:
            below = (*path, *construct.child)
            missed_first = self.search.values(_at(self.shapes, below))[::-1]
            yield from self._exchanged(below, missed_first)
        # Exchanging a part changes the verdict only where the shape itself decides it otherwise.
        less = _at(given, path)
        turning = [
            value
            for value in self.search.values(shape)
            if self.search.holds(shape, value)
            is not self._decided(less, value, given["definitions"])
        ]
        yield from self._exchanged(path, turning)
        yield from (anchor for anchor, _ in self.anchors)

    def _decided(self, shape: Any, value: Any, definitions: Any) -> bool | None:
        try:
            return holds(shape, value, definitions, self.search.budget)
        except _OutOfReach as stop:
            if stop.reason == OVER_BUDGET:
                raise
            self.stopped = stop.reason
            return None

    def _turned(self, given: Shapes, wanted: bool) -> tuple[Any, bool] | None:
        """The first anchor of the wanted verdict that *given* decides otherwise; all are judged."""
        for value, verdict in self.anchors:
            if verdict is wanted:
                other = self._decided(given["root"], value, given["definitions"])
                if other is not None and other is not verdict:
                    return value, verdict
        return None

    def _first(
        self, instances: Iterator[Any], given: Shapes, wanted: bool | None, name: str
    ) -> tuple[Any, bool] | None:
        """The first instance *given* decides otherwise, of the wanted verdict if one is wanted."""
        for value in instances:
            try:
                expected = self.verdict(value)
                if wanted not in (None, expected):
                    continue
                if self.verdict(value, given) is not expected:
                    return value, self.judge(value, name)
            except _OutOfReach as stop:
                if stop.reason == OVER_BUDGET:
                    raise
                self.stopped = stop.reason
        return None

    def witness(self, path: Path, construct: _Construct, name: str) -> dict[str, str]:
        """A refused and an accepted instance that turn on *construct*, both judged."""
        assert construct.without is not None
        budget, shape = self.search.budget, _at(self.shapes, path)
        self.stopped = None
        budget.spend(1 + len(shape.get("properties", ())) // _COPIED)
        without = _replace(self.shapes, path, construct.without(), budget)
        flipped = _replace(self.shapes, path, {"not": shape}, budget)
        decisive = self._first(
            self._deciding(path, construct, without), without, None, name
        )
        counterpart = None
        if decisive is not None:
            wanted = not decisive[1]
            counterpart = self._turned(flipped, wanted) or self._first(
                self._exchanged(path, self.search.values(shape)), flipped, wanted, name
            )
        if decisive is None or counterpart is None:
            limits, child = self.search.limits, _at(shape, construct.child)
            known = self.stopped or limits.get(id(shape)) or limits.get(id(child))
            raise _OutOfReach(known or NO_INSTANCE)
        verdicts = {verdict: value for value, verdict in (decisive, counterpart)}
        return {
            "construct": name,
            "refused": digest(verdicts[False]),
            "accepted": digest(verdicts[True]),
        }


def _alone(shape: Mapping[str, Any], keyword: str) -> dict[str, Any]:
    """A typed shape reduced to its type and one stated field."""
    kept = {keyword: shape[keyword]}
    if keyword in ("additional_properties", "required"):
        kept["properties"] = dict.fromkeys(shape["properties"], _ANY)
    return {**_bare(shape["type"]), **kept}


def _rendered_alone(
    rendered: Mapping[str, Any],
    shape: Mapping[str, Any],
    keyword: str,
    binding: Mapping[str, Any],
) -> dict[str, Any]:
    maps = binding["maps"]
    kept = set(binding["semantic_type_map"][shape["type"]])
    if keyword != "type":
        kept.add(maps[keyword])
    out = {k: v for k, v in rendered.items() if k in kept}
    if keyword == "additional_properties":
        stated = rendered.get(maps["properties"], {})
        out[maps["properties"]] = dict.fromkeys(stated, {})
    return out


def _rendered_at(
    schema: Mapping[str, Any], path: Path, binding: Mapping[str, Any]
) -> dict[str, Any]:
    """The rendered schema object of the shape at *path*."""
    maps = binding["maps"]
    keys = path[1:] if path[0] == "root" else path
    node: Any = schema
    named = False
    try:
        for key in keys:
            node = node[key if named or isinstance(key, int) else maps[key]]
            named = not named and key in ("properties", "definitions")
        if not isinstance(node, dict):
            raise TypeError("a schema object is expected")
    except (KeyError, IndexError, TypeError) as exc:
        raise SemanticDivergence(
            f"the rendered schema states nothing at {location(path)}",
            diagnostics={"construct": location(path)},
            first_divergence={"path": location(path), "kind": "shape_not_rendered"},
        ) from exc
    return node


def _require_stated_fields(
    shapes: Shapes, schema: Mapping[str, Any], binding: Mapping[str, Any]
) -> None:
    """Refuse a rendering that drops or adds a required field, or that opens a closed object.

    Costs what the document costs, so it reaches every object. The search below is bounded, and in a
    very wide object it ends before it has turned on each field.
    """
    maps = binding["maps"]
    for path, shape in _nodes(shapes):
        if shape.get("type") != "object":
            continue
        rendered = _rendered_at(schema, path, binding)
        closed = shape.get("additional_properties") is False
        for construct, same in (
            (
                "required",
                sorted(rendered.get(maps["required"], []))
                == sorted(shape.get("required", [])),
            ),
            (
                "additional_properties",
                (rendered.get(maps["additional_properties"]) is False) is closed,
            ),
        ):
            if not same:
                raise SemanticDivergence(
                    f"the rendered schema does not state {construct} as the source does",
                    diagnostics={"construct": f"{location(path)} {construct}"},
                    first_divergence={
                        "path": location(path),
                        "kind": f"{construct}_not_rendered",
                    },
                )


def validator_identity() -> str:
    """What judges the rendered schema; its verdict is inherited by a no-change compile."""
    return f"jsonschema {version('jsonschema')} Draft202012Validator"


def _opened(
    search: _Search, judge: Any, shapes: Shapes, schema: Mapping[str, Any], name: str
) -> _Scope | _OutOfReach:
    scope = _Scope(search, judge, shapes, schema)
    try:
        scope.open(name)
    except _OutOfReach as stop:
        return stop
    return scope


def witness_enforcement(
    document: Mapping[str, Any], content: bytes, binding: Mapping[str, Any]
) -> dict[str, Any]:
    """Judge the rendered *content* against *document*, construct by construct.

    A construct is looked for in the whole document first. One that the rest of the document implies
    decides nothing there, so it is then judged at its own shape, and last alone with its type, each
    time against the same part of the rendered schema. Every value derived for a shape is judged at
    that shape too, whether or not a construct turns on it. Raises :class:`SemanticDivergence` as soon as
    ``jsonschema`` and the source disagree on one derived instance, or when an object's required fields or
    its closure are not rendered, and for no other reason.
    """
    source = normal_form(document)
    shapes: Shapes = {"root": source["root"], "definitions": source["definitions"]}
    schema = json.loads(content)
    definitions = {
        k: v for k, v in schema.items() if k == binding["maps"]["definitions"]
    }
    _require_stated_fields(shapes, schema, binding)
    budget = _Budget(WORK_STEPS)
    search = _Search(shapes["definitions"], budget)
    judge = _counting_validator(budget)
    for_document = WORK_STEPS // 2

    def shared(steps: int, attempt: Callable[[], Any]) -> Any:
        """*attempt* within its share, or why it was out of reach."""
        try:
            with budget.share(steps):
                return attempt()
        except _OutOfReach as stop:
            return stop
        except RecursionError:
            return _OutOfReach(OVER_NESTING)

    def same_meaning(scope: _Scope) -> None:
        # The rendering starts from the normal form, so the document itself is the judge here.
        root, named = document["root"], document["definitions"]
        for value, expected in scope.judged:
            if holds(root, value, named, budget) is not expected:
                raise SemanticDivergence(
                    "the normal form does not mean what the document says",
                    first_divergence={"path": "$", "kind": "normal_form_mismatch"},
                )

    # The deepest shapes first: a parent finds its parts derived, and a wide root starves nothing.
    nodes = sorted(_nodes(shapes), key=lambda node: -len(node[0]))

    def open_whole() -> Any:
        if len(nodes[0][0]) > _DEEP:
            for _, shape in nodes:
                search.values(shape)
        return _opened(search, judge, shapes, schema, "$")

    whole = shared(for_document, open_whole)
    if isinstance(whole, _Scope):
        shared(CONSTRUCT_STEPS, lambda: same_meaning(whole))
    witnessed: dict[str, list[dict[str, str]]] = {
        "in_document": [],
        "at_shape": [],
        "alone": [],
    }
    nothing: list[str] = []
    missing: list[dict[str, str]] = []

    def alone(shape: Mapping[str, Any], construct: _Construct, name: str) -> Any:
        if construct.keyword is None:
            return _OutOfReach(NO_INSTANCE)
        budget.spend(1 + len(shape.get("properties", ())) // 4)
        reduced = _alone(shape, construct.keyword)
        search.keep.append(reduced)
        part = _rendered_alone(rendered, shape, construct.keyword, binding)
        given = {**shapes, "root": reduced}
        scope = _opened(search, judge, given, {**definitions, **part}, name)
        if isinstance(scope, _OutOfReach):
            return scope
        same = next(c for c in _constructs(reduced) if c.name == construct.name)
        if same.without is None:
            return _OutOfReach(NO_INSTANCE)
        return scope.witness(("root",), same, name)

    for path, shape in nodes:
        at_path = location(path)
        rendered = _rendered_at(schema, path, binding)
        local: Any = whole
        if path != ("root",):
            local = shared(
                CONSTRUCT_STEPS,
                lambda: _opened(
                    search,
                    judge,
                    {**shapes, "root": shape},
                    {**definitions, **rendered},
                    at_path,
                ),
            )
        for construct in _constructs(shape):
            name = f"{at_path} {construct.name}"
            if construct.without is None:
                nothing.append(name)
                continue
            left = max(budget.left - (WORK_STEPS - for_document), 0)
            attempts = [(whole, "in_document", path, min(CONSTRUCT_STEPS, left))]
            if path == ("root",):
                attempts = [(whole, "in_document", path, CONSTRUCT_STEPS)]
            else:
                attempts.append((local, "at_shape", ("root",), CONSTRUCT_STEPS))
            reason = NO_INSTANCE
            for scope, where, at, steps in attempts:
                if isinstance(scope, _OutOfReach):
                    found: Any = scope
                else:
                    found = shared(
                        steps, functools.partial(scope.witness, at, construct, name)
                    )
                if isinstance(found, dict):
                    break
                if isinstance(found, _OutOfReach) and found.reason != NO_INSTANCE:
                    reason = found.reason
            else:
                where = "alone"
                found = shared(CONSTRUCT_STEPS, lambda: alone(shape, construct, name))
            if isinstance(found, dict):
                witnessed[where].append(found)
                continue
            if found.reason != NO_INSTANCE:
                reason = found.reason
            missing.append({"construct": name, "reason": reason})
    proven = sum(map(len, witnessed.values()))
    return {
        "role": SELF_CHECK_ROLE,
        "independent_conformance": "not_claimed",
        "validator": validator_identity(),
        "result": "INCOMPLETE" if missing else "PASS",
        # The reader of a receipt must not take a partial check for a check of the contract.
        "coverage": {
            "constructs": proven + len(missing),
            "witnessed": proven,
            "whole_contract": not missing,
        },
        "witnessed": {where: len(found) for where, found in witnessed.items()},
        "witness_digest": digest(witnessed),
        "constrains_nothing": sorted(nothing),
        "not_witnessed": sorted(missing, key=lambda entry: entry["construct"]),
        "work_budget": {
            "steps": WORK_STEPS,
            "steps_per_construct": CONSTRUCT_STEPS,
            "largest_instance": MAX_NODES,
            "spent": WORK_STEPS - budget.left,
        },
    }
