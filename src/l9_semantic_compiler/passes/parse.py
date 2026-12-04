from __future__ import annotations

from typing import Any

from ..engine.errors import InvalidSpec


def parse_semantic_spec(document: Any) -> dict:
    if not isinstance(document, dict):
        raise InvalidSpec("SemanticSpec must be a mapping")
    schema = document.get("schema")
    if not isinstance(schema, str):
        raise InvalidSpec("SemanticSpec requires schema")
    return dict(document)
