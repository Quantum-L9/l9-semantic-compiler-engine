from __future__ import annotations
from typing import Any
from ..engine.errors import TypeMismatch, DimensionMismatch


def type_and_dimension_check(spec: dict) -> dict:
    body = spec.get("body", {})
    if not isinstance(body, (dict, list, str, int, float, bool, type(None))):
        raise TypeMismatch("unsupported semantic body type")
    dimensions = spec.get("dimensions", {})
    if dimensions is not None and not isinstance(dimensions, dict):
        raise DimensionMismatch("dimensions must be mapping")
    return spec
