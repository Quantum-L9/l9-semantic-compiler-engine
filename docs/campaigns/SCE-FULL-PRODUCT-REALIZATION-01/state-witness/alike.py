"""The same calls to l9-state's own service and to the generated behavior; prints every answer that differs.

usage: PYTHONPATH=<node>/src python alike.py <l9-state checkout> [store]

``store``: the generated MongoDB store against l9-state's own adapter, on the replica set at 127.0.0.1:27117.
"""

import asyncio
import collections
import copy
import importlib.util
import json
import random
import sys
from pathlib import Path

from constellation_node_sdk import create_transport_packet
from constellation_node_sdk.runtime.handlers import clear_handlers, get_handler
from l9_state import behavior_ports as bp
from l9_state.adapters.memory import InProcessStateStore
from l9_state.catalog import ConfiguredContractCatalog
from l9_state.cursor import CursorCodec
from l9_state.service import StateService
from l9_state_node import composition as c

root = Path(sys.argv[1])
# The gate module of the checkout still registers every action itself; the node has the one without them.
spec = importlib.util.spec_from_file_location(
    "l9_state.bindings.own_gate", root / "src/l9_state/bindings/gate.py"
)
own = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = own
spec.loader.exec_module(own)
P = "urn:l9:state:port:%s:1.0"


def catalog():
    k = ConfiguredContractCatalog()
    k.admit_schema("s:a", "a" * 64, lambda p: isinstance(p.get("value"), int))
    k.admit_retention("r:a", "b" * 64)
    return k


MONGO = (
    "mongodb://127.0.0.1:27117/?directConnection=true"
    if "store" in sys.argv[2:]
    else None
)


class Side:
    def __init__(self, generated, store=None):
        store = store or InProcessStateStore()
        k = catalog()
        clear_handlers()
        self.service = StateService(store, k, cursor_codec=CursorCodec(b"x" * 32))
        own.bind_handlers(self.service)
        self.h = {a: get_handler(a) for a in c.ACTIONS}
        if generated:
            ports = {
                P % "Records": store if MONGO else bp.StateRecordsAdapter(store),
                P % "ScopeDecisions": bp.ScopeDecisionsAdapter(None),
                P % "ContractAdmission": bp.ContractAdmissionAdapter(k),
                P % "Issuance": bp.IssuanceAdapter(store),
                P % "Cursors": bp.CursorsAdapter(self.service._cursors),
            }
            for a, f in [
                (g[0], getattr(c, f"_handle_behavior_{n}"))
                for n, g in enumerate(c.GENERATED_BEHAVIOR)
            ]:
                self.h[a] = lambda _t, _p, packet, f=f: f(ports, packet)

    async def call(self, action, request, key, tenant="t1"):
        t = {
            "org_id": tenant,
            "actor": "agent",
            "on_behalf_of": "agent",
            "originator": "agent",
        }
        key = key if key and key.strip() else None
        packet = create_transport_packet(
            action=action,
            payload=request,
            tenant=t,
            timeout_ms=30000,
            idempotency_key=key,
        )
        try:
            return await self.h[action](tenant, request, packet)
        except Exception as e:
            return {"raised": type(e).__name__, "says": str(e)[:80]}


def plain(v, names):
    """Identifiers, instants and the authorization reference are each side's own; everything else has to be equal."""
    if isinstance(v, dict):
        return {
            k: (
                names.setdefault(x, f"#{len(names)}")
                if k in ("receipt_id", "event_ref", "claim_id")
                else "@"
                if k
                in (
                    "issued_at",
                    "recorded_at",
                    "observed_at",
                    "expires_at",
                    "acquired_at",
                    "renewed_at",
                    "released_at",
                )
                else "*"
                if k == "authorization_ref"
                else plain(x, names)
            )
            for k, x in sorted(v.items())
        }
    return [plain(x, names) for x in v] if isinstance(v, list) else v


ODD = [
    None,
    True,
    False,
    0,
    1,
    -1,
    1.0,
    1.5,
    "",
    "0",
    "1",
    " ",
    "a\n",
    "é",
    "x" * 201,
    "x" * 513,
    [],
    {},
    [1],
    {"value": 1},
    2**53,
    2**53 - 1,
    2**64,
    "A" * 64,
]
BASE = {
    "state.create": {
        "contract_version": "1.0",
        "object_id": "o1",
        "scope_ref": "s1",
        "schema_ref": "s:a",
        "schema_digest": "a" * 64,
        "payload": {"value": 1},
        "operation_id": "op1",
        "retention_policy_ref": "r:a",
        "retention_policy_digest": "b" * 64,
    },
    "state.get": {
        "contract_version": "1.0",
        "object_id": "o1",
        "scope_ref": "s1",
        "revision": 0,
    },
}


async def main():
    rng = random.Random(7)
    if MONGO:
        from l9_state import document_store_runtime as rt
        from l9_state.adapters.mongodb import MongoStateStore
        from l9_state.slice_store import StateSliceStore
        from pymongo import AsyncMongoClient

        client = AsyncMongoClient(MONGO)
        for name in ("state_slice", "l9_state_alike"):
            await client.drop_database(name)
        db = client.state_slice
        for name in ("l9_scope", "l9_receipt", "object", "event"):
            await db.create_collection(name)
        await db.l9_store.insert_one({"_id": StateSliceStore.DIGEST})
        theirs = MongoStateStore.from_uri(MONGO, "l9_state_alike")
        await theirs.ensure_indexes()
        database = rt.Database(MONGO)
        ours = StateSliceStore(database)
        await database.startup()
        a, b = Side(False, theirs), Side(True, ours)
    else:
        a, b = Side(False), Side(True)
    na, nb = {}, {}
    n = 0
    kinds = collections.Counter()
    differ = collections.Counter()
    first = {}

    def script():
        for action, base in BASE.items():
            yield action, base, base.get("operation_id"), "same"
            for field in base:
                yield (
                    action,
                    {k: v for k, v in base.items() if k != field},
                    base.get("operation_id"),
                    f"{action}.{field} left out",
                )
                for odd in ODD:
                    yield (
                        action,
                        {**base, field: odd},
                        odd
                        if field == "operation_id" and isinstance(odd, str) and odd
                        else base.get("operation_id"),
                        f"{action}.{field}={json.dumps(odd)[:24]}",
                    )
            yield (
                action,
                {**base, "more": 1},
                base.get("operation_id"),
                f"{action} one member more",
            )
        for k in range(1500 if MONGO else 4000):
            o, s, op = (
                f"o{rng.randrange(12)}",
                f"s{rng.randrange(2)}",
                f"op{rng.randrange(400)}",
            )
            if rng.random() < 0.5:
                r = {
                    **BASE["state.create"],
                    "object_id": o,
                    "scope_ref": s,
                    "operation_id": op,
                    "payload": {
                        "value": rng.choice([1, 2, "x", 2**53 + 1, 1.5]),
                        "n": rng.choice([None, [1, {"é": "\U0001f600"}], 0.1]),
                    },
                    "schema_ref": rng.choice(["s:a"] * 9 + ["s:b"]),
                    "schema_digest": rng.choice(["a" * 64] * 9 + ["c" * 64]),
                    "retention_policy_ref": rng.choice(["r:a"] * 9 + ["r:b"]),
                }
                yield (
                    "state.create",
                    r,
                    op if rng.random() < 0.95 else "other",
                    "random create",
                )
            elif rng.random() < 0.5 and not MONGO:
                roll = rng.random()
                op = "u" + op
                if roll < 0.6:
                    yield (
                        "state.transition",
                        {
                            "contract_version": "1.0",
                            "object_id": o,
                            "scope_ref": s,
                            "expected_revision": "?",
                            "expected_state_digest": "?",
                            "expected_schema_ref": rng.choice(["s:a"] * 9 + ["s:b"]),
                            "expected_schema_digest": "a" * 64,
                            "payload": {"value": rng.choice([1, 2, 3, "x"])},
                            "transition_label": "l",
                            "operation_id": op,
                            **rng.choice(
                                [
                                    {},
                                    {},
                                    {"claim_id": "claim.x", "fencing_token": 1},
                                    {"claim_id": "claim.x"},
                                ]
                            ),
                        },
                        op,
                        "transition",
                    )
                elif roll < 0.8:
                    yield (
                        "state.operation.inspect",
                        {
                            "contract_version": "1.0",
                            "scope_ref": s,
                            "operation_id": rng.choice([op, op[1:], "tt" + op]),
                        },
                        None,
                        "inspect",
                    )
                else:
                    yield (
                        "state.claim",
                        {
                            "contract_version": "1.0",
                            "object_id": o,
                            "scope_ref": s,
                            "expected_revision": "?",
                            "ttl_seconds": 3600,
                            "operation_id": "c" + op,
                        },
                        "c" + op,
                        "claim",
                    )
            elif rng.random() < 0.25 and not MONGO:
                yield (
                    "state.tombstone",
                    {
                        "contract_version": "1.0",
                        "object_id": o,
                        "scope_ref": s,
                        "expected_revision": 0,
                        "expected_state_digest": "?",
                        "reason_code": "done",
                        "operation_id": "t" + op,
                    },
                    "t" + op,
                    "tombstone",
                )
            else:
                yield (
                    "state.get",
                    {
                        "contract_version": "1.0",
                        "object_id": o,
                        "scope_ref": s,
                        **(
                            {"revision": rng.randrange(3)} if rng.random() < 0.5 else {}
                        ),
                    },
                    None,
                    "random get",
                )

    for action, request, key, what in script():
        if action in ("state.tombstone", "state.transition", "state.claim"):
            seen = await a.call(
                "state.get",
                {
                    "contract_version": "1.0",
                    "object_id": request["object_id"],
                    "scope_ref": request["scope_ref"],
                },
                None,
            )
            if "state_ref" not in seen:
                continue
            if request["expected_revision"] == "?":
                request["expected_revision"] = seen["state_ref"][
                    "revision"
                ] + rng.choice([0, 0, 0, 1])
            if "expected_state_digest" in request:
                request["expected_state_digest"] = seen["state_ref"]["state_digest"]
        x, y = (
            plain(await a.call(action, copy.deepcopy(request), key), na),
            plain(await b.call(action, copy.deepcopy(request), key), nb),
        )
        n += 1
        what += " | own raised " + x["raised"] if "raised" in x else ""
        kinds[
            action, x.get("status") or x.get("payload_status") or x.get("raised")
        ] += 1
        if x != y:
            differ[what] += 1
            first.setdefault(what, (x, y))
    if MONGO:

        async def race(side, tag):
            same = await asyncio.gather(
                *(
                    side.call(
                        "state.create",
                        {
                            **BASE["state.create"],
                            "object_id": "race" + tag,
                            "operation_id": "race" + tag,
                        },
                        "race" + tag,
                    )
                    for _ in range(12)
                )
            )
            one = await asyncio.gather(
                *(
                    side.call(
                        "state.create",
                        {
                            **BASE["state.create"],
                            "object_id": "one" + tag,
                            "operation_id": f"one{tag}{i}",
                        },
                        f"one{tag}{i}",
                    )
                    for i in range(12)
                )
            )
            return len({x.get("receipt_id") for x in same}), sorted(
                collections.Counter(
                    x["status"] + "".join(x["reason_codes"]) for x in one
                ).items()
            )

        for name, side in (("own", a), ("generated", b)):
            print(
                "12 at once, one operation id -> receipts; 12 ids, one object:",
                name,
                [await race(side, t) for t in "abc"],
            )
        print(
            "records left:",
            "own",
            await client.l9_state_alike.state_objects.count_documents({})
            if "state_objects" in await client.l9_state_alike.list_collection_names()
            else await client.l9_state_alike.list_collection_names(),
            "generated",
            await db.object.count_documents({}),
            "receipts",
            await db.l9_receipt.count_documents({}),
        )
    print(dict(kinds))
    print("calls", n, "different", sum(differ.values()))
    for what, k in differ.items():
        print(
            f" {k} x {what}\n     own:       {json.dumps(first[what][0], ensure_ascii=False)[:230]}\n     generated: {json.dumps(first[what][1], ensure_ascii=False)[:230]}"
        )


asyncio.run(main())
