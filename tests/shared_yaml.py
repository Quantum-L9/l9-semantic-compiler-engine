"""One parse of each YAML text per test process.

A compile reads the same pinned documents again and again: measured on 2026-12-31, the 38 tests of
``tests/test_named_target_binding.py`` called ``yaml.safe_load`` 5,636 times on 106 texts, which took
184 of their 214 seconds. ``conftest.py`` puts :func:`shared_safe_load` in its place.

What is shared is the parse and never the document. The parser reads each text once, its answer is
kept aside, and every caller gets a copy of its own. So no test sees what another one changed. The
key is the whole text and its type: a text that differs by one character is parsed.

The parser itself still answers:

* a text it refuses, every time, so each refusal is its own;
* a text shorter than ``SMALLEST``, a stream, and a subclass of ``str`` or ``bytes``;
* a document with an alias, or with a container that is neither a mapping nor a list;
* a document nested deeper than ``DEEPEST``, and every call made with more than ``STACK`` frames in
  use or at another recursion limit: there the answer depends on the stack that is left. Below both
  bounds it does not: a level costs the parser at most five frames.

``L9_TEST_SHARED_YAML=0`` turns it off, to compare the suite with and without it.
"""

from __future__ import annotations

import sys
from collections import OrderedDict
from typing import Any

import yaml

SMALLEST = 1_000
DEEPEST = 60
STACK = 400
RECURSION_LIMIT = 1_000
KEPT = 2_000

parse = yaml.safe_load
_parsed: OrderedDict[tuple[type, str | bytes], Any] = OrderedDict()


def _deep_stack() -> bool:
    if sys.getrecursionlimit() != RECURSION_LIMIT:
        return True
    try:
        sys._getframe(STACK)
    except ValueError:
        return False
    return True


def is_plain(document: Any) -> bool:
    """Whether *document* is mappings and lists of scalars, none used twice or nested too deep."""
    seen: set[int] = set()
    waiting = [(document, 1)]
    while waiting:
        node, depth = waiting.pop()
        kind = type(node)
        if kind is dict:
            if any(isinstance(key, (tuple, frozenset)) for key in node):
                return False
            children = node.values()
        elif kind is list:
            children = node
        elif isinstance(node, (dict, list, tuple, set, frozenset)):
            return False
        else:
            continue
        if depth > DEEPEST or id(node) in seen:
            return False
        seen.add(id(node))
        waiting.extend((child, depth + 1) for child in children)
    return True


def _copy(node: Any) -> Any:
    kind = type(node)
    if kind is dict:
        return {
            key: _copy(value) if type(value) in (dict, list) else value
            for key, value in node.items()
        }
    if kind is list:
        return [
            _copy(value) if type(value) in (dict, list) else value for value in node
        ]
    return node


def shared_safe_load(stream: Any) -> Any:
    """``yaml.safe_load``, answered from an earlier parse of the same text when there is one."""
    kind = type(stream)
    if kind not in (str, bytes) or len(stream) < SMALLEST or _deep_stack():
        return parse(stream)
    key = (kind, stream)
    if key in _parsed:
        _parsed.move_to_end(key)
        return _copy(_parsed[key])
    document = parse(stream)
    if is_plain(document):
        _parsed[key] = _copy(document)
        if len(_parsed) > KEPT:
            _parsed.popitem(last=False)
    return document
