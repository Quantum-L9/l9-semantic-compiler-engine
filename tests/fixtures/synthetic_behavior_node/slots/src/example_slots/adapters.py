"""In-memory adapters. Each commit decides its identity and its condition inside the one call."""

from __future__ import annotations

from typing import Any


class MemorySlotStore:
    def __init__(self) -> None:
        self.slots: dict[tuple[str, str], dict[str, Any]] = {}
        self.receipts: dict[tuple[str, str], dict[str, Any]] = {}
        self.events: list[dict[str, Any]] = []

    async def read_receipt(self, *, tenant: str, operation_id: str) -> tuple:
        receipt = self.receipts.get((tenant, operation_id))
        if receipt is None:
            return ("looked_up", {})
        return (
            "looked_up",
            {"request_digest": receipt["request_digest"], "receipt": receipt["body"]},
        )

    async def read_slot(self, *, tenant: str, slot_id: str) -> tuple:
        slot = self.slots.get((tenant, slot_id))
        if slot is None:
            return ("looked_up", {})
        return ("looked_up", {"revision": slot["revision"], "state": slot["state"]})

    def _known(self, tenant: str, operation_id: str, request_digest: str) -> Any:
        receipt = self.receipts.get((tenant, operation_id))
        if receipt is None:
            return None
        if receipt["request_digest"] != request_digest:
            return ("identity_conflict", {})
        return ("identity_known", {"receipt": receipt["body"]})

    async def commit_revision(
        self,
        *,
        tenant: str,
        operation_id: str,
        request_digest: str,
        slot_id: str,
        expected_revision: int,
        writes: tuple[tuple[str, dict[str, Any]], ...],
    ) -> tuple:
        known = self._known(tenant, operation_id, request_digest)
        if known is not None:
            return known
        slot = self.slots.get((tenant, slot_id))
        if slot is None or slot["revision"] != expected_revision:
            return ("revision_moved", {})
        records = dict(writes)
        slot.update(records["slot"])
        self.events.append(records["event"]["body"])
        self.receipts[(tenant, operation_id)] = records["receipt"]
        return ("committed", {})

    async def commit_refusal(
        self,
        *,
        tenant: str,
        operation_id: str,
        request_digest: str,
        writes: tuple[tuple[str, dict[str, Any]], ...],
    ) -> tuple:
        known = self._known(tenant, operation_id, request_digest)
        if known is not None:
            return known
        self.receipts[(tenant, operation_id)] = dict(writes)["receipt"]
        return ("committed", {})


class FixedClock:
    def __init__(self, instant: str = "2026-01-01T00:00:00Z") -> None:
        self.instant = instant

    def now(self) -> tuple:
        return ("read_time", {"instant": self.instant})
