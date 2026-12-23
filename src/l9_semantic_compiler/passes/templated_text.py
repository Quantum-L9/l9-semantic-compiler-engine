"""Generic templated-text target and digest-pinned opaque-asset passthrough (SCE-GDR-01 GDR-E3).

Two target classes for the generic ``compile`` path. They carry no domain knowledge: the domain
owner supplies every template and asset as a pinned input, and the compiler only verifies, fills
and copies.

``templated-text`` (binding ``l9.binding/templated-text@1``)
    The output declares ``template: {path, digest}`` and ``values``, a projection shape evaluated
    with the same ``$select`` / ``$literal`` evaluator the region bindings use
    (``passes/projection._eval_shape``). The template is UTF-8 text with two placeholder forms:

    * ``<<l9:NAME>>``: the value of ``NAME``, which must be a string, inserted verbatim;
    * ``<<l9:json:NAME>>``: the value of ``NAME`` as canonical JSON (sorted keys, no
      whitespace, non-ASCII kept), for any JSON value.

    ``NAME`` is ``[A-Za-z_][A-Za-z0-9_]*``. Any other text beginning ``<<l9:``, a placeholder
    naming no value, or a value no placeholder uses is a typed refusal. Text outside placeholders
    is copied byte-for-byte, so rendering is deterministic.

``opaque-asset`` (binding ``l9.binding/opaque-asset@1``)
    The output declares ``asset: {path, digest}``. The bytes are copied unchanged.

In both, the digest is ``sha256:<hex>`` of the file's exact bytes, the convention
``semantic_spec.digest`` uses. A missing file is ``UNRESOLVED_REFERENCE``, and different bytes
are ``REVISION_MISMATCH``. Both are re-checked when the bytes are rendered.
"""

from __future__ import annotations

import base64
import json
import math
import re
from pathlib import Path
from typing import Any

from ..engine.canonical import digest_bytes
from ..engine.errors import (
    InvalidRequest,
    RenderFailed,
    RevisionMismatch,
    UnresolvedReference,
)

TEMPLATED_TEXT_TARGET = "templated-text"
OPAQUE_ASSET_TARGET = "opaque-asset"
PINNED_TARGETS = frozenset({TEMPLATED_TEXT_TARGET, OPAQUE_ASSET_TARGET})

_OPEN = "<<l9:"
_PLACEHOLDER = re.compile(r"<<l9:(?:(json):)?([A-Za-z_][A-Za-z0-9_]*)>>")
_DIGEST = re.compile(r"^sha256:[0-9a-f]{64}\Z")


def _pin(output: dict[str, Any], role: str) -> dict[str, str]:
    pin = output.get(role)
    if (
        not isinstance(pin, dict)
        or not isinstance(pin.get("path"), str)
        or not pin["path"]
        or not isinstance(pin.get("digest"), str)
        or not _DIGEST.match(pin["digest"])
    ):
        raise InvalidRequest(
            f"output requires a pinned {role}: {{path, digest: sha256:<64 hex>}}",
            diagnostics={"output_id": output.get("id"), "role": role},
        )
    return {"path": pin["path"], "digest": pin["digest"]}


def read_pinned(pin: dict[str, str], *, role: str, output_id: Any) -> bytes:
    """Read a pinned input's exact bytes, failing closed on absence or any byte difference."""
    path = Path(pin["path"])
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise UnresolvedReference(
            f"pinned {role} unreadable: {pin['path']}",
            diagnostics={
                "output_id": output_id,
                "role": role,
                "path": pin["path"],
                "exception_type": type(exc).__name__,
            },
        ) from exc
    observed = digest_bytes(data)
    if observed != pin["digest"]:
        raise RevisionMismatch(
            f"pinned {role} digest mismatch: {pin['path']}",
            diagnostics={
                "output_id": output_id,
                "role": role,
                "path": pin["path"],
                "expected_digest": pin["digest"],
                "observed_digest": observed,
            },
        )
    return data


def placeholders(text: str) -> list[tuple[str, bool]]:
    """Return ``(name, as_json)`` per placeholder in order; refuse any malformed ``<<l9:``."""
    found: list[tuple[str, bool]] = []
    position = 0
    while True:
        start = text.find(_OPEN, position)
        if start < 0:
            return found
        match = _PLACEHOLDER.match(text, start)
        if match is None:
            raise InvalidRequest(
                "malformed template placeholder",
                diagnostics={"offset": start, "text": text[start : start + 40]},
            )
        found.append((match.group(2), match.group(1) == "json"))
        position = match.end()


def _unrepresentable(value: Any, path: str = "$") -> tuple[str, str] | None:
    """Return ``(path, reason)`` of the first value with no exact JSON/UTF-8 form, else None."""
    if isinstance(value, bool) or value is None or isinstance(value, int):
        return None
    if isinstance(value, float):
        return None if math.isfinite(value) else (path, "non-finite number")
    if isinstance(value, str):
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            return (path, "string is not encodable as UTF-8")
        return None
    if isinstance(value, list):
        for index, item in enumerate(value):
            found = _unrepresentable(item, f"{path}[{index}]")
            if found:
                return found
        return None
    if isinstance(value, dict):
        for key in value:
            if not isinstance(key, str):
                return (path, f"mapping key {key!r} is not a string")
            found = _unrepresentable(key, f"{path}.<key>") or _unrepresentable(
                value[key], f"{path}.{key}"
            )
            if found:
                return found
        return None
    return (path, f"type {type(value).__name__} has no JSON form")


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def fill(text: str, values: dict[str, Any]) -> str:
    """Fill every placeholder; refuse unknown names, unused values and non-string verbatim slots."""
    used = placeholders(text)
    names = {name for name, _ in used}
    unknown = sorted(names - set(values))
    unused = sorted(set(values) - names)
    if unknown or unused:
        raise InvalidRequest(
            "template placeholders and values differ",
            diagnostics={"unknown_placeholders": unknown, "unused_values": unused},
        )
    for name, as_json in used:
        if not as_json and not isinstance(values[name], str):
            raise InvalidRequest(
                f"verbatim placeholder {name} requires a string; use <<l9:json:{name}>>",
                diagnostics={"name": name, "type": type(values[name]).__name__},
            )
        # L9-UNKNOWN-001: a value with no exact JSON (or UTF-8) form is refused, never
        # rendered as approximate or non-JSON text.
        found = _unrepresentable(values[name])
        if found:
            raise InvalidRequest(
                f"placeholder {name} value is not representable: {found[1]}",
                diagnostics={
                    "name": name,
                    "placeholder": f"<<l9:json:{name}>>"
                    if as_json
                    else f"<<l9:{name}>>",
                    "path": found[0],
                    "reason": found[1],
                },
            )

    def substitute(match: re.Match[str]) -> str:
        value = values[match.group(2)]
        return _canonical_json(value) if match.group(1) == "json" else str(value)

    return _PLACEHOLDER.sub(substitute, text)


def lower_pinned_output(
    target: str,
    output: dict[str, Any],
    *,
    evaluate_values: Any,
) -> dict[str, Any]:
    """Build the TargetIR payload of a pinned-input output (JSON-serializable, digest-bearing)."""
    output_id = output.get("id")
    if target == TEMPLATED_TEXT_TARGET:
        pin = _pin(output, "template")
        raw = read_pinned(pin, role="template", output_id=output_id)
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise InvalidRequest(
                "template must be UTF-8 text",
                diagnostics={"output_id": output_id, "path": pin["path"]},
            ) from exc
        values = evaluate_values(output.get("values", {}))
        if not isinstance(values, dict):
            raise InvalidRequest(
                "templated-text values must evaluate to a mapping",
                diagnostics={"output_id": output_id},
            )
        fill(text, values)  # refuse at lowering, before any byte is planned
        return {
            "inputs": [{"role": "template", **pin}],
            "template_text": text,
            "values": values,
        }
    if target == OPAQUE_ASSET_TARGET:
        pin = _pin(output, "asset")
        raw = read_pinned(pin, role="asset", output_id=output_id)
        return {
            "inputs": [{"role": "asset", **pin}],
            "content_base64": base64.b64encode(raw).decode("ascii"),
        }
    raise InvalidRequest(f"not a pinned-input target: {target}")


def render_pinned_output(target: str, payload: dict[str, Any]) -> bytes:
    """Render a pinned-input TargetIR payload to exact bytes, re-checking every pinned digest."""
    if target == TEMPLATED_TEXT_TARGET:
        text = payload["template_text"]
        pin = payload["inputs"][0]
        if digest_bytes(text.encode("utf-8")) != pin["digest"]:
            raise RenderFailed(
                "template text no longer matches its pinned digest",
                diagnostics={"path": pin["path"], "expected_digest": pin["digest"]},
            )
        return fill(text, payload["values"]).encode("utf-8")
    if target == OPAQUE_ASSET_TARGET:
        data = base64.b64decode(payload["content_base64"], validate=True)
        pin = payload["inputs"][0]
        if digest_bytes(data) != pin["digest"]:
            raise RenderFailed(
                "asset bytes no longer match their pinned digest",
                diagnostics={"path": pin["path"], "expected_digest": pin["digest"]},
            )
        return data
    raise RenderFailed(f"not a pinned-input target: {target}")
