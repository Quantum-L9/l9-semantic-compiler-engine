from __future__ import annotations

import re
from copy import deepcopy
from typing import Any

from .errors import InvalidProfile

_FILTER = re.compile(
    r'^\$\.(?P<collection>[A-Za-z0-9_-]+)\[\?\(@\.(?P<field>[A-Za-z0-9_-]+)\s*(?P<op>==|contains)\s*"(?P<value>[^"]*)"\)\]\Z'
)


def select(document: Any, selector: str) -> Any:
    if selector == "$":
        return deepcopy(document)
    m = _FILTER.match(selector)
    if m:
        if not isinstance(document, dict) or not isinstance(
            document.get(m["collection"]), list
        ):
            raise InvalidProfile(f"selector collection missing: {selector}")
        out = []
        for item in document[m["collection"]]:
            if not isinstance(item, dict):
                continue
            actual = item.get(m["field"])
            ok = (
                actual == m["value"]
                if m["op"] == "=="
                else (
                    m["value"] in actual if isinstance(actual, (list, str)) else False
                )
            )
            if ok:
                out.append(deepcopy(item))
        return out
    if not selector.startswith("$."):
        raise InvalidProfile(f"unsupported selector: {selector}")
    tokens = selector[2:].split(".")
    cur = document
    for i, tok in enumerate(tokens):
        wildcard = tok.endswith("[*]")
        key = tok[:-3] if wildcard else tok
        if not isinstance(cur, dict) or key not in cur:
            raise InvalidProfile(f"missing selector field {key}: {selector}")
        cur = cur[key]
        if wildcard:
            if not isinstance(cur, list):
                raise InvalidProfile(f"selector expects list: {selector}")
            rest = tokens[i + 1 :]
            if not rest:
                return deepcopy(cur)
            vals = []
            sub = "$." + ".".join(rest)
            for item in cur:
                vals.append(select(item, sub))
            return vals
    return deepcopy(cur)


# Record-preserving selection (l9.selector/v1, same grammar as ``select``).
#
# ``select`` returns each selector's values in isolation, so ``$.items[*].a`` and ``$.items[*].b``
# come back as parallel arrays whose alignment is only positional. ``select_records`` instead
# restricts the source document to the union of every selected path: a collection item stays one
# record carrying exactly the selected fields it holds, in source order. Absent fields are never
# invented; a record lacking a selected field is reported, not padded.

_SEGMENT = re.compile(r"^(?P<key>[A-Za-z0-9_-]+)(?P<all>\[\*\])?\Z")
_WHOLE = True


class _Present:
    """Mask for a list or mapping that was reached but whose members are selected individually."""

    __slots__ = ("members",)

    def __init__(self) -> None:
        self.members: dict[Any, Any] = {}


def _parse(selector: str) -> list[tuple[str, ...]]:
    if not isinstance(selector, str):
        raise InvalidProfile(
            "selector must be a string", diagnostics={"selector": selector}
        )
    if selector == "$":
        return []
    m = _FILTER.match(selector)
    if m:
        return [("field", m["collection"]), ("filter", m["field"], m["op"], m["value"])]
    if not selector.startswith("$."):
        raise InvalidProfile(
            f"unsupported selector: {selector}", diagnostics={"selector": selector}
        )
    steps: list[tuple[str, ...]] = []
    for token in selector[2:].split("."):
        seg = _SEGMENT.match(token)
        if not seg:
            raise InvalidProfile(
                f"unsupported selector: {selector}", diagnostics={"selector": selector}
            )
        steps.append(("field", seg["key"]))
        if seg["all"]:
            steps.append(("all",))
    return steps


def _record_label(item: Any, index: int) -> Any:
    if isinstance(item, dict) and isinstance(item.get("id"), str):
        return item["id"]
    return index


def _merge_mask(existing: Any, new: Any) -> Any:
    if existing is _WHOLE or new is _WHOLE:
        return _WHOLE
    if existing is None:
        return new
    for key, value in new.members.items():
        existing.members[key] = _merge_mask(existing.members.get(key), value)
    return existing


def _mask(
    value: Any, steps: list[tuple[str, ...]], selector: str, absent: list[Any]
) -> Any:
    """Return the selection mask of *steps* over *value*, or None when the path is absent."""
    if not steps:
        return _WHOLE
    step, rest = steps[0], steps[1:]
    if step[0] == "field":
        if not isinstance(value, dict) or step[1] not in value:
            return None
        child = _mask(value[step[1]], rest, selector, absent)
        if child is None:
            return None
        node = _Present()
        node.members[step[1]] = child
        return node
    if not isinstance(value, list):
        raise InvalidProfile(
            f"selector expects list: {selector}", diagnostics={"selector": selector}
        )
    node = _Present()
    if step[0] == "all":
        for index, item in enumerate(value):
            child = _mask(item, rest, selector, absent)
            if child is None:
                absent.append(_record_label(item, index))
                continue
            node.members[index] = child
        if value and not node.members:
            return None
        return node
    _, field, op, expected = step
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            continue
        actual = item.get(field)
        ok = (
            actual == expected
            if op == "=="
            else (expected in actual if isinstance(actual, (list, str)) else False)
        )
        if ok:
            node.members[index] = _WHOLE
    if not node.members:
        return None
    return node


def _apply(value: Any, mask: Any) -> Any:
    if mask is _WHOLE:
        return deepcopy(value)
    if isinstance(value, dict):
        return {key: _apply(value[key], sub) for key, sub in mask.members.items()}
    return [_apply(value[index], mask.members[index]) for index in sorted(mask.members)]


def _has_content(value: Any, mask: Any) -> bool:
    if mask is _WHOLE:
        return not (isinstance(value, (list, dict)) and not value)
    if isinstance(value, dict):
        return any(_has_content(value[key], sub) for key, sub in mask.members.items())
    return any(_has_content(value[index], sub) for index, sub in mask.members.items())


def selects_content(document: Any, selector: str) -> bool:
    """True when *selector* (l9.selector/v1) reaches at least one non-empty value in *document*.

    An absent path, a filter matching no record, and an empty collection select nothing. An
    unsupported selector fails closed exactly as it does for ``select_records``.
    """
    mask = _mask(document, _parse(selector), selector, [])
    return mask is not None and _has_content(document, mask)


def _intersect(left: Any, right: Any) -> Any:
    if left is None or right is None:
        return None
    if left is _WHOLE:
        return right
    if right is _WHOLE:
        return left
    node = _Present()
    for key, sub in left.members.items():
        if key in right.members:
            both = _intersect(sub, right.members[key])
            if both is not None:
                node.members[key] = both
    return node if node.members else None


def selections_overlap(document: Any, selectors: list[str], excluded: str) -> bool:
    """True when the union of *selectors* over *document* reaches content *excluded* also selects.

    Both masks are taken over the same source document, so a filter is decided by the source
    record and never by whatever subset of its fields a selection happens to keep: selecting
    ``$.items[*].secret`` overlaps ``$.items[?(@.class=="x")]`` on every ``x`` record even though
    the projected record no longer carries ``class``.
    """
    selected: Any = None
    for selector in selectors:
        mask = _mask(document, _parse(selector), selector, [])
        if mask is not None:
            selected = _merge_mask(selected, mask)
    common = _intersect(selected, _mask(document, _parse(excluded), excluded, []))
    return common is not None and _has_content(document, common)


def select_records(
    document: Any, selectors: list[str]
) -> tuple[Any, list[dict[str, Any]]]:
    """Restrict *document* to the union of *selectors*, preserving source records and order.

    Every selector is required: a selector whose path does not resolve in the source, or that
    resolves over a non-empty collection without matching any record, fails closed. Returns the
    restricted payload and a per-selector coverage report naming the records that lack a
    selected field.
    """
    if not isinstance(selectors, list) or not selectors:
        raise InvalidProfile("selection requires a non-empty selector list")
    mask: Any = None
    coverage: list[dict[str, Any]] = []
    for selector in selectors:
        steps = _parse(selector)
        absent: list[Any] = []
        selected = _mask(document, steps, selector, absent)
        if selected is None:
            raise InvalidProfile(
                f"missing required selector result: {selector}",
                diagnostics={"selector": selector, "records_lacking_selection": absent},
            )
        mask = _merge_mask(mask, selected)
        coverage.append(
            {
                "selector": selector,
                "status": "resolved",
                "records_lacking_selection": absent,
            }
        )
    return _apply(document, mask), coverage
