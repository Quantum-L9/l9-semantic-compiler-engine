"""Witness only: State's own store, catalog and scope policy behind the ports of its behavior contracts.

Nothing is decided here that State does not decide already. Every rule of the actions is in their contracts; the store checks the conditions of a commit again.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Protocol
from uuid import uuid4

from .adapters.memory import InProcessStateStore
from .adapters.mongodb_contract import state_key
from .cursor import CursorClaims, CursorCodec, CursorError, filter_digest
from .errors import ContractRefused, StateConflict, StateInfrastructureFailure
from .execution import ExecutionBudget
from .models import (
    StateAckReceipt,
    StateClaimReceipt,
    StateReceipt,
    StateRef,
    StateTransitionEvent,
)
from .ports import (
    ACK_RECEIPT_SCHEMA_REF,
    CLAIM_RECEIPT_SCHEMA_REF,
    STATE_RECEIPT_SCHEMA_REF,
    PendingRevision,
    ScopeAuthorizationRequest,
    StoredOperation,
    StoredRevision,
)
from .receipt_commits import FENCE_MOVED, Commit
from .timestamps import durable_now, to_store_precision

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
            if str(exc).endswith(FENCE_MOVED):
                return "fence_moved", {}
            return _INFRASTRUCTURE[exc.code], {}
        except StateConflict as exc:
            if exc.code == "ACK_REGRESSION":
                return "ack_regression", {}
            if exc.code != "IDEMPOTENCY_COLLISION":
                raise
            return "identity_conflict", {}
        if kept["receipt_id"] != sent:
            return "identity_known", {"receipt": kept}
        if kept["status"] not in ("refused", "conflict"):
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

    async def commit_tombstone(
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
                    "state.tombstone", request_digest, STATE_RECEIPT_SCHEMA_REF, receipt
                ),
                event=StateTransitionEvent.model_validate(
                    {**records["event"]["body"], "journal_seq": 1}
                ),
                budget=ExecutionBudget.start(budget_ms),
            ),
            receipt.receipt_id,
        )

    async def commit_restore(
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
        row = records["revision"]
        commit = self._taking(
            "state.restore",
            tenant,
            scope_ref,
            object_id,
            request_digest,
            receipt,
            budget_ms,
        )
        return await self._commit(
            commit.run(
                "restore",
                revision=StoredRevision(
                    tenant,
                    StateRef.model_validate(row["state_ref"]),
                    dict(row["payload"]),
                    receipt.issued_at,
                    "",
                    "",
                ),
                event=StateTransitionEvent.model_validate(
                    {**records["event"]["body"], "journal_seq": 1}
                ),
                expected_revision=expected_revision,
                expected_state_digest=expected_state_digest,
                claim_id=claim_id,
                fencing_token=fencing_token,
                holder_ref=holder_ref,
            ),
            receipt.receipt_id,
        )

    def _taking(
        self,
        action: str,
        tenant: str,
        scope_ref: str,
        object_id: str,
        request_digest: str,
        receipt: StateReceipt | StateClaimReceipt,
        budget_ms: int,
    ) -> Commit:
        family = (
            STATE_RECEIPT_SCHEMA_REF
            if isinstance(receipt, StateReceipt)
            else CLAIM_RECEIPT_SCHEMA_REF
        )
        operation = StoredOperation(action, request_digest, family, receipt)
        budget = ExecutionBudget.start(budget_ms)
        return Commit(self._store, tenant, scope_ref, object_id, operation, budget)

    async def commit_claim(
        self,
        *,
        tenant: str,
        scope_ref: str,
        operation_id: str,
        request_digest: str,
        object_id: str,
        budget_ms: int,
        expected_revision: int,
        highest_fence: int,
        writes: Writes,
    ) -> Answer:
        records = dict(writes)
        receipt = StateClaimReceipt.model_validate(records["receipt"]["body"])
        commit = self._taking(
            "state.claim",
            tenant,
            scope_ref,
            object_id,
            request_digest,
            receipt,
            budget_ms,
        )
        return await self._commit(
            commit.run(
                "claim",
                expected_revision=expected_revision,
                highest_fence=highest_fence,
                claim={**records["claim"], "expires_at": receipt.expires_at},
                at=receipt.issued_at,
            ),
            receipt.receipt_id,
        )

    async def commit_renew(
        self,
        *,
        tenant: str,
        scope_ref: str,
        operation_id: str,
        request_digest: str,
        object_id: str,
        budget_ms: int,
        claim_id: str,
        fencing_token: int,
        holder_ref: str,
        writes: Writes,
    ) -> Answer:
        receipt = StateClaimReceipt.model_validate(dict(writes)["receipt"]["body"])
        commit = self._taking(
            "state.renew",
            tenant,
            scope_ref,
            object_id,
            request_digest,
            receipt,
            budget_ms,
        )
        return await self._commit(
            commit.run(
                "held",
                held={
                    "claim_id": claim_id,
                    "fencing_token": fencing_token,
                    "holder_ref": holder_ref,
                },
                update={"expires_at": receipt.expires_at, "released_at": None},
            ),
            receipt.receipt_id,
        )

    async def commit_release(
        self,
        *,
        tenant: str,
        scope_ref: str,
        operation_id: str,
        request_digest: str,
        object_id: str,
        budget_ms: int,
        claim_id: str,
        fencing_token: int,
        holder_ref: str,
        writes: Writes,
    ) -> Answer:
        receipt = StateClaimReceipt.model_validate(dict(writes)["receipt"]["body"])
        commit = self._taking(
            "state.release",
            tenant,
            scope_ref,
            object_id,
            request_digest,
            receipt,
            budget_ms,
        )
        return await self._commit(
            commit.run(
                "held",
                held={
                    "claim_id": claim_id,
                    "fencing_token": fencing_token,
                    "holder_ref": holder_ref,
                },
                update={"active": False, "released_at": receipt.released_at},
            ),
            receipt.receipt_id,
        )

    async def commit_ack(
        self,
        *,
        tenant: str,
        scope_ref: str,
        operation_id: str,
        request_digest: str,
        consumer_ref: str,
        cursor_seq: int,
        budget_ms: int,
        writes: Writes,
    ) -> Answer:
        records = dict(writes)
        receipt = StateAckReceipt.model_validate(records["receipt"]["body"])
        return await self._commit(
            self._store.acknowledge(
                tenant_org_id=tenant,
                scope_ref=scope_ref,
                consumer_ref=consumer_ref,
                cursor_seq=cursor_seq,
                committed_cursor=records["checkpoint"]["cursor"],
                operation=StoredOperation(
                    "state.ack", request_digest, ACK_RECEIPT_SCHEMA_REF, receipt
                ),
                budget=ExecutionBudget.start(budget_ms),
            ),
            receipt.receipt_id,
        )

    async def commit_tombstone_refusal(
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
            "state.tombstone", tenant, scope_ref, request_digest, budget_ms, receipt
        )

    async def commit_restore_refusal(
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
            "state.restore", tenant, scope_ref, request_digest, budget_ms, receipt
        )

    async def commit_claim_refusal(
        self,
        *,
        tenant: str,
        scope_ref: str,
        operation_id: str,
        request_digest: str,
        budget_ms: int,
        writes: Writes,
    ) -> Answer:
        receipt = StateClaimReceipt.model_validate(dict(writes)["receipt"]["body"])
        return await self._refuse(
            "state.claim", tenant, scope_ref, request_digest, budget_ms, receipt
        )

    async def _look(
        self, method: str, budget_ms: int, *args: Any, **kwargs: Any
    ) -> Any:
        return await getattr(self._store, method)(
            *args, budget=ExecutionBudget.start(budget_ms), **kwargs
        )

    async def read_current(
        self, *, tenant: str, scope_ref: str, object_id: str, budget_ms: int
    ) -> Answer:
        return await self.read_retained(
            tenant=tenant, scope_ref=scope_ref, object_id=object_id, budget_ms=budget_ms
        )

    async def read_retained(
        self,
        *,
        tenant: str,
        scope_ref: str,
        object_id: str,
        budget_ms: int,
        revision: int | None = None,
    ) -> Answer:
        named = revision is not None
        try:
            found = await self._look(
                "get_revision", budget_ms, tenant, scope_ref, object_id, revision
            )
        except StateInfrastructureFailure as exc:
            return _INFRASTRUCTURE[exc.code], {}
        if found is None:
            return "looked_up", {}
        ref = found.state_ref
        fields = {"schema_ref": ref.schema_ref, "schema_digest": ref.schema_digest}
        if not named:
            fields |= {"revision": ref.revision, "lifecycle": ref.lifecycle}
            fields["state_digest"] = ref.state_digest
        if found.payload is not None:
            fields["payload"] = found.payload
        return "looked_up", fields

    async def read_fence(
        self, *, tenant: str, scope_ref: str, object_id: str, budget_ms: int
    ) -> Answer:
        inner = getattr(self._store, "inner", self._store)
        try:
            found = await self._look(
                "get_revision", budget_ms, tenant, scope_ref, object_id, None
            )
            if found is None:
                return "looked_up", {}
            if isinstance(inner, InProcessStateStore):
                claim = await inner.get_claim(tenant, scope_ref, object_id)
                fence = None if claim is None else claim.highest_fence
            else:
                row = await inner._majority_collection(inner._claims).find_one(
                    state_key(tenant, scope_ref, object_id)
                )
                fence = None if row is None else int(row["highest_fence"])
        except StateInfrastructureFailure as exc:
            return _INFRASTRUCTURE[exc.code], {}
        fields = {
            "revision": found.state_ref.revision,
            "lifecycle": found.state_ref.lifecycle,
        }
        return "looked_up", fields | ({} if fence is None else {"highest_fence": fence})

    async def read_journal_position(
        self, *, tenant: str, scope_ref: str, budget_ms: int
    ) -> Answer:
        try:
            seq = await self._look("current_journal_seq", budget_ms, tenant, scope_ref)
        except StateInfrastructureFailure as exc:
            return _INFRASTRUCTURE[exc.code], {}
        return "looked_up", {"high_water_seq": seq}

    async def read_checkpoint(
        self, *, tenant: str, scope_ref: str, consumer_ref: str, budget_ms: int
    ) -> Answer:
        try:
            seq = await self._look(
                "get_consumer_cursor", budget_ms, tenant, scope_ref, consumer_ref
            )
        except StateInfrastructureFailure as exc:
            return _INFRASTRUCTURE[exc.code], {}
        return "looked_up", {} if seq is None else {"journal_seq": seq}

    async def read_states(
        self,
        *,
        tenant: str,
        scope_ref: str,
        schema_refs: list[str],
        lifecycle: str,
        after_object_id: str | None = None,
        limit: int,
        budget_ms: int,
    ) -> Answer:
        try:
            states, more = await self._look(
                "list_state_refs",
                budget_ms,
                tenant,
                scope_ref,
                schema_refs=tuple(schema_refs),
                lifecycle=lifecycle,
                after_object_id=after_object_id,
                limit=limit,
            )
        except StateInfrastructureFailure as exc:
            return _INFRASTRUCTURE[exc.code], {}
        fields = {"states": [x.wire_dump() for x in states], "has_more": more}
        return "looked_up", fields | (
            {"last_object_id": states[-1].object_id} if states else {}
        )

    async def read_events(
        self, *, tenant: str, scope_ref: str, after_seq: int, limit: int, budget_ms: int
    ) -> Answer:
        try:
            page = await self._look(
                "read_events",
                budget_ms,
                tenant,
                scope_ref,
                after_seq=after_seq,
                limit=limit,
            )
        except StateInfrastructureFailure as exc:
            return _INFRASTRUCTURE[exc.code], {}
        fields = {
            "events": [x.wire_dump() for x in page.events],
            "high_water_seq": page.high_water_seq,
            "retained_from_seq": page.retained_from_seq,
        }
        return "looked_up", fields | (
            {"last_seq": page.events[-1].journal_seq} if page.events else {}
        )

    async def read_history(
        self,
        *,
        tenant: str,
        scope_ref: str,
        object_id: str,
        after_revision: int,
        limit: int,
        budget_ms: int,
    ) -> Answer:
        try:
            page = await self._look(
                "read_history",
                budget_ms,
                tenant,
                scope_ref,
                object_id,
                after_revision=after_revision,
                limit=limit,
            )
        except StateInfrastructureFailure as exc:
            return _INFRASTRUCTURE[exc.code], {}
        if page is None:
            return "looked_up", {}
        fields = {
            "events": [x.wire_dump() for x in page.events],
            "oldest_available_revision": page.oldest_available_revision,
            "latest_revision": page.latest_revision,
        }
        return "looked_up", fields | (
            {"last_revision": page.events[-1].state_ref.revision} if page.events else {}
        )

    async def _refuse(
        self,
        action: str,
        tenant: str,
        scope_ref: str,
        request_digest: str,
        budget_ms: int,
        receipt: StateReceipt | StateClaimReceipt,
    ) -> Answer:
        return await self._commit(
            self._store.record_operation(
                tenant_org_id=tenant,
                scope_ref=scope_ref,
                operation=StoredOperation(
                    action,
                    request_digest,
                    STATE_RECEIPT_SCHEMA_REF
                    if isinstance(receipt, StateReceipt)
                    else CLAIM_RECEIPT_SCHEMA_REF,
                    receipt,
                ),
                budget=ExecutionBudget.start(budget_ms),
            ),
            receipt.receipt_id,
            ends=False,
        )


class ScopeDecisionsAdapter:
    """The base decision of l9-state: tenant membership, and a caller reads only as itself.

    A configured policy may delegate a consumer and otherwise only tighten it.
    """

    def __init__(self, policy: Any = None) -> None:
        self._policy = policy

    async def decide(
        self, *, tenant: str, principal: str, scope_ref: str, action: str
    ) -> Answer:
        return await self._decide(tenant, principal, scope_ref, action, None)

    async def decide_for_consumer(
        self,
        *,
        tenant: str,
        principal: str,
        scope_ref: str,
        action: str,
        consumer_ref: str,
    ) -> Answer:
        return await self._decide(tenant, principal, scope_ref, action, consumer_ref)

    async def _decide(
        self,
        tenant: str,
        principal: str,
        scope_ref: str,
        action: str,
        consumer_ref: str | None,
    ) -> Answer:
        base = f"l9.state.authorization/tenant-base@1:{tenant}:{principal}"
        if self._policy is None:
            own = consumer_ref is None or consumer_ref == principal
            return "decided", {"allowed": own, "authorization_ref": base}
        try:
            # on_behalf_of and originator are not in the admitted context of a contract (R21).
            decision = await self._policy.authorize(
                ScopeAuthorizationRequest(
                    tenant_org_id=tenant,
                    principal_ref=principal,
                    scope_ref=scope_ref,
                    action=action,
                    base_authorization_ref=base,
                    consumer_ref=consumer_ref,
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
    """Identifiers and the time. For a claim the time is the store's, as in l9-state: the caller has none."""

    def __init__(self, store: Any = None) -> None:
        self._store = store

    def issue(self) -> Answer:
        return "issued", {
            "receipt_id": f"receipt.{uuid4().hex}",
            "event_id": f"event.{uuid4().hex}",
            "instant": _wire(durable_now()),
        }

    async def _now(self) -> datetime:
        inner = getattr(self._store, "inner", self._store)
        if isinstance(inner, InProcessStateStore):
            return inner._now()
        said = await inner._client.admin.command("hello")
        return to_store_precision(said["localTime"])

    async def issue_at_store(self) -> Answer:
        now = await self._now()
        return "issued", self.issue()[1] | {
            "claim_id": f"claim.{uuid4().hex}",
            "instant": _wire(now),
        }

    async def issue_until(self, *, ttl_seconds: int) -> Answer:
        now = await self._now()
        return "issued", self.issue()[1] | {
            "claim_id": f"claim.{uuid4().hex}",
            "instant": _wire(now),
            "expires_at": _wire(now + timedelta(seconds=ttl_seconds)),
        }


class Cursors(Protocol):
    def open_events_cursor(
        self, *, tenant: str, scope_ref: str, cursor: str, consumer_ref: str
    ) -> Answer: ...


class CursorsAdapter:
    """The cursor codec of l9-state. It says whom a cursor was given to and where it stands, and decides nothing else."""

    def __init__(self, codec: CursorCodec) -> None:
        self._codec = codec

    def _open(
        self,
        purpose: Any,
        tenant: str,
        scope_ref: str,
        cursor: str | None,
        consumer_ref: str | None = None,
    ) -> tuple[str, CursorClaims | None]:
        if cursor is None:
            return "VALID", None
        try:
            claims = self._codec.decode(cursor, purpose=purpose)
        except CursorError as exc:
            return exc.code, None
        if claims.scope_binding != self._codec.scope_binding(tenant, scope_ref):
            return "CURSOR_SCOPE_MISMATCH", None
        if (
            consumer_ref is not None
            and claims.consumer_binding != self._codec.consumer_binding(consumer_ref)
        ):
            return "CURSOR_CONSUMER_MISMATCH", None
        return "VALID", claims

    def open_events_cursor(
        self, *, tenant: str, scope_ref: str, cursor: str, consumer_ref: str
    ) -> Answer:
        return self.open_events_position(
            tenant=tenant, scope_ref=scope_ref, cursor=cursor, consumer_ref=consumer_ref
        )

    def open_events_position(
        self,
        *,
        tenant: str,
        scope_ref: str,
        cursor: str | None = None,
        consumer_ref: str,
    ) -> Answer:
        verdict, claims = self._open("events", tenant, scope_ref, cursor, consumer_ref)
        return "opened", {
            "verdict": verdict,
            **({"position": claims.position} if claims else {}),
        }

    def open_history_cursor(
        self, *, tenant: str, scope_ref: str, cursor: str | None = None, object_id: str
    ) -> Answer:
        verdict, claims = self._open("history", tenant, scope_ref, cursor)
        if claims is not None and claims.object_binding != self._codec.object_binding(
            object_id
        ):
            verdict, claims = "CURSOR_INVALID", None
        return "opened", {
            "verdict": verdict,
            **({"position": claims.position} if claims else {}),
        }

    def open_list_cursor(
        self,
        *,
        tenant: str,
        scope_ref: str,
        cursor: str | None = None,
        consumer_ref: str,
        schema_refs: list[str],
        lifecycle: str,
    ) -> Answer:
        verdict, claims = self._open("list", tenant, scope_ref, cursor, consumer_ref)
        wanted = filter_digest(schema_refs=tuple(schema_refs), lifecycle=lifecycle)
        if claims is not None and (
            claims.filter_digest != wanted or claims.resume_seq is None
        ):
            verdict, claims = "CURSOR_INVALID", None
        fields: dict[str, Any] = {"verdict": verdict}
        if claims is not None:
            fields["resume_seq"] = claims.resume_seq
            if claims.last_object_id is not None:
                fields["after_object_id"] = claims.last_object_id
        return "opened", fields

    def _seal(
        self, purpose: Any, tenant: str, scope_ref: str, position: int, **more: Any
    ) -> Answer:
        scope = self._codec.scope_binding(tenant, scope_ref)
        return "sealed", {
            "cursor": self._codec.issue(CursorClaims(purpose, scope, position, **more))
        }

    def seal_events_cursor(
        self, *, tenant: str, scope_ref: str, consumer_ref: str, position: int
    ) -> Answer:
        bound = self._codec.consumer_binding(consumer_ref)
        return self._seal("events", tenant, scope_ref, position, consumer_binding=bound)

    def seal_history_cursor(
        self, *, tenant: str, scope_ref: str, object_id: str, position: int
    ) -> Answer:
        bound = self._codec.object_binding(object_id)
        return self._seal("history", tenant, scope_ref, position, object_binding=bound)

    def seal_list_cursor(
        self,
        *,
        tenant: str,
        scope_ref: str,
        consumer_ref: str,
        schema_refs: list[str],
        lifecycle: str,
        resume_seq: int,
        last_object_id: str,
    ) -> Answer:
        return self._seal(
            "list",
            tenant,
            scope_ref,
            0,
            consumer_binding=self._codec.consumer_binding(consumer_ref),
            filter_digest=filter_digest(
                schema_refs=tuple(schema_refs), lifecycle=lifecycle
            ),
            resume_seq=resume_seq,
            last_object_id=last_object_id,
        )
