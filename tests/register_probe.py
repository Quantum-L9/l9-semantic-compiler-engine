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
from collections.abc import Awaitable, Callable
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
        headers={"kid": kid or key},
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
async def one_of_many_racing_writers_wins(c: Client) -> None:
    assert await c.keep("race", "0") == "kept"
    said = await asyncio.gather(
        *(c.keep("race", str(n), expected=1) for n in range(20))
    )
    assert sorted(said) == ["kept", *["moved"] * 19], said
    assert (await c.look("race"))["revision"] == 2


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
        "INSERT INTO example_register.entry (scope, name, text, kept_at, kept_by, revision)"
        " VALUES ('everyone', 'open', 'general', 1, 'x', 1)"
    )
    assert await c.keep("open", "own") == "kept"
    found = await c.look("open")
    assert found["open_to_all"] is True and found["text"] == "own", found
    general = await sql(
        "SELECT text FROM example_register.entry WHERE scope = 'everyone'"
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
async def a_lost_answer_is_unknown_and_the_repeat_decides(c: Client) -> None:
    """The connection dies while COMMIT is on its way: once before and once after it took effect."""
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
        assert said == "undecided", (when, said)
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
        cursor = await connection.execute("SELECT count(*) FROM example_register.entry")
        assert await cursor.fetchone() in [(0,), (1,)], (
            "no scope sees at most the shared row"
        )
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
    tokens._read_at = None
    DOWN.append(True)
    try:
        assert await _session(c, token()) == "no_answer"
        before = len(FETCHED)
        assert await _session(c, token()) == "no_answer"
        assert len(FETCHED) == before, "it waits before it asks again"
    finally:
        DOWN.clear()
        tokens._failed_at = None
    assert await _session(c, token()) == "200"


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
        "REGISTER_SETTINGS": json.dumps({"fresh_seconds": 60, "limits": {}}),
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
