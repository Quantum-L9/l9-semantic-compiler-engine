"""What ``tests/slot_store_probe.py`` does to PostgreSQL behind the back of the store under test."""

from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

import psycopg
from example_slots.record_store_runtime import Database


class Behind:
    # COMMIT never arrived, so the server rolled back when the connection closed.
    BEFORE = frozenset({"aborted"})
    COMMITS_A_REFUSAL = False

    def __init__(self, owner: str, service: str) -> None:
        self.owner, self.service = owner, service

    def database(self) -> Database:
        return Database(self.service, connections=8)

    async def sql(self, statement: str, *values: Any) -> list[Any]:
        async with await psycopg.AsyncConnection.connect(
            self.owner, autocommit=True
        ) as connection:
            cursor = await connection.execute(statement, values)
            return await cursor.fetchall() if cursor.description else []

    async def prepare(self, schema: tuple[str, ...]) -> None:
        await self.sql("\n".join(schema))
        await self.sql("GRANT USAGE ON SCHEMA example_slots TO service")
        await self.sql(
            "GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA example_slots TO service"
        )

    async def slot(self, tenant: str, slot_id: str, state: str = "open") -> None:
        await self.sql(
            "INSERT INTO example_slots.slot (scope, slot_id, state, revision, content)"
            " VALUES (%s, %s, %s, 1, 'null')",
            tenant,
            slot_id,
            state,
        )

    async def held(self, tenant: str, slot_id: str) -> tuple[int, str]:
        (row,) = await self.sql(
            "SELECT revision, state FROM example_slots.slot WHERE scope = %s AND slot_id = %s",
            tenant,
            slot_id,
        )
        return row

    @staticmethod
    def statements(warning: str) -> list[str]:
        """The lines that the statements of a warning write down."""
        line = r'INSERT INTO "example_slots"\.l9_store VALUES \(\'(.*?)\'\);'
        return re.findall(line, warning)

    async def write_down(self, text: str) -> None:
        await self.sql("INSERT INTO example_slots.l9_store VALUES (%s)", text)

    async def forget(self, text: str) -> None:
        await self.sql("DELETE FROM example_slots.l9_store WHERE digest = %s", text)

    async def move(self, slot_id: str, revision: int) -> None:
        await self.sql(
            "UPDATE example_slots.slot SET revision = %s WHERE slot_id = %s",
            revision,
            slot_id,
        )

    async def events(self, prefix: str) -> int:
        (row,) = await self.sql(
            "SELECT count(*) FROM example_slots.event WHERE operation_id LIKE %s",
            f"{prefix}%",
        )
        return int(row[0])

    async def effects(self, operation: str) -> tuple[int, int]:
        """How many events and how many receipts an identity left."""
        (row,) = await self.sql(
            "SELECT (SELECT count(*) FROM example_slots.event WHERE scope = 't1' AND operation_id = %s),"
            " (SELECT count(*) FROM example_slots.l9_receipt WHERE scope = 't1' AND identity = %s)",
            operation,
            json.dumps([operation]),
        )
        return row

    async def cut(self, transaction: Any) -> None:
        await transaction._connection.close()

    def losing(self, when: str) -> Callable[[], None]:
        """The connection dies while the next COMMIT is on its way."""
        real = psycopg.AsyncTransaction.__aexit__
        armed = [True]

        async def lose(transaction: Any, *exc: Any) -> Any:
            connection = transaction.connection
            cursor = await connection.execute("SHOW transaction_read_only")
            reads = (await cursor.fetchone())["transaction_read_only"] == "on"
            if exc[0] is None and not reads and armed:
                armed.clear()
                if when == "after":
                    await real(transaction, *exc)
                await connection.close()
                raise psycopg.OperationalError("lost")
            return await real(transaction, *exc)

        psycopg.AsyncTransaction.__aexit__ = lose  # type: ignore[method-assign]

        def restore() -> None:
            psycopg.AsyncTransaction.__aexit__ = real  # type: ignore[method-assign]
            assert not armed, "nothing was lost"

        return restore

    @asynccontextmanager
    async def holding(self, scope: str) -> AsyncIterator[None]:
        """Another process is in the middle of a commit of *scope*."""
        async with (
            await psycopg.AsyncConnection.connect(self.service, autocommit=True) as one,
            one.transaction(),
        ):
            await one.execute("SELECT set_config('l9.scope', %s, true)", [scope])
            await one.execute(
                "SELECT 1 FROM example_slots.l9_scope WHERE scope = %s FOR UPDATE",
                [scope],
            )
            yield

    @asynccontextmanager
    async def undecided(self) -> AsyncIterator[Any]:
        """What the store knows a transaction by that the server is still at."""
        async with (
            await psycopg.AsyncConnection.connect(self.service, autocommit=True) as one,
            one.transaction(),
        ):
            cursor = await one.execute("SELECT pg_current_xact_id()::text")
            yield (await cursor.fetchone())[0]
