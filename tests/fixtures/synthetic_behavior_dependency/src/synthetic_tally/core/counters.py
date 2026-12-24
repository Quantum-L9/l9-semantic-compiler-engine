"""The outbound port of ``bump_counter`` and one implementation a consumer may use."""

from __future__ import annotations

from typing import Any, Protocol


class CounterStore(Protocol):
    async def read_counter(self, *, counter: str) -> tuple[str, dict[str, Any]]: ...

    async def commit_bump(
        self,
        *,
        counter: str,
        operation_id: str,
        expected_value: int,
        writes: tuple[tuple[str, dict[str, Any]], ...],
        note: str | None = None,
    ) -> tuple[str, dict[str, Any]]: ...


class MemoryCounterStore:
    """Counters in a dict. The commit decides the condition and the identity together."""

    def __init__(self, counters: dict[str, int]) -> None:
        self.counters = counters
        self.receipts: dict[str, int] = {}
        self.notes: list[str | None] = []

    async def read_counter(self, *, counter: str) -> tuple[str, dict[str, Any]]:
        if counter not in self.counters:
            return "missing", {}
        return "found", {"value": self.counters[counter]}

    async def commit_bump(
        self,
        *,
        counter: str,
        operation_id: str,
        expected_value: int,
        writes: tuple[tuple[str, dict[str, Any]], ...],
        note: str | None = None,
    ) -> tuple[str, dict[str, Any]]:
        if operation_id in self.receipts:
            return "known", {"value": self.receipts[operation_id]}
        if self.counters[counter] != expected_value:
            return "moved", {}
        records = dict(writes)
        self.counters[counter] = records["counter"]["value"]
        self.receipts[operation_id] = records["receipt"]["value"]
        self.notes.append(note)
        return "committed", {}
