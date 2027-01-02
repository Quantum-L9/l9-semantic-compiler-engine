"""Runs the synthetic register service against a real PostgreSQL. A script, not a test.

Run by ``tests/test_port_realization_postgres.py`` in an interpreter that has psycopg, PyJWT and cryptography:
``python register_probe.py <dsn of an owner role> <dsn of the service's role>``, with the generated package on
the path. It prints one JSON object: check name -> "ok" or what went wrong.
"""

from __future__ import annotations

import asyncio
import base64
import hmac
import json
import os
import secrets
import sys
import time
import traceback
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

import jwt
import psycopg
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from example_order import access_store, access_token_runtime, register_store
from example_order.asgi import build_app
from example_order.record_store_runtime import Database, StoreNotReady

OWNER, SERVICE = sys.argv[1:]
ISSUER, AUDIENCE = "https://issuer.example/", "https://register.example"
KEYS = {
    "one": rsa.generate_private_key(public_exponent=65537, key_size=2048),
    "two": ec.generate_private_key(ec.SECP256R1()),
}
SETTINGS: dict[str, Any] = {"fresh_seconds": 60, "limits": {}, "mode": "open"}
FETCHED: list[str] = []
DOWN: list[bool] = []
CHECKS: dict[str, Callable[[Any], Awaitable[None]]] = {}


def check(
    function: Callable[[Any], Awaitable[None]],
) -> Callable[[Any], Awaitable[None]]:
    CHECKS[function.__name__] = function
    return function


def _published() -> dict[str, Any]:
    of = {
        "one": (jwt.algorithms.RSAAlgorithm, "RS256"),
        "two": (jwt.algorithms.ECAlgorithm, "ES256"),
    }
    return {
        "keys": [
            {
                **json.loads(algorithm.to_jwk(KEYS[name].public_key())),  # type: ignore[arg-type]
                "kid": name,
                "alg": alg,
                "use": "sig",
            }
            for name, (algorithm, alg) in of.items()
        ]
    }


class _Response:
    def __init__(self, body: bytes) -> None:
        self.body = body

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *_: Any) -> None:
        return None

    def read(self, limit: int) -> bytes:
        return self.body[:limit]

    def read1(self, limit: int) -> bytes:
        found, self.body = self.body[:limit], self.body[limit:]
        return found


class _Issuer:
    def open(self, request: Any, timeout: float) -> _Response:
        FETCHED.append(request.full_url)
        if DOWN:
            raise OSError("down")
        if request.full_url.endswith("/.well-known/openid-configuration"):
            found: Any = {"issuer": ISSUER, "jwks_uri": "https://issuer.example/keys"}
        else:
            found = _published()
        return _Response(json.dumps(found).encode())


def token(
    subject: str = "ada",
    *,
    key: str = "one",
    kid: str | None = None,
    alg: str | None = None,
    typ: str = "JWT",
    crit: list[str] | None = None,
    **claims: Any,
) -> str:
    now = int(time.time())
    body = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": subject,
        "iat": now,
        "exp": now + 300,
        **claims,
    }
    body = {k: v for k, v in body.items() if v is not None}
    return jwt.encode(
        body,
        KEYS[key],
        algorithm=alg or {"one": "RS256", "two": "ES256"}[key],
        headers={
            "kid": kid or key,
            "typ": typ,
            **({"crit": crit, "cap": 1} if crit else {}),
        },
    )


class Client:
    def __init__(self, app: Any) -> None:
        self.app = app

    async def post(self, surface: str, **request: Any) -> tuple[int, Any]:
        sent: list[Any] = []

        async def receive() -> Any:
            return {"type": "http.request", "body": json.dumps(request).encode()}

        async def send(message: Any) -> None:
            sent.append(message)

        scope = {
            "type": "http",
            "path": f"/{surface}",
            "raw_path": f"/{surface}".encode(),
            "method": "POST",
            "headers": [(b"content-type", b"application/json")],
        }
        await self.app(scope, receive, send)
        return sent[0]["status"], json.loads(sent[1]["body"])

    async def keep(
        self,
        name: str,
        text: str = "a",
        *,
        tenant: str = "t1",
        who: str = "ada",
        **more: Any,
    ) -> str:
        more.setdefault("request_id", f"{time.monotonic_ns()}")
        _, answer = await self.post(
            "keep", tenant_ref=tenant, session=token(who), name=name, text=text, **more
        )
        return str(answer["outcome"])

    async def look(
        self, name: str, *, tenant: str = "t1", who: str = "ada"
    ) -> dict[str, Any]:
        _, answer = await self.post(
            "look", tenant_ref=tenant, session=token(who), name=name
        )
        return dict(answer)


async def sql(statement: str, *values: Any) -> list[Any]:
    async with await psycopg.AsyncConnection.connect(
        OWNER, autocommit=True
    ) as connection:
        cursor = await connection.execute(statement, values)
        return await cursor.fetchall() if cursor.description else []


# ── the store ────────────────────────────────────────────────────────────────


@check
async def what_was_kept_is_read(c: Client) -> None:
    detail = {"b": [1, 2.5, None, "\u0000 \u20ac"], "a": 1e300}
    assert await c.keep("first", "hello", detail=detail) == "kept"
    found = await c.look("first")
    assert found["text"] == "hello" and found["detail"] == detail, found
    assert (found["revision"], found["fresh"], found["open_to_all"]) == (
        1,
        True,
        False,
    ), found
    assert found["label"] == "t1/first/1" and found["entries"] == 1, found
    assert abs(found["now"] - time.time()) < 5, found


@check
async def a_repeat_writes_nothing_and_answers_the_same(c: Client) -> None:
    assert await c.keep("again", "x", request_id="r-1") == "kept"
    assert await c.keep("again", "y", request_id="r-1") == "kept"
    found = await c.look("again")
    assert (found["text"], found["revision"]) == ("x", 1), found


@check
async def a_condition_is_compared_with_what_is_stored(c: Client) -> None:
    assert await c.keep("seen", "1") == "kept"
    assert await c.keep("seen", "2") == "moved", (
        "an absent argument needs an absent value"
    )
    assert await c.keep("seen", "2", expected=7) == "moved"
    assert await c.keep("seen", "2", expected=1) == "kept"
    assert (await c.look("seen"))["revision"] == 2
    assert await c.keep("never", "1", expected=1) == "moved"


@check
async def a_window_that_is_over_begins_again(c: Client) -> None:
    async def window() -> tuple[int, int, int]:
        (row,) = await sql(
            "SELECT began, began_nested, used FROM example_register.entry"
            " WHERE scope = 't1' AND name = 'window'"
        )
        return row

    assert await c.keep("window", "1") == "kept"
    first, nested, used = await window()
    assert (nested, used) == (first, 1), (first, nested, used)
    assert await c.keep("window", "2", expected=1) == "kept"
    assert await window() == (first, first, 2)
    # As if the window had begun a second before the last moment at which it is over.
    over = first - SETTINGS["fresh_seconds"] - 1
    await sql(
        "UPDATE example_register.entry SET began = %s, began_nested = %s"
        " WHERE scope = 't1' AND name = 'window'",
        over,
        over,
    )
    assert await c.keep("window", "3", expected=2) == "kept"
    again, nested, used = await window()
    assert again >= first and (nested, used) == (again, 1), (over, again, nested, used)
    # It is a window like the first: the next count goes on in it.
    assert await c.keep("window", "4", expected=3) == "kept"
    assert await window() == (again, again, 2)


@check
async def one_of_many_racing_writers_wins(c: Client) -> None:
    assert await c.keep("race", "0") == "kept"
    said = await asyncio.gather(
        *(c.keep("race", str(n), expected=1) for n in range(20))
    )
    assert sorted(said) == ["kept", *["moved"] * 19], said
    assert (await c.look("race"))["revision"] == 2


@asynccontextmanager
async def another_process() -> AsyncIterator[Any]:
    """The same store on connections of its own, so that only the database stands between the two."""
    database = Database(SERVICE, connections=8)
    store = register_store.RegisterStore(database, settings=SETTINGS)
    await database.startup()
    try:
        yield store
    finally:
        await database.shutdown()


async def commit(
    store: Any, name: str, text: str, tenant: str = "t1", **more: Any
) -> str:
    more.setdefault("request_id", secrets.token_hex(8))
    writes = [("entry", {"text": text}), ("receipt", {"answer": {}})]
    answer = await store.commit_entry(
        tenant_ref=tenant, name=name, writes=writes, **more
    )
    return str(answer[0])


@check
async def one_of_many_racing_processes_wins(c: Client) -> None:
    assert await c.keep("race-2", "0") == "kept"
    async with another_process() as a, another_process() as b:
        for expected in range(1, 11):
            said = await asyncio.gather(
                *(
                    commit(s, "race-2", str(n), expected=expected)
                    for n, s in enumerate((a, b) * 2)
                )
            )
            assert sorted(said) == ["committed", *["moved"] * 3], said
        said = await asyncio.gather(
            *(
                commit(s, "race-3", str(n), request_id="race-3")
                for n, s in enumerate((a, b) * 4)
            )
        )
        assert sorted(said) == ["committed", *["known"] * 7], said


@check
async def a_shared_row_does_not_change_under_a_commit_that_read_it(c: Client) -> None:
    async with another_process() as one, another_process() as other:
        for first, second in (("t1", "everyone"), ("everyone", "t1")):
            loaded, go, load = asyncio.Event(), asyncio.Event(), one._load

            async def held(
                *given: Any, load: Any = load, loaded: Any = loaded, go: Any = go
            ) -> Any:
                found = await load(*given)
                loaded.set()
                await go.wait()
                return found

            one._load = held
            waiting = asyncio.create_task(commit(one, f"held-{first}", "a", first))
            await loaded.wait()
            # Another tenant that reads the same shared row waits only for one that writes it.
            third = asyncio.create_task(commit(other, f"third-{first}", "a", "t3"))
            await asyncio.sleep(0.2)
            late = asyncio.create_task(commit(other, f"late-{second}", "a", second))
            await asyncio.sleep(0.5)
            assert (late.done(), third.done()) == (False, first == "t1"), first
            go.set()
            assert await asyncio.gather(waiting, late, third) == ["committed"] * 3
            one._load = load


@check
async def only_a_named_commit_writes_the_shared_scope(c: Client) -> None:
    plan = register_store._COMMIT_ENTRY
    plan["in_shared_scope"] = False
    try:
        assert await commit(_store(c), "x", "a", "everyone") == "moved"
        assert await commit(_store(c), "x-2", "a", "t1") == "committed"
    finally:
        plan["in_shared_scope"] = True


@check
async def a_function_of_the_product_only_reads(c: Client) -> None:
    plan, asked, kept = register_store._COMMIT_ENTRY, [], []
    count = "SELECT count(*) AS n FROM example_register.entry"

    async def reads(
        tx: Any, parameters: Any, rows: Any, writes: Any, settings: Any
    ) -> Any:
        asked.append(
            (parameters["name"], writes["entry"]["text"], settings["fresh_seconds"])
        )
        kept.append(tx)
        # What it was given is its own: altering it changes neither what is kept nor what counts as a change.
        parameters["name"] = writes["entry"]["text"] = settings["mode"] = "altered"
        if rows["entry"]:
            rows["entry"]["text"] = "b"
        return await tx.fetch_one(count)

    refused = {
        "UPDATE example_register.entry SET text = 'by the way'": ValueError,
        f"{count}; {count}": ValueError,
        "WITH w AS (UPDATE example_register.entry SET text = 'by the way' RETURNING 1)"
        " SELECT * FROM w": psycopg.errors.ReadOnlySqlTransaction,
    }

    async def raised() -> int:
        return int(
            (
                await sql(
                    "SELECT revision FROM example_register.ledger WHERE scope = 't3'"
                )
            )[0][0]
        )

    try:
        plan["queries"] = {"reads": reads}
        assert await commit(_store(c), "function", "a", "t3") == "committed"
        before = await raised()
        said = await commit(_store(c), "function", "b", "t3", expected=1)
        assert said == "committed" and await raised() == before + 1, (
            "a change was hidden"
        )
        assert asked == [("function", "a", 60), ("function", "b", 60)], asked
        assert _store(c).settings["mode"] == "open"
        found = await sql(
            "SELECT name, text FROM example_register.entry WHERE scope = 't3' AND name = 'function'"
        )
        assert found == [("function", "b")], found
        try:
            await kept[0].fetch(count)
        except RuntimeError:
            pass
        else:
            raise AssertionError("a function read on after its operation")
        for statement, problem in refused.items():

            async def writes(tx: Any, *_: Any, statement: str = statement) -> Any:
                return await tx.fetch(statement)

            plan["queries"] = {"writes": writes}
            try:
                said = await commit(_store(c), "function-2", "a", "t3")
            except problem:
                said = "refused"
            assert said == "refused", (statement, said)
    finally:
        plan["queries"] = {}
    found = await sql(
        "SELECT name FROM example_register.entry WHERE text = 'by the way' OR name = 'function-2'"
    )
    assert found == [], found


@check
async def a_first_row_is_a_change_even_with_default_values(c: Client) -> None:
    (absent,) = [
        row[4] for row in register_store._COMMIT_ENTRY["rows"] if row[0] == "entry"
    ]
    revision = "SELECT revision FROM example_register.ledger WHERE scope = 't3'"
    before = await sql(revision)
    absent["text"] = "the default"
    try:
        assert await commit(_store(c), "defaults", "the default", "t3") == "committed"
        assert await sql(revision) == [(before[0][0] + 1,)], (
            "who asks whether it exists was not told"
        )
        assert (
            await commit(_store(c), "defaults", "the default", "t3", expected=1)
            == "committed"
        )
        assert await sql(revision) == [(before[0][0] + 1,)]
    finally:
        del absent["text"]


@check
async def a_stuck_scope_holds_up_no_other(c: Client) -> None:
    async with (
        another_process() as store,
        await psycopg.AsyncConnection.connect(SERVICE, autocommit=True) as stuck,
        stuck.transaction(),
    ):
        await stuck.execute("SELECT set_config('l9.scope', 't1', true)")
        await stuck.execute(
            "SELECT 1 FROM example_register.l9_scope WHERE scope = 't1' FOR UPDATE"
        )
        many = [
            asyncio.create_task(commit(store, f"stuck-{n}", "a")) for n in range(30)
        ]
        await asyncio.sleep(0.3)
        begun = time.monotonic()
        assert await commit(store, "free", "a", "t3") == "committed"
        assert time.monotonic() - begun < 1
        for task in many:
            task.cancel()
        await asyncio.gather(*many, return_exceptions=True)


@check
async def nobody_keeps_the_shared_scope_from_being_written(c: Client) -> None:
    async with (
        another_process() as store,
        another_process() as other,
        await psycopg.AsyncConnection.connect(SERVICE, autocommit=True) as stuck,
    ):
        await stuck.execute("SET idle_in_transaction_session_timeout = '5s'")
        # A tenant whose commits only wait for each other holds up nothing.
        async with stuck.transaction():
            await stuck.execute("SELECT set_config('l9.scope', 't3', true)")
            await stuck.execute(
                "INSERT INTO example_register.l9_scope VALUES ('t3') ON CONFLICT DO NOTHING"
            )
            await stuck.execute(
                "SELECT 1 FROM example_register.l9_scope WHERE scope = 't3' FOR UPDATE"
            )
            waits = asyncio.create_task(commit(other, "waits", "a", "t3"))
            await asyncio.sleep(0.3)
            begun = time.monotonic()
            assert await commit(store, "for-all-1", "a", "everyone") == "committed"
            assert time.monotonic() - begun < 1
        assert await waits == "committed"
        # A process that froze in the middle of a commit is ended by the server, and the write waits for that.
        shared = "SELECT pg_advisory_xact_lock_shared(hashtextextended('example_register.everyone', 0))"
        own = "SELECT 1 FROM example_register.l9_scope WHERE scope = 'everyone' FOR UPDATE"
        for held in (shared, own):
            frozen = await psycopg.AsyncConnection.connect(SERVICE, autocommit=True)
            await frozen.execute("SET idle_in_transaction_session_timeout = '5s'")
            await frozen.execute("BEGIN")
            await frozen.execute("SELECT set_config('l9.scope', 'everyone', true)")
            await frozen.execute(held)
            said = await commit(store, secrets.token_hex(4), "a", "everyone")
            await frozen.close()
            assert said == "committed", (held, said)


@check
async def what_is_configured_wrongly_does_not_start(c: Client) -> None:
    database = Database(SERVICE, connections=1)
    for wrong in (
        {},
        {**SETTINGS, "fresh_seconds": "60"},
        {**SETTINGS, "limits": {"a": True}},
        {**SETTINGS, "fresh_seconds": -1},
        {**SETTINGS, "mode": "opne"},
    ):
        try:
            register_store.RegisterStore(database, settings=wrong)
        except ValueError as problem:
            assert "settings" in str(problem)
        else:
            raise AssertionError(wrong)
    try:
        Database("host=here password=s3cret pass")
    except ValueError as problem:
        assert "cret" not in str(problem) + str(problem.__context__) + str(
            problem.__cause__
        )
    else:
        raise AssertionError("an address nobody can read")


@check
async def one_of_many_racing_repeats_writes(c: Client) -> None:
    said = await asyncio.gather(
        *(c.keep("twice", str(n), request_id="same") for n in range(20))
    )
    assert said == ["kept"] * 20, said
    assert (await c.look("twice"))["revision"] == 1


@check
async def a_counter_is_raised_only_by_a_change(c: Client) -> None:
    before = int((await c.look("first"))["label"].split("/")[2])
    assert await c.keep("first", "hello", expected=1) == "kept"
    assert int((await c.look("first"))["label"].split("/")[2]) == before
    assert await c.keep("first", "other", expected=2) == "kept"
    assert int((await c.look("first"))["label"].split("/")[2]) == before + 1


@check
async def a_name_belongs_to_the_first_tenant(c: Client) -> None:
    assert await c.keep("mine") == "kept"
    assert await c.keep("mine", tenant="t2", who="bob") == "moved"
    assert (await c.look("mine", tenant="t2", who="bob"))["outcome"] == "missing"
    kept = await sql(
        "SELECT count(*) FROM example_register.l9_receipt WHERE scope = 't2'"
    )
    assert kept == [(0,)], kept


@check
async def a_shared_row_is_seen_by_all_and_written_by_none(c: Client) -> None:
    await sql(
        "INSERT INTO example_register.entry (scope, name, text, kept_at, kept_by, began, began_nested, used, revision)"
        " VALUES ('everyone', 'open', 'general', 1, 'x', 1, 1, 1, 1)"
    )
    assert await c.keep("open", "own") == "kept"
    found = await c.look("open")
    assert found["open_to_all"] is True and found["text"] == "own", found
    assert found["revision"] == 2, "its own and the general one"
    assert await c.keep("open", "own", expected=1) == "moved"
    assert await c.keep("open", "own", expected=2) == "kept"
    general = await sql(
        "SELECT text FROM example_register.entry WHERE scope = 'everyone' AND name = 'open'"
    )
    assert general == [("general",)], general


@check
async def what_cannot_be_returned_is_not_written(c: Client) -> None:
    before = await sql("SELECT count(*) FROM example_register.l9_receipt")
    assert await c.keep("bad", "nul \u0000") == "moved"
    said = await _store(c).commit_entry(
        tenant_ref="t1",
        name="bad",
        request_id="bad-1",
        writes=[("entry", {"text": "half \ud800"}), ("receipt", {"answer": {}})],
    )
    assert said == ("moved", {}), said
    for answer in ({"a": float("nan")}, {1: "a"}, {"a": object()}):
        said = await _store(c).commit_entry(
            tenant_ref="t1",
            name="bad",
            request_id="bad-2",
            writes=[
                ("entry", {"text": "a", "detail": answer}),
                ("receipt", {"answer": {}}),
            ],
        )
        assert said == ("moved", {}), (answer, said)
    assert await c.keep(secrets.token_hex(9000)) == "moved", (
        "longer than an index entry"
    )
    assert (await c.look("nul \u0000"))["outcome"] == "missing"
    assert await sql("SELECT count(*) FROM example_register.l9_receipt") == before


@check
async def a_lost_answer_is_asked_for_and_the_repeat_agrees(c: Client) -> None:
    """The connection dies while COMMIT is on its way: once before and once after it took effect.

    The server says what became of it. This store names no answer for a commit that was broken off, so the one
    that had no effect stays undecided, and the repeat decides.
    """
    store = _store(c)
    commit = store._commit

    async def writing(*given: Any) -> Any:
        WRITING.append(True)
        return await commit(*given)

    store._commit = writing
    for when in ("before", "after"):
        WRITING.clear()
        real = psycopg.AsyncTransaction.__aexit__

        async def lose(self: Any, *exc: Any, when: str = when, real: Any = real) -> Any:
            if exc[0] is None and self.connection.autocommit and WRITING:
                WRITING.clear()
                if when == "after":
                    await real(self, *exc)
                await self.connection.close()
                raise psycopg.OperationalError("lost")
            return await real(self, *exc)

        psycopg.AsyncTransaction.__aexit__ = lose  # type: ignore[method-assign]
        try:
            said = await c.keep(f"lost-{when}", "1", request_id=f"lost-{when}")
        finally:
            psycopg.AsyncTransaction.__aexit__ = real  # type: ignore[method-assign]
            WRITING.clear()
        assert said == {"before": "undecided", "after": "kept"}[when], (when, said)
        assert await c.keep(f"lost-{when}", "2", request_id=f"lost-{when}") == "kept"
        assert (await c.look(f"lost-{when}"))["text"] == {"before": "2", "after": "1"}[
            when
        ]
    del store._commit


WRITING: list[bool] = []


def _store(c: Client) -> Any:
    return c.app._ports["example.port/register"]


@check
async def a_killed_backend_is_no_answer_and_the_next_call_works(c: Client) -> None:
    assert await c.keep("killed") == "kept"

    async def kill() -> None:
        await sql(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE usename = 'service'"
        )

    said = await asyncio.gather(*(c.look("killed") for _ in range(8)), kill())
    assert all(
        s is None or s.get("outcome") == "no_answer" or s["text"] == "a" for s in said
    ), said
    assert (await c.look("killed"))["text"] == "a"


@check
async def the_database_itself_keeps_tenants_apart(c: Client) -> None:
    async with await psycopg.AsyncConnection.connect(
        SERVICE, autocommit=True
    ) as connection:
        cursor = await connection.execute(
            "SELECT DISTINCT scope FROM example_register.entry"
        )
        assert await cursor.fetchall() == [("everyone",)], "what everybody may read"
        async with connection.transaction():
            await connection.execute("SELECT set_config('l9.scope', 't2', true)")
            cursor = await connection.execute(
                "SELECT count(*) FROM example_register.entry WHERE scope = 't1'"
            )
            assert await cursor.fetchone() == (0,)
            cursor = await connection.execute(
                "UPDATE example_register.entry SET text = 'stolen'"
            )
            assert cursor.rowcount == 0
        try:
            async with connection.transaction():
                await connection.execute("SELECT set_config('l9.scope', 't2', true)")
                await connection.execute(
                    "INSERT INTO example_register.taken VALUES ('t1', 'x')"
                )
        except psycopg.errors.InsufficientPrivilege:
            return
        raise AssertionError("a row of another tenant was written")


@check
async def it_starts_only_on_its_own_schema_and_a_bound_role(c: Client) -> None:
    async def starts(dsn: str, digest: str) -> bool:
        database = Database(dsn, connections=1)
        database.expect("example_register", digest)
        try:
            await database.startup()
        except StoreNotReady:
            return False
        await database.shutdown()
        return True

    good = register_store.RegisterStore.DIGEST
    assert await starts(SERVICE, good)
    assert not await starts(SERVICE, "sha256:other")
    assert not await starts(OWNER, good), "a superuser is not bound by row security"


# ── who the caller is ────────────────────────────────────────────────────────


async def _session(c: Client, session: Any) -> str:
    status, answer = await c.post(
        "look", tenant_ref="t1", session=session, name="first"
    )
    return str(answer.get("outcome", status))


@check
async def a_genuine_token_of_either_key_signs_in(c: Client) -> None:
    assert await _session(c, token()) == "200"
    assert await _session(c, token(key="two")) == "200"
    assert await _session(c, token(aud=["https://other.example", AUDIENCE])) == "200"
    for kind in ("at+jwt", "application/at+jwt"):
        assert await _session(c, token(typ=kind)) == "200"


def _headed(header: Any, body: str) -> str:
    head = base64.urlsafe_b64encode(json.dumps(header).encode()).rstrip(b"=")
    return f"{head.decode()}.{body}."


def _forged(public: bytes, body: str) -> str:
    """An HS256 token whose secret is what everybody can read."""
    head = base64.urlsafe_b64encode(
        json.dumps({"alg": "HS256", "kid": "one"}).encode()
    ).rstrip(b"=")
    text = head + b"." + body.encode()
    mac = base64.urlsafe_b64encode(hmac.new(public, text, "sha256").digest()).rstrip(
        b"="
    )
    return (text + b"." + mac).decode()


@check
async def no_other_token_does(c: Client) -> None:
    now = int(time.time())
    published = _published()["keys"][0]
    head = base64.urlsafe_b64encode(
        json.dumps({"alg": "none", "kid": "one"}).encode()
    ).rstrip(b"=")
    body = token().split(".")[1]
    refused = {
        "expired": token(exp=now - 60),
        "no expiry": token(exp=None),
        "no issue time": token(iat=None),
        "not yet": token(nbf=now + 600),
        "other issuer": token(iss="https://evil.example/"),
        "other audience": token(aud="https://other.example"),
        "no audience": token(aud=None),
        "no subject": token(sub=None),
        "empty subject": token(sub=""),
        "unknown key": token(kid="three"),
        "another key's name": token(kid="two"),
        "another algorithm": token(alg="RS512"),
        "unsigned": f"{head.decode()}.{body}.",
        "an algorithm that is a list": _headed({"alg": ["RS256"], "kid": "one"}, body),
        "an algorithm that is an object": _headed({"alg": {}, "kid": "one"}, body),
        "a critical header nobody knows": token(crit=["cap"]),
        "a token that ends a session": token(typ="logout+jwt"),
        "signed with the public key": _forged(json.dumps(published).encode(), body),
        "changed": token()[:-6] + "AAAAAA",
        "no token": "",
        "text": "ada",
        "too long": "a" * 20000,
        "not ascii": "é.é.é",
    }
    for name, session in refused.items():
        assert await _session(c, session) == "closed", name


@check
async def a_role_is_read_for_every_call_and_for_its_tenant(c: Client) -> None:
    assert await c.keep("role", who="cid") == "closed", "a reader does not write"
    assert (await c.look("first", who="cid"))["text"] == "other"
    assert (await c.look("first", tenant="t2"))["outcome"] == "closed", (
        "a role of another tenant"
    )
    await sql(
        "UPDATE example_access.role_grant SET active = false WHERE subject = 'cid'"
    )
    assert (await c.look("first", who="cid"))["outcome"] == "closed", (
        "taken away at once"
    )


@check
async def keys_are_read_rarely_and_an_unreachable_issuer_is_no_answer(
    c: Client,
) -> None:
    FETCHED.clear()
    await asyncio.gather(*(_session(c, token(kid=f"invented-{n}")) for n in range(30)))
    assert len(FETCHED) <= 2, FETCHED
    tokens = c.app._ports["example.port/access"]._credentials
    clock = tokens._clock
    DOWN.append(True)
    try:
        for later, answer in ((700, "200"), (1700, "200"), (1900, "no_answer")):
            tokens._clock = lambda later=later: clock() + later
            FETCHED.clear()
            said = await asyncio.gather(*(_session(c, token()) for _ in range(20)))
            assert said == [answer] * 20, (later, said)
            await asyncio.sleep(0.05)
            assert await _session(c, token()) == answer
            assert len(FETCHED) == 1, "one asks for all, and waits before it asks again"
    finally:
        DOWN.clear()
        tokens._clock, tokens._failed_at = clock, None
    assert await _session(c, token()) == "200"


@check
async def a_slow_issuer_is_waited_for_once_and_not_for_ever(c: Client) -> None:
    fetched: list[str] = []
    runtime = access_token_runtime

    def slowly(url: str) -> bytes:
        fetched.append(url)
        time.sleep(1.5)
        raise OSError

    limit, runtime.READ_TIMEOUT_SECONDS = runtime.READ_TIMEOUT_SECONDS, 0.25  # type: ignore[assignment]
    try:
        tokens = runtime.AccessTokens(ISSUER, AUDIENCE, fetch=slowly)
        callers = [asyncio.create_task(tokens.verify(token())) for _ in range(30)]
        await asyncio.sleep(0.05)
        for caller in callers[:29]:
            caller.cancel()
        begun = time.monotonic()
        said = await asyncio.gather(*callers, return_exceptions=True)
        assert isinstance(said[-1], runtime.IssuerUnavailable), said[-1]
        assert time.monotonic() - begun < 1 and len(fetched) == 1, fetched

        # The next reading does not stand in line behind the one that hangs.
        def answers(url: str) -> bytes:
            if url.endswith("configuration"):
                keys = "https://issuer.example/keys"
                return json.dumps({"issuer": ISSUER, "jwks_uri": keys}).encode()
            return json.dumps(_published()).encode()

        tokens._fetch, tokens._failed_at = answers, None
        begun = time.monotonic()
        assert await tokens.verify(token()) and time.monotonic() - begun < 0.4

        class Drips:
            def open(self, request: Any, timeout: float) -> Any:
                return self

            def __enter__(self) -> Any:
                return self

            def __exit__(self, *_: Any) -> None:
                return None

            def read1(self, limit: int) -> bytes:
                time.sleep(0.02)
                return b" "

        opener, runtime._OPENER = runtime._OPENER, Drips()  # type: ignore[assignment]
        begun = time.monotonic()
        try:
            runtime._fetch(ISSUER)
        except TimeoutError:
            assert time.monotonic() - begun < 1
        else:
            raise AssertionError("it read for ever")
        finally:
            runtime._OPENER = opener
    finally:
        runtime.READ_TIMEOUT_SECONDS = limit


@check
async def an_entry_that_is_no_key_takes_no_other_away(c: Client) -> None:
    def fetch(url: str) -> bytes:
        broken = [
            {"kty": "oct", "kid": "b"},
            {"kty": "RSA", "kid": "c", "alg": ["RS256"]},
            7,
        ]
        found = {"keys": [*broken, *_published()["keys"]]}
        if url.endswith("configuration"):
            found = {"issuer": ISSUER, "jwks_uri": "https://issuer.example/keys"}
        return json.dumps(found).encode()

    tokens = access_token_runtime.AccessTokens(ISSUER, AUDIENCE, fetch=fetch)
    claims = await tokens.verify(token())
    assert claims and claims["sub"] == "ada"


@check
async def a_port_without_a_provider_answers_nothing(c: Client) -> None:
    status, answer = await c.post("count", tenant_ref="t1", session=token())
    assert (status, answer) == (503, {"outcome": "no_answer"}), (status, answer)


# ── the run ──────────────────────────────────────────────────────────────────


async def main() -> dict[str, str]:
    for module in (register_store, access_store):
        await sql("\n".join(module.DATABASE_SCHEMA))
    for schema in ("example_register", "example_access"):
        await sql(f"GRANT USAGE ON SCHEMA {schema} TO service")
        await sql(
            f"GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA {schema} TO service"
        )
    for grant in (("t1", "ada"), ("t2", "bob")):
        for role in ("writer", "reader"):
            await sql(
                "INSERT INTO example_access.role_grant (scope, subject, role, active) VALUES (%s, %s, %s, true)",
                *grant,
                role,
            )
    await sql(
        "INSERT INTO example_access.role_grant (scope, subject, role, active) VALUES ('t1', 'cid', 'reader', true)"
    )
    access_token_runtime._OPENER = _Issuer()  # type: ignore[assignment]
    os.environ |= {
        "DATABASE_URL": SERVICE,
        "TOKEN_ISSUER": ISSUER,
        "TOKEN_AUDIENCE": AUDIENCE,
        "REGISTER_SETTINGS": json.dumps(SETTINGS),
    }
    app = build_app()
    said: list[str] = []
    waiting: asyncio.Queue[Any] = asyncio.Queue()
    await waiting.put({"type": "lifespan.startup"})

    async def send(message: Any) -> None:
        said.append(message["type"])

    life = asyncio.create_task(app({"type": "lifespan"}, waiting.get, send))
    while not said:
        await asyncio.sleep(0.01)
    assert said == ["lifespan.startup.complete"], said
    found = {}
    client = Client(app)
    for name, function in CHECKS.items():
        try:
            await asyncio.wait_for(function(client), 60)
            found[name] = "ok"
        except Exception:
            found[name] = traceback.format_exc()[-1500:]
    await waiting.put({"type": "lifespan.shutdown"})
    await life
    found["it_stops"] = "ok" if said[-1] == "lifespan.shutdown.complete" else str(said)
    return found


print(json.dumps(asyncio.run(main()), indent=1))
