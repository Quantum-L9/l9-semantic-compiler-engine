"""In-memory adapters. Each commit decides its identity and its conditions inside the one call."""

from __future__ import annotations

from typing import Any

Writes = tuple[tuple[str, dict[str, Any]], ...]


class MemoryOrderStore:
    def __init__(self) -> None:
        self.accounts: dict[tuple[str, str], dict[str, Any]] = {}
        self.intents: dict[tuple[str, str], dict[str, Any]] = {}
        self.settlements: dict[tuple[str, str], dict[str, Any]] = {}

    async def read_account(self, *, tenant: str, account_id: str) -> tuple:
        account = self.accounts.get((tenant, account_id))
        return ("missing", {}) if account is None else ("found", dict(account))

    async def read_intent(self, *, tenant: str, order_id: str) -> tuple:
        intent = self.intents.get((tenant, order_id))
        return ("missing", {}) if intent is None else ("found", dict(intent))

    async def commit_intent(
        self,
        *,
        tenant: str,
        order_id: str,
        account_id: str,
        expected_used: int,
        expected_generation: int,
        writes: Writes,
    ) -> tuple:
        known = self.intents.get((tenant, order_id))
        if known is not None:
            return ("order_known", {"state": known["state"], "units": known["units"]})
        account = self.accounts.get((tenant, account_id))
        if account is None or (account["used"], account["generation"]) != (
            expected_used,
            expected_generation,
        ):
            return ("account_moved", {})
        records = dict(writes)
        account.update(records["account"])
        self.intents[(tenant, order_id)] = {**records["intent"], "revision": 0}
        return ("committed", {})

    async def commit_settlement(
        self,
        *,
        tenant: str,
        event_id: str,
        order_id: str,
        expected_revision: int,
        writes: Writes,
    ) -> tuple:
        known = self.settlements.get((tenant, event_id))
        if known is not None:
            return ("event_known", {"settlement": known})
        intent = self.intents.get((tenant, order_id))
        if intent is None or intent["revision"] != expected_revision:
            return ("intent_moved", {})
        records = dict(writes)
        intent.update(records["intent"])
        self.settlements[(tenant, event_id)] = records["settlement"]
        return ("committed", {})


class StaticAuthority:
    def __init__(self, current: bool = True) -> None:
        self.current = current

    async def is_current(self, *, tenant: str, principal: str, order_id: str) -> tuple:
        return ("decided", {"current": self.current})


class SharedProofVerifier:
    def __init__(self, proof: str = "proof") -> None:
        self.proof = proof

    async def verify(self, *, tenant: str, principal: str, proof: str) -> tuple:
        return ("judged", {"authentic": proof == self.proof})


class MemoryFulfiller:
    def __init__(self) -> None:
        self.performed: dict[str, str] = {}

    async def perform(
        self, *, call_identity: str, units: int, budget_ms: int | None = None
    ) -> tuple:
        if call_identity in self.performed:
            return ("identity_known", {"reference": self.performed[call_identity]})
        self.performed[call_identity] = f"ref-{len(self.performed) + 1}"
        return ("performed", {"reference": self.performed[call_identity]})

    async def look_up(self, *, call_identity: str) -> tuple:
        reference = self.performed.get(call_identity)
        if reference is None:
            return ("answered", {})
        fields = {"call_identity": call_identity, "verdict": "fulfilled"}
        return ("answered", {**fields, "reference": reference})
