"""The ten rules, asked of the generated behavior on its generated store, on a real database. Run by ``witness.py``.

``python checks.py <postgres|mongo> <owner address> <service address> <objects|history|folded|needed> <one rule, or nothing>`` with the generated sources on
the path. A rule's check holds what has to go through and what has to be refused. Where a rule is about several callers, they
are several: each store here has connections of its own, as a process of its own would. Prints one JSON object: check -> "ok"
or what went wrong.
"""

from __future__ import annotations

import asyncio
import importlib
import json
import re
import sys
import traceback
from collections.abc import Awaitable, Callable
from typing import Any

from example_objects import object_store

KIND, OWNER, SERVICE, VARIANT, ONLY = sys.argv[1:]
STORE, DECISIONS = "example.port/object-store", "example.port/decisions"
CHECKS: dict[str, Callable[[], Awaitable[None]]] = {}
WRITERS = 12


def check(rule: str, *variants: str) -> Callable[[Any], Any]:
    def add(function: Any) -> Any:
        if VARIANT in (variants or ("objects",)) and ONLY in ("", rule):
            CHECKS[rule] = function
        return function

    return add


# ── the database, behind the store's back ────────────────────────────────────


class Postgres:
    def __init__(self) -> None:
        self.tables: list[str] = []

    async def sql(
        self, statement: str, values: Any = (), as_: str = OWNER
    ) -> list[Any]:
        import psycopg
        from psycopg.rows import dict_row

        async with await psycopg.AsyncConnection.connect(
            as_, autocommit=True, row_factory=dict_row
        ) as one:
            cursor = await one.execute(statement, values)
            return await cursor.fetchall() if cursor.description else []

    async def prepare(self, schema: Any) -> None:
        await self.sql("DROP SCHEMA IF EXISTS example_objects CASCADE")
        await self.sql("\n".join(schema))
        await self.sql("GRANT USAGE ON SCHEMA example_objects TO service")
        await self.sql(
            "GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA example_objects TO service"
        )
        self.tables = [
            r["tablename"]
            for r in await self.sql(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'example_objects'"
            )
        ]

    async def rows(self, table: str, **where: Any) -> list[dict[str, Any]]:
        named = " AND ".join(f'"{name}" = %s' for name in where) or "true"
        return await self.sql(
            f'SELECT * FROM example_objects."{table}" WHERE {named}',
            list(where.values()),
        )

    async def delete(self, table: str, object_id: str) -> None:
        await self.sql(
            f'DELETE FROM example_objects."{table}" WHERE object_id = %s', [object_id]
        )

    async def service_cannot_delete(self) -> None:
        import psycopg

        try:
            await self.sql("DELETE FROM example_objects.claim", as_=SERVICE)
        except psycopg.errors.InsufficientPrivilege:
            return
        raise AssertionError("the role of the service can delete")

    async def cut(self, transaction: Any) -> None:
        await transaction._connection.close()


class Mongo:
    def __init__(self) -> None:
        from pymongo import AsyncMongoClient

        self.client: Any = AsyncMongoClient(OWNER)
        self.database = self.client.example_objects
        self.tables: list[str] = []

    async def prepare(self, schema: Any) -> None:
        """What mongosh does with the script, for the three statements it has."""
        await self.client.drop_database("example_objects")
        index = r"db\.getCollection\((.*?)\)\.createIndex\((.*?)(, {unique: true})?\);"
        for line in schema:
            if found := re.fullmatch(r"db\.createCollection\((.*)\);", line):
                self.tables.append(json.loads(found[1]))
                await self.database.create_collection(self.tables[-1])
            elif found := re.fullmatch(index, line):
                keys = list(json.loads(found[2]).items())
                await self.database[json.loads(found[1])].create_index(
                    keys, unique=bool(found[3])
                )
            elif found := re.fullmatch(r".*insertOne\({_id: (.*)}\);", line):
                await self.database.l9_store.insert_one({"_id": json.loads(found[1])})
            else:
                assert line.startswith(("//", "db = db.getSiblingDB(")), line

    async def rows(self, table: str, **where: Any) -> list[dict[str, Any]]:
        return list(await self.database[table].find(where).to_list())

    async def delete(self, table: str, object_id: str) -> None:
        await self.database[table].delete_many({"object_id": object_id})

    async def service_cannot_delete(self) -> None:
        """The server has no such rule without accounts. That nothing generated deletes is read by witness.py."""

    async def cut(self, transaction: Any) -> None:
        session = [transaction._session.session_id]
        await self.client.admin.command("killSessions", session)


behind: Any = Postgres() if KIND == "postgres" else Mongo()
stores: list[Any] = []


# ── the product ──────────────────────────────────────────────────────────────


class Decisions:
    """Who may change an object, and which erasures were decided. Nobody here asks the store."""

    def __init__(self) -> None:
        self.erasures: dict[str, str] = {}

    async def may(self, *, principal: str, **_: Any) -> Any:
        return "decided", {"allowed": principal != "stranger"}

    async def erasure(self, *, object_id: str, **_: Any) -> Any:
        policy = self.erasures.get(object_id)
        return "decided", {} if policy is None else {"policy": policy}


decisions = Decisions()
counted = iter(range(10**9))


async def call(
    action: str,
    object_id: str,
    *,
    by: str = "ann",
    store: int = 0,
    space: str = "s",
    tenant: str = "t1",
    **request: Any,
) -> Any:
    module = importlib.import_module(f"example_objects.behavior_object_{action}")
    request = {
        "operation_id": f"op-{next(counted)}",
        "space": space,
        "object_id": object_id,
        **request,
    }
    return await getattr(module, f"behavior_object_{action}")(
        request=request,
        context={"tenant_ref": tenant, "principal_ref": by},
        ports={STORE: stores[store % len(stores)], DECISIONS: decisions},
    )


async def done(*args: Any, **more: Any) -> Any:
    said = await call(*args, **more)
    assert said.outcome == "committed", (args, more, said)
    return said.value


async def refused(outcome: str, *args: Any, **more: Any) -> None:
    said = await call(*args, **more)
    assert said.outcome == outcome, (args, more, said)


async def create(name: str, payload: Any = 0, **more: Any) -> None:
    await done("create", name, payload=payload, policy="p1", **more)


async def held(name: str) -> dict[str, Any]:
    _, found = await stores[0].look(tenant="t1", space="s", object_id=name)
    return dict(found)


async def at(name: str) -> tuple[int, str]:
    found = await held(name)
    return found["revision"], found["lifecycle"]


async def racing(action: str, name: str, **request: Any) -> list[str]:
    """Twelve callers at once, each with an operation of its own, over the connections of three stores."""
    said = await asyncio.gather(
        *(call(action, name, store=n, by=f"w{n}", **request) for n in range(WRITERS))
    )
    return sorted(s.outcome for s in said)


async def journal(name: str) -> list[tuple[int, str]]:
    rows = await behind.rows("event", object_id=name)
    return [(r["revision"], r["kind"]) for r in sorted(rows, key=lambda r: r["seq"])]


# ── the ten rules ────────────────────────────────────────────────────────────


@check("STATE-REV-001")
async def _() -> None:
    await create("rev")
    assert await at("rev") == (0, "active"), "the first revision is not 0"
    first = {"operation_id": "rev-1", "payload": 1, "expected_revision": 0}
    receipt = await done("change", "rev", **first)
    again = await call("change", "rev", **first)
    assert (again.outcome, again.value) == ("replayed", receipt), again
    await refused("revision_moved", "change", "rev", payload=2, expected_revision=0)
    await done("claim", "rev", claim_id="c", ttl_seconds=60)
    await done("release", "rev", claim_id="c", fence=1)
    assert await at("rev") == (1, "active"), "a repeat, a refusal or a claim counted"
    said = await racing("change", "rev", payload=3, expected_revision=1)
    assert said == ["committed"] + ["revision_moved"] * (WRITERS - 1), said
    assert await at("rev") == (2, "active")
    # Every operation compares it, and not only a change.
    await create("each")
    moved = "revision_moved"
    await refused(moved, "tombstone", "each", expected_revision=5)
    await done("tombstone", "each", expected_revision=0)
    await refused(moved, "restore", "each", expected_revision=0, source_revision=0)
    await done("restore", "each", expected_revision=1, source_revision=0)
    decisions.erasures["each"] = "p1"
    await refused(moved, "erase", "each", expected_revision=0)
    assert await at("each") == (2, "active")
    # An id is never used again, whatever became of its object.
    await refused("id_used", "create", "rev", payload=0, policy="p1")
    await done("tombstone", "rev", expected_revision=2)
    await refused("id_used", "create", "rev", payload=0, policy="p1")
    decisions.erasures["rev"] = "p1"
    await done("erase", "rev", expected_revision=3)
    await refused("id_used", "create", "rev", payload=0, policy="p1")
    said = await asyncio.gather(
        *(
            call("create", "new", store=n, payload=n, policy="p1")
            for n in range(WRITERS)
        )
    )
    assert sorted(s.outcome for s in said) == ["committed"] + ["id_used"] * (
        WRITERS - 1
    )


@check("STATE-LIFECYCLE-001")
async def _() -> None:
    await create("life")
    wrong = "wrong_lifecycle"
    await refused(wrong, "restore", "life", expected_revision=0, source_revision=0)
    await done("tombstone", "life", expected_revision=0)
    await refused(wrong, "change", "life", payload=1, expected_revision=1)
    await refused(wrong, "tombstone", "life", expected_revision=1)
    await done("restore", "life", expected_revision=1, source_revision=0)
    await refused(wrong, "restore", "life", expected_revision=2, source_revision=0)
    decisions.erasures["life"] = "p1"
    await done("erase", "life", expected_revision=2)
    last = {"expected_revision": 3}
    for action, more in (
        ("change", {"payload": 1, **last}),
        ("tombstone", last),
        ("restore", {"source_revision": 0, **last}),
        ("erase", last),
        ("claim", {"claim_id": "c", "ttl_seconds": 60}),
    ):
        await refused(wrong, action, "life", **more)
    assert await at("life") == (3, "erased")
    # Of a change and an end at one revision, one is done.
    await create("both")
    said = await asyncio.gather(
        *(
            call("change", "both", store=n, payload=n, expected_revision=0)
            if n % 2
            else call("tombstone", "both", store=n, expected_revision=0)
            for n in range(WRITERS)
        )
    )
    assert [s.outcome for s in said].count("committed") == 1, said
    assert (await at("both"))[0] == 1


@check("STATE-RESTORE-001")
async def _() -> None:
    await create("back", "first")
    await done("change", "back", payload="last", expected_revision=0)
    await done("tombstone", "back", expected_revision=1)
    for source in (
        0,
        2,
        3,
    ):  # not retained, the tombstone itself, and one that never was
        await refused(
            "source_unavailable",
            *("restore", "back"),
            expected_revision=2,
            source_revision=source,
        )
    # A claim on an object that has ended decides who restores it.
    last = {"expected_revision": 2, "source_revision": 1}
    await done("claim", "back", claim_id="c", ttl_seconds=60)
    await refused("claim_refused", "restore", "back", by="bob", **last)
    await done("release", "back", claim_id="c", fence=1)
    said = await racing("restore", "back", **last)
    assert said.count("committed") == 1, said
    found = await held("back")
    assert (found["revision"], found["lifecycle"]) == (3, "active"), found
    assert found["payload"] == "last", found


SECRET = "a-text-that-has-to-go"


async def everything() -> str:
    return str([await behind.rows(table) for table in behind.tables])


@check("STATE-ERASE-001")
async def _() -> None:
    first = {"operation_id": "gone-0", "payload": {"text": SECRET}, "policy": "p1"}
    receipts = {"gone-0": await done("create", "gone", **first)}
    second = {
        "operation_id": "gone-1",
        "payload": {"text": [SECRET]},
        "expected_revision": 0,
    }
    receipts["gone-1"] = await done("change", "gone", **second)
    await done("claim", "gone", claim_id="c", ttl_seconds=60)
    await done("release", "gone", claim_id="c", fence=1)
    await done("tombstone", "gone", expected_revision=1)
    assert SECRET in await everything(), "the check would notice nothing"
    decisions.erasures["gone"] = "p1"
    await done("erase", "gone", operation_id="gone-3", expected_revision=2)
    assert SECRET not in await everything(), "a payload is left"
    assert await held("gone") == {
        **{"revision": 3, "lifecycle": "erased", "fence": 1},
        "holder": "ann",
    }
    kinds = ["created", "changed", "tombstoned", "erased"]
    assert await journal("gone") == list(enumerate(kinds))
    # An operation from before is answered as it was, and brings nothing back.
    for action, request in (("create", first), ("change", second)):
        said = await call(action, "gone", **request)
        receipt = receipts[request["operation_id"]]
        assert (said.outcome, said.value) == ("replayed", receipt), said
    assert SECRET not in await everything(), "a payload is left"
    await refused(
        "wrong_lifecycle",
        *("restore", "gone"),
        expected_revision=3,
        source_revision=1,
    )
    # A claim that still holds ends with its object, and its fence stays.
    await create("held")
    await done("claim", "held", claim_id="c", ttl_seconds=60)
    decisions.erasures["held"] = "p1"
    await done("erase", "held", expected_revision=0, claim_id="c", fence=1)
    (row,) = await behind.rows("claim", object_id="held")
    assert (row["active"], row["fence"]) == (False, 1), "the claim did not end"


@check("STATE-FENCE-001")
async def _() -> None:
    await create("fence")
    change = {"payload": 1, "expected_revision": 0}
    said = await asyncio.gather(
        *(
            call("claim", "fence", store=n, by=f"w{n}", claim_id=f"c{n}", ttl_seconds=5)
            for n in range(WRITERS)
        )
    )
    winners = [n for n, s in enumerate(said) if s.outcome == "committed"]
    assert len(winners) == 1, "several claims hold at once"
    (won,) = winners
    assert {s.outcome for s in said} == {"committed", "claim_refused"}, said
    assert said[won].value["fence"] == 1, said[won]
    own = {"by": f"w{won}", "claim_id": f"c{won}", "fence": 1}
    # While it holds, nobody gets another one: not somebody else, and not its holder.
    for by in ("bob", own["by"]):
        second = {"by": by, "claim_id": "second", "ttl_seconds": 60}
        await refused("claim_refused", "claim", "fence", **second)
    (row,) = await behind.rows("claim", object_id="fence")
    assert (row["claim_id"], row["holder"], row["fence"]) == (
        *(own["claim_id"], own["by"]),
        1,
    ), row
    await refused("claim_refused", "change", "fence", **change)  # without the claim
    await refused("claim_refused", "change", "fence", **change, **{**own, "fence": 2})
    await done("renew", "fence", **own, ttl_seconds=2)
    assert (await held("fence"))["fence"] == 1, "a renewal gave out a fence"
    await asyncio.sleep(3.1)
    for action, more in (("change", change), ("renew", {"ttl_seconds": 60})):
        await refused("claim_refused", action, "fence", **more, **own)
    later = await done("claim", "fence", by="bob", claim_id="b", ttl_seconds=60)
    assert later["fence"] == 2
    assert (await held("fence"))["fence"] == 2, "a fence was given out twice"
    for action, more in (
        ("change", change),
        ("tombstone", {"expected_revision": 0}),
        ("renew", {"ttl_seconds": 60}),
        ("release", {}),
    ):
        await refused("claim_refused", action, "fence", **more, **own)
    bob = {"by": "bob", "claim_id": "b", "fence": 2}
    await done("change", "fence", **change, **bob)
    await done("release", "fence", **bob)
    await refused(
        "claim_refused", "change", "fence", **{**change, "expected_revision": 1}, **bob
    )
    last = await done("claim", "fence", claim_id="a", ttl_seconds=60)
    assert last["fence"] == 3, "a released fence was given out again"


@check("STATE-FENCE-001, by one holder")
async def _() -> None:
    """Who holds the claim now and had one before is no stranger, so only the commit can tell the two apart."""
    await create("own", "kept")
    await done("claim", "own", claim_id="c1", ttl_seconds=60)
    await done("release", "own", claim_id="c1", fence=1)
    await done("claim", "own", claim_id="c2", ttl_seconds=60)
    now, old = {"claim_id": "c2", "fence": 2}, {"claim_id": "c1", "fence": 1}
    decisions.erasures["own"] = "p1"
    for action, more in (
        ("renew", {"ttl_seconds": 60}),
        ("change", {"payload": "kept", "expected_revision": 0}),
        ("tombstone", {"expected_revision": 1}),
        ("restore", {"expected_revision": 2, "source_revision": 1}),
        ("erase", {"expected_revision": 3}),
    ):
        for wrong in (old, {**now, "fence": 1}, {**now, "claim_id": "c1"}):
            await refused("claim_refused", action, "own", **more, **wrong)
            await refused("claim_refused", "release", "own", **wrong)
        await done(action, "own", **more, **now)


@check("STATE-CLAIM-001")
async def _() -> None:
    await create("right")
    change = {"payload": 1, "expected_revision": 0}
    await done("claim", "right", by="stranger", claim_id="c", ttl_seconds=60)
    own = {"claim_id": "c", "fence": 1}
    await refused("forbidden", "change", "right", by="stranger", **change, **own)
    await refused("claim_refused", "change", "right", by="ann", **change, **own)
    await done("release", "right", by="stranger", **own)
    await done("claim", "right", claim_id="d", ttl_seconds=60)
    ann = {"claim_id": "d", "fence": 2}
    moved = {"payload": 1, "expected_revision": 4}
    await refused("revision_moved", "change", "right", **moved, **ann)
    await done("change", "right", **change, **ann)
    # Who may needs no claim while nobody holds one.
    await done("release", "right", **ann)
    await done("change", "right", payload=2, expected_revision=1)


@check("STATE-JOURNAL-001")
async def _() -> None:
    await create("told")
    await done("change", "told", operation_id="told-1", payload=1, expected_revision=0)
    before = await behind.rows("journal", space="s")
    again = {"payload": 1, "expected_revision": 0}
    assert (
        await call("change", "told", operation_id="told-1", **again)
    ).outcome == "replayed"
    await refused("revision_moved", "change", "told", **again)
    await done("claim", "told", claim_id="c", ttl_seconds=60)
    await done("release", "told", claim_id="c", fence=1)
    # The connection dies after the object, its event and the journal were written, and before COMMIT.
    store, real = stores[0], stores[0]._keep

    async def die(tx: Any, *args: Any) -> None:
        await behind.cut(tx)
        await real(tx, *args)

    store._keep = die
    try:
        said = await call("change", "told", payload=2, expected_revision=1)
    finally:
        del store._keep
    # Rolled back, or run again by the store itself: a whole commit or none.
    assert said.outcome in ("aborted", "committed"), said
    now = (await at("told"))[0]
    assert now == (2 if said.outcome == "committed" else 1), said
    events = await behind.rows("event", object_id="told")
    assert len(events) == now + 1, "an event is missing"
    if said.outcome == "aborted":
        assert await behind.rows("journal", space="s") == before, "a number was lost"
        await done("change", "told", payload=2, expected_revision=1)
    await done("tombstone", "told", expected_revision=2)
    await done("restore", "told", expected_revision=3, source_revision=2)
    kinds = ["created", "changed", "changed", "tombstoned", "restored"]
    assert await journal("told") == list(enumerate(kinds)), "an event is missing"


@check("STATE-EVENT-001")
async def _() -> None:
    """Writers of two spaces and two tenants at once, and a consumer that reads meanwhile."""
    places = [("one", "t1"), ("two", "t1"), ("one", "t2")]
    each, seen = 20, []

    async def write(n: int, space: str, tenant: str) -> None:
        place = {"space": space, "tenant": tenant, "store": n}
        await create(f"{space}-{n}", **place)
        await done("change", f"{space}-{n}", payload=1, expected_revision=0, **place)

    async def consume() -> None:
        module = importlib.import_module("example_objects.behavior_object_next_event")
        while len(seen) < 2 * each:
            said = await module.behavior_object_next_event(
                request={"space": "one", "seq": len(seen) + 1},
                context={"tenant_ref": "t1"},
                ports={STORE: stores[0]},
            )
            if said.outcome == "read":
                seen.append((said.value["object_id"], said.value["revision"]))
            else:
                assert said.outcome == "none_yet", said
                await asyncio.sleep(0.002)

    reader = asyncio.create_task(consume())
    await asyncio.gather(*(write(n, *p) for p in places for n in range(each)))
    await asyncio.wait([reader], timeout=5)
    assert reader.done(), f"the space has no event {len(seen) + 1}"
    await reader
    for space, tenant in places:
        rows = await behind.rows("event", space=space, scope=tenant)
        rows.sort(key=lambda r: r["seq"])
        assert [r["seq"] for r in rows] == list(range(1, 2 * each + 1)), (space, tenant)
        told: dict[str, int] = {}
        for row in rows:
            assert row["revision"] == told.get(row["object_id"], -1) + 1, row
            told[row["object_id"]] = row["revision"]
        if (space, tenant) == places[0]:
            assert seen == [(r["object_id"], r["revision"]) for r in rows]


@check("STATE-RETENTION-001")
async def _() -> None:
    """Time ends a claim because it is compared with the clock, and not because something was cleaned up."""
    await create("kept")
    change = {"payload": 1, "expected_revision": 0}
    own = {"claim_id": "c", "fence": 1}
    await done("claim", "kept", claim_id="c", ttl_seconds=1)
    await asyncio.sleep(2.1)
    (row,) = await behind.rows("claim", object_id="kept")
    assert row["active"] is True and row["fence"] == 1, "something cleaned up"
    await refused("claim_refused", "change", "kept", **change, **own)
    await done("change", "kept", **change)  # it does not hold anybody up either
    await done("claim", "kept", by="bob", claim_id="b", ttl_seconds=60)
    # Were the claim cleaned up while it holds, nobody would be let in by that.
    await behind.delete("claim", "kept")
    await refused("not_found", "change", "kept", payload=2, expected_revision=1)
    await refused("not_found", "claim", "kept", claim_id="d", ttl_seconds=60)
    await behind.service_cannot_delete()


@check("STATE-RETENTION-002")
async def _() -> None:
    await create("bound", SECRET + "-2")
    await done("tombstone", "bound", expected_revision=0)
    await refused("not_decided", "erase", "bound", expected_revision=1)
    decisions.erasures["bound"] = "p2"
    await refused("policy_differs", "erase", "bound", expected_revision=1)
    assert (await held("bound"))["payload"] == SECRET + "-2"
    decisions.erasures["bound"] = "p1"
    said = await racing("erase", "bound", expected_revision=1)
    assert said.count("committed") == 1, said
    assert "payload" not in await held("bound")


@check("a claim is given after another came and went", "objects")
async def _() -> None:
    """Somebody claims and releases after the next claim has read the fence, and before it commits."""
    await create("between")
    store, real = stores[0], stores[0].claim

    async def late(**given: Any) -> Any:
        del store.claim
        other = {"by": "bob", "store": 1, "claim_id": "b"}
        await done("claim", "between", ttl_seconds=60, **other)
        await done("release", "between", fence=1, **other)
        return await real(**given)

    store.claim = late
    mine = {"operation_id": "between-1", "claim_id": "c", "ttl_seconds": 60}
    said = await call("claim", "between", **mine)
    fence = (await held("between"))["fence"]
    assert (said.outcome, said.value["fence"], fence) == ("committed", 2, 2), said
    # A repeat is told the same, also when the fence has moved on.
    await done("release", "between", claim_id="c", fence=2)
    await done("claim", "between", claim_id="d", ttl_seconds=60)
    assert await call("claim", "between", **mine) == said


# ── every payload retained, as l9-state has it ───────────────────────────────


@check("any retained revision can be restored", "history", "folded")
async def _() -> None:
    await create("all", "r0")
    for n in range(3):
        await done("change", "all", payload=f"r{n + 1}", expected_revision=n)
    await done("tombstone", "all", expected_revision=3)
    await done("restore", "all", expected_revision=4, source_revision=1)
    found = await held("all")
    assert (found["revision"], found["payload"]) == (5, "r1"), found


@check("a source that is not retained is refused", "history", "folded")
async def _() -> None:
    await create("none", "r0")
    await done("tombstone", "none", expected_revision=0)
    said = await call("restore", "none", expected_revision=1, source_revision=7)
    assert said.outcome in ("source_unavailable", "aborted"), (said, await held("none"))
    assert await at("none") == (1, "tombstoned")


@check("an erasure leaves no payload", "history", "folded")
async def _() -> None:
    await create("gone", SECRET)
    await done("change", "gone", payload="other", expected_revision=0)
    assert SECRET in await everything(), "the check would notice nothing"
    decisions.erasures["gone"] = "p1"
    await create("stays", SECRET + "-of-another")
    await done("erase", "gone", expected_revision=1)
    stays = await behind.rows("object", object_id="stays")
    assert SECRET in str(stays), "another object lost its payload"
    await behind.delete("object", "stays")
    if "revision" in behind.tables:
        kept = await behind.rows("revision", object_id="stays")
        assert SECRET in str(kept), "another object lost its payload"
        await behind.delete("revision", "stays")
    left = [t for t in behind.tables if SECRET in str(await behind.rows(t))]
    assert not left, f"a payload is left in {left}"


@check("a needed column without a value refuses the commit", "needed")
async def _() -> None:
    await create("has", {"label": "a"})
    said = await call("create", "lacks", payload={}, policy="p1")
    rows = await behind.rows("object", object_id="lacks")
    assert (said.outcome, rows) == ("aborted", []), (said.outcome, rows)


# ── the run ──────────────────────────────────────────────────────────────────


async def main() -> dict[str, str]:
    module = "record_store_runtime" if KIND == "postgres" else "document_store_runtime"
    runtime = importlib.import_module(f"example_objects.{module}")
    await behind.prepare(object_store.DATABASE_SCHEMA)
    for _ in range(3):
        stores.append(
            object_store.ObjectStore(runtime.Database(SERVICE, connections=6))
        )
        await stores[-1]._database.startup()
    found = {}
    for name, function in CHECKS.items():
        try:
            await asyncio.wait_for(function(), 60)
            found[name] = "ok"
        except Exception:
            found[name] = traceback.format_exc()[-900:]
    for store in stores:
        await store._database.shutdown()
    return found


print(json.dumps(asyncio.run(main()), indent=1))
