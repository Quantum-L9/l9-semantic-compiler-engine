"""Asks a generated store for pages, on a real database. A script.

Run by ``tests/test_store_pages_postgres.py`` and ``tests/test_store_pages_mongodb.py``:
``python task_store_probe.py <postgres|mongo> <owner address> <service address>`` with the generated source on the path.
Every check is the same for both databases. Prints one JSON object: check name -> "ok" or what went wrong.
"""

from __future__ import annotations

import asyncio
import importlib
import json
import random
import re
import sys
import traceback
from collections.abc import Awaitable, Callable
from typing import Any

from example_tasks import task_store

KIND, OWNER, SERVICE = sys.argv[1:]
RUNTIME = importlib.import_module(
    "example_tasks."
    + ("record_store_runtime" if KIND == "postgres" else "document_store_runtime")
)
CHECKS: dict[str, Callable[[Any], Awaitable[None]]] = {}
# Texts that languages order in other ways than their code points do. The last two differ in UTF-16 too.
ODD = ["a", "B", "b", "A", "_", "a b", "a-b", "ab", "é", "e", "z", "Z", "ß", "10", "9"]
ODD += ["'", "%s", "{x}", "$gt", "\uffee", "\U0001f600"]


def check(function: Callable[[Any], Awaitable[None]]) -> Any:
    CHECKS[function.__name__] = function
    return function


class Postgres:
    async def sql(self, statement: str, values: Any = ()) -> list[Any]:
        import psycopg

        async with await psycopg.AsyncConnection.connect(OWNER, autocommit=True) as one:
            cursor = await one.execute(statement, values or None)
            return await cursor.fetchall() if cursor.description else []

    async def prepare(self) -> None:
        await self.sql("\n".join(task_store.DATABASE_SCHEMA))
        await self.sql("GRANT USAGE ON SCHEMA example_tasks TO service")
        await self.sql(
            "GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA example_tasks TO service"
        )
        ((first,),) = await self.sql("SELECT 'a' < 'B'")
        assert first, "this database orders text by code point, so it proves nothing"

    async def drop_indexes(self) -> None:
        named = await self.sql(
            "SELECT indexname FROM pg_indexes WHERE tablename = 'task' AND indexname NOT LIKE '%pkey'"
        )
        for (name,) in named:
            await self.sql(f'DROP INDEX example_tasks."{name}"')

    async def many(self, project: str, count: int, opened: int) -> None:
        """*count* tasks that are done, and a few among them that are not."""
        await self.sql(
            "INSERT INTO example_tasks.task (scope, project, task, state, kind, turns)"
            " SELECT 't1', %s, lpad(n::text, 6, '0'),"
            " CASE WHEN n %% %s = 0 THEN 'new' ELSE 'done' END, 'k', 1 FROM generate_series(1, %s) AS n",
            [project, count // opened, count],
        )
        await self.sql("ANALYZE example_tasks.task")

    async def newest(self, project: str, number: int) -> None:
        await self.sql(
            "UPDATE example_tasks.project SET newest = %s WHERE project = %s",
            [number, project],
        )

    async def looked_at(self, plan: Any, values: list[Any]) -> int:
        """How many rows the server read for a page."""
        import psycopg

        async with await psycopg.AsyncConnection.connect(SERVICE) as one:
            await one.execute("SELECT set_config('l9.scope', 't1', true)")
            text = f"EXPLAIN (ANALYZE, FORMAT JSON) {plan['statement'][1]}"
            cursor = await one.execute(text, values)
            ((found,),) = await cursor.fetchall()
        rows = 0

        def walk(node: dict[str, Any]) -> None:
            nonlocal rows
            if "Scan" in node["Node Type"]:
                rows += node["Actual Rows"] + node.get("Rows Removed by Filter", 0)
            for inner in node.get("Plans", []):
                walk(inner)

        walk(found[0]["Plan"])
        return int(rows)


class Mongo:
    def __init__(self) -> None:
        from pymongo import AsyncMongoClient

        self.client: Any = AsyncMongoClient(OWNER)
        self.database = self.client.example_tasks

    async def prepare(self) -> None:
        """What mongosh does with the script, for the statements it has."""
        await self.client.drop_database("example_tasks")
        index = r"db\.getCollection\((.*?)\)\.createIndex\((\{.*?\}), (\{.*\})\);"
        for line in task_store.DATABASE_SCHEMA:
            if found := re.fullmatch(r"db\.createCollection\((.*)\);", line):
                await self.database.create_collection(json.loads(found[1]))
            elif found := re.fullmatch(index, line):
                keys = list(json.loads(found[2]).items())
                await self.database[json.loads(found[1])].create_index(
                    keys, **json.loads(found[3])
                )
            elif found := re.fullmatch(r".*insertOne\({_id: (.*)}\);", line):
                await self.database.l9_store.insert_one({"_id": json.loads(found[1])})
            else:
                assert line.startswith(("//", "db = db.getSiblingDB(")), line

    async def drop_indexes(self) -> None:
        await self.database.task.drop_indexes()

    async def many(self, project: str, count: int, opened: int) -> None:
        rows = []
        for n in range(1, count + 1):
            key = {"project": project, "task": f"{n:06}"}
            state = "done" if n % (count // opened) else "new"
            rows.append(
                {"_id": {"scope": "t1", **key}, "scope": "t1", **key}
                | {"state": state, "kind": "k", "turns": 1}
            )
        await self.database.task.insert_many(rows)

    async def newest(self, project: str, number: int) -> None:
        changed = {"$set": {"newest": number}}
        await self.database.project.update_one({"project": project}, changed)

    async def looked_at(self, plan: Any, values: list[Any]) -> int:
        _, collection, compared, sets, _, order, _ = plan["statement"]
        scope, *given = values[: 1 + len(compared)]
        wanted = [
            {"scope": scope},
            *({c: v} for c, v in zip(compared, given, strict=True)),
        ]
        wanted += [{c: {"$in": list(v)}} for c, v in sets]
        place = values[1 + len(compared) : -1]
        wanted.append(RUNTIME._behind(list(zip(order, place, strict=True))))
        cursor = self.database[collection].find(
            {"$and": wanted}, sort=[(c, 1) for c in order], limit=values[-1]
        )
        told = await cursor.explain()
        return int(told["executionStats"]["totalDocsExamined"])


behind: Any = Postgres() if KIND == "postgres" else Mongo()
counted = iter(range(10**9))


async def put(
    store: Any,
    task: str,
    state: str = "new",
    *,
    project: str,
    tenant: str = "t1",
    **more: Any,
) -> None:
    fields = {"state": state, "kind": more.pop("kind", "k"), **more}
    said, _ = await store.put_task(
        tenant=tenant,
        operation_id=f"o{next(counted)}",
        project=project,
        task=task,
        writes={"task": fields, "receipt": {"body": None}},
    )
    assert said == "committed", said


async def opened(
    store: Any, project: str, limit: int = 3, tenant: str = "t1", between: Any = None
) -> list[list[str]]:
    """Every page of the open tasks, each asked for with the last place of the one before."""
    pages, after = [], {}
    while True:
        said, page = await store.list_open(
            tenant=tenant, project=project, limit=limit, **after
        )
        assert said == "listed", said
        pages.append([t["task"] for t in page["found"]])
        assert ("last" in page) == bool(page["found"])
        if not page["more"]:
            return pages
        assert page["found"], "more follow, and nobody can ask for them"
        after = {"after": page["last"]}
        if between is not None:
            await between(len(pages), page["last"])


@check
async def every_row_is_given_once_in_the_order_of_its_code_points(store: Any) -> None:
    for task in random.sample(ODD, len(ODD)):
        await put(store, task, project="odd")
    assert ["a", "B"] == sorted(["a", "B"], key=str.lower), "the texts prove nothing"
    for limit in (1, 2, 3):
        pages = await opened(store, "odd", limit)
        assert sum(pages, []) == sorted(ODD), pages
        assert all(len(page) == limit for page in pages[:-1])


@check
async def a_page_is_never_larger_than_declared_and_says_what_follows(
    store: Any,
) -> None:
    for n in range(4):
        await put(store, f"t{n}", project="size")
    _, page = await store.list_open(tenant="t1", project="size", limit=10**6)
    assert [t["task"] for t in page["found"]] == ["t0", "t1", "t2"] and page["more"]
    _, page = await store.list_open(tenant="t1", project="size", limit=3, after="t0")
    assert len(page["found"]) == 3 and page["more"] is False, (
        "exactly as many as asked for"
    )
    for limit in (0, -1, -9):
        _, page = await store.list_open(tenant="t1", project="size", limit=limit)
        assert page == {"found": [], "more": True}, page
    _, page = await store.list_open(tenant="t1", project="size", limit=3, after="t3")
    assert page == {"found": [], "more": False}, page


@check
async def only_rows_with_a_declared_value_and_in_the_declared_form(store: Any) -> None:
    for task, state in (("a", "new"), ("b", "done"), ("c", "it's 50%"), ("d", "New")):
        about = {"n": [1, None, 2.5]} if task == "c" else None
        more = {} if about is None else {"about": about}
        await put(store, task, state, project="form", **more)
    await put(store, "c", "it's 50%", project="form", about={"n": []})
    _, page = await store.list_open(tenant="t1", project="form", limit=3)
    assert page["found"] == [
        {"task": "a", "state": "new", "turns": 1},
        {"task": "c", "state": "it's 50%", "about": {"n": []}, "turns": 2},
    ], page


@check
async def the_caller_can_say_the_values_and_the_order_has_two_columns(
    store: Any,
) -> None:
    wanted = []
    for project in ("q1", "q2", "q10"):
        for n, kind in enumerate(("x", "y", "z", "x")):
            await put(store, f"{n}", "held", project=project, kind=kind)
            wanted += [(project, f"{n}")] if kind != "z" else []
    await put(store, "0", "other", project="q3", kind="x")
    found, after = [], {}
    while True:
        _, page = await store.list_chosen(
            tenant="t1",
            state="held",
            kinds=["y", "x", "nobody", 7, None, "\0"],
            **after,
        )
        found += page["found"]
        if not page["more"]:
            break
        after = {"after_project": page["last_project"], "after_task": page["last_task"]}
    assert found == [task for _, task in sorted(wanted)], found
    assert (page["last_project"], page["last_task"]) == ("q2", "3")
    for kinds in ([], ["nobody"], "x", {"x": 1}, None):
        _, page = await store.list_chosen(tenant="t1", state="held", kinds=kinds)
        assert page == {"found": [], "more": False}, (kinds, page)
    _, page = await store.list_chosen(tenant="t1", state="he\0ld", kinds=["x"])
    assert page == {"found": [], "more": False}, page


@check
async def a_page_holds_no_row_of_another_tenant(store: Any) -> None:
    for tenant in ("t1", "t2"):
        for n in range(5):
            await put(
                store, f"{tenant}-{n}", project="apart", tenant=tenant, kind="apart"
            )
    for tenant in ("t1", "t2"):
        pages = await opened(store, "apart", tenant=tenant)
        assert sum(pages, []) == [f"{tenant}-{n}" for n in range(5)], pages
        _, page = await store.list_chosen(
            tenant=tenant, state="new", kinds=["apart"], after_project="", after_task=""
        )
        assert all(task.startswith(tenant) for task in page["found"]), page
        _, page = await store.read_journal(
            tenant=tenant, project="apart", after=0, limit=99
        )
        assert all(e["task"].startswith(tenant) for e in page["found"]), page
    assert await opened(store, "apart", tenant="t3") == [[]]


@check
async def a_row_that_stays_is_given_once_while_others_write(store: Any) -> None:
    """What is promised, and what is not: see the comments."""
    stay = [f"{n:03}s" for n in range(0, 60, 2)]
    for task in stay:
        await put(store, task, project="busy")
    leaves = [f"{n:03}x" for n in range(1, 60, 4)]
    for task in leaves:
        await put(store, task, project="busy")
    ended = False

    async def write(seed: int) -> None:
        chance = random.Random(seed)  # noqa: S311
        while not ended:
            # Rows that stay open are written too: their values change, and not their place.
            await put(
                store, chance.choice(stay), project="busy", kind=str(chance.random())
            )
            await put(
                store,
                chance.choice(leaves),
                chance.choice(["new", "done"]),
                project="busy",
            )
            await put(store, f"{chance.randrange(60):03}n{seed}", project="busy")

    writers = [asyncio.create_task(write(seed)) for seed in range(4)]
    try:
        for _ in range(4):
            given = sum(await opened(store, "busy"), [])
            assert given == sorted(set(given)), "a row twice, or out of order"
            assert set(stay) <= set(given), sorted(set(stay) - set(given))
    finally:
        ended = True
        await asyncio.gather(*writers)


@check
async def a_row_that_comes_is_given_where_the_reader_has_not_been(store: Any) -> None:
    for n in range(2, 8):
        await put(store, f"{n}", project="comes")

    async def between(page: int, last: str) -> None:
        if page == 1:
            await put(
                store, "1", project="comes"
            )  # before the place: of the next round
            await put(store, "4a", project="comes")  # after it: of this one
            await put(store, "6", "done", project="comes")  # not wanted any more
            await put(
                store, "4", "done", project="comes"
            )  # the place itself goes, and stays a place

    assert await opened(store, "comes", between=between) == [
        ["2", "3", "4"],
        ["4a", "5", "7"],
    ]
    assert sum(await opened(store, "comes"), []) == ["1", "2", "3", "4a", "5", "7"]


@check
async def a_journal_is_read_without_a_gap_while_others_write(store: Any) -> None:
    ended, count = False, 0

    async def write(seed: int) -> None:
        nonlocal count
        for n in range(25):
            await put(store, f"{seed}-{n}", project="journal")
            count += 1

    async def read() -> list[int]:
        found: list[int] = []
        while True:
            last = ended
            _, page = await store.read_journal(
                tenant="t1", project="journal", after=len(found), limit=7
            )
            numbers = [entry["number"] for entry in page["found"]]
            found += numbers
            assert page["last"] == len(found), "a number was passed over"
            # The page and the newest number are of one moment.
            assert page["more"] == (page["last"] < page["newest"]), page
            assert page.get("oldest", 1) == 1
            if last and not page["more"]:
                return found

    readers = [asyncio.create_task(read()) for _ in range(3)]
    await asyncio.gather(*(write(seed) for seed in range(6)))
    ended = True
    for found in await asyncio.gather(*readers):
        assert found == list(range(1, count + 1)), found


@check
async def who_follows_misses_no_commit_that_ends_late(store: Any) -> None:
    """The commit with the smaller number has done everything but its COMMIT when the next one begins."""
    arrived, go = asyncio.Event(), asyncio.Event()
    real = RUNTIME.Transaction.keep

    async def held(transaction: Any, *given: Any) -> Any:
        RUNTIME.Transaction.keep = real
        await real(transaction, *given)
        arrived.set()
        await go.wait()

    async def after(number: int) -> list[str]:
        _, page = await store.read_journal(
            tenant="t1", project="late", after=number, limit=9
        )
        return [entry["task"] for entry in page["found"]]

    # Of another process, so that nothing but the database keeps the two apart.
    database = RUNTIME.Database(SERVICE, connections=2)
    other = task_store.TaskStore(database)
    await database.startup()
    RUNTIME.Transaction.keep = held
    first = asyncio.create_task(put(store, "first", project="late"))
    await arrived.wait()
    second = asyncio.create_task(put(other, "second", project="late"))
    await asyncio.sleep(0.5)
    assert not second.done() and await after(0) == [], "a later number is there already"
    go.set()
    await asyncio.gather(first, second)
    assert await after(0) == ["first", "second"] and await after(1) == ["second"]
    await database.shutdown()


@check
async def a_journal_is_followed_past_what_fits_in_32_bits(store: Any) -> None:
    """From 2 ** 31 on the driver of MongoDB gives a number a type of its own. A reader hands back what it got."""
    await put(store, "0", project="long")
    last = 2**31 - 3
    await behind.newest("long", last)
    for n in range(1, 7):
        await put(store, str(n), project="long")
    found: list[str] = []
    more = True
    while more:
        _, page = await store.read_journal(
            tenant="t1", project="long", after=last, limit=2
        )
        found += [entry["task"] for entry in page["found"]]
        numbers = [page["last"], page["newest"], *(e["number"] for e in page["found"])]
        assert {type(n) for n in numbers} == {int}, "the driver's type is handed out"
        last, more = page["last"], page["more"]
    assert found == [str(n) for n in range(1, 7)], found
    assert last == page["newest"] == 2**31 + 3


@check
async def what_one_read_answers_is_of_one_moment(store: Any) -> None:
    """A task comes after the read took the newest number, and before it reads its page."""
    await put(store, "a", project="moment")
    real = RUNTIME.Transaction.page

    async def late(transaction: Any, *given: Any) -> Any:
        RUNTIME.Transaction.page = real
        await put(store, "b", project="moment")
        return await real(transaction, *given)

    RUNTIME.Transaction.page = late
    _, page = await store.read_journal(tenant="t1", project="moment", after=0, limit=9)
    assert (len(page["found"]), page["newest"], page["last"]) == (1, 1, 1), page
    _, page = await store.read_journal(tenant="t1", project="moment", after=0, limit=9)
    assert (len(page["found"]), page["newest"], page["last"]) == (2, 2, 2), page


@check
async def what_is_no_position_starts_nothing_over(store: Any) -> None:
    await put(store, "a", project="place")
    for wrong in ({"after_project": "place"}, {"after_task": "a"}):
        try:
            await store.list_chosen(tenant="t1", state="new", kinds=["k"], **wrong)
        except ValueError as exc:
            assert "no position" in str(exc)
        else:
            raise AssertionError(f"{wrong}: half a position was taken for one")
    for wrong in ("\0", "\ud800", 7):
        try:
            await store.list_open(tenant="t1", project="place", limit=1, after=wrong)
        except ValueError as exc:
            assert "no position" in str(exc)
        else:
            raise AssertionError(f"{wrong!r} was taken for a position")
    # A text that no row has is a place all the same.
    _, page = await store.list_open(tenant="t1", project="place", limit=1, after="")
    assert [t["task"] for t in page["found"]] == ["a"]


@check
async def a_page_costs_what_a_page_costs(store: Any) -> None:
    """Thirty open tasks among thirty thousand. The server reads a page of them, and no other row."""
    await behind.many("large", 30_000, 30)
    assert len(sum(await opened(store, "large"), [])) == 30
    for after in ("", "015000", "029000"):
        (plan,) = task_store._LIST_OPEN["pages"]
        seen = await behind.looked_at(plan, ["t1", "large", after, 4])
        assert seen <= 4, f"after {after!r}: {seen} rows were read for a page of 3"
    journal = task_store._READ_JOURNAL["pages"][0]
    assert await behind.looked_at(journal, ["t1", "journal", 100, 8]) <= 8


@check
async def the_order_is_asked_for_and_not_a_gift_of_the_index(store: Any) -> None:
    await behind.drop_indexes()
    assert sum(await opened(store, "odd"), []) == sorted(ODD)


async def main() -> dict[str, str]:
    await behind.prepare()
    database = RUNTIME.Database(SERVICE, connections=12)
    store = task_store.TaskStore(database)
    real = RUNTIME.Transaction.page

    async def counted_rows(transaction: Any, *given: Any) -> Any:
        found = await real(transaction, *given)
        assert len(found) <= given[-1], "more rows were fetched than asked for"
        return found

    RUNTIME.Transaction.page = counted_rows
    await database.startup()
    found = {}
    for name, function in CHECKS.items():
        try:
            await asyncio.wait_for(function(store), 60)
            found[name] = "ok"
        except Exception:
            found[name] = traceback.format_exc()[-1500:]
    await database.shutdown()
    return found


if __name__ == "__main__":
    print(json.dumps(asyncio.run(main())))
