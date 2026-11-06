from __future__ import annotations
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class IRTransition:
    source: str
    target: str
    operations: tuple[str, ...]

    def permits(self, operation: str) -> bool:
        return operation in self.operations


DEFAULT_TRANSITIONS = (
    IRTransition(
        "l9.semantic-spec/v1", "l9.semantic-ir/v1", ("normalization", "derivation")
    ),
    IRTransition(
        "l9.semantic-ir/v1", "l9.target-ir/v1", ("binding_selection", "lowering")
    ),
    IRTransition("l9.target-ir/v1", "l9.artifact-plan/v1", ("planning",)),
)
