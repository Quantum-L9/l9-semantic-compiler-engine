"""One running program with a generated store, for ``tests/store_upgrade_checks.py``. A script.

``python store_upgrade_program.py <postgres|mongo> <service address>`` with the generated source on the path. Each line it
reads is a JSON list, a command and its arguments, and it answers each with one line of JSON.
"""

from __future__ import annotations

import asyncio
import importlib
import json
import sys
from typing import Any

from example_tasks import task_store

KIND, SERVICE = sys.argv[1:]
RUNTIME = importlib.import_module(
    "example_tasks."
    + ("record_store_runtime" if KIND == "postgres" else "document_store_runtime")
)


class Program:
    def __init__(self) -> None:
        self.database: Any = None
        self.store: Any = None
        self.ended = asyncio.Event()
        self.writing: asyncio.Task[list[Any]] | None = None

    async def start(self) -> str:
        database = RUNTIME.Database(SERVICE, connections=4)
        store = task_store.TaskStore(database)
        try:
            await database.startup()
        except RUNTIME.StoreNotReady:
            return "refused"
        self.database, self.store = database, store
        return "started"

    async def call(self, name: str, given: dict[str, Any]) -> Any:
        return await getattr(self.store, name)(**given)

    async def put(
        self, operation: str, identity: str, task: str, more: dict[str, Any]
    ) -> Any:
        written = {"task": {"state": "new", "kind": "k", **more}}
        if operation == "assign_task":
            written["note"] = {"text": "t"}
        written["receipt"] = {"body": None}
        return await self.call(
            operation,
            {
                "tenant": "t1",
                "operation_id": identity,
                "project": "p",
                "task": task,
                "writes": written,
            },
        )

    async def go_on(self, prefix: str) -> str:
        """Writes one task after another until it is told to end."""

        async def write() -> list[Any]:
            said = []
            while not self.ended.is_set():
                name = f"{prefix}{len(said):05}"
                said.append((await self.put("put_task", name, name, {}))[0])
            return said

        self.writing = asyncio.create_task(write())
        return "writing"

    async def end(self) -> list[Any]:
        self.ended.set()
        assert self.writing is not None
        return await self.writing

    async def stop(self) -> str:
        await self.database.shutdown()
        return "stopped"


async def main() -> None:
    program, loop = Program(), asyncio.get_running_loop()
    while line := await loop.run_in_executor(None, sys.stdin.readline):
        command, *given = json.loads(line)
        try:
            answer = await getattr(program, command)(*given)
        except Exception as exc:
            answer = f"{type(exc).__name__}: {exc}"
        print(json.dumps(answer), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
