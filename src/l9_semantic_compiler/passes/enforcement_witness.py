"""Producer self-check: does the rendered schema enforce each construct of its source (ADR-0018)?

For every construct of a structural-requirements document this derives a *decisive* instance, one
whose verdict changes when that construct alone is taken out of the document, and a counterpart with
the opposite verdict that the construct's shape also decides. One is accepted and one is refused by
the document, and ``jsonschema`` must agree with the document on both. Verdicts of the document come
from :func:`holds`, which reads the grammar and never the rendering.

A construct for which no such pair is derived is reported ``not_witnessed``, never proven. The
search is deterministic and bounded. It runs in the compiler that produced the schema, so it is a
self-check and no conformance evidence.
"""

from __future__ import annotations

import calendar
import functools
import json
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from importlib.metadata import version
from typing import Any

from jsonschema import Draft202012Validator

from ..engine.canonical import canonical_json, digest
from ..engine.errors import SemanticDivergence
from .structural_requirements import Path, children, location, normal_form

SELF_CHECK_ROLE = "producer_self_check"
# Bounds of the search. Past one of them a construct is reported not witnessed.
MAX_NODES = 12_000
MAX_TEXT = 12_000
MAX_VERDICTS = 200_000
MAX_VALUES = 80
_ANCHORS = 12
_DEPTH = 4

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


def _typed(shape: Mapping[str, Any], value: Any, named: Mapping[str, Any]) -> bool:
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
            and all(holds(shape["items"], item, named) for item in value)
            and not (shape.get("unique_items") and _repeats(value))
        )
    if kind == "object":
        return isinstance(value, dict) and _object(shape, value, named)
    if not isinstance(value, str):
        return False
    if kind == "semantic_digest":
        return re.fullmatch(r"sha256:[0-9a-f]{64}", value) is not None
    if kind == "reference":
        return len(value) >= 1
    return (
        _counted(shape, len(value), "length")
        and ("format" not in shape or _is_date_time(value))
        and (
            "pattern" not in shape or _judge(shape["pattern"]).search(value) is not None
        )
    )


@functools.lru_cache(maxsize=1024)
def _judge(pattern: str) -> re.Pattern[str]:
    """The pattern as Python must spell it; read here apart from how the binding renders it."""
    return re.compile(_DOLLAR.sub(lambda m: r"\Z" if m[0] == "$" else m[0], pattern))


def _repeats(items: list[Any]) -> bool:
    seen: set[bytes] = set()
    for item in items:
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


def _object(shape: Mapping[str, Any], value: dict, named: Mapping[str, Any]) -> bool:
    properties, additional = shape["properties"], shape["additional_properties"]
    if not _counted(shape, len(value), "properties"):
        return False
    if any(name not in value for name in shape["required"]):
        return False
    for name, item in value.items():
        if "property_names" in shape and not holds(
            shape["property_names"], name, named
        ):
            return False
        if name in properties:
            if not holds(properties[name], item, named):
                return False
        elif additional is False or (
            additional is not True and not holds(additional, item, named)
        ):
            return False
    return True


def holds(shape: Mapping[str, Any], value: Any, definitions: Mapping[str, Any]) -> bool:
    """Whether *shape* holds of *value*, as ``l9.schema/structural-requirements-ir@1`` states it."""
    if "type" in shape:
        return _typed(shape, value, definitions)
    if "const" in shape:
        return json_equal(value, shape["const"])
    if "enum" in shape:
        return any(json_equal(value, literal) for literal in shape["enum"])
    if "definition" in shape:
        return holds(definitions[shape["definition"]], value, definitions)
    if "all_of" in shape:
        return all(holds(member, value, definitions) for member in shape["all_of"])
    if "any_of" in shape:
        return any(holds(member, value, definitions) for member in shape["any_of"])
    if "one_of" in shape:
        return sum(holds(member, value, definitions) for member in shape["one_of"]) == 1
    if "not" in shape:
        return not holds(shape["not"], value, definitions)
    branch = "then" if holds(shape["when"], value, definitions) else "else"
    return branch not in shape or holds(shape[branch], value, definitions)


# --- texts that match a pattern --------------------------------------------------------------
def _pattern_tree(text: str) -> list[list[tuple[Any, int, int]]]:
    """The alternatives of a dialect pattern as (character or group, least, most); no assertions."""
    stack: list[tuple[list[list[tuple[Any, int, int]]], bool]] = [([[]], True)]
    index = 0
    while index < len(text):
        char = text[index]
        item: Any = None
        if char == "(":
            look = text.startswith(("(?=", "(?!"), index)
            stack.append(([[]], not look))
            index += 3 if text.startswith("(?", index) else 1
            continue
        if char == ")":
            group, keeps = stack.pop()
            index += 1
            if not keeps:
                continue
            item = group
        elif char == "|":
            stack[-1][0].append([])
            index += 1
            continue
        elif char in "^$":
            index += 1
            continue
        elif char == "[":
            end = index + 1
            while text[end] != "]" or end == index + 1:
                end += 2 if text[end] == "\\" else 1
            item = _class_character(text[index : end + 1])
            index = end + 1
        elif char == "\\":
            end = index + {"x": 4, "u": 6}.get(text[index + 1], 2)
            escape = text[index:end]
            item = json.loads(f'"{escape}"') if escape[1] == "u" else None
            if item is None:
                named = {"t": "\t", "n": "\n", "r": "\r", "f": "\f", "v": "\v"}
                item = (
                    chr(int(escape[2:], 16))
                    if escape[1] == "x"
                    else named.get(escape[1], escape[1])
                )
            index = end
        else:
            item = char
            index += 1
        repeat = re.compile(r"(?:([*+?])|\{(\d+)(,(\d*))?\})\??").match(text, index)
        least, most = 1, 1
        if repeat:
            index = repeat.end()
            if repeat[1]:
                least, most = {"*": (0, MAX_TEXT), "+": (1, MAX_TEXT), "?": (0, 1)}[
                    repeat[1]
                ]
            else:
                least = int(repeat[2])
                most = int(repeat[4] or MAX_TEXT) if repeat[3] else least
        stack[-1][0][-1].append((item, least, most))
    return stack[0][0]


def _class_character(text: str) -> str:
    """One character of a class, found by asking the class itself."""
    judge = re.compile(text)
    for code in (97, 65, 48, *range(33, 127), 32, 233, 9, 10, 0x4E2D):
        if judge.fullmatch(chr(code)):
            return chr(code)
    return "a"


def _spell(tree: list[list[tuple[Any, int, int]]], pick: int, repeat: int) -> str:
    out: list[str] = []
    for item, least, most in tree[pick % len(tree)]:
        text = item if isinstance(item, str) else _spell(item, pick, repeat)
        out.append(text * min(most, max(least, repeat)))
        if sum(map(len, out)) > MAX_TEXT:
            break
    return "".join(out)[:MAX_TEXT]


def _texts(shape: Mapping[str, Any]) -> Iterator[str]:
    low, high = shape.get("min_length", 0), shape.get("max_length", 0)
    wanted = [n for n in (low - 1, low, high, high + 1, 1, 2) if 0 <= n <= MAX_TEXT]
    if "format" in shape:
        yield from _DATE_TIMES
        return
    if "pattern" not in shape:
        yield from ("a" * n for n in dict.fromkeys(wanted))
        return
    judge = _judge(shape["pattern"])
    tree = _pattern_tree(shape["pattern"])
    found: dict[str, None] = {}
    for pick in range(min(len(tree) + 1, 4)):
        for repeat in (0, 1, 2, *(n - k for n in wanted for k in range(3) if n >= k)):
            text = _spell(tree, pick, repeat)
            if judge.search(text):
                found[text] = None
    yield from found
    for text in list(found)[:3]:
        for near in (text + "\n", text + "!", "!" + text, text[:-1], text[1:], "", "!"):
            if not judge.search(near):
                yield near


# --- values around a shape -------------------------------------------------------------------
@dataclass
class _Search:
    """One document under check: its shapes, its verdicts so far and the values derived from it."""

    definitions: Mapping[str, Any]
    verdicts: int = 0
    memo: dict[tuple[int, int], list[Any]] = field(default_factory=dict)
    # Shapes made during the check. The memo is keyed by identity, so they must outlive it.
    keep: list[Any] = field(default_factory=list)

    def holds(self, shape: Mapping[str, Any], value: Any) -> bool:
        self.verdicts += 1
        return holds(shape, value, self.definitions)

    def values(self, shape: Mapping[str, Any], depth: int = _DEPTH) -> list[Any]:
        """Values that hold of *shape* first, then values that miss it narrowly."""
        key = (id(shape), depth)
        if key not in self.memo:
            self.memo[key] = []  # a definition cycle met again yields nothing new
            found: dict[bytes, Any] = {}
            for value in self._derive(shape, depth):
                if _size(value) <= MAX_NODES:
                    found.setdefault(canonical_json(value), value)
                if len(found) >= MAX_VALUES:
                    break
            for value in _FOREIGN:  # one of every kind, whatever the shape
                found.setdefault(canonical_json(value), value)
            ordered = sorted(found.values(), key=lambda v: not self.holds(shape, v))
            self.memo[key] = ordered
        return self.memo[key]

    def good(self, shape: Mapping[str, Any], depth: int, count: int = 1) -> list[Any]:
        """Up to *count* different values that hold of *shape*."""
        found = [v for v in self.values(shape, depth)[:count] if self.holds(shape, v)]
        if len(found) >= count or not found:
            return found
        seen = {canonical_json(value) for value in found}
        for value in self._vary(shape, found[0], count * 2, depth):
            text = canonical_json(value)
            if text not in seen and self.holds(shape, value):
                seen.add(text)
                found.append(value)
                if len(found) >= count:
                    break
        return found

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
            tree = _pattern_tree(shape["pattern"])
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
            yield from _texts(shape)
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
        good = self.good(items, depth, max(sizes) if unique else 2)
        for size in sizes:
            if good and (not unique or size <= len(good)):
                yield [good[i] if unique else good[i % len(good)] for i in range(size)]
        if good:
            fill = max(low, 2)
            yield (good[:1] + good)[:fill] if unique else good[:1] * fill
        for value in self.values(items, depth):
            if not self.holds(items, value):
                yield [value, *(good * low)[: max(low - 1, 0)]]

    def _objects(self, shape: Mapping[str, Any], depth: int) -> Iterator[Any]:
        properties, additional = shape["properties"], shape["additional_properties"]
        best = {
            name: found[0]
            for name, child in properties.items()
            if (found := self.good(child, depth))
        }
        least = {n: best[n] for n in shape["required"] if n in best}
        extra = self._names(shape, depth)
        low = shape.get("min_properties", 0)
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
        high = shape.get("max_properties")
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
            merged += [{**left, **right} for left in merged[:8] for right in others]
            merged += [{**right, **left} for left in merged[:3] for right in others]
        yield from merged
        yield from (value for pool in pools for value in pool)


def _size(value: Any) -> int:
    count, stack = 0, [value]
    while stack and count <= MAX_NODES:
        node = stack.pop()
        count += 1
        if isinstance(node, dict):
            stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
    return count


# --- constructs, and the shape without one of them -------------------------------------------
@dataclass(frozen=True)
class _Construct:
    name: str
    without: (
        dict[str, Any] | None
    )  # the shape without it; None when it constrains nothing
    keyword: str | None = None  # the field of a typed shape that states it
    child: Path = ()  # the child shape whose values decide it


def _constructs(shape: Mapping[str, Any]) -> Iterator[_Construct]:
    if "type" in shape:
        yield from _typed_constructs(shape)
    elif "when" in shape:
        yield _Construct("when", {"all_of": [shape["then"], _ANY]})
        yield _Construct("then", {**shape, "then": _ANY}, child=("then",))
        if "else" in shape:
            less = {k: v for k, v in shape.items() if k != "else"}
            yield _Construct("else", less, child=("else",))
    else:
        kind = next(iter(shape))
        yield _Construct(kind, _ANY)
        if kind in ("any_of", "one_of"):
            for index in range(len(shape[kind])):
                rest = [m for i, m in enumerate(shape[kind]) if i != index]
                yield _Construct(f"{kind}[{index}]", {kind: rest}, child=(kind, index))
        if kind == "one_of":
            yield _Construct("one_of exclusivity", {"any_of": shape["one_of"]})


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
    yield _Construct("type", {"any_of": [{"not": _bare(kind)}, dict(shape)]}, "type")
    if kind == "integer":
        yield _Construct("whole number", {**shape, "type": "number"}, "type")
    for name, value in shape.items():
        less: dict[str, Any] | None = {k: v for k, v in shape.items() if k != name}
        if name in ("type", "properties", "required"):
            continue
        if name == "additional_properties":
            less = None if value is True else {**shape, name: True}
        elif name == "items":
            less = None if value == _ANY else {**shape, name: _ANY}
        elif name.startswith("min_") and value == 0:
            less = None
        yield _Construct(name, less, name)
    if kind != "object":
        return
    properties = shape["properties"]
    for name in shape["required"]:
        rest = [n for n in shape["required"] if n != name]
        yield _Construct(f"required[{name}]", {**shape, "required": rest}, "required")
    for name, child in properties.items():
        less = None
        if child != _ANY:
            less = {**shape, "properties": {**properties, name: _ANY}}
        elif shape["additional_properties"] is not True:
            less = {
                **shape,
                "properties": {n: s for n, s in properties.items() if n != name},
                "required": [n for n in shape["required"] if n != name],
            }
        yield _Construct(
            f"properties[{name}]", less, "properties", ("properties", name)
        )


def _replace(node: Any, path: Path, new: Any) -> Any:
    if not path:
        return new
    head, rest = path[0], path[1:]
    if isinstance(node, list):
        index = int(head)
        return [*node[:index], _replace(node[index], rest, new), *node[index + 1 :]]
    return {**node, head: _replace(node[head], rest, new)}


Shapes = dict[str, Any]  # {"root": shape, "definitions": {name: shape}}


def _nodes(shapes: Shapes) -> Iterator[tuple[Path, dict[str, Any]]]:
    stack: list[tuple[Path, dict[str, Any]]] = [(("root",), shapes["root"])]
    stack += [(("definitions", n), s) for n, s in shapes["definitions"].items()]
    while stack:
        path, shape = stack.pop(0)
        yield path, shape
        stack.extend(((*path, *step), child) for step, child, _ in children(shape))


Place = tuple[
    Path, bool
]  # where a shape judges a part of an instance; True for a property name


def _places(shapes: Shapes, value: Any, limit: int = 4_000) -> dict[Path, list[Place]]:
    """For every shape, the first parts of *value* it judges."""
    found: dict[Path, list[Place]] = {}
    stack: list[tuple[Path, Any, Path]] = [(("root",), value, ())]
    while stack and limit:
        limit -= 1
        path, part, at = stack.pop()
        shape: Any = shapes
        for key in path:
            shape = shape[key]
        places = found.setdefault(path, [])
        if len(places) >= 3:
            continue
        places.append((at, False))
        if "definition" in shape:
            stack.append((("definitions", shape["definition"]), part, at))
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


def _put(instance: Any, place: Place, new: Any) -> Any:
    at, is_name = place
    if not is_name:
        return _replace(instance, at, new)
    if not isinstance(new, str):
        return instance
    parent: Any = instance
    for step in at[:-1]:
        parent = parent[step]
    renamed = {(new if n == at[-1] else n): v for n, v in parent.items()}
    return _replace(instance, at[:-1], renamed)


# --- the check -------------------------------------------------------------------------------
class _Scope:
    """One schema judged against one source: the whole document, one shape of it, or one construct."""

    def __init__(self, search: _Search, shapes: Shapes, schema: Mapping[str, Any]):
        self.search, self.shapes = search, shapes
        self.validator = Draft202012Validator(schema)
        self.seeds = search.values(shapes["root"])
        accepted = [v for v in self.seeds if self.verdict(v)][:_ANCHORS]
        refused = [v for v in self.seeds if not self.verdict(v)][:_ANCHORS]
        self.anchors = [*accepted, *refused]
        self.places = [(a, _places(shapes, a)) for a in self.anchors]

    def verdict(self, value: Any, given: Shapes | None = None) -> bool:
        given = given or self.shapes
        self.search.verdicts += 1
        return holds(given["root"], value, given["definitions"])

    def judge(self, value: Any, name: str) -> None:
        expected = self.verdict(value)
        if self.validator.is_valid(value) is not expected:
            raise SemanticDivergence(
                f"the rendered schema does not enforce its source at {name}",
                diagnostics={"construct": name},
                first_divergence={
                    "path": name,
                    "kind": "enforcement_mismatch",
                    "instance": value,
                    "source_accepts": expected,
                    "schema_accepts": not expected,
                },
            )

    def _probes(self, paths: tuple[Path, ...]) -> Iterator[Any]:
        """Each anchor as it is, then with one judged part exchanged."""
        yield from self.anchors
        for path in paths:
            shape: Any = self.shapes
            for key in path:
                shape = shape[key]
            near = self.search.values(shape)
            for anchor, found in self.places:
                for place in found.get(path, []):
                    for value in near:
                        yield _put(anchor, place, value)

    def _first(
        self, given: Shapes, paths: tuple[Path, ...], wanted: bool | None, name: str
    ) -> tuple[Any, bool] | None:
        """The first instance *given* decides otherwise, of the wanted verdict if one is wanted."""
        for value in self._probes(paths):
            if self.search.verdicts > MAX_VERDICTS:
                return None
            expected = self.verdict(value)
            if wanted in (None, expected) and self.verdict(value, given) != expected:
                self.judge(value, name)
                return value, expected
        return None

    def witness(
        self, path: Path, construct: _Construct, name: str
    ) -> dict[str, str] | None:
        """A refused and an accepted instance that turn on *construct*, both judged."""
        shape: Any = self.shapes
        for key in path:
            shape = shape[key]
        paths = (path, (*path, *construct.child)) if construct.child else (path,)
        without = _replace(self.shapes, path, construct.without)
        decisive = self._first(without, paths, None, name)
        if decisive is None:
            return None
        flipped = _replace(self.shapes, path, {"not": shape})
        counterpart = self._first(flipped, paths, not decisive[1], name)
        if counterpart is None:
            return None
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
    except (KeyError, IndexError, TypeError) as exc:
        raise SemanticDivergence(
            f"the rendered schema states nothing at {location(path)}",
            diagnostics={"construct": location(path)},
            first_divergence={"path": location(path), "kind": "shape_not_rendered"},
        ) from exc
    return node


def validator_identity() -> str:
    """What judges the rendered schema; its verdict is inherited by a no-change compile."""
    return f"jsonschema {version('jsonschema')} Draft202012Validator"


def _witness_alone(
    search: _Search,
    shapes: Shapes,
    definitions: Mapping[str, Any],
    shape: Mapping[str, Any],
    rendered: Mapping[str, Any],
    construct: _Construct,
    name: str,
    binding: Mapping[str, Any],
) -> dict[str, str] | None:
    if construct.keyword is None:
        return None
    reduced = _alone(shape, construct.keyword)
    search.keep.append(reduced)
    part = _rendered_alone(rendered, shape, construct.keyword, binding)
    scope = _Scope(search, {**shapes, "root": reduced}, {**definitions, **part})
    for value in scope.seeds:
        scope.judge(value, name)
    for same in _constructs(reduced):
        if same.name == construct.name and same.without is not None:
            return scope.witness(("root",), same, name)
    return None


def witness_enforcement(
    document: Mapping[str, Any], content: bytes, binding: Mapping[str, Any]
) -> dict[str, Any]:
    """Judge the rendered *content* against *document*, construct by construct.

    A construct is looked for in the whole document first. One that the rest of the document implies
    decides nothing there, so it is then judged at its own shape, and last alone with its type, each
    time against the same part of the rendered schema. Every value derived for a shape is judged at
    that shape too, whether or not a construct turns on it. Raises :class:`SemanticDivergence` as soon as
    ``jsonschema`` and the source disagree on one derived instance.
    """
    source = normal_form(document)
    shapes: Shapes = {"root": source["root"], "definitions": source["definitions"]}
    schema = json.loads(content)
    definitions = {
        k: v for k, v in schema.items() if k == binding["maps"]["definitions"]
    }
    search = _Search(shapes["definitions"])
    whole = _Scope(search, shapes, schema)
    for value in whole.seeds:
        # The rendering starts from the normal form, so the document itself is the judge here.
        if whole.verdict(value) is not holds(
            document["root"], value, document["definitions"]
        ):
            raise SemanticDivergence(
                "the normal form does not mean what the document says",
                first_divergence={"path": "$", "kind": "normal_form_mismatch"},
            )
        whole.judge(value, "$")
    witnessed: dict[str, list[dict[str, str]]] = {
        "in_document": [],
        "at_shape": [],
        "alone": [],
    }
    nothing: list[str] = []
    missing: list[str] = []

    for path, shape in _nodes(shapes):
        at_path = location(path)
        rendered = _rendered_at(schema, path, binding)
        local = _Scope(search, {**shapes, "root": shape}, {**definitions, **rendered})
        for value in local.seeds:
            local.judge(value, at_path)
        for construct in _constructs(shape):
            name = f"{at_path} {construct.name}"
            if construct.without is None:
                nothing.append(name)
                continue
            if found := whole.witness(path, construct, name):
                witnessed["in_document"].append(found)
            elif found := local.witness(("root",), construct, name):
                witnessed["at_shape"].append(found)
            elif found := _witness_alone(
                search, shapes, definitions, shape, rendered, construct, name, binding
            ):
                witnessed["alone"].append(found)
            else:
                missing.append(name)
    return {
        "role": SELF_CHECK_ROLE,
        "independent_conformance": "not_claimed",
        "validator": validator_identity(),
        "result": "INCOMPLETE" if missing else "PASS",
        "witnessed": {where: len(found) for where, found in witnessed.items()},
        "witness_digest": digest(witnessed),
        "constrains_nothing": sorted(nothing),
        "not_witnessed": sorted(missing),
        "search_bound_reached": search.verdicts > MAX_VERDICTS,
    }
