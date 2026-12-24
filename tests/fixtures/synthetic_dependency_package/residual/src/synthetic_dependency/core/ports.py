"""Product-owned outbound port interface of the synthetic dependency."""

from __future__ import annotations

from typing import Protocol


class ClockPort(Protocol):
    def now(self) -> int: ...
