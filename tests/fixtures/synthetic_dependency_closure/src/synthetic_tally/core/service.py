"""Product-owned implementation of the synthetic tally surface."""

from __future__ import annotations

from typing import Any


class TallyService:
    """Sums whole numbers on top of an optional earlier total."""

    def evaluate(self, entries: list[Any], prior: int) -> int:
        return prior + sum(entries)
