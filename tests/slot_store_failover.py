"""What the generated MongoDB store says while its server has lost the majority, and what is true afterwards. A script.

Run by ``tests/test_slot_store_mongodb.py``: ``python slot_store_failover.py <plain|kept> <container> <container>
<container>``, three members of one replica set ``rs0``, with the sources of the product and of its compiled node on the path. The first of
them is the primary. It is cut off from the other two, asked, and replaced by one of them, which never heard of what it
did meanwhile. Prints one JSON object: what was asked -> what was said.
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from typing import Any

from example_slots import slot_store
from example_slots.adapters import FixedClock
from example_slots.document_store_runtime import Database
from example_slots_node.behavior_slot_reconcile import behavior_slot_reconcile
from example_slots_node.behavior_slot_revise import behavior_slot_revise
from pymongo import AsyncMongoClient
from pymongo.errors import PyMongoError
from slot_store_mongo import Behind

VARIANT, *MEMBERS = sys.argv[1:]
BUDGET = {"budget_ms": 3000} if VARIANT == "kept" else {}
PORT, CLOCK = "example.port/slot-store", "example.port/clock"
BODY = [("receipt", {"request_digest": "a" * 64, "body": {"said": 1}})]
GIVEN = {"tenant": "t1", "operation_id": "cut-off", "request_digest": "a" * 64}
WRITES = [("slot", {"revision": 2, "content": 1}), ("event", {"body": 1}), *BODY]
REVISION = {**GIVEN, **BUDGET, "slot_id": "s", "expected_revision": 1, "writes": WRITES}


def docker(*command: str) -> str:
    done = subprocess.run(
        ["docker", *command], capture_output=True, text=True, timeout=60, check=True
    )
    return done.stdout.strip()


def address(member: str) -> str:
    where = docker(
        "inspect",
        "-f",
        "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}",
        member,
    )
    return f"mongodb://{where}:27017/?directConnection=true"


async def said(call: Any) -> str:
    """The outcome, or that the call got no answer."""
    try:
        answer = await asyncio.wait_for(call, 20)
    except Exception as exc:
        return f"no answer: {type(exc).__name__}"
    return str(answer[0] if isinstance(answer, tuple) else answer.outcome)


async def revise(store: Any, operation: str) -> str:
    request = {
        "operation_id": operation,
        "slot_id": "s",
        "expected_revision": 1,
        "content": {"a": 1},
    }
    context = {"tenant_ref": "t1", "idempotency_key": operation, **BUDGET}
    ports = {PORT: store, CLOCK: FixedClock()}
    return await said(
        behavior_slot_revise(request=request, context=context, ports=ports)
    )


async def opened(member: str) -> Any:
    store = slot_store.SlotStore(Database(address(member), timeout_seconds=3))
    await store._database.startup()
    return store


async def admin(member: str, *commands: Any) -> None:
    client: Any = AsyncMongoClient(address(member))
    for command in commands:
        await client.admin.command(command)
    await client.close()


async def patience() -> None:
    """Members wait longer than this script runs before they elect another primary by themselves."""
    client: Any = AsyncMongoClient(address(MEMBERS[0]))
    config = (await client.admin.command("replSetGetConfig"))["config"]
    config["settings"]["electionTimeoutMillis"] = 120_000
    config["version"] += 1
    await client.admin.command({"replSetReconfig": config})
    await client.close()


async def take_over(member: str) -> None:
    for _ in range(60):
        try:
            await admin(member, {"replSetStepUp": 1})
        except PyMongoError:
            await asyncio.sleep(
                0.5
            )  # it is not back yet, or still counts on the old one
        else:
            return
    raise AssertionError("no other member took over")


async def main() -> dict[str, str]:
    found = {}
    behind = Behind(address(MEMBERS[0]), address(MEMBERS[0]))
    await behind.prepare(slot_store.DATABASE_SCHEMA)
    await behind.slot("t1", "s")
    store = await opened(MEMBERS[0])
    await patience()
    for member in MEMBERS[1:]:
        docker("kill", member)  # paused, its sockets would still take what it is sent
    found["the first call"] = await said(store.commit_revision(**REVISION))
    found["the same call again"] = await said(store.commit_revision(**REVISION))
    other = {**REVISION, "request_digest": "b" * 64}
    found["another request under its identity"] = await said(
        store.commit_revision(**other)
    )
    fresh = {**REVISION, "operation_id": "fresh"}
    found["another call, for the revision before"] = await said(
        store.commit_revision(**fresh)
    )
    found["a read of its receipt"] = await said(
        store.read_receipt(tenant="t1", operation_id="cut-off")
    )
    reconciled = behavior_slot_reconcile(
        request={"operation_id": "cut-off"},
        context={"tenant_ref": "t1"},
        ports={PORT: store},
    )
    found["the reconciling behavior"] = await said(reconciled)
    found["the behavior"] = await revise(store, "cut-off")
    docker("kill", MEMBERS[0])
    for member in MEMBERS[1:]:
        docker("start", member)
    primary = MEMBERS[1]
    await take_over(primary)
    after = Behind(address(primary), address(primary))
    store = await opened(primary)
    found["what is left"] = json.dumps(await after.effects("cut-off"))
    found["the same call afterwards"] = await said(store.commit_revision(**REVISION))
    found["and once more"] = await said(store.commit_revision(**REVISION))
    return found


print(json.dumps(asyncio.run(main()), indent=1))
