"""The two functions of ``example.objects`` for the form that keeps every payload in one value. They only compute."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

Values = Mapping[str, Any]


def _with(rows: Values, payload: Any) -> dict[str, Any]:
    held = rows["object"] or {"revision": -1, "payloads": {}}
    revision = held["revision"] + 1
    return {
        "revision": revision,
        "payloads": {**held["payloads"], str(revision): payload},
    }


async def folded(
    _: Any, parameters: Values, rows: Values, written: Values, *__: Any
) -> Values:
    """Every payload there was, and the one of the revision this commit makes."""
    now = written["object"].get("payload", (rows["object"] or {}).get("payload"))
    return _with(rows, now)


async def source(_: Any, parameters: Values, rows: Values, *__: Any) -> Values:
    """The payload to go back to. Nothing, when it is not retained."""
    payloads = rows["object"]["payloads"]
    named = str(parameters["source_revision"])
    if named not in payloads:
        return {}
    return {"payload": payloads[named], **_with(rows, payloads[named])}
