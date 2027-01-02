"""Asks a generated store what it answers with, and what it writes at once, on a real database. A script.

Run by ``tests/test_store_lowerings_postgres.py`` and ``tests/test_store_lowerings_mongodb.py``:
``python shelf_store_probe.py <postgres|mongo> <owner address> <service address>`` with the generated source on the path.
Every check is the same for both databases. Prints one JSON object: check name -> "ok" or what went wrong.
"""

from __future__ import annotations

import asyncio
import faulthandler
import importlib
import json
import re
import sys
import traceback
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

from example_shelves import shelf_store

KIND, OWNER, SERVICE = sys.argv[1:]
RUNTIME = importlib.import_module(
    "example_shelves."
    + ("record_store_runtime" if KIND == "postgres" else "document_store_runtime")
)
CHECKS: dict[str, Callable[[list[Any]], Awaitable[None]]] = {}


def check(function: Callable[[list[Any]], Awaitable[None]]) -> Any:
    CHECKS[function.__name__] = function
    return function


class Postgres:
    async def sql(self, statement: str, values: Any = ()) -> list[Any]:
        import psycopg
        from psycopg.rows import dict_row

        async with await psycopg.AsyncConnection.connect(
            OWNER, autocommit=True, row_factory=dict_row
        ) as one:
            cursor = await one.execute(statement, values)
            return await cursor.fetchall() if cursor.description else []

    async def prepare(self) -> None:
        await self.sql("\n".join(shelf_store.DATABASE_SCHEMA))
        await self.sql("GRANT USAGE ON SCHEMA example_shelves TO service")
        await self.sql(
            "GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA example_shelves TO service"
        )

    async def rows(self, table: str, **where: Any) -> list[dict[str, Any]]:
        named = " AND ".join(f'"{name}" = %s' for name in where) or "true"
        return await self.sql(
            f'SELECT * FROM example_shelves."{table}" WHERE {named}',
            list(where.values()),
        )

    async def put(self, shelf: str, numbers: list[int]) -> None:
        await self.sql(
            "INSERT INTO example_shelves.book (scope, shelf, number, title, turns)"
            " SELECT 't1', %s, n, 'b', 1 FROM unnest(%s::bigint[]) AS n",
            [shelf, numbers],
        )

    async def weighed_before(self, shelf: str, times: int) -> None:
        await self.sql(
            "UPDATE example_shelves.weight SET times = %s WHERE shelf = %s",
            [times, shelf],
        )

    def losing(self, when: str) -> Any:
        """Takes the answer of the next COMMIT away, before or after it took effect."""
        import psycopg

        real = psycopg.AsyncTransaction.__aexit__

        async def lose(transaction: Any, *exc: Any) -> Any:
            if transaction.savepoint_name:  # the part in which a function only reads
                return await real(transaction, *exc)
            psycopg.AsyncTransaction.__aexit__ = real  # type: ignore[method-assign]
            if when == "after":
                await real(transaction, *exc)
            await transaction.connection.close()
            raise psycopg.OperationalError("lost")

        psycopg.AsyncTransaction.__aexit__ = lose  # type: ignore[method-assign]


class Mongo:
    def __init__(self) -> None:
        from pymongo import AsyncMongoClient

        self.client: Any = AsyncMongoClient(OWNER)
        self.database = self.client.example_shelves

    async def prepare(self) -> None:
        """What mongosh does with the script, for the statements it has."""
        await self.client.drop_database("example_shelves")
        index = r"db\.getCollection\((.*?)\)\.createIndex\((.*?)\);"
        indexed = 0
        for line in shelf_store.DATABASE_SCHEMA:
            if found := re.fullmatch(r"db\.createCollection\((.*)\);", line):
                await self.database.create_collection(json.loads(found[1]))
            elif found := re.fullmatch(index, line):
                keys = list(json.loads(found[2]).items())
                await self.database[json.loads(found[1])].create_index(keys)
                indexed += 1
            elif found := re.fullmatch(r".*insertOne\({_id: (.*)}\);", line):
                await self.database.l9_store.insert_one({"_id": json.loads(found[1])})
            else:
                assert line.startswith(("//", "db = db.getSiblingDB(")), line
        assert indexed == 1, "the rows of a shelf are looked for without an index"

    async def rows(self, table: str, **where: Any) -> list[dict[str, Any]]:
        return list(await self.database[table].find(where).to_list())

    async def put(self, shelf: str, numbers: list[int]) -> None:
        rows = [
            {"_id": {"scope": "t1", "number": n, "shelf": shelf}, "scope": "t1"}
            | {"shelf": shelf, "number": n, "title": "b", "turns": 1}
            for n in numbers
        ]
        await self.database.book.insert_many(rows)

    async def weighed_before(self, shelf: str, times: int) -> None:
        change = {"$set": {"times": times}}
        await self.database.weight.update_one({"shelf": shelf}, change)

    def losing(self, when: str) -> Any:
        from pymongo.asynchronous.client_session import AsyncClientSession
        from pymongo.errors import AutoReconnect

        real = AsyncClientSession.commit_transaction

        async def lose(session: Any) -> None:
            AsyncClientSession.commit_transaction = real  # type: ignore[method-assign]
            if when == "after":
                await real(session)
            lost = AutoReconnect("lost")
            lost._add_error_label("UnknownTransactionCommitResult")
            raise lost

        AsyncClientSession.commit_transaction = lose  # type: ignore[method-assign]


behind: Any = Postgres() if KIND == "postgres" else Mongo()
counted = iter(range(10**9))


async def commit(store: Any, name: str, shelf: str, **more: Any) -> Any:
    note = more.pop("note", name)
    given = {
        "tenant": "t1",
        "operation_id": f"op-{next(counted)}",
        "shelf": shelf,
        **({"title": "a", "about": {"back": "b"}} if name == "add_book" else {}),
        **({"mark": "x"} if name == "clear_shelf" else {}),
        **({"words": {"title": "a"}} if name == "dust_shelf" else {}),
        **({"more": -1} if name == "weigh" else {}),
        **more,
    }
    body = {"said": given["operation_id"]}
    writes = [("shelf", {"note": note}), ("receipt", {"body": body})]
    return await getattr(store, name)(**given, writes=writes)


async def filled(store: Any, shelf: str, books: int, **more: Any) -> None:
    for number in range(books):
        said = await commit(store, "add_book", shelf, **more)
        assert said == ("committed", {"number": number + 1, "back": "b"}), said


async def books(**where: Any) -> list[dict[str, Any]]:
    found = await behind.rows("book", **where)
    return sorted(found, key=lambda b: b["number"])


# ── a commit answers with a value it made ────────────────────────────────────


@check
async def a_repeat_is_answered_with_what_the_first_was(stores: list[Any]) -> None:
    first = await commit(stores[0], "add_book", "said", operation_id="said-1")
    assert first == ("committed", {"number": 1, "back": "b"}), first
    await filled_after(stores[1], "said", 3)
    again = await commit(stores[2], "add_book", "said", operation_id="said-1")
    kept = {"number": 1, "back": "b", "body": {"said": "said-1"}}
    assert again == ("known", kept), again
    assert len(await books(shelf="said")) == 4


async def filled_after(store: Any, shelf: str, more: int) -> None:
    for _ in range(more):
        await commit(store, "add_book", shelf)


@check
async def of_racing_calls_each_gets_a_number_of_its_own(stores: list[Any]) -> None:
    """Thirty callers, and each of them three times at once with one identity."""
    said = await asyncio.gather(
        *(
            commit(stores[n % 3], "add_book", "race", operation_id=f"race-{n // 3}")
            for n in range(90)
        )
    )
    numbers = {}
    for n, (outcome, fields) in enumerate(said):
        assert outcome in ("committed", "known"), said[n]
        numbers.setdefault(n // 3, set()).add(fields["number"])
    assert all(len(found) == 1 for found in numbers.values()), numbers
    given = sorted(number for (number,) in numbers.values())
    assert given == list(range(1, 31)), given
    assert [o for o, _ in said].count("committed") == 30


@check
async def after_a_lost_commit_the_answer_is_still_the_one(stores: list[Any]) -> None:
    await filled(stores[0], "lost", 2)
    for when in ("after", "before"):
        behind.losing(when)
        said = await commit(stores[0], "add_book", "lost", operation_id=f"lost-{when}")
        kept = await books(shelf="lost")
        if said[0] == "aborted":
            assert when == "before", said
            said = await commit(
                stores[0], "add_book", "lost", operation_id=f"lost-{when}"
            )
            kept = await books(shelf="lost")
        now = ("committed", {"number": len(kept), "back": "b"})
        assert said == now, (when, said)
        again = await commit(stores[1], "add_book", "lost", operation_id=f"lost-{when}")
        assert again[1]["number"] == said[1]["number"], (when, again)
    assert len(await books(shelf="lost")) == 4


@check
async def an_answer_nobody_could_read_is_no_commit(stores: list[Any]) -> None:
    """Its caller would take the call for unanswered, although it took effect."""
    for about in ({}, {"back": 5}, {"back": None}, {"back": "b", "hint": 5}):
        said = await commit(stores[0], "add_book", "odd", about=about)
        assert said == ("aborted", {}), (about, said)
    assert await behind.rows("shelf", shelf="odd") == [], "it took effect"
    # What may be missing is missing for both, also when it was given as nothing.
    for name, hint, said in (("a", None, {}), ("b", "h", {"hint": "h"})):
        again = []
        for _ in range(2):
            about = {"back": "b", "hint": hint}
            given = {"about": about, "operation_id": f"odd-{name}"}
            again.append(await commit(stores[0], "add_book", "odd", **given))
        (_, first), (_, second) = again
        assert {k: v for k, v in first.items() if k == "hint"} == said, again
        del second["body"]
        assert first == second, again


# ── a commit writes every row with a part of a key ───────────────────────────


@check
async def every_row_of_the_part_is_written_and_no_other(stores: list[Any]) -> None:
    store = stores[0]
    await filled(store, "wide", 4)
    await filled(store, "wide-2", 2)
    await filled(store, "wide", 3, tenant="t2")
    others = [await books(shelf="wide-2"), await books(shelf="wide", scope="t2")]
    said = await commit(store, "clear_shelf", "wide", operation_id="wide-1", mark="m")
    assert said == ("committed", {"books": 4}), said
    found = await books(shelf="wide", scope="t1")
    assert len(found) == 4
    for book in found:
        # What was named is written, what was cleared is gone, and the row counts its change.
        assert (book["mark"], book["about"]) == ("m", None), book
        assert (book["turns"], book["title"]) == (2, "a"), book
    assert others == [
        await books(shelf="wide-2"),
        await books(shelf="wide", scope="t2"),
    ]
    # A repeat says the same and writes nothing, also when there are more rows now.
    await commit(store, "add_book", "wide")
    again = await commit(store, "clear_shelf", "wide", operation_id="wide-1", mark="m")
    assert again == ("known", {"books": 4, "body": {"said": "wide-1"}}), again
    assert (await books(shelf="wide", scope="t1"))[-1].get("mark") is None


@check
async def none_is_an_answer_of_its_own(stores: list[Any]) -> None:
    store = stores[0]
    said = await commit(store, "clear_shelf", "bare", operation_id="bare-1")
    assert said == ("empty", {}), said
    assert await behind.rows("shelf", shelf="bare") == [], "a refusal wrote a row"
    # This refusal is kept, so it stays the answer when there is a row.
    await filled(store, "bare", 1)
    said = await commit(store, "clear_shelf", "bare", operation_id="bare-1")
    assert said == ("empty", {}), said
    # Where none is allowed, the commit goes on, and says so.
    said = await commit(store, "dust_shelf", "bare-2")
    assert said == ("committed", {"books": 0}), said


@check
async def too_many_rows_are_refused_and_none_is_written(stores: list[Any]) -> None:
    store = stores[0]
    await filled(store, "full", 5)
    said = await commit(store, "clear_shelf", "full", mark="five")
    assert said == ("committed", {"books": 5}), said
    await commit(store, "add_book", "full")
    before = await books(shelf="full"), await behind.rows("shelf", shelf="full")
    said = await commit(store, "clear_shelf", "full", mark="six")
    assert said == ("too_full", {}), said
    after = await books(shelf="full"), await behind.rows("shelf", shelf="full")
    assert after == before, "a refused commit wrote a part"


@check
async def rows_that_come_meanwhile_are_written_or_come_after(stores: list[Any]) -> None:
    """Of writers at the same shelf, one commit sees all rows of those before it and none of those after it."""
    await filled(stores[0], "busy", 3)
    calls = [commit(stores[n % 3], "add_book", "busy") for n in range(30)]
    calls += [commit(stores[n % 3], "dust_shelf", "busy") for n in range(10)]
    said = await asyncio.gather(*calls)
    assert all(outcome == "committed" for outcome, _ in said), said
    found = await books(shelf="busy")
    assert [b["number"] for b in found] == list(range(1, 34))
    # Each dusting raised the count of each book that was there. So the later a book came, the fewer.
    turns = [b["turns"] - 1 for b in found]
    assert turns == sorted(turns, reverse=True) and turns[0] == 10, turns
    assert sum(turns) == sum(f["books"] for _, f in said[30:]), (turns, said[30:])


@check
async def a_connection_that_dies_leaves_all_or_nothing(stores: list[Any]) -> None:
    store = stores[0]
    await filled(store, "cut", 4)
    real = RUNTIME.Transaction.write

    async def die(self: Any, schema: str, statement: Any, values: Any) -> int:
        """After every book was written, and before anything else is."""
        RUNTIME.Transaction.write = real
        await real(self, schema, statement, values)
        if KIND == "postgres":
            await self._connection.close()
        else:
            dead = [self._session.session_id]
            await behind.client.admin.command("killSessions", dead)
        return await real(self, schema, statement, values)

    RUNTIME.Transaction.write = die
    try:
        said = await commit(store, "clear_shelf", "cut", mark="cut")
    finally:
        RUNTIME.Transaction.write = real
    marks = {b["mark"] for b in await books(shelf="cut")}
    assert (said[0], marks) in (("aborted", {None}), ("committed", {"cut"})), (
        said,
        marks,
    )


@check
async def a_needed_column_without_a_value_refuses(stores: list[Any]) -> None:
    await filled(stores[0], "named", 2)
    said = await commit(stores[0], "dust_shelf", "named", words={})
    assert said == ("aborted", {}), said
    found = await books(shelf="named")
    assert [(b["title"], b["turns"]) for b in found] == [("a", 1)] * 2, found


@check
async def what_refuses_later_leaves_no_row_written(stores: list[Any]) -> None:
    """The one row that is written beside the many has a needed column too, and the call does not give it."""
    await filled(stores[0], "later", 2)
    said = await commit(stores[0], "clear_shelf", "later", note=None)
    assert said == ("aborted", {}), said
    found = await books(shelf="later")
    assert [b["turns"] for b in found] == [1, 1], found


@check
async def a_row_put_in_from_outside_is_not_half_counted(stores: list[Any]) -> None:
    """Whoever goes past the store does not wait for its turn. What is written is still what was counted."""
    await filled(stores[0], "slip", 2)
    real = RUNTIME.Transaction.count

    async def slip(self: Any, *args: Any) -> int:
        RUNTIME.Transaction.count = real
        found = await real(self, *args)
        await behind.put("slip", [3])
        return found

    RUNTIME.Transaction.count = slip
    try:
        said = await commit(stores[0], "dust_shelf", "slip")
    finally:
        RUNTIME.Transaction.count = real
    written = sum(b["turns"] == 2 for b in await books(shelf="slip"))
    # PostgreSQL sees the new row and refuses. MongoDB reads one moment, in which it is not there.
    assert (said, written) in (
        (("aborted", {}), 0),
        (("committed", {"books": 2}), 2),
    ), (said, written)


@check
async def what_is_counted_is_what_the_transaction_sees(stores: list[Any]) -> None:
    """The row comes from outside after the commit has begun and before it counts."""
    await filled(stores[0], "seen", 2)
    real = RUNTIME.Transaction.count

    async def late(self: Any, *args: Any) -> int:
        RUNTIME.Transaction.count = real
        await behind.put("seen", [3])
        return await real(self, *args)

    RUNTIME.Transaction.count = late
    try:
        said = await commit(stores[0], "dust_shelf", "seen")
    finally:
        RUNTIME.Transaction.count = real
    # PostgreSQL sees it, and writes it too. MongoDB reads one moment, in which it is not there.
    here = 3 if KIND == "postgres" else 2
    assert said == ("committed", {"books": here}), said
    written = sum(b["turns"] == 2 for b in await books(shelf="seen"))
    assert written == here, written


@check
async def other_rows_written_than_counted_leave_nothing(stores: list[Any]) -> None:
    """Once a row was written, no refusal is committed: that would keep the rows and say none took effect."""
    await filled(stores[0], "fewer", 3)
    real = RUNTIME.Transaction.write

    async def fewer(self: Any, *args: Any) -> int:
        RUNTIME.Transaction.write = real
        return await real(self, *args) - 1

    RUNTIME.Transaction.write = fewer
    try:
        said = await commit(stores[0], "clear_shelf", "fewer", mark="f")
    finally:
        RUNTIME.Transaction.write = real
    assert said == ("aborted", {}), said
    found = await books(shelf="fewer")
    assert [(b.get("mark"), b["turns"]) for b in found] == [(None, 1)] * 3, found


@check
async def two_thousand_rows_are_one_commit(stores: list[Any]) -> None:
    store = stores[0]
    await filled(store, "long", 1)
    await behind.put("long", list(range(2, 2001)))
    said = await commit(store, "dust_shelf", "long")
    assert said == ("committed", {"books": 2000}), said
    assert all(b["dusted_at"] for b in await books(shelf="long"))


# ── numbers of every size ─────────────────────────────────────────────────────

EDGES = (2**31 - 1, 2**31, 2**53 + 1, 2**63 - 1, -(2**31) - 1, 1 - 2**63)


@check
async def a_number_of_any_size_is_read_as_it_was_written(stores: list[Any]) -> None:
    """Written, read, copied, added to, given to a function, and answered again as a repeat."""
    for number in EDGES:
        shelf = f"number-{number}"
        more = 1 if number < 0 else -1
        said = await commit(stores[0], "weigh", shelf, grams=number)
        assert said == ("committed", {}), (number, said)
        call = {"grams": 7, "more": more, "operation_id": f"{shelf}-again"}
        first = await commit(stores[1], "weigh", shelf, **call)
        found = {"before": number, "total": number + more, "given": number}
        # A driver's own kind of number would reach the product, and it is not an int everywhere.
        assert first == ("committed", {**found, "kind": "int", "times": 1}), first
        assert {type(first[1][name]) for name in found} == {int}, first
        again = await commit(stores[2], "weigh", shelf, **call)
        body = {"said": f"{shelf}-again"}
        assert again == ("known", {**first[1], "body": body}), again
        (row,) = await behind.rows("weight", shelf=shelf)
        kept = [row[name] for name in ("grams", "before", "total", "times")]
        assert kept == [7, number, number + more, 2], row
        if KIND == "mongo":  # what the reader of a function gives
            async with stores[0]._database.transaction("t1", writes=False) as tx:
                wanted = {"shelf": shelf}
                (row,) = await tx.find("example_shelves", "weight", wanted, None, 0)
            assert (row["before"], type(row["before"])) == (number, int), row
            assert row["sure"] is True, (
                row
            )  # a bool is an int too, and stays what it is


@check
async def a_count_goes_on_past_any_size_and_no_number_past_the_last(
    stores: list[Any],
) -> None:
    await commit(stores[0], "weigh", "often", grams=2**63 - 1)
    for times in (2**31 - 1, 2**53 + 1):
        await behind.weighed_before("often", times)
        said = await commit(stores[0], "weigh", "often", grams=2**63 - 1)
        assert said[0] == "committed" and said[1]["times"] == times, said
        (row,) = await behind.rows("weight", shelf="often")
        assert row["times"] == times + 1, row
    said = await commit(stores[0], "weigh", "often", grams=1, more=1)
    assert said == ("aborted", {}), said
    (row,) = await behind.rows("weight", shelf="often")
    assert row["grams"] == 2**63 - 1, row


@asynccontextmanager
async def opened() -> Any:
    found = []
    for _ in range(3):
        store = shelf_store.ShelfStore(RUNTIME.Database(SERVICE, connections=6))
        await store._database.startup()
        found.append(store)
    yield found
    for store in found:
        await store._database.shutdown()


async def main() -> dict[str, str]:
    await behind.prepare()
    found = {}
    async with opened() as stores:
        for name, function in CHECKS.items():
            # What never gives the loop back cannot be timed out. Then the script ends and says where it was.
            faulthandler.dump_traceback_later(75, exit=True)
            try:
                await asyncio.wait_for(function(stores), 60)
                found[name] = "ok"
            except Exception:
                found[name] = traceback.format_exc()[-1500:]
    faulthandler.cancel_dump_traceback_later()
    return found


print(json.dumps(asyncio.run(main()), indent=1))
