"""What the scripts of ``store-upgrade`` do to a database that holds data (docs/adr/0052).

Each check is the same for both databases. ``tests/test_store_upgrade_postgres.py`` and ``tests/test_store_upgrade_mongodb.py``
give the database: how it is made, how a script is run as its owner does, and what stands in it. The old and the new
program are processes of their own, each with the source that was generated for it.
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import synthetic_store_upgrade as upgrades
import synthetic_task_store as tasks

from l9_semantic_compiler.passes import store_upgrade as su

PROGRAM = Path(__file__).with_name("store_upgrade_program.py")
LINE = 'identity put_task ["tenant", "operation_id"]'


class Running:
    """A program that runs, and answers one command after another."""

    def __init__(self, source: Path, kind: str, address: str) -> None:
        self.process = subprocess.Popen(
            [os.environ["L9_STORE_PYTHON"], str(PROGRAM), kind, address],
            env={"PATH": os.environ["PATH"], "PYTHONPATH": str(source), "TZ": "UTC"},
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )

    def ask(self, *command: Any) -> Any:
        assert self.process.stdin and self.process.stdout
        print(json.dumps(command), file=self.process.stdin, flush=True)
        return json.loads(self.process.stdout.readline())

    def put(self, operation: str, identity: str, task: str, **more: Any) -> Any:
        return self.ask("put", operation, identity, task, more)


class Case:
    """A database that the old declaration made, both programs, and both scripts."""

    def __init__(
        self, database: Any, root: Path, before: Any, after: Any, *retired: str
    ) -> None:
        self.database = database
        self.source = {}
        for name, given in (("old", before), ("new", after)):
            files, _ = tasks.build(given.store, given.called, database.provider)
            for path, raw in files.items():
                (root / name / path).parent.mkdir(parents=True, exist_ok=True)
                (root / name / path).write_bytes(raw)
            (root / name / tasks.SOURCE / "__init__.py").write_text("")
            self.source[name] = root / name / "src"
        self.upgrade = upgrades.compared(before, after, database.provider, *retired)
        self.add, self.retire = su.scripts(self.upgrade).values()
        self.running: list[Running] = []
        database.make(self.upgrade.old.schema)

    def program(self, name: str) -> Running:
        found = Running(self.source[name], self.database.kind, self.database.service)
        self.running.append(found)
        return found

    def started(self, name: str) -> Running:
        found = self.program(name)
        assert found.ask("start") == "started", name
        return found

    def ran(self, script: str) -> str:
        good, said = self.database.run(script)
        assert good, said
        return said

    def refused(self, script: str) -> str:
        """The script says no, and what stands in the database is what stood there."""
        before = self.database.shape()
        good, said = self.database.run(script)
        assert not good, said
        assert self.database.shape() == before
        return said


@contextmanager
def case(
    database: Any, root: Path, before: Any = None, after: Any = None, *retired: str
) -> Iterator[Case]:
    found = Case(
        database,
        root,
        before or upgrades.before(),
        after or upgrades.after(),
        *retired,
    )
    try:
        yield found
    finally:
        for program in found.running:
            program.process.kill()
            program.process.wait()


CHECKS: dict[str, Callable[[Case], None]] = {}


def check(function: Callable[[Case], None]) -> Callable[[Case], None]:
    CHECKS[function.__name__] = function
    return function


@check
def the_old_program_goes_on_and_a_used_identity_stays_used(given: Case) -> None:
    old = given.started("old")
    for n in range(20):
        assert old.put("put_task", f"o{n}", f"t{n}")[0] == "committed"
    assert given.program("new").ask("start") == "refused", "before the script"
    assert old.ask("go_on", "w") == "writing"
    time.sleep(0.3)
    given.ran(given.add)
    new = given.started("new")
    given.database.grant()
    time.sleep(0.3)
    said = old.ask("end")
    assert len(said) > 20 and set(said) <= {"committed", "aborted"}, set(said)
    # Whoever asks again gets the answer that was kept, from either program, and nothing is written.
    for n in range(20):
        for program in (old, new):
            assert program.put("put_task", f"o{n}", f"other{n}")[0] == "known"
    rows = given.database.rows("task")
    assert not [r for r in rows if r["task"].startswith("other")]
    assert len(rows) == 20 + said.count("committed")
    # Each program sees what the other one commits.
    assert new.put("assign_task", "n1", "t1", owner="ann")[0] == "committed"
    assert old.put("put_task", "n2", "t2")[0] == "committed"
    assert new.put("put_task", "n2", "t3")[0] == "known"


@check
def the_old_program_keeps_what_it_does_not_know(given: Case) -> None:
    given.ran(given.add)
    given.database.grant()
    old, new = given.started("old"), given.started("new")
    assert new.put("assign_task", "n1", "t", owner="ann")[0] == "committed"
    assert old.put("put_task", "o1", "t", kind="other")[0] == "committed"
    (row,) = given.database.rows("task")
    assert (row["owner"], row["kind"], row["turns"]) == ("ann", "other", 2), row
    _, page = new.ask("call", "list_open", {"tenant": "t1", "project": "p", "limit": 3})
    assert page["found"][0]["owner"] == "ann", page


@check
def the_second_script_ends_the_old_program(given: Case) -> None:
    assert "did not run here" in given.refused(given.retire)
    given.ran(given.add)
    old = given.started("old")
    given.ran(given.retire)
    assert given.program("old").ask("start") == "refused"
    given.started("new")
    assert old.put("put_task", "o1", "t")[0] == "committed", "one that runs goes on"
    given.ran(given.retire)
    given.started("new")


@check
def a_second_run_and_one_beside_it_change_nothing(given: Case) -> None:
    said: list[tuple[bool, str]] = []
    both = [
        threading.Thread(target=lambda: said.append(given.database.run(given.add)))
        for _ in range(3)
    ]
    for one in both:
        one.start()
    for one in both:
        one.join()
    assert all(good for good, _ in said), said
    shape = given.database.shape()
    assert "added already" in given.ran(given.add)
    assert given.database.shape() == shape
    # It is the database that the new declaration makes from nothing.
    given.database.make(given.upgrade.new.schema)
    made, kept = given.database.shape(), {given.upgrade.old.digest}
    assert {**shape, "lines": shape["lines"] - kept} == made


@check
def another_database_is_left_alone(given: Case) -> None:
    given.database.make(given.upgrade.old.schema.replace(given.upgrade.old.digest, "x"))
    assert "was not made by the declaration" in given.refused(given.add)
    given.database.drop()
    good, said = given.database.run(given.add)
    assert not good and any(
        why in said for why in ("there is no store", "was not made by the declaration")
    ), said


@check
def a_database_that_does_not_say_what_an_identity_means_is_asked_for_it(
    given: Case,
) -> None:
    """The old declaration says it, and that is not enough: the database can be older than it."""
    given.database.forget(LINE)
    said = given.refused(given.add)
    assert "does not say what its identities count within" in said
    (statement,) = given.database.statements(said)
    given.ran(statement)
    given.ran(given.add)


@check
def an_identity_that_counts_within_something_else_stops_it(given: Case) -> None:
    given.database.forget(LINE)
    given.database.write_down('identity put_task ["tenant", "project", "operation_id"]')
    assert "count within something else" in given.refused(given.add)


@check
def receipts_under_the_name_of_a_new_commit_stop_it(given: Case) -> None:
    """Such as those of a commit that was retired and has come back with another meaning."""
    given.database.receipt("assign_task")
    said = given.refused(given.add)
    assert "receipts lie under the name of a new commit" in said
    assert "assign_task" in said


def a_commit_is_retired(database: Any, root: Path) -> None:
    """Its receipts stay and are counted, and nothing of it is taken away."""
    with case(
        database, root, upgrades.after(), upgrades.retired(), "assign_task"
    ) as given:
        old = given.started("old")
        for n in range(3):
            assert old.put("assign_task", f"o{n}", "t", owner="a")[0] == "committed"
        before = database.shape()["lines"]
        said = given.ran(given.add)
        assert "assign_task is retired" in said and "3" in said, said
        assert database.shape()["lines"] - before == {given.upgrade.new.digest}
        assert len(database.rows("l9_receipt")) == 3
        new = given.started("new")
        assert new.put("put_task", "o9", "t")[0] == "committed"
