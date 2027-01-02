"""Runs the generated behavior of the synthetic slots on their generated store, on a real PostgreSQL. A script.

Run by ``tests/test_slot_store_postgres.py``: ``python slot_store_probe.py <owner dsn> <service dsn> <plain|kept>``
with the sources of the product and of its compiled node on the path. The witness for what the store answers is
the adapter in memory that the fixture wrote by hand. Prints one JSON object: check name -> "ok" or what went wrong.
"""

from __future__ import annotations

import asyncio
import json
import random
import sys
import time
import traceback
from collections.abc import Awaitable, Callable
from typing import Any

import psycopg
from example_slots import slot_store
from example_slots.adapters import FixedClock, MemorySlotStore
from example_slots.record_store_runtime import Database
from example_slots_node.behavior_slot_reconcile import behavior_slot_reconcile
from example_slots_node.behavior_slot_revise import behavior_slot_revise

OWNER, SERVICE, VARIANT = sys.argv[1:]
PORT, CLOCK = "example.port/slot-store", "example.port/clock"
Check = Callable[[Any], Awaitable[None]]
CHECKS: dict[str, tuple[str, Check]] = {}


def check(*variants: str) -> Callable[[Check], Check]:
    def add(function: Check) -> Check:
        if VARIANT in (variants or ("plain", "kept")):
            CHECKS[function.__name__] = function  # type: ignore[assignment]
        return function

    return add


async def sql(statement: str, *values: Any) -> list[Any]:
    async with await psycopg.AsyncConnection.connect(
        OWNER, autocommit=True
    ) as connection:
        cursor = await connection.execute(statement, values)
        return await cursor.fetchall() if cursor.description else []


async def slot(
    tenant: str, slot_id: str, revision: int = 1, state: str = "open"
) -> None:
    await sql(
        "INSERT INTO example_slots.slot (scope, slot_id, state, revision, content)"
        " VALUES (%s, %s, %s, %s, 'null')",
        tenant,
        slot_id,
        state,
        revision,
    )


async def revise(
    store: Any, operation: str, slot_id: str = "s", expected: int = 1, **more: Any
) -> Any:
    tenant = more.pop("tenant", "t1")
    budget = more.pop("budget_ms", 30000)
    request = {
        "operation_id": operation,
        "slot_id": slot_id,
        "expected_revision": expected,
        "content": {"a": 1},
        **more,
    }
    context = {"tenant_ref": tenant, "idempotency_key": operation, "budget_ms": budget}
    return await behavior_slot_revise(
        request=request, context=context, ports={PORT: store, CLOCK: FixedClock()}
    )


async def effects(operation: str, tenant: str = "t1") -> tuple[int, int]:
    """How many events and how many receipts an identity left."""
    (row,) = await sql(
        "SELECT (SELECT count(*) FROM example_slots.event WHERE scope = %s AND operation_id = %s),"
        " (SELECT count(*) FROM example_slots.l9_receipt WHERE scope = %s AND identity = %s)",
        tenant,
        operation,
        tenant,
        json.dumps([operation]),
    )
    return row


async def another_process() -> Any:
    database = Database(SERVICE, connections=8)
    store = slot_store.SlotStore(database)
    await database.startup()
    return store


# ── the witness in memory ────────────────────────────────────────────────────


class Memory(MemorySlotStore):
    """The adapter in memory, which is never slow, so it takes no notice of a budget."""

    async def read_slot(self, *, budget_ms: int = 0, **given: Any) -> Any:
        return await super().read_slot(**given)

    async def commit_revision(self, *, budget_ms: int = 0, **given: Any) -> Any:
        return await super().commit_revision(**given)


@check()
async def it_answers_what_the_adapter_in_memory_answers(store: Any) -> None:
    chance = random.Random(7)
    memory = Memory()
    asked_before: dict[str, Any] = {}
    names = {f"w{n}": "closed" if n == 3 else "open" for n in range(4)}
    for tenant in ("t1", "t2"):
        for name, state in names.items():
            await slot(tenant, name, state=state)
            memory.slots[tenant, name] = {"revision": 1, "state": state}
    seen: dict[str, int] = {}
    for turn in range(400):
        tenant = chance.choice(("t1", "t2"))
        name = chance.choice([*names, "nowhere"])
        operation = f"w-{chance.randrange(160)}"
        if chance.random() < 0.15:
            said = [
                await behavior_slot_reconcile(
                    request={"operation_id": operation},
                    context={"tenant_ref": tenant},
                    ports={PORT: s},
                )
                for s in (store, memory)
            ]
        else:
            now = memory.slots.get((tenant, name), {"revision": 1})["revision"]
            more: dict[str, Any] = {"content": {"turn": turn % 5}}
            if chance.random() < 0.4:
                more["note"] = chance.choice(("a", None))
            call = (name, chance.choice((now, now, now, now + 1, 0)), tenant, more)
            if chance.random() < 0.5:  # a repeat says the same again
                call = asked_before.get(operation, call)
            asked_before[operation] = call
            said = [
                await revise(s, operation, *call[:2], tenant=call[2], **call[3])
                for s in (store, memory)
            ]
        assert said[0] == said[1], (turn, said)
        seen[said[0].outcome] = seen.get(said[0].outcome, 0) + 1
    wanted = {"committed", "replayed", "key_reused", "slot_missing", "slot_closed"}
    assert wanted | {"revision_stale", "decided", "still_undecided"} <= set(seen), seen
    for (tenant, name), held in memory.slots.items():
        found = await sql(
            "SELECT revision, state FROM example_slots.slot WHERE scope = %s AND slot_id = %s",
            tenant,
            name,
        )
        assert found == [(held["revision"], held["state"])], (tenant, name)
    counted = await sql(
        "SELECT count(*) FROM example_slots.event WHERE operation_id LIKE 'w-%%'"
    )
    assert counted == [(len(memory.events),)], counted


# ── one identity ─────────────────────────────────────────────────────────────


@check()
async def an_identity_is_bound_to_what_its_call_said(store: Any) -> None:
    """Past the early read: the commit itself decides it, also when the other call is another operation."""
    await slot("t1", "bound")
    given = {"tenant": "t1", "operation_id": "bound-1"}
    body = [("receipt", {"request_digest": "a" * 64, "body": {"said": 1}})]
    revision = [("slot", {"revision": 2, "content": 1}), ("event", {"body": 1}), *body]
    more = (
        {"slot_id": "bound", "expected_revision": 1, "budget_ms": 30000}
        if VARIANT == "kept"
        else {"slot_id": "bound", "expected_revision": 1}
    )
    first = await store.commit_refusal(**given, request_digest="a" * 64, writes=body)
    assert first == ("committed", {}), first
    for digest, answer in (
        ("a" * 64, ("identity_known", {"receipt": {"said": 1}})),
        ("b" * 64, ("identity_conflict", {})),
    ):
        said = await store.commit_revision(
            **given, **more, request_digest=digest, writes=revision
        )
        assert said == answer, (digest, said)
        said = await store.commit_refusal(**given, request_digest=digest, writes=body)
        assert said == answer, (digest, said)
    assert await effects("bound-1") == (0, 1)
    found = await sql("SELECT revision FROM example_slots.slot WHERE slot_id = 'bound'")
    assert found == [(1,)], found
    # The same identity of another tenant is another one.
    await slot("t2", "bound")
    said = await store.commit_revision(
        **{**given, **more, "tenant": "t2"}, request_digest="b" * 64, writes=revision
    )
    assert said == ("committed", {}), said


@check()
async def of_racing_calls_with_one_identity_one_has_an_effect(store: Any) -> None:
    others = [store, await another_process(), await another_process()]
    for turn in range(12):
        await slot("t1", f"race-{turn}")
        # Half of them say the same, and some ask for a slot that is not there, which records a refusal.
        calls = [
            revise(
                others[n % 3],
                f"race-{turn}",
                f"race-{turn}" if n % 4 else "nowhere",
                content={"n": n % 2},
            )
            for n in range(12)
        ]
        said = [o.outcome for o in await asyncio.gather(*calls)]
        events, receipts = await effects(f"race-{turn}")
        first = said.count("committed") + said.count("slot_missing")
        assert (first, receipts) == (1, 1), said
        assert events == said.count("committed"), said
        rest = {"replayed", "replayed_in_commit", "key_reused"}
        assert set(said) <= {"committed", "slot_missing", *rest}, said
        assert said.count("key_reused") >= 6, said
    for other in others[1:]:
        await other._database.shutdown()


# ── an answer that got lost ──────────────────────────────────────────────────


def losing(when: str) -> Callable[[], None]:
    """The connection dies while the next COMMIT is on its way: before or after it took effect."""
    real = psycopg.AsyncTransaction.__aexit__
    armed = [True]

    async def lose(self: Any, *exc: Any) -> Any:
        writes = self.connection.info.transaction_status.name == "INTRANS"
        cursor = await self.connection.execute("SHOW transaction_read_only")
        reads = (await cursor.fetchone())["transaction_read_only"] == "on"
        if exc[0] is None and writes and not reads and armed:
            armed.clear()
            if when == "after":
                await real(self, *exc)
            await self.connection.close()
            raise psycopg.OperationalError("lost")
        return await real(self, *exc)

    psycopg.AsyncTransaction.__aexit__ = lose  # type: ignore[method-assign]

    def restore() -> None:
        psycopg.AsyncTransaction.__aexit__ = real  # type: ignore[method-assign]
        assert not armed, "nothing was lost"

    return restore


@check()
async def after_a_lost_commit_the_server_says_what_became_of_it(store: Any) -> None:
    for when, answer, left in (
        ("after", "committed", (1, 1)),
        ("before", "aborted", (0, 0)),
    ):
        name = f"lost-{when}"
        await slot("t1", name)
        restore = losing(when)
        try:
            said = await revise(store, name, name)
        finally:
            restore()
        assert said.outcome == answer, (when, said)
        assert await effects(name) == left, when
        again = await revise(store, name, name)
        assert again.outcome == {"after": "replayed", "before": "committed"}[when]
        assert await effects(name) == (1, 1), "an effect happened twice, or not at all"
        if when == "after":
            assert again.value == said.value


@check()
async def a_server_that_does_not_say_it_leaves_the_call_undecided(store: Any) -> None:
    await slot("t1", "silent")
    database, asked = store._database, []
    real = database.outcome

    async def nothing(number: str, until: float) -> None:
        asked.append(number)

    database.outcome = nothing
    restore = losing("after")
    try:
        said = await revise(store, "silent", "silent")
    finally:
        restore()
        database.outcome = real
    assert said.outcome == "undecided" and len(asked) == 1, (said, asked)
    assert (await revise(store, "silent", "silent")).outcome == "replayed"
    # A number the server never gave out is no answer either.
    soon = asyncio.get_running_loop().time() + 1
    assert await database.outcome("9" * 15, soon) is None


@check()
async def a_connection_that_dies_before_commit_wrote_nothing(store: Any) -> None:
    await slot("t1", "early")
    real = store._load

    async def die(tx: Any, call: Any, rows: Any) -> Any:
        if call.written:
            await tx._connection.close()
        return await real(tx, call, rows)

    store._load = die
    try:
        said = await revise(store, "early", "early")
    finally:
        del store._load
    assert said.outcome == "aborted" and await effects("early") == (0, 0), said
    assert (await revise(store, "early", "early")).outcome == "committed"


# ── a refusal that is kept, and a call that ends in time ─────────────────────


def between(store: Any, name: str) -> None:
    """Another writer moves the slot after the next call has read it."""
    real = store.commit_revision

    async def late(**given: Any) -> Any:
        del store.commit_revision
        await sql(
            "UPDATE example_slots.slot SET revision = revision + 1 WHERE slot_id = %s",
            name,
        )
        return await real(**given)

    store.commit_revision = late


@check()
async def a_revision_that_moved_meanwhile_is_told_apart(store: Any) -> None:
    await slot("t1", "moved")
    between(store, "moved")
    said = await revise(store, "moved", "moved")
    assert said.outcome == "precondition_failed", said
    assert await effects("moved") == (0, VARIANT == "kept")


@check("kept")
async def a_kept_refusal_is_repeated_whatever_changed(store: Any) -> None:
    await slot("t1", "kept")
    between(store, "kept")
    said = await revise(store, "kept", "kept")
    assert said.value["current_revision"] == 2, said
    assert abs(said.value["decided_at"] - time.time()) < 60
    # Now the same request would succeed, and it was decided.
    await sql("UPDATE example_slots.slot SET revision = 1 WHERE slot_id = 'kept'")
    held = await sql("SELECT * FROM example_slots.slot WHERE slot_id = 'kept'")
    other = await another_process()
    again = await asyncio.gather(
        *(revise(s, "kept", "kept") for s in (store, other) * 4)
    )
    assert again == [said] * 8, again
    assert await sql("SELECT * FROM example_slots.slot WHERE slot_id = 'kept'") == held
    assert await effects("kept") == (0, 1)
    # Another request under the identity is refused as such, and another identity is free.
    assert (await revise(store, "kept", "kept", content=2)).outcome == "key_reused"
    assert (await revise(store, "kept-2", "kept")).outcome == "committed"
    await other._database.shutdown()


@check("kept")
async def a_kept_refusal_whose_answer_got_lost_is_still_the_answer(store: Any) -> None:
    await slot("t1", "both")
    between(store, "both")
    restore = losing("after")
    try:
        said = await revise(store, "both", "both")
    finally:
        restore()
    assert said.outcome == "precondition_failed", said
    assert await revise(store, "both", "both") == said
    assert await effects("both") == (0, 1)


@check("kept")
async def of_racing_writers_the_losers_are_decided_for_good(store: Any) -> None:
    await slot("t1", "many")
    other = await another_process()
    names = [f"many-{n}" for n in range(12)]
    said = await asyncio.gather(
        *(revise((store, other)[n % 2], name, "many") for n, name in enumerate(names))
    )
    assert [s.outcome for s in said].count("committed") == 1, said
    again = await asyncio.gather(*(revise(store, name, "many") for name in names))
    for first, second in zip(said, again, strict=True):
        assert second.value == first.value, (first, second)
        assert second.outcome != "committed"
    await other._database.shutdown()


@check("kept")
async def a_call_ends_within_its_budget(store: Any) -> None:
    await slot("t1", "slow")
    async with (
        await psycopg.AsyncConnection.connect(SERVICE, autocommit=True) as stuck,
        stuck.transaction(),
    ):
        await stuck.execute("SELECT set_config('l9.scope', 't1', true)")
        await stuck.execute(
            "SELECT 1 FROM example_slots.l9_scope WHERE scope = 't1' FOR UPDATE"
        )
        begun = time.monotonic()
        said = await revise(store, "slow", "slow", budget_ms=1500)
        took = time.monotonic() - begun
    assert said.outcome == "aborted" and 0.8 < took < 1.5, (said, took)
    assert await effects("slow") == (0, 0)
    # Less than what is kept back: nothing is begun.
    begun = time.monotonic()
    said = await revise(store, "slow", "slow", budget_ms=300)
    assert said.outcome == "aborted" and time.monotonic() - begun < 0.3, said
    said = await revise(store, "slow", "slow", budget_ms=50)
    assert said.outcome == "store_unavailable", said
    assert await effects("slow") == (0, 0)
    assert (await revise(store, "slow", "slow", budget_ms=5000)).outcome == "committed"


@check("kept")
async def a_lost_answer_is_asked_for_within_the_budget(store: Any) -> None:
    """A transaction the server is still at: the call waits for it no longer than its budget."""
    await slot("t1", "hangs")
    async with (
        await psycopg.AsyncConnection.connect(SERVICE, autocommit=True) as open_one,
        open_one.transaction(),
    ):
        cursor = await open_one.execute("SELECT pg_current_xact_id()::text")
        number = (await cursor.fetchone())[0]
        real = store._database.outcome

        async def still_at_it(_: str, until: float) -> Any:
            return await real(number, until)

        store._database.outcome = still_at_it
        restore = losing("after")
        begun = time.monotonic()
        try:
            said = await revise(store, "hangs", "hangs", budget_ms=1200)
        finally:
            restore()
            store._database.outcome = real
        took = time.monotonic() - begun
    assert said.outcome == "undecided" and 0.9 < took < 1.2, (said, took)


# ── the run ──────────────────────────────────────────────────────────────────


async def main() -> dict[str, str]:
    await sql("\n".join(slot_store.DATABASE_SCHEMA))
    await sql("GRANT USAGE ON SCHEMA example_slots TO service")
    await sql(
        "GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA example_slots TO service"
    )
    store = await another_process()
    found = {}
    for name, function in CHECKS.items():
        try:
            await asyncio.wait_for(function(store), 60)  # type: ignore[operator]
            found[name] = "ok"
        except Exception:
            found[name] = traceback.format_exc()[-1500:]
    await store._database.shutdown()
    return found


print(json.dumps(asyncio.run(main()), indent=1))
