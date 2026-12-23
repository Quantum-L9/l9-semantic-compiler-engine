from __future__ import annotations

from datetime import date
from typing import Any

from ..engine.errors import InvalidSpec


def parse_semantic_spec(document: Any) -> dict:
    if not isinstance(document, dict):
        raise InvalidSpec("SemanticSpec must be a mapping")
    schema = document.get("schema")
    if not isinstance(schema, str):
        raise InvalidSpec("SemanticSpec requires schema")
    return dict(document)


def _yaml_only_value(value: Any, field: str) -> tuple[str, Any] | None:
    """The first value under *field* that YAML can state and canonical JSON cannot: a date or a set."""
    if isinstance(value, dict):
        members = [(f"{field}.{k}" if field else str(k), v) for k, v in value.items()]
    elif isinstance(value, (list, tuple)):
        members = [(f"{field}[{i}]", v) for i, v in enumerate(value)]
    else:
        return (field, value) if isinstance(value, (date, set)) else None
    for name, member in members:
        found = _yaml_only_value(member, name)
        if found is not None:
            return found
    return None


def require_canonical_values(document: Any) -> None:
    """Refuse a parsed document its canonical digest cannot state, naming the first such value.

    YAML turns an unquoted date into a date object and ``!!set`` into a set. Neither has a canonical
    JSON form, so the digest every pass record needs would raise a bare ``TypeError``.
    """
    found = _yaml_only_value(document, "")
    if found is None:
        return
    field, value = found
    raise InvalidSpec(
        f"{field}: a YAML {type(value).__name__} has no canonical JSON form; quote it or use a list",
        diagnostics={"field": field, "rule": "type"},
    )
