"""The scripts of ``store-upgrade`` on a replica set of MongoDB, run by mongosh (docs/adr/0052).

``tests/store_upgrade_checks.py`` has the checks that both databases share. mongosh runs in the container of the server's image,
so docker is needed also where ``L9_MONGO_URI`` names a server. The other prerequisites and skips are those of
``tests/test_slot_store_mongodb.py``. The database ``example_tasks`` is deleted.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from collections.abc import Iterator
from typing import Any

import pytest
import store_upgrade_checks as checks
from test_slot_store_mongodb import IMAGE, _docker, replica_set

__all__ = ["replica_set"]


class Mongo:
    kind, provider = "mongo", "mongodb"

    def __init__(self, address: str, shell: str) -> None:
        self.service, self.shell = address, shell

    def run(self, script: str) -> tuple[bool, str]:
        inside = 'f=$(mktemp); cat > $f.js; mongosh --quiet "$0" $f.js'
        done = subprocess.run(
            ["docker", "exec", "-i", self.shell, "sh", "-c", inside, self.service],
            input=script,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        return done.returncode == 0, done.stdout + done.stderr

    def told(self, expression: str) -> Any:
        good, said = self.run(
            f"const d = db.getSiblingDB('example_tasks'); print(EJSON.stringify({expression}));"
        )
        assert good, said
        return json.loads(said)

    def drop(self) -> None:
        self.told("d.dropDatabase()")

    def make(self, schema: str) -> None:
        self.drop()
        good, said = self.run(schema)
        assert good, said

    def grant(self) -> None:
        """A role of MongoDB has its rights on the whole database."""

    def rows(self, table: str) -> list[dict[str, Any]]:
        return list(self.told(f"d.{table}.find().toArray()"))

    def shape(self) -> dict[str, Any]:
        found = self.told(
            "Object.fromEntries(d.getCollectionNames().map("
            "(name) => [name, d.getCollection(name).getIndexes()]))"
        )
        indexes = {
            json.dumps([n, i], sort_keys=True)
            for n, all_ in found.items()
            for i in all_
        }
        lines = {r["_id"] for r in self.rows("l9_store")}
        return {"collections": set(found), "indexes": indexes, "lines": lines}

    def forget(self, line: str) -> None:
        self.told(f"d.l9_store.deleteOne({{_id: {json.dumps(line)}}})")

    def write_down(self, line: str) -> None:
        self.told(f"d.l9_store.insertOne({{_id: {json.dumps(line)}}})")

    def statements(self, said: str) -> list[str]:
        return re.findall(r"db\.getSiblingDB\(.*?\}\);", said)

    def receipt(self, operation: str) -> None:
        key = {"scope": "t9", "space": operation, "identity": '["o"]'}
        self.told(f"d.l9_receipt.insertOne({json.dumps({'_id': key, 'answer': '{}'})})")


@pytest.fixture(scope="module")
def database(replica_set: str) -> Iterator[Mongo]:
    if shutil.which("docker") is None:
        pytest.skip("mongosh runs in a container, and there is no docker")
    shell = _docker(
        "run", "-d", "--rm", "--network", "host", "--entrypoint", "sleep", IMAGE, "600"
    )
    try:
        yield Mongo(replica_set, shell)
    finally:
        _docker("rm", "-f", shell)


@pytest.mark.parametrize("name", checks.CHECKS)
def test_the_scripts(database, tmp_path, name):
    with checks.case(database, tmp_path) as given:
        checks.CHECKS[name](given)


def test_a_commit_is_retired(database, tmp_path):
    checks.a_commit_is_retired(database, tmp_path)


def test_a_script_that_is_stopped_after_any_step_is_run_again(database, tmp_path):
    with checks.case(database, tmp_path) as given:
        lines = given.add.splitlines()
        steps = [
            n
            for n, line in enumerate(lines)
            if re.match(r"  (write|db\.createCollection|db\.getCollection)\(", line)
        ]
        assert len(steps) == 1 + 3 + 2, "a record, three indexes, a line and the digest"
        for at in steps:
            database.make(given.upgrade.old.schema)
            stopped = [*lines[:at], "  throw new Error('stopped');", *lines[at:]]
            good, said = database.run("\n".join(stopped))
            assert not good and "stopped" in said, said
            old, new = given.program("old"), given.program("new")
            assert old.ask("start") == "started" and new.ask("start") == "refused"
            assert old.put("put_task", "o1", "t")[0] == "committed"
            given.ran(given.add)
            assert new.ask("start") == "started"
            assert new.put("put_task", "o1", "t")[0] == "known"
            assert old.ask("stop") == new.ask("stop") == "stopped"
