"""The store of one built side of Advertising-Bot on a real PostgreSQL, with a failure put into it.

Started by ``transfer.py`` with the interpreter of the run. It loads the product's own
``authoring/run_on_postgres.py`` from a checkout of its commit and changes nothing in it: every call
of the two stored ports is answered by the product's port in memory and by the generated store.

  store_witness.py run <product> <side> <postgres bin> <fault> <judge> <result.json>
  store_witness.py fill <product> <side> <postgres bin> <socket folder> <kept.json> <witness>
  store_witness.py reopen <product> <side> <postgres bin> <socket folder> <kept.json>
  store_witness.py write_down <product> <side> <postgres bin> <socket folder> <kept.json> <log>
  store_witness.py changed <product> <side> <postgres bin> <socket folder> <kept.json>

fault  none | lost     every third COMMIT of a write takes effect and its connection dies
       unsent          every third dies before its COMMIT is sent
       restart         the server is killed and started again after every tenth took effect
judge  compare         the answers of both are compared, the operation goes on with the one in memory
       served          the operation goes on with the answer of the generated store, and with silence
                       where that store raised; the product's witness judges what comes of it
"""

from __future__ import annotations

import importlib.util
import json
import multiprocessing
import sys
import time
from pathlib import Path
from typing import Any

FLOW = "flow.from_settings_to_the_end_of_the_watch"
# Three witnesses on one worker, because a restart takes the connections of all workers.
RESTARTED = (
    FLOW,
    "duplicate.every_operation",
    "approval.a_second_one_replaces_nothing",
)
EVERY = {"none": 0, "lost": 3, "unsent": 3, "restart": 10}


class Fault:
    """What dies, and how often it did. The count starts again with every witness."""

    kind = "none"
    server: Any = None
    commits = hits = 0
    told: dict[int, Any] = {}
    by_operation: dict[str, int] = {}
    operation = ""


def product_harness(product: str, side: str) -> Any:
    path = Path(product) / "authoring" / "run_on_postgres.py"
    sys.path[:0] = [side, str(Path(product) / "spec/service/witnesses")]
    spec = importlib.util.spec_from_file_location("run_on_postgres", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["run_on_postgres"] = module
    spec.loader.exec_module(module)
    return module


def restart(harness: Any) -> None:
    import psycopg

    server = Fault.server
    options = (
        f"-k {server.home} -c listen_addresses='' -c fsync=off -c max_connections=60"
    )
    data, log = server.home / "data", server.home / "log"
    server.run("pg_ctl", "-D", data, "-m", "immediate", "-w", "stop")
    server.run("pg_ctl", "-D", data, "-w", "-o", options, "-l", log, "start")
    side = harness.SIDES["one"]
    side.owner.close()
    side.owner = psycopg.connect(
        f"host={server.home} dbname=w0 user=owner", autocommit=True
    )


def let_commits_die(harness: Any) -> None:
    import psycopg

    leave = psycopg.AsyncTransaction.__aexit__

    async def dying(self: Any, kind: Any, error: Any, trace: Any) -> Any:
        if kind is None and not self.force_rollback:
            cursor = await self.connection.execute(
                "SELECT pg_current_xact_id_if_assigned() IS NOT NULL AS wrote"
            )
            if (await cursor.fetchone())["wrote"]:
                Fault.commits += 1
                if Fault.commits % EVERY[Fault.kind] == 0:
                    Fault.hits += 1
                    at = Fault.operation
                    Fault.by_operation[at] = Fault.by_operation.get(at, 0) + 1
                    if Fault.kind != "unsent":
                        await leave(self, kind, error, trace)
                    if Fault.kind == "restart":
                        restart(harness)
                    self.connection.pgconn.finish()
                    raise psycopg.OperationalError("the connection died (injected)")
        return await leave(self, kind, error, trace)

    if Fault.kind != "none":
        psycopg.AsyncTransaction.__aexit__ = dying  # type: ignore[method-assign]


def watch(harness: Any, served: bool) -> None:
    """Know which operation is asked, and hand on the answer of the store when it is the one served."""
    answer, in_step = harness.Side.answer, harness.InStep

    def named(self: Any, world: Any, port: str, operation: str, given: Any) -> Any:
        Fault.operation = operation
        told = answer(self, world, port, operation, given)
        if served:
            Fault.told[id(given)] = told
        return told

    class Served(in_step):  # type: ignore[misc, valid-type]
        def __await__(self) -> Any:
            in_memory = yield from super().__await__()
            told = Fault.told.pop(
                id(self.given), in_memory
            )  # a port that is down is not asked
            if told is None and in_memory is not None:
                raise ConnectionError("the generated store gave no answer")
            return told

    harness.Side.answer = named
    if served:
        harness.InStep = Served


def begin(harness: Any, dsn: str, side: str, numbers: Any) -> None:
    harness.start(dsn, side, numbers)


def one(job: tuple[str, bool]) -> dict[str, Any]:
    name, served = job
    harness = sys.modules["run_on_postgres"]
    Fault.commits = Fault.hits = 0
    Fault.told, Fault.by_operation = {}, {}
    begun = time.time()
    _, error, calls, _ = harness.run_one(name)
    differing = len(harness.SIDES["one"].differing)
    if served and differing and error and "answers differ" in error:
        # The harness reports the first difference before the witness; here the witness judges.
        error = None
    return {
        "witness": name,
        "failed": bool(error),
        "error": (error or "")[:200],
        "calls": calls,
        "differing": differing,
        "writes": Fault.commits,
        "faults": Fault.hits,
        "by_operation": Fault.by_operation,
        "seconds": round(time.time() - begun, 1),
    }


def run(
    product: str, side: str, binaries: str, fault: str, judge: str, out: str
) -> None:
    harness = product_harness(product, side)
    from witnesses import WITNESSES  # type: ignore[import-not-found]

    Fault.kind, served = fault, judge == "served"
    names = list(RESTARTED) if fault in ("restart", "unsent") else list(WITNESSES)
    if fault == "restart":
        harness.WORKERS = 1
    if served:
        catch_witness(harness)
    watch(harness, served)
    let_commits_die(harness)
    found = []
    with harness.Server(binaries) as server:
        Fault.server = server
        numbers: Any = multiprocessing.Queue()
        for worker in range(harness.WORKERS):
            numbers.put(worker)
        given = (harness, f"host={server.home}", side, numbers)
        with multiprocessing.get_context("fork").Pool(
            harness.WORKERS, begin, given
        ) as pool:
            found = list(pool.imap_unordered(one, [(n, served) for n in names]))
    found.sort(key=lambda row: str(row["witness"]))
    Path(out).write_text(json.dumps(found, indent=1) + "\n", encoding="utf-8")


def catch_witness(harness: Any) -> None:
    """``run_one`` puts a difference in the place of what the witness said. Served, both are wanted."""
    ask = harness.run_one

    def asked(name: str) -> Any:
        from witnesses import WITNESSES

        said: list[str] = []
        witness = WITNESSES[name]

        def judged() -> None:
            try:
                witness()
            except Exception as failure:
                said.append(f"{type(failure).__name__}: {str(failure)[:300]}")
                raise

        WITNESSES[name] = judged
        try:
            _, _, calls, seconds = ask(name)
        finally:
            WITNESSES[name] = witness
        return name, (said[0] if said else None), calls, seconds

    harness.run_one = asked


def dump(server: Any) -> str:
    """Every row of the two stores, as the server writes them."""
    import subprocess

    command = [*server.user, str(server.binaries / "pg_dump"), "-h", str(server.home)]
    command += ["-U", "owner", "--data-only", "--inserts", "--restrict-key=rows", "w0"]
    done = subprocess.run(command, check=True, capture_output=True, text=True)
    return "\n".join(sorted(done.stdout.splitlines()))


def opened(harness: Any, folder: str, binaries: str) -> Any:
    """A server that is already running, as the harness describes its own."""
    server = object.__new__(harness.Server)
    server.home, server.binaries = Path(folder), Path(binaries)
    import os

    server.user = ["runuser", "-u", "postgres", "--"] if os.geteuid() == 0 else []
    return server


def replay(harness: Any, folder: str, kept: Any) -> list[Any]:
    """Ask the store that stands on the database every kept call again, and give back its answers."""
    import asyncio

    from advertising_bot_service import (  # type: ignore[import-not-found]
        identity_store,
        ledger_store,
        record_store_runtime,
    )

    at = {"now": 0}

    async def read_clock(transaction: Any) -> None:
        transaction.now = at["now"]

    class Sessions:
        async def verify(self, session: str) -> dict[str, str] | None:
            subject = kept["sessions"].get(session)
            return {"sub": subject} if subject else None

    async def ask() -> list[Any]:
        record_store_runtime.Transaction.read_clock = read_clock
        database = record_store_runtime.Database(
            f"host={folder} dbname=w0 user=service", connections=1
        )
        ports = {
            "ledger": ledger_store.LedgerStore(database, settings=harness.SETTINGS),
            "identity": identity_store.IdentityStore(database, credentials=Sessions()),
        }
        await database.startup()  # refuses a database schema that is not its own
        answers = []
        try:
            for call in kept["calls"]:
                at["now"] = call["now"]
                ports["ledger"].settings = call["settings"]
                operation = getattr(ports[call["port"]], call["operation"])
                answers.append(await operation(**call["given"]))
        finally:
            await database.shutdown()
        return answers

    return json.loads(json.dumps(asyncio.run(ask())))


def fill(
    product: str, side: str, binaries: str, folder: str, out: str, witness: str
) -> None:
    """What a witness of the product writes into an empty database, and what this store says to a repeat."""
    harness = product_harness(product, side)
    server, calls = opened(harness, folder, binaries), []
    numbers: Any = multiprocessing.Queue()
    numbers.put(0)
    harness.start(f"host={folder}", side, numbers)
    one_side = harness.SIDES["one"]
    answer = harness.Side.answer

    def noted(self: Any, world: Any, port: str, operation: str, given: Any) -> Any:
        if world is not self.world:
            calls.clear()  # the tables are emptied for a new world
        told = answer(self, world, port, operation, given)
        calls.append(
            json.loads(
                json.dumps(
                    {
                        "port": port,
                        "operation": operation,
                        "given": given,
                        "now": world.now,
                        "settings": self.ledger.settings,
                        "answer": told,
                    }
                )
            )
        )
        return told

    harness.Side.answer = noted
    _, error, _, _ = harness.run_one(witness)
    assert error is None, error
    sessions = one_side.world.sessions
    one_side.loop.run_until_complete(one_side.database.shutdown())
    one_side.owner.close()
    kept = {"calls": calls, "sessions": sessions}
    kept["repeated"] = replay(harness, folder, kept)
    kept["rows"] = dump(server)
    Path(out).write_text(json.dumps(kept), encoding="utf-8")


def reopen(product: str, side: str, binaries: str, folder: str, kept_at: str) -> None:
    """Another store on that database: the same calls with their old identities."""
    harness = product_harness(product, side)
    server = opened(harness, folder, binaries)
    kept = json.loads(Path(kept_at).read_text(encoding="utf-8"))
    assert dump(server) == kept["rows"], "the database is not the one that was filled"
    answers = replay(harness, folder, kept)
    commits = [
        i for i, c in enumerate(kept["calls"]) if c["operation"].startswith("commit_")
    ]
    first = {i: kept["calls"][i]["answer"][0] for i in commits}
    repeats = [i for i in commits if answers[i][0] != first[i]]
    result = {
        "calls": len(answers),
        "commits": len(commits),
        "took_effect_then_and_answered_as_a_repeat_now": len(repeats),
        "commits_answered_as_then": len(commits) - len(repeats),
        "repeat_outcomes": sorted({answers[i][0] for i in repeats}),
        "differing_from_the_old_store": [
            kept["calls"][i]["operation"]
            for i, told in enumerate(answers)
            if told != kept["repeated"][i]
        ],
        "rows_changed": dump(server) != kept["rows"],
        "lines_written_down": kept.get("lines", 0),
    }
    Path(kept_at).with_suffix(".result.json").write_text(
        json.dumps(result, indent=1) + "\n", encoding="utf-8"
    )


def write_down(
    product: str, side: str, binaries: str, folder: str, kept_at: str, log: str
) -> None:
    """Run the statements a store named in its warning, as the owner of the database."""
    import re

    import psycopg

    server = opened(product_harness(product, side), folder, binaries)
    kept = json.loads(Path(kept_at).read_text(encoding="utf-8"))
    named = re.findall(
        r"INSERT INTO \S+ VALUES \('[^']*'\);", Path(log).read_text(encoding="utf-8")
    )
    with psycopg.connect(f"host={folder} dbname=w0 user=owner") as owner:
        for statement in named:
            owner.execute(statement.encode())
    kept |= {"lines": len(named), "rows": dump(server)}
    Path(kept_at).write_text(json.dumps(kept), encoding="utf-8")


def changed(product: str, side: str, binaries: str, folder: str, kept_at: str) -> None:
    """A store whose declaration counts two identities within less, on the data of the one before."""
    harness = product_harness(product, side)
    from advertising_bot_service.record_store_runtime import StoreNotReady

    server = opened(harness, folder, binaries)
    kept = json.loads(Path(kept_at).read_text(encoding="utf-8"))
    kept["calls"] = [c for c in kept["calls"] if c["operation"] == "commit_signal"]
    result: dict[str, Any] = {"commits sent again": len(kept["calls"])}
    try:
        answers = replay(harness, folder, kept)
    except StoreNotReady:
        result |= {"opens the data": False}
    else:
        result |= {"opens the data": True, "answers": sorted({a[0] for a in answers})}
    result["took effect a second time"] = dump(server) != kept["rows"]
    Path(kept_at).with_suffix(".result.json").write_text(
        json.dumps(result, indent=1) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    modes = {
        "run": run,
        "fill": fill,
        "reopen": reopen,
        "write_down": write_down,
        "changed": changed,
    }
    modes[sys.argv[1]](*sys.argv[2:])
