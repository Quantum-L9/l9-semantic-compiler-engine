"""A store that answers with pages, on a real PostgreSQL (docs/adr/0051).

``tests/task_store_probe.py`` asks the store. Its database orders text as a language does, which the pages must not.
Prerequisites and skips are those of ``tests/test_port_realization_postgres.py``.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest
import synthetic_task_store as tasks
from test_port_realization_postgres import _binaries, server

__all__ = ["server"]
PROBE = Path(__file__).with_name("task_store_probe.py")


def run_probe(
    tmp_path: Path, database: str, provider: str, addresses: list[str]
) -> None:
    """Generate the store for *provider* and run every check of the probe on it."""
    tasks.write(tmp_path, provider)
    done = subprocess.run(
        [os.environ["L9_STORE_PYTHON"], str(PROBE), database, *addresses],
        env={
            "PATH": os.environ["PATH"],
            "PYTHONPATH": str(tmp_path / "src"),
            "TZ": "UTC",
        },
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-3000:]
    found = json.loads(done.stdout)
    assert len(found) == 13
    wrong = {k: v for k, v in found.items() if v != "ok"}
    assert not wrong, "\n".join(f"{k}: {v}" for k, v in wrong.items())


@pytest.mark.parametrize("language", ["en-US", "sv-u-kf-upper"])
def test_a_read_answers_with_pages(server, tmp_path, language):
    """In two languages that order the same texts differently: a place means the same in both."""
    name = f"tasks_{language[:2]}"
    psql = [str(_binaries() / "psql"), "-d", f"{server} user=owner", "-qc"]
    create = (
        f"CREATE DATABASE {name} TEMPLATE template0 ENCODING 'UTF8'"
        f" LOCALE_PROVIDER icu ICU_LOCALE '{language}' LOCALE 'C'"
    )
    subprocess.run([*psql, create], check=True)
    here = server.replace("dbname=postgres", f"dbname={name}")
    roles = [f"{here} user={role}" for role in ("owner", "service")]
    run_probe(tmp_path, "postgres", "postgresql", roles)
