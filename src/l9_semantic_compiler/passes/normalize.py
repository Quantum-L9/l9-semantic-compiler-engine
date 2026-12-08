from __future__ import annotations

from ..engine.canonical import normalize


def canonical_normalize(spec: dict) -> dict:
    return normalize(spec)
