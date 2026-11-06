from __future__ import annotations
from dataclasses import dataclass
from typing import Any
from ..engine.canonical import digest
from ..engine.models import PassObservation


def observed(pass_id: str, state: str, before: Any, after: Any) -> PassObservation:
    return PassObservation(pass_id, state, digest(before), digest(after))
