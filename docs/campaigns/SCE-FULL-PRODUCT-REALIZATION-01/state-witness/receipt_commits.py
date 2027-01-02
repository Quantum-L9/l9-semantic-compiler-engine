"""Witness only: the commits of l9-state that make their receipt themselves, as commits that take it.

``state.transition`` already takes its receipt, and ``state.tombstone`` uses it here unchanged. ``restore``,
``claim``, ``renew`` and ``release`` of l9-state take the request instead. Each has here its own checks, in the order
of l9-state, and its own records. Lock, transaction, replay, reconciliation and refusal are those of its stores.
"""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any

from .adapters.memory import InProcessStateStore
from .adapters.mongodb_contract import (
    acquire_claim_filter,
    exact_claim_filter,
    state_key,
)
from .errors import (
    ContractRefused,
    StateConflict,
    StateError,
    StateInfrastructureFailure,
)
from .execution import ExecutionBudget
from .models import StateClaimReceipt, StateReceipt, StateTransitionEvent
from .outcomes import state_terminal_receipt, terminal_status
from .ports import StoredClaim, StoredOperation, StoredRevision

FENCE_MOVED = "the fence moved between the read and the commit"


def _ended(
    receipt: StateReceipt | StateClaimReceipt, at: datetime, exc: StateError
) -> Any:
    if isinstance(receipt, StateReceipt):
        return state_terminal_receipt(receipt, exc)
    said = {"claim_id", "fencing_token", "holder_ref", "expires_at", "released_at"}
    return receipt.model_copy(
        update={
            **dict.fromkeys(said),
            "issued_at": at,
            "status": terminal_status(exc),
            "reason_codes": (exc.code,),
        }
    )


@dataclass(frozen=True)
class Commit:
    store: Any
    tenant: str
    scope_ref: str
    object_id: str
    operation: StoredOperation
    budget: ExecutionBudget
    ended_at: datetime

    async def run(self, kind: str, **facts: Any) -> Any:
        inner = getattr(self.store, "inner", self.store)
        receipt = self.operation.receipt
        if isinstance(inner, InProcessStateStore):
            async with inner._lock:
                key = inner._operation_key(
                    self.tenant, self.scope_ref, receipt.operation_id
                )
                known = inner._resolve_existing_operation(
                    key=key,
                    action=self.operation.action,
                    request_digest=self.operation.request_digest,
                )
                if known is not None:
                    return deepcopy(known.receipt)
                self.budget.require_mutation_start(
                    operation_id=receipt.operation_id, scope_ref=self.scope_ref
                )
                try:
                    write: Callable[[], None] = getattr(self, f"_memory_{kind}")(
                        inner, **facts
                    )
                except (StateConflict, ContractRefused) as exc:
                    receipt = _ended(receipt, self.ended_at, exc)
                else:
                    write()
                inner._operations[key] = replace(self.operation, receipt=receipt)
                return deepcopy(receipt)

        async def callback(session: Any) -> Any:
            found = await inner._get_operation_raw(
                self.tenant, self.scope_ref, receipt.operation_id, session=session
            )
            known = inner._resolve_existing(
                found,
                action=self.operation.action,
                request_digest=self.operation.request_digest,
            )
            if known is not None:
                return known
            await getattr(self, f"_mongo_{kind}")(inner, session, **facts)
            await inner._operations.insert_one(
                inner._operation_document(self.tenant, self.scope_ref, self.operation),
                session=session,
            )
            return receipt

        return await inner._run_mutation(
            tenant_org_id=self.tenant,
            scope_ref=self.scope_ref,
            operation_id=receipt.operation_id,
            action=self.operation.action,
            request_digest=self.operation.request_digest,
            receipt_schema_ref=self.operation.receipt_schema_ref,
            callback=callback,
            logical_receipt_factory=lambda exc: _ended(receipt, self.ended_at, exc),
            budget=self.budget,
        )

    @property
    def _key(self) -> tuple[str, str, str]:
        return (self.tenant, self.scope_ref, self.object_id)

    @staticmethod
    def _restorable(
        lifecycle: str | None,
        revision: int,
        digest: str,
        expected: int,
        expected_digest: str,
    ) -> None:
        if lifecycle is None:
            raise StateConflict("OBJECT_NOT_FOUND", "StateKey does not exist")
        if lifecycle == "erased":
            raise ContractRefused("OBJECT_ERASED", "erased state is terminal in v1")
        if lifecycle != "tombstoned":
            raise StateConflict(
                "OBJECT_ALREADY_EXISTS", "restore requires tombstoned state"
            )
        if revision != expected:
            raise StateConflict(
                "REVISION_CONFLICT", "expected revision is not the current one"
            )
        if digest != expected_digest:
            raise StateConflict(
                "STATE_DIGEST_CONFLICT", "expected digest is not the current one"
            )

    def _memory_restore(
        self,
        store: InProcessStateStore,
        *,
        revision: StoredRevision,
        event: StateTransitionEvent,
        expected_revision: int,
        expected_state_digest: str,
        claim_id: str | None,
        fencing_token: int | None,
        holder_ref: str,
    ) -> Callable[[], None]:
        at = store._current.get(self._key)
        ref = None if at is None else store._revisions[(*self._key, at)].state_ref
        self._restorable(
            None if ref is None else ref.lifecycle,
            -1 if ref is None else ref.revision,
            "" if ref is None else ref.state_digest,
            expected_revision,
            expected_state_digest,
        )
        claim = store._claims.get(self._key)
        if claim is None or at is None:
            raise StateConflict("CLAIM_NOT_FOUND", "claim lineage missing for StateKey")
        guarded = store._guard_transition(
            claim,
            claim_id=claim_id,
            fencing_token=fencing_token,
            holder_ref=holder_ref,
            now=store._now(),
        )
        was = store._revisions[(*self._key, at)]

        def write() -> None:
            seq = store._next_seq(self.tenant, self.scope_ref)
            store._claims[self._key] = guarded
            store._revisions[(*self._key, revision.state_ref.revision)] = replace(
                deepcopy(revision),
                retention_policy_ref=was.retention_policy_ref,
                retention_policy_digest=was.retention_policy_digest,
            )
            store._current[self._key] = revision.state_ref.revision
            store._events[(self.tenant, self.scope_ref)].append(
                event.model_copy(update={"journal_seq": seq})
            )

        return write

    async def _mongo_restore(
        self,
        store: Any,
        session: Any,
        *,
        revision: StoredRevision,
        event: StateTransitionEvent,
        expected_revision: int,
        expected_state_digest: str,
        claim_id: str | None,
        fencing_token: int | None,
        holder_ref: str,
    ) -> None:
        key = state_key(*self._key)
        now = await store._objects.find_one(key, session=session)
        self._restorable(
            None if now is None else str(now["lifecycle"]),
            -1 if now is None else int(now["current_revision"]),
            "" if now is None else str(now["state_digest"]),
            expected_revision,
            expected_state_digest,
        )
        await store._guard_transition_claim(
            tenant_org_id=self.tenant,
            scope_ref=self.scope_ref,
            object_id=self.object_id,
            claim_id=claim_id,
            fencing_token=fencing_token,
            holder_ref=holder_ref,
            session=session,
        )
        was = store._revision_from_document(
            await store._revisions.find_one(
                {**key, "revision": expected_revision}, session=session
            )
        )
        final = replace(
            revision,
            retention_policy_ref=was.retention_policy_ref,
            retention_policy_digest=was.retention_policy_digest,
        )
        moved = await store._objects.update_one(
            {**key, "current_revision": expected_revision, "lifecycle": "tombstoned"},
            {"$set": store._current_document(final)},
            session=session,
        )
        if moved.matched_count != 1:
            raise StateConflict("REVISION_CONFLICT", "state changed during restore")
        seq = await store._next_journal_seq(self.tenant, self.scope_ref, session)
        await store._revisions.insert_one(
            store._revision_document(final), session=session
        )
        await store._events.insert_one(
            store._event_document(
                self.tenant, event.model_copy(update={"journal_seq": seq})
            ),
            session=session,
        )

    @staticmethod
    def _claimable(lifecycle: str | None, revision: int, expected: int) -> None:
        if lifecycle is None:
            raise StateConflict("OBJECT_NOT_FOUND", "StateKey does not exist")
        if lifecycle == "erased":
            raise ContractRefused("OBJECT_ERASED", "erased state is terminal in v1")
        if revision != expected:
            raise StateConflict("REVISION_CONFLICT", "claim expected revision is stale")

    @staticmethod
    def _moved() -> StateInfrastructureFailure:
        return StateInfrastructureFailure(
            code="STORAGE_UNAVAILABLE", message=FENCE_MOVED
        )

    def _memory_claim(
        self,
        store: InProcessStateStore,
        *,
        expected_revision: int,
        highest_fence: int,
        claim: dict[str, Any],
        at: datetime,
    ) -> Callable[[], None]:
        current = store._current.get(self._key)
        ref = (
            None
            if current is None
            else store._revisions[(*self._key, current)].state_ref
        )
        self._claimable(
            None if ref is None else ref.lifecycle,
            -1 if ref is None else ref.revision,
            expected_revision,
        )
        lineage = store._claims.get(self._key)
        if lineage is None:
            raise StateConflict("CLAIM_NOT_FOUND", "claim lineage missing for StateKey")
        if store._claim_is_active(lineage, store._now()):
            raise StateConflict("CLAIM_ACTIVE", "StateKey already has an active claim")
        if lineage.highest_fence != highest_fence:
            raise self._moved()
        taken = StoredClaim(
            *self._key,
            highest_fence=claim["fencing_token"],
            acquired_at=at,
            guard_version=lineage.guard_version,
            **claim,
        )
        return lambda: store._claims.__setitem__(self._key, taken)

    async def _mongo_claim(
        self,
        store: Any,
        session: Any,
        *,
        expected_revision: int,
        highest_fence: int,
        claim: dict[str, Any],
        at: datetime,
    ) -> None:
        key = state_key(*self._key)
        now = await store._objects.find_one(key, session=session)
        self._claimable(
            None if now is None else str(now["lifecycle"]),
            -1 if now is None else int(now["current_revision"]),
            expected_revision,
        )
        free = await store._claims.find_one(
            acquire_claim_filter(*self._key), session=session
        )
        if free is None:
            if await store._claims.find_one(key, session=session) is None:
                raise StateConflict(
                    "CLAIM_NOT_FOUND", "claim lineage missing for StateKey"
                )
            raise StateConflict("CLAIM_ACTIVE", "StateKey already has an active claim")
        if int(free["highest_fence"]) != highest_fence:
            raise self._moved()
        taken = {
            "highest_fence": claim["fencing_token"],
            "acquired_at": at,
            "released_at": None,
            **claim,
        }
        await store._claims.update_one(key, {"$set": taken}, session=session)

    def _memory_held(
        self,
        store: InProcessStateStore,
        *,
        held: dict[str, Any],
        update: dict[str, Any],
    ) -> Callable[[], None]:
        lineage = store._claims.get(self._key)
        if lineage is None:
            raise StateConflict("CLAIM_NOT_FOUND", "claim lineage missing for StateKey")
        store._assert_supplied_claim(lineage, now=store._now(), **held)
        return lambda: store._claims.__setitem__(self._key, replace(lineage, **update))

    async def _mongo_held(
        self, store: Any, session: Any, *, held: dict[str, Any], update: dict[str, Any]
    ) -> None:
        changed = await store._claims.update_one(
            exact_claim_filter(*self._key, **held), {"$set": update}, session=session
        )
        if changed.matched_count != 1:
            await store._classify_claim_failure(
                tenant_org_id=self.tenant,
                scope_ref=self.scope_ref,
                object_id=self.object_id,
                session=session,
                **held,
            )
            raise AssertionError("claim failure classifier must raise")
