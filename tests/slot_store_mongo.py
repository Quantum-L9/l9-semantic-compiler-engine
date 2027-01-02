"""What ``tests/slot_store_probe.py`` does to MongoDB behind the back of the store under test."""

from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

from example_slots.document_store_runtime import Database
from pymongo import AsyncMongoClient
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.errors import AutoReconnect


class Behind:
    # COMMIT never arrived, and the transaction is still open. Asked for again, it takes effect, once.
    BEFORE = frozenset({"committed"})
    # A refusal rests on what was read, and only a COMMIT says that this stays.
    COMMITS_A_REFUSAL = True

    def __init__(self, owner: str, service: str) -> None:
        self.service = service
        self.client: Any = AsyncMongoClient(owner)
        self.slots = self.client.example_slots

    def database(self) -> Database:
        return Database(self.service, connections=8)

    async def prepare(self, schema: tuple[str, ...]) -> None:
        """What mongosh does with the script, for the three statements it has."""
        created, indexed = 0, 0
        for line in schema:
            if found := re.fullmatch(r"db\.createCollection\((.*)\);", line):
                await self.slots.create_collection(json.loads(found[1]))
                created += 1
            elif found := re.fullmatch(
                r"db\.getCollection\((.*?)\)\.createIndex\((.*), {unique: true}\);",
                line,
            ):
                keys = list(json.loads(found[2]).items())
                await self.slots[json.loads(found[1])].create_index(keys, unique=True)
                indexed += 1
            elif found := re.fullmatch(r".*insertOne\({_id: (.*)}\);", line):
                await self.slots.l9_store.insert_one({"_id": json.loads(found[1])})
            else:
                assert line.startswith(("//", "db = db.getSiblingDB(")), line
        assert (created, indexed) in ((4, 0), (5, 1)), (created, indexed)

    async def slot(self, tenant: str, slot_id: str, state: str = "open") -> None:
        await self.slots.slot.insert_one(
            {
                "_id": {"scope": tenant, "slot_id": slot_id},
                "scope": tenant,
                "slot_id": slot_id,
                "state": state,
                "revision": 1,
                "content": "null",
            }
        )

    async def held(self, tenant: str, slot_id: str) -> tuple[int, str]:
        (row,) = await self.slots.slot.find(
            {"scope": tenant, "slot_id": slot_id}
        ).to_list()
        return row["revision"], row["state"]

    @staticmethod
    def statements(warning: str) -> list[str]:
        """The lines that the statements of a warning write down."""
        line = r'db\.getSiblingDB\("example_slots"\)\.getCollection\("l9_store"\)\.insertOne\({_id: (".*?[^\\]")}\);'
        return [json.loads(text) for text in re.findall(line, warning)]

    async def write_down(self, text: str) -> None:
        await self.slots.l9_store.insert_one({"_id": text})

    async def forget(self, text: str) -> None:
        await self.slots.l9_store.delete_one({"_id": text})

    async def move(self, slot_id: str, revision: int) -> None:
        await self.slots.slot.update_one(
            {"slot_id": slot_id}, {"$set": {"revision": revision}}
        )

    async def events(self, prefix: str) -> int:
        wanted = {"operation_id": {"$regex": f"^{prefix}"}}
        return int(await self.slots.event.count_documents(wanted))

    async def effects(self, operation: str) -> tuple[int, int]:
        """How many events and how many receipts an identity left."""
        mine = {"scope": "t1", "operation_id": operation}
        receipt = {"_id.scope": "t1", "_id.identity": json.dumps([operation])}
        return (
            await self.slots.event.count_documents(mine),
            await self.slots.l9_receipt.count_documents(receipt),
        )

    async def cut(self, transaction: Any) -> None:
        """The server forgets the session in the middle of the work."""
        await self._kill(transaction._session)

    async def _kill(self, session: Any) -> None:
        await self.client.admin.command("killSessions", [session.session_id])

    def losing(self, when: str) -> Callable[[], None]:
        """The answer of the next COMMIT does not arrive."""
        real = AsyncClientSession.commit_transaction
        armed = [True]

        async def lose(session: Any) -> None:
            if not armed or not session._transaction.opts.write_concern:
                return await real(session)
            if session in reading:
                return await real(session)
            armed.clear()
            if when == "after":
                await real(session)
            if when == "gone":
                await self._kill(session)
            lost = AutoReconnect("lost")
            lost._add_error_label("UnknownTransactionCommitResult")
            raise lost

        # A transaction that only reads holds no scope, and its COMMIT is not the one to lose.
        reading: list[Any] = []
        begin = Database.transaction

        @asynccontextmanager
        async def noted(database: Any, scope: str, *, writes: bool) -> Any:
            async with begin(database, scope, writes=writes) as transaction:
                if not writes:
                    reading.append(transaction._session)
                yield transaction

        Database.transaction = noted  # type: ignore[method-assign, assignment]
        AsyncClientSession.commit_transaction = lose  # type: ignore[method-assign]

        def restore() -> None:
            AsyncClientSession.commit_transaction = real  # type: ignore[method-assign]
            Database.transaction = begin  # type: ignore[method-assign]
            assert not armed, "nothing was lost"

        return restore

    @asynccontextmanager
    async def holding(self, scope: str) -> AsyncIterator[None]:
        """Another process is in the middle of a commit of *scope*."""
        async with self.client.start_session() as one, await one.start_transaction():
            await self.slots.l9_scope.update_one(
                {"_id": scope}, {"$inc": {"turns": 1}}, session=one
            )
            yield
            await one.abort_transaction()

    @asynccontextmanager
    async def undecided(self) -> AsyncIterator[Any]:
        """What the store knows a transaction by that the server is still at."""

        class StillAtIt:
            async def commit_transaction(self) -> None:
                lost = AutoReconnect("no answer")
                lost._add_error_label("UnknownTransactionCommitResult")
                raise lost

            async def end_session(self) -> None:
                return None

        yield StillAtIt()
