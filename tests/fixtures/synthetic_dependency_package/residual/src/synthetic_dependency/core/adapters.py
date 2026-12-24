"""Product-owned adapter of the synthetic dependency's outbound port."""

from __future__ import annotations


class FixedClock:
    def __init__(self, instant: int) -> None:
        self._instant = instant

    def now(self) -> int:
        return self._instant
