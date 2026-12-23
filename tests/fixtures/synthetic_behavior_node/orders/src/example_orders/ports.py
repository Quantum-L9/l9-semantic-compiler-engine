"""The port interfaces the behavior contracts of ``example.orders`` call."""

from __future__ import annotations

from typing import Any, Protocol

Writes = tuple[tuple[str, dict[str, Any]], ...]


class OrderStore(Protocol):
    async def read_account(self, *, tenant: str, account_id: str) -> tuple: ...

    async def read_intent(self, *, tenant: str, order_id: str) -> tuple: ...

    async def commit_intent(
        self,
        *,
        tenant: str,
        order_id: str,
        account_id: str,
        expected_used: int,
        expected_generation: int,
        writes: Writes,
    ) -> tuple: ...

    async def commit_settlement(
        self,
        *,
        tenant: str,
        event_id: str,
        order_id: str,
        expected_revision: int,
        writes: Writes,
    ) -> tuple: ...


class OrderAuthority(Protocol):
    async def is_current(
        self, *, tenant: str, principal: str, order_id: str
    ) -> tuple: ...


class CallerVerifier(Protocol):
    async def verify(self, *, tenant: str, principal: str, proof: str) -> tuple: ...


class Fulfiller(Protocol):
    async def perform(
        self, *, call_identity: str, units: int, budget_ms: int | None = None
    ) -> tuple: ...

    async def look_up(self, *, call_identity: str) -> tuple: ...
