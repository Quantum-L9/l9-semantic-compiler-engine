"""The scripts of ``store-upgrade`` on a real PostgreSQL (docs/adr/0052).

``tests/store_upgrade_checks.py`` has the checks that both databases share. The owner of the database here is no
superuser, so row security holds for it as it does for an owner in earnest. Prerequisites and skips are those of
``tests/test_port_realization_postgres.py``.
"""

from __future__ import annotations

import json
import re
import subprocess
import threading
import time
from collections.abc import Iterator
from typing import Any

import pytest
import store_upgrade_checks as checks
import synthetic_store_upgrade as upgrades
from test_port_realization_postgres import _binaries, server

__all__ = ["server"]
SPACE = "example_tasks"


class Postgres:
    kind, provider = "postgres", "postgresql"

    def __init__(self, server: str, name: str) -> None:
        here = server.replace("dbname=postgres", f"dbname={name}")
        self.owner = f"{here} user=keeper"
        self.superuser = f"{here} user=owner"
        self.service = f"{here} user=service"

    def psql(self, script: str, address: str) -> tuple[bool, str]:
        command = [str(_binaries() / "psql"), "-d", address, "-qAtX"]
        done = subprocess.run(
            [*command, "-v", "ON_ERROR_STOP=1"],
            input=script,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        return done.returncode == 0, done.stdout + done.stderr

    def run(self, script: str) -> tuple[bool, str]:
        return self.psql(script, self.owner)

    def sql(self, statement: str) -> str:
        good, said = self.psql(statement, self.superuser)
        assert good, said
        return said

    def drop(self) -> None:
        self.sql(
            f"SET client_min_messages = error; DROP SCHEMA IF EXISTS {SPACE} CASCADE"
        )

    def make(self, schema: str) -> None:
        self.drop()
        good, said = self.run(schema)
        assert good, said
        good, said = self.run(f"GRANT USAGE ON SCHEMA {SPACE} TO service")
        self.grant()

    def grant(self) -> None:
        good, said = self.run(
            f"GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA {SPACE} TO service"
        )
        assert good, said

    def rows(self, table: str) -> list[dict[str, Any]]:
        said = self.sql(f"SELECT row_to_json(t) FROM {SPACE}.{table} AS t")
        return [json.loads(line) for line in said.splitlines()]

    def shape(self) -> dict[str, Any]:
        """Every table, column, index and rule of the schema, and what the store wrote down."""
        asked = {
            "columns": "SELECT table_name, column_name, data_type, is_nullable"
            f" FROM information_schema.columns WHERE table_schema = '{SPACE}'",
            "indexes": "SELECT regexp_replace(indexdef, 'INDEX \\S+ ON', 'INDEX ON')"
            f" FROM pg_indexes WHERE schemaname = '{SPACE}'",
            "rules": "SELECT tablename, policyname, cmd, qual, with_check"
            f" FROM pg_policies WHERE schemaname = '{SPACE}'",
            "security": "SELECT relname, relrowsecurity, relforcerowsecurity FROM pg_class"
            f" WHERE relnamespace = '{SPACE}'::regnamespace AND relkind = 'r'",
            "lines": f"SELECT digest FROM {SPACE}.l9_store",
        }
        return {k: set(self.sql(q).splitlines()) for k, q in asked.items()}

    def forget(self, line: str) -> None:
        self.sql(f"DELETE FROM {SPACE}.l9_store WHERE digest = '{line}'")

    def write_down(self, line: str) -> None:
        self.sql(f"INSERT INTO {SPACE}.l9_store VALUES ('{line}')")

    def statements(self, said: str) -> list[str]:
        return re.findall(r"INSERT INTO .*?\);", said)

    def receipt(self, operation: str) -> None:
        self.sql(
            f"INSERT INTO {SPACE}.l9_receipt VALUES ('t9', '{operation}', '[\"o\"]', '{{}}')"
        )


@pytest.fixture(scope="module")
def databases(server: str) -> Iterator[Any]:
    psql = [str(_binaries() / "psql"), "-d", f"{server} user=owner", "-qc"]
    subprocess.run([*psql, "CREATE ROLE keeper LOGIN"], check=True)
    yield lambda name: (
        subprocess.run([*psql, f"CREATE DATABASE {name} OWNER keeper"], check=True),
        Postgres(server, name),
    )[1]


@pytest.mark.parametrize("name", checks.CHECKS)
def test_the_scripts(databases, tmp_path, name):
    database = databases(f"u{list(checks.CHECKS).index(name)}")
    with checks.case(database, tmp_path) as given:
        checks.CHECKS[name](given)


def test_a_commit_is_retired(databases, tmp_path):
    checks.a_commit_is_retired(databases("retired"), tmp_path)


def test_an_index_of_a_new_column_comes_after_it(databases, tmp_path):
    database = databases("newcolumn")
    after = upgrades.retired()
    del after.store["records"]["note"]
    with checks.case(database, tmp_path, after=after) as given:
        assert given.add.index("ADD COLUMN") < given.add.index("CREATE INDEX")
        given.ran(given.add)
        made = database.shape()["indexes"]
        database.make(given.upgrade.new.schema)
        assert database.shape()["indexes"] == made


def test_a_number_above_its_counter_is_not_followed(databases, tmp_path):
    """Row security would hide such a row from the owner, and the check would see nothing wrong."""
    database = databases("numbers")
    with checks.case(database, tmp_path, after=upgrades.after(True)) as given:
        old = given.started("old")
        assert old.put("put_task", "o1", "t")[0] == "committed"
        database.sql(f"INSERT INTO {SPACE}.entry VALUES ('t1', 'p', 7, '{{}}')")
        assert "above project.newest" in given.refused(given.add)
        database.sql(f"UPDATE {SPACE}.entry SET project = 'q' WHERE number = 7")
        assert "above project.newest" in given.refused(given.add), "without a counter"
        database.sql(f"DELETE FROM {SPACE}.entry WHERE project = 'q'")
        given.ran(given.add)
        assert given.started("new").put("put_task", "o2", "t")[0] == "committed"


def test_a_script_that_is_cut_off_or_does_not_get_its_turn_changes_nothing(
    databases, tmp_path
):
    database = databases("cut")
    with checks.case(database, tmp_path) as given:
        before, said = database.shape(), []
        for cut in (True, False):
            with subprocess.Popen(
                [str(_binaries() / "psql"), "-d", database.superuser, "-qAtX"],
                stdin=subprocess.PIPE,
                text=True,
            ) as holder:
                assert holder.stdin
                # A commit of a program that hangs.
                holder.stdin.write(
                    f"BEGIN; INSERT INTO {SPACE}.l9_scope VALUES ('t1');\n"
                )
                holder.stdin.flush()
                time.sleep(0.5)
                script = threading.Thread(
                    target=lambda: said.append(database.run(given.add))
                )
                script.start()
                if cut:
                    time.sleep(1)
                    database.sql(
                        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity"
                        " WHERE usename = 'keeper'"
                    )
                script.join()
                holder.stdin.write("ROLLBACK;\n")
                holder.stdin.close()
            good, _ = said[-1]
            assert not good and database.shape() == before
        assert "lock timeout" in said[-1][1]
        given.ran(given.add)


def test_it_does_not_run_inside_a_transaction_of_somebody_else(databases, tmp_path):
    database = databases("inside")
    with checks.case(database, tmp_path) as given:
        given.refused(f"BEGIN;\n{given.add}\nCOMMIT;\n")
