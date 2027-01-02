"""Witness only: State's own store, catalog and scope policy behind the ports of two behavior contracts.

Nothing is decided here that State does not decide already. Every rule of the two actions is in their contracts.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol
from uuid import uuid4

from .errors import ContractRefused, StateConflict, StateInfrastructureFailure
from .execution import ExecutionBudget
from .models import StateReceipt, StateRef, StateTransitionEvent
from .ports import (
    STATE_RECEIPT_SCHEMA_REF,
    PendingRevision,
    ScopeAuthorizationRequest,
    StoredOperation,
    StoredRevision,
)
from .timestamps import durable_now

Writes = tuple[tuple[str, dict[str, Any]], ...]
Answer = tuple[str, dict[str, Any]]
_INFRASTRUCTURE = {
    "STORAGE_UNAVAILABLE": "storage_unavailable",
    "DEADLINE_EXCEEDED": "deadline_exceeded",
    "OUTCOME_UNKNOWN": "outcome_unknown",
}


class StateRecords(Protocol):
    async def read_operation(
        self, *, tenant: str, scope_ref: str, operation_id: str, budget_ms: int
    ) -> Answer: ...

    async def read_revision(
        self,
        *,
        tenant: str,
        scope_ref: str,
        object_id: str,
        revision: int | None = None,
        budget_ms: int,
    ) -> Answer: ...

    async def commit_create(
        self,
        *,
        tenant: str,
        scope_ref: str,
        operation_id: str,
        request_digest: str,
        object_id: str,
        budget_ms: int,
        writes: Writes,
    ) -> Answer: ...

    async def commit_refusal(
        self,
        *,
        tenant: str,
        scope_ref: str,
        operation_id: str,
        request_digest: str,
        budget_ms: int,
        writes: Writes,
    ) -> Answer: ...


class ScopeDecisions(Protocol):
    async def decide(
        self, *, tenant: str, principal: str, scope_ref: str, action: str
    ) -> Answer: ...


class ContractAdmission(Protocol):
    async def judge(
        self,
        *,
        schema_ref: str,
        schema_digest: str,
        payload: dict[str, Any],
        retention_policy_ref: str,
        retention_policy_digest: str,
    ) -> Answer: ...


class Issuance(Protocol):
    def issue(self) -> Answer: ...


def _wire(instant: datetime) -> str:
    return instant.isoformat().replace("+00:00", "Z")


class StateRecordsAdapter:
    def __init__(self, store: Any) -> None:
        self._store = store

    async def read_operation(
        self, *, tenant: str, scope_ref: str, operation_id: str, budget_ms: int
    ) -> Answer:
        try:
            found = await self._store.get_operation(
                tenant, scope_ref, operation_id, budget=ExecutionBudget.start(budget_ms)
            )
        except StateInfrastructureFailure as exc:
            return _INFRASTRUCTURE[exc.code], {}
        if found is None:
            return "looked_up", {}
        return "looked_up", {
            "request_digest": found.request_digest,
            "receipt_schema_ref": found.receipt_schema_ref,
            "receipt": found.receipt.wire_dump(),
        }

    async def read_revision(
        self,
        *,
        tenant: str,
        scope_ref: str,
        object_id: str,
        revision: int | None = None,
        budget_ms: int,
    ) -> Answer:
        try:
            found = await self._store.get_revision(
                tenant,
                scope_ref,
                object_id,
                revision,
                budget=ExecutionBudget.start(budget_ms),
            )
        except StateInfrastructureFailure as exc:
            return _INFRASTRUCTURE[exc.code], {}
        if found is None:
            return "looked_up", {}
        fields = {
            "state_ref": found.state_ref.wire_dump(),
            "lifecycle": found.state_ref.lifecycle,
            "recorded_at": _wire(found.recorded_at),
        }
        if found.payload is not None:
            fields["payload"] = found.payload
        return "looked_up", fields

    async def _commit(self, call: Any, sent: str, *, ends: bool = True) -> Answer:
        """What State's store answered: our receipt, an earlier one, or the terminal one it kept instead."""
        try:
            kept = (await call).wire_dump()
        except StateInfrastructureFailure as exc:
            return _INFRASTRUCTURE[exc.code], {}
        except StateConflict as exc:
            if exc.code != "IDEMPOTENCY_COLLISION":
                raise
            return "identity_conflict", {}
        if kept["receipt_id"] != sent:
            return "identity_known", {"receipt": kept}
        if kept["status"] == "committed":
            return "committed", {}
        if not ends:
            return "committed", {}
        code = kept["reason_codes"][0]
        named = {
            "OBJECT_ALREADY_EXISTS": "object_exists",
            "OBJECT_ID_REUSE_FORBIDDEN": "object_ended",
        }
        return named.get(code, code.lower()), {}

    async def commit_create(
        self,
        *,
        tenant: str,
        scope_ref: str,
        operation_id: str,
        request_digest: str,
        object_id: str,
        budget_ms: int,
        writes: Writes,
    ) -> Answer:
        records = dict(writes)
        receipt = StateReceipt.model_validate(records["receipt"]["body"])
        row = records["revision"]
        state_ref = StateRef.model_validate(row["state_ref"])
        return await self._commit(
            self._store.create(
                revision=StoredRevision(
                    tenant,
                    state_ref,
                    dict(row["payload"]),
                    receipt.issued_at,
                    row["retention_policy_ref"],
                    row["retention_policy_digest"],
                ),
                operation=StoredOperation(
                    "state.create", request_digest, STATE_RECEIPT_SCHEMA_REF, receipt
                ),
                event=StateTransitionEvent.model_validate(
                    {**records["event"]["body"], "journal_seq": 1}
                ),
                budget=ExecutionBudget.start(budget_ms),
            ),
            receipt.receipt_id,
        )

    async def commit_refusal(
        self,
        *,
        tenant: str,
        scope_ref: str,
        operation_id: str,
        request_digest: str,
        budget_ms: int,
        writes: Writes,
    ) -> Answer:
        receipt = StateReceipt.model_validate(dict(writes)["receipt"]["body"])
        return await self._refuse(
            "state.create", tenant, scope_ref, request_digest, budget_ms, receipt
        )

    async def commit_transition_refusal(
        self,
        *,
        tenant: str,
        scope_ref: str,
        operation_id: str,
        request_digest: str,
        budget_ms: int,
        writes: Writes,
    ) -> Answer:
        receipt = StateReceipt.model_validate(dict(writes)["receipt"]["body"])
        return await self._refuse(
            "state.transition", tenant, scope_ref, request_digest, budget_ms, receipt
        )

    async def commit_transition(
        self,
        *,
        tenant: str,
        scope_ref: str,
        operation_id: str,
        request_digest: str,
        object_id: str,
        budget_ms: int,
        expected_revision: int,
        expected_state_digest: str,
        holder_ref: str,
        claim_id: str | None = None,
        fencing_token: int | None = None,
        writes: Writes,
    ) -> Answer:
        records = dict(writes)
        receipt = StateReceipt.model_validate(records["receipt"]["body"])
        state_ref = StateRef.model_validate(records["revision"]["state_ref"])
        return await self._commit(
            self._store.transition(
                revision=PendingRevision(
                    tenant,
                    state_ref,
                    dict(records["revision"]["payload"]),
                    receipt.issued_at,
                ),
                expected_revision=expected_revision,
                expected_state_digest=expected_state_digest,
                expected_schema_ref=state_ref.schema_ref,
                expected_schema_digest=state_ref.schema_digest,
                claim_id=claim_id,
                fencing_token=fencing_token,
                holder_ref=holder_ref,
                operation=StoredOperation(
                    "state.transition",
                    request_digest,
                    STATE_RECEIPT_SCHEMA_REF,
                    receipt,
                ),
                event=StateTransitionEvent.model_validate(
                    {**records["event"]["body"], "journal_seq": 1}
                ),
                budget=ExecutionBudget.start(budget_ms),
            ),
            receipt.receipt_id,
        )

    async def _refuse(
        self,
        action: str,
        tenant: str,
        scope_ref: str,
        request_digest: str,
        budget_ms: int,
        receipt: StateReceipt,
    ) -> Answer:
        return await self._commit(
            self._store.record_operation(
                tenant_org_id=tenant,
                scope_ref=scope_ref,
                operation=StoredOperation(
                    action, request_digest, STATE_RECEIPT_SCHEMA_REF, receipt
                ),
                budget=ExecutionBudget.start(budget_ms),
            ),
            receipt.receipt_id,
            ends=False,
        )


class ScopeDecisionsAdapter:
    """The base decision is tenant membership, as in State; a configured policy may only tighten it."""

    def __init__(self, policy: Any = None) -> None:
        self._policy = policy

    async def decide(
        self, *, tenant: str, principal: str, scope_ref: str, action: str
    ) -> Answer:
        base = f"l9.state.authorization/tenant-base@1:{tenant}:{principal}"
        if self._policy is None:
            return "decided", {"allowed": True, "authorization_ref": base}
        try:
            # on_behalf_of and originator are not in the admitted context of a contract (R21).
            decision = await self._policy.authorize(
                ScopeAuthorizationRequest(
                    tenant_org_id=tenant,
                    principal_ref=principal,
                    scope_ref=scope_ref,
                    action=action,
                    base_authorization_ref=base,
                )
            )
        except StateInfrastructureFailure as exc:
            return _INFRASTRUCTURE[exc.code], {}
        allowed = decision.allowed and bool(decision.authorization_ref.strip())
        return "decided", {
            "allowed": allowed,
            "authorization_ref": decision.authorization_ref,
        }


class ContractAdmissionAdapter:
    def __init__(self, catalog: Any) -> None:
        self._catalog = catalog

    async def judge(
        self,
        *,
        schema_ref: str,
        schema_digest: str,
        payload: dict[str, Any],
        retention_policy_ref: str,
        retention_policy_digest: str,
    ) -> Answer:
        try:
            await self._catalog.validate_state_payload(
                schema_ref, schema_digest, payload
            )
            await self._catalog.assert_retention_contract(
                retention_policy_ref, retention_policy_digest
            )
        except ContractRefused as exc:
            return "judged", {"verdict": exc.code}
        return "judged", {"verdict": "ADMITTED"}

    async def judge_payload(
        self, *, schema_ref: str, schema_digest: str, payload: dict[str, Any]
    ) -> Answer:
        try:
            await self._catalog.validate_state_payload(
                schema_ref, schema_digest, payload
            )
        except ContractRefused as exc:
            return "judged", {"verdict": exc.code}
        return "judged", {"verdict": "ADMITTED"}


class IssuanceAdapter:
    def issue(self) -> Answer:
        return "issued", {
            "receipt_id": f"receipt.{uuid4().hex}",
            "event_id": f"event.{uuid4().hex}",
            "instant": _wire(durable_now()),
        }
