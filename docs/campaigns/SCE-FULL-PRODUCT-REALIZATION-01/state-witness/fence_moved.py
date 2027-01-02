"""The fence moves between the read and the commit of one state.claim: another caller takes the claim and releases it there.

usage: PYTHONPATH=<node>/src python fence_moved.py <l9-state checkout>
"""

import asyncio

from alike_nine import OBJECT, Clock, InProcessStateStore, Side, bp


async def race(generated):
    side = Side(generated, InProcessStateStore(now=Clock()))
    create = {
        **OBJECT,
        "schema_ref": "s:a",
        "schema_digest": "a" * 64,
        "payload": {"value": 1},
        "operation_id": "create",
        "retention_policy_ref": "r:a",
        "retention_policy_digest": "b" * 64,
    }
    await side.call("state.create", create, "create")
    done = []

    async def claim(key):
        request = {
            **OBJECT,
            "expected_revision": 0,
            "operation_id": key,
            "ttl_seconds": 60,
        }
        return await side.call("state.claim", request, key)

    async def somebody_else():
        if done:
            return
        done.append(True)
        got = await claim("other")
        held = {k: got[k] for k in ("claim_id", "fencing_token")}
        release = {**OBJECT, **held, "operation_id": "gone"}
        await side.call("state.release", release, "gone")

    owner, name = (
        (bp.StateRecordsAdapter, "read_fence")
        if generated
        else (InProcessStateStore, "get_operation")
    )
    read = getattr(owner, name)

    async def interrupted(*args, **kwargs):
        said = await read(*args, **kwargs)
        await somebody_else()
        return said

    setattr(owner, name, interrupted)
    try:
        return [await claim("mine") for _ in range(2)]
    finally:
        setattr(owner, name, read)


SHOWN = ("status", "code", "retry_class", "fencing_token")
for generated in (False, True):
    answers = asyncio.run(race(generated))
    for turn, said in zip(("first", "again"), answers, strict=True):
        print("generated" if generated else "own", turn, [said.get(k) for k in SHOWN])
