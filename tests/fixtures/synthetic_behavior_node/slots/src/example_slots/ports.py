"""The port interfaces the behavior contracts of ``example.slots`` call."""

from __future__ import annotations

from typing import Any, Protocol


class SlotStore(Protocol):
    async def read_receipt(self, *, tenant: str, operation_id: str) -> tuple: ...

    async def read_slot(self, *, tenant: str, slot_id: str) -> tuple: ...

    async def commit_revision(
        self,
        *,
        tenant: str,
        operation_id: str,
        request_digest: str,
        slot_id: str,
        expected_revision: int,
        writes: tuple[tuple[str, dict[str, Any]], ...],
    ) -> tuple: ...

    async def commit_refusal(
        self,
        *,
        tenant: str,
        operation_id: str,
        request_digest: str,
        writes: tuple[tuple[str, dict[str, Any]], ...],
    ) -> tuple: ...


class Clock(Protocol):
    def now(self) -> tuple: ...
