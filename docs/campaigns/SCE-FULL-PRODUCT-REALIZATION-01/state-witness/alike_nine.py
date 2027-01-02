"""The nine further actions: the same calls to l9-state's own service and to the generated behavior.

usage: PYTHONPATH=<node>/src python alike_nine.py <l9-state checkout> [mongo] [seed]

The clock of the service is five hours ahead of the store's, so a time shows which of the two it came from. In memory a
time has to be equal. On MongoDB the two sides run on real time, and the whole hours between a time and now are compared.
Not compared: identifiers and the authorization reference, which are each side's own, and ``causation_ref``, which a
contract cannot state.
"""

import asyncio
import collections
import copy
import importlib.util
import json
import random
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from constellation_node_sdk import create_transport_packet
from constellation_node_sdk.runtime.handlers import clear_handlers, get_handler
from l9_state import behavior_ports as bp
from l9_state import service as service_module
from l9_state.adapters.memory import InProcessStateStore
from l9_state.catalog import ConfiguredContractCatalog
from l9_state.cursor import CursorClaims, CursorCodec
from l9_state.digests import request_digest
from l9_state.service import StateService
from l9_state_node import composition as c

root = Path(sys.argv[1])
MONGO = "mongo" in sys.argv
SEED = int(next((a for a in sys.argv[2:] if a.isdigit()), 7))
# The gate module of the checkout still registers every action itself; the node has the one without them.
spec = importlib.util.spec_from_file_location(
    "l9_state.bindings.own_gate", root / "src/l9_state/bindings/gate.py"
)
own = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = own
spec.loader.exec_module(own)
P = "urn:l9:state:port:%s:1.0"


AHEAD = timedelta(hours=5)


class Clock:
    def __init__(self):
        self.at = datetime(2027, 1, 1, tzinfo=UTC)

    def __call__(self):
        return self.at


class Side:
    def __init__(self, generated, store):
        self.generated = generated
        k = ConfiguredContractCatalog()
        k.admit_schema("s:a", "a" * 64, lambda p: isinstance(p.get("value"), int))
        k.admit_schema("s:b", "c" * 64, lambda p: True)
        k.admit_retention("r:a", "b" * 64)
        codec = CursorCodec(b"x" * 32)
        self.service = StateService(store, k, cursor_codec=codec)
        self.store = store
        clear_handlers()
        own.bind_handlers(self.service)
        self.h = {a: get_handler(a) for a in c.ACTIONS}
        if generated:
            ports = {
                P % "Records": bp.StateRecordsAdapter(store),
                P % "ScopeDecisions": bp.ScopeDecisionsAdapter(None),
                P % "ContractAdmission": bp.ContractAdmissionAdapter(k),
                P % "Issuance": bp.IssuanceAdapter(store),
                P % "Cursors": bp.CursorsAdapter(codec),
            }
            for a, f in [
                (g[0], getattr(c, f"_handle_behavior_{n}"))
                for n, g in enumerate(c.GENERATED_BEHAVIOR)
            ]:
                self.h[a] = lambda _t, _p, packet, f=f: f(ports, packet)
        self.claims = {}
        self.names = {}

    async def call(self, action, request, key, who="agent"):
        request = copy.deepcopy(request)
        if request.get("claim_id") == "?":
            request["claim_id"] = self.claims.get(
                (request["scope_ref"], request["object_id"]), "claim.none"
            )
        t = {"org_id": "t1", "actor": who, "on_behalf_of": who, "originator": who}
        packet = create_transport_packet(
            action=action,
            payload=request,
            tenant=t,
            timeout_ms=30000,
            idempotency_key=key if key and key.strip() else None,
        )
        try:
            said = await self.h[action]("t1", request, packet)
        except Exception as e:
            return {"raised": type(e).__name__, "says": str(e)[:90]}
        # A claim identifier is each side's own, so a digest is compared with the one of the request that was sent.
        if "request_digest" in said and said["request_digest"] == request_digest(
            action, {k: v for k, v in request.items()}
        ):
            said = {**said, "request_digest": "of the request"}
        if said.get("status") == "claimed":
            self.claims[request["scope_ref"], request["object_id"]] = said["claim_id"]
        return said

    def plain(self, value):
        """An answer without what is each side's own."""
        if isinstance(value, list):
            return [self.plain(x) for x in value]
        if not isinstance(value, dict):
            return value
        said = {}
        for name, x in sorted(value.items()):
            if name in ("receipt_id", "event_ref", "event_id", "claim_id"):
                said[name] = self.names.setdefault(x, f"#{len(self.names)}")
            elif name == "authorization_ref":
                said[name] = "*"
            elif name.endswith("_at"):
                said[name] = self.time(value, name, datetime.fromisoformat(x))
            elif name != "causation_ref":
                said[name] = self.plain(x)
        return said

    def time(self, value, name, moment):
        if MONGO:
            return round((moment - datetime.now(UTC)) / timedelta(hours=1))
        if not self.generated and name in ("issued_at", "committed_at"):
            # The adapter in memory of l9-state takes the store's clock here. Its operation semantics say the service's,
            # and its MongoDB adapter takes that.
            ended = value.get("status") in ("refused", "conflict")
            if (
                value.get("action") in ("state.tombstone", "state.restore")
                or value.get("event_kind") in ("tombstoned", "restored")
                or (
                    value.get("action")
                    in ("state.claim", "state.renew", "state.release")
                    and ended
                )
            ):
                moment += AHEAD
        return moment.isoformat()


ODD = [
    None,
    True,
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
    2**53,
    2**64,
    "A" * 64,
    ["s:a"] * 21,
    "active",
    3601,
]
V = {"contract_version": "1.0", "scope_ref": "s0"}
OBJECT = {**V, "object_id": "o0"}
BASE = {
    "state.tombstone": {
        **OBJECT,
        "expected_revision": 0,
        "expected_state_digest": "d" * 64,
        "reason_code": "done",
        "operation_id": "b1",
        "claim_id": "c",
        "fencing_token": 1,
    },
    "state.restore": {
        **OBJECT,
        "expected_revision": 1,
        "expected_state_digest": "d" * 64,
        "source_revision": 0,
        "transition_label": "back",
        "operation_id": "b2",
        "claim_id": "c",
        "fencing_token": 1,
    },
    "state.claim": {
        **OBJECT,
        "expected_revision": 9,
        "operation_id": "b3",
        "ttl_seconds": 60,
    },
    "state.renew": {
        **OBJECT,
        "claim_id": "c",
        "fencing_token": 1,
        "operation_id": "b4",
        "ttl_seconds": 60,
    },
    "state.release": {
        **OBJECT,
        "claim_id": "c",
        "fencing_token": 1,
        "operation_id": "b5",
    },
    "state.ack": {**V, "consumer_ref": "agent", "cursor": "x.y", "operation_id": "b6"},
    "state.list": {
        **V,
        "consumer_ref": "agent",
        "schema_refs": ["s:a"],
        "lifecycle": "active",
        "limit": 2,
        "cursor": "x.y",
    },
    "state.events": {**V, "consumer_ref": "agent", "limit": 2, "cursor": "x.y"},
    "state.history": {**OBJECT, "limit": 2, "cursor": "x.y"},
}


async def main():
    rng = random.Random(SEED)
    clock = Clock()
    if not MONGO:
        service_module.durable_now = bp.durable_now = lambda: clock.at + AHEAD
    if MONGO:
        from l9_state.adapters import mongodb
        from l9_state.adapters.mongodb import MongoStateStore
        from l9_state.timestamps import durable_now

        for module in (service_module, mongodb, bp):
            module.durable_now = lambda: durable_now() + AHEAD
        from pymongo import AsyncMongoClient

        uri = "mongodb://127.0.0.1:27117/?directConnection=true"
        client = AsyncMongoClient(uri)
        stores = []
        for n in (f"l9_nine_own_{SEED}", f"l9_nine_gen_{SEED}"):
            await client.drop_database(n)
            s = MongoStateStore.from_uri(uri, n)
            await s.ensure_indexes()
            stores.append(s)
    else:
        stores = [InProcessStateStore(now=clock), InProcessStateStore(now=clock)]
    a, b = Side(False, stores[0]), Side(True, stores[1])
    n = 0
    kinds = collections.Counter()
    differ = collections.Counter()
    first = {}
    cursors = collections.defaultdict(list)

    async def both(action, request, key, what, who="agent"):
        nonlocal n
        x, y = [
            side.plain(await side.call(action, request, key, who)) for side in (a, b)
        ]
        n += 1
        kinds[
            action,
            x.get("status") or x.get("coverage") or x.get("raised"),
            *x.get("reason_codes", ()),
        ] += 1
        if x != y:
            what += " | own raised " + x["raised"] if "raised" in x else ""
            differ[what] += 1
            first.setdefault(what, (x, y))
        for k in ("next_cursor", "resume_event_cursor"):
            if k in x:
                cursors["events" if k[0] == "r" else action[6:]].append(x[k])
        return x

    for o in range(3):
        await both(
            "state.create",
            {
                **OBJECT,
                "object_id": f"o{o}",
                "schema_ref": "s:a",
                "schema_digest": "a" * 64,
                "payload": {"value": o},
                "operation_id": f"c{o}",
                "retention_policy_ref": "r:a",
                "retention_policy_digest": "b" * 64,
            },
            f"c{o}",
            "create",
        )
    for action, base in BASE.items():
        for more, what in [({}, "same"), ({"more": 1}, "one member more")]:
            await both(
                action, {**base, **more}, base.get("operation_id"), f"{action} {what}"
            )
        for field in base:
            await both(
                action,
                {k: v for k, v in base.items() if k != field},
                base.get("operation_id"),
                f"{action}.{field} left out",
            )
            for odd in ODD if not MONGO else ODD[:13:3]:
                await both(
                    action,
                    {**base, field: odd},
                    odd
                    if field == "operation_id" and isinstance(odd, str) and odd
                    else base.get("operation_id"),
                    f"{action}.{field}={json.dumps(odd)[:24]}",
                )
    # A signed cursor from ahead of the journal: a codec with the same secret gave it out over another database.
    codec = a.service._cursors
    scope, mine = codec.scope_binding("t1", "s0"), codec.consumer_binding("agent")
    ahead = codec.issue(CursorClaims("events", scope, 10**6, consumer_binding=mine))
    later = codec.issue(
        CursorClaims("history", scope, 10**6, object_binding=codec.object_binding("o0"))
    )
    await both(
        "state.ack",
        {**V, "consumer_ref": "agent", "cursor": ahead, "operation_id": "ahead"},
        "ahead",
        "ack ahead",
    )
    await both(
        "state.events",
        {**V, "consumer_ref": "agent", "limit": 2, "cursor": ahead},
        None,
        "events ahead",
    )
    await both(
        "state.history", {**OBJECT, "limit": 2, "cursor": later}, None, "history ahead"
    )
    past = []
    for k in range(700 if MONGO else 9000):
        o, s, opid = f"o{rng.randrange(6)}", f"s{rng.randrange(2)}", f"op{k}"
        key = {**V, "object_id": o, "scope_ref": s}
        who = "agent" if rng.random() < 0.9 else "other"
        now = [await side.store.get_revision("t1", s, o) for side in (a, b)]
        claim = (
            await a.store.get_claim("t1", s, o)
            if not MONGO
            else await a.store._claims.find_one(
                {"tenant_org_id": "t1", "scope_ref": s, "object_id": o}
            )
        )
        rev = now[0].state_ref.revision if now[0] else 0
        digest = now[0].state_ref.state_digest if now[0] else "d" * 64
        token = (
            (claim.fencing_token if not MONGO else claim["fencing_token"])
            if claim
            else None
        )
        rev += rng.choice([0] * 9 + [1])
        digest = digest if rng.random() < 0.95 else "e" * 64
        fence = (
            {}
            if rng.random() < (0.25 if token else 0.9)
            else {
                "claim_id": "?" if rng.random() < 0.9 else "claim.x",
                "fencing_token": max(1, (token or 1) + rng.choice([0] * 9 + [1])),
            }
        )
        held = {
            "claim_id": "?" if rng.random() < 0.95 else "claim.x",
            "fencing_token": max(1, (token or 1) - rng.choice([0] * 9 + [1])),
        }
        roll = rng.random()
        limit = rng.choice([1, 2, 3, 200])

        def cur(kind):
            if rng.random() < 0.3 or not cursors[kind]:
                return {}
            given = rng.choice(
                cursors[kind][-40:]
                if rng.random() < 0.95
                else sum(cursors.values(), [])
            )
            return {"cursor": given if rng.random() < 0.95 else given[:-2] + "AA"}

        if roll < 0.12:
            call = (
                "state.create",
                {
                    **key,
                    "schema_ref": "s:a" if rng.random() < 0.8 else "s:b",
                    "schema_digest": "",
                    "payload": {"value": k},
                    "operation_id": opid,
                    "retention_policy_ref": "r:a",
                    "retention_policy_digest": "b" * 64,
                },
                opid,
                who,
            )
            call[1]["schema_digest"] = (
                "a" if call[1]["schema_ref"] == "s:a" else "c"
            ) * 64
        elif roll < 0.22:
            call = (
                "state.transition",
                {
                    **key,
                    "expected_revision": rev,
                    "expected_state_digest": digest,
                    "expected_schema_ref": now[0].state_ref.schema_ref
                    if now[0]
                    else "s:a",
                    "expected_schema_digest": now[0].state_ref.schema_digest
                    if now[0]
                    else "a" * 64,
                    "payload": {"value": k},
                    "transition_label": "l",
                    "operation_id": opid,
                    **fence,
                },
                opid,
                who,
            )
        elif roll < 0.31:
            call = (
                "state.tombstone",
                {
                    **key,
                    "expected_revision": rev,
                    "expected_state_digest": digest,
                    "reason_code": "r",
                    "operation_id": opid,
                    **fence,
                },
                opid,
                who,
            )
        elif roll < 0.43:
            call = (
                "state.restore",
                {
                    **key,
                    "expected_revision": rev,
                    "expected_state_digest": digest,
                    "source_revision": rng.randrange(max(1, rev + 2)),
                    "transition_label": "b",
                    "operation_id": opid,
                    **fence,
                },
                opid,
                who,
            )
        elif roll < 0.53:
            call = (
                "state.claim",
                {
                    **key,
                    "expected_revision": rev,
                    "operation_id": opid,
                    "ttl_seconds": rng.choice([1, 30, 3600]),
                },
                opid,
                who,
            )
        elif roll < 0.59:
            call = (
                "state.renew",
                {
                    **key,
                    **held,
                    "operation_id": opid,
                    "ttl_seconds": rng.choice([1, 30, 3600]),
                },
                opid,
                who,
            )
        elif roll < 0.65:
            call = ("state.release", {**key, **held, "operation_id": opid}, opid, who)
        elif roll < 0.71:
            call = (
                "state.ack",
                {
                    **V,
                    "scope_ref": s,
                    "consumer_ref": "agent",
                    "cursor": "x.y",
                    "operation_id": opid,
                    **cur("events"),
                },
                opid,
                who,
            )
        elif roll < 0.78:
            call = (
                "state.list",
                {
                    **V,
                    "scope_ref": s,
                    "consumer_ref": "agent",
                    "schema_refs": rng.choice(
                        [["s:a"], ["s:a", "s:b"], ["s:b", "s:a"], ["s:z"]]
                    ),
                    "lifecycle": rng.choice(
                        ["active", "active", "tombstoned", "erased"]
                    ),
                    "limit": limit,
                    **cur("list"),
                },
                None,
                who,
            )
        elif roll < 0.87:
            call = (
                "state.events",
                {
                    **V,
                    "scope_ref": s,
                    "consumer_ref": "agent",
                    "limit": limit,
                    **cur("events"),
                },
                None,
                who,
            )
        elif roll < 0.96:
            call = (
                "state.history",
                {**key, "limit": limit, **cur("history")},
                None,
                who,
            )
        elif roll < 0.98 and past:
            call = rng.choice(past[-60:])
        else:
            if MONGO:
                continue
            if rng.random() < 0.8:
                clock.at += timedelta(seconds=rng.choice([1, 20, 31]))
            elif rng.random() < 0.1:
                floor = a.store._scope_seq["t1", s] - rng.randrange(6)
                if floor > 0:
                    [
                        await side.store._trim_events_before_for_test("t1", s, floor)
                        for side in (a, b)
                    ]
            continue
        if call[2]:
            past.append(
                call
                if rng.random() < 0.7
                else (call[0], {**call[1], "scope_ref": "s0"}, call[2], call[3])
            )
        await both(call[0], call[1], call[2], call[0], call[3])
    if MONGO:
        for name, side in (("own", a), ("generated", b)):
            rows = []
            for t in "abc":
                await side.call(
                    "state.create",
                    {
                        **V,
                        "object_id": "race" + t,
                        "schema_ref": "s:a",
                        "schema_digest": "a" * 64,
                        "payload": {"value": 1},
                        "operation_id": "mk" + t,
                        "retention_policy_ref": "r:a",
                        "retention_policy_digest": "b" * 64,
                    },
                    "mk" + t,
                )

                def want(i, kind="race", side=side, t=t):
                    return side.call(
                        "state.claim",
                        {
                            **V,
                            "object_id": "race" + t,
                            "expected_revision": 0,
                            "operation_id": f"{kind}{t}{i}",
                            "ttl_seconds": 60,
                        },
                        f"{kind}{t}{i}",
                    )

                one = await asyncio.gather(*(want(0, "same") for _ in range(12)))
                got = next(x for x in one if x.get("status") == "claimed")
                some = await asyncio.gather(
                    *(want(i) for i in range(6)),
                    side.call(
                        "state.release",
                        {
                            **V,
                            "object_id": "race" + t,
                            "claim_id": got["claim_id"],
                            "fencing_token": 1,
                            "operation_id": "let" + t,
                        },
                        "let" + t,
                    ),
                    *(want(i) for i in range(6, 12)),
                )
                rows.append(
                    (
                        len({x.get("receipt_id") for x in one}),
                        sorted(
                            collections.Counter(
                                (x.get("code") or x["status"])
                                + "".join(x["reason_codes"])
                                for x in some
                            ).items()
                        ),
                        sorted(
                            x["fencing_token"]
                            for x in some
                            if x.get("status") == "claimed"
                        ),
                    )
                )
            print(
                name,
                "12 claims, one id -> receipts; then 12 claims around one release; fences:",
                rows,
            )
    print("calls", n, "different", sum(differ.values()))
    for k, v in sorted(kinds.items(), key=str):
        print("  ", v, *map(str, k))
    for what, k in differ.items():
        print(
            f" {k} x {what}\n     own:       {json.dumps(first[what][0], ensure_ascii=False)[:330]}\n     generated: {json.dumps(first[what][1], ensure_ascii=False)[:330]}"
        )


if __name__ == "__main__":
    asyncio.run(main())
