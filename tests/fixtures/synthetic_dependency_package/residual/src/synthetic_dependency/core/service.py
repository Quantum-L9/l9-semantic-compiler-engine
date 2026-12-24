"""Product-owned inbound port implementation of the synthetic dependency."""

from __future__ import annotations

from synthetic_dependency.core.ports import ClockPort


class SyntheticService:
    def __init__(self, clock: ClockPort) -> None:
        self._clock = clock

    def evaluate(self, value: int) -> dict[str, int]:
        return {"value": value, "at": self._clock.now()}
