"""What a commit answers with and writes at once, on a real PostgreSQL (docs/adr/0050).

``tests/shelf_store_probe.py`` asks the store. Prerequisites and skips are those of ``tests/test_port_realization_postgres.py``.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import synthetic_shelf_store as shelves
from test_port_realization_postgres import _binaries, server

__all__ = ["server"]
PROBE = Path(__file__).with_name("shelf_store_probe.py")


def run_probe(
    tmp_path: Path, database: str, provider: str, addresses: list[str]
) -> None:
    """Generate the store for *provider* and run every check of the probe on it."""
    shelves.write(tmp_path, provider)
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


def test_a_commit_answers_and_writes_what_it_was_asked(server, tmp_path):
    psql = [str(_binaries() / "psql"), "-d", f"{server} user=owner", "-qc"]
    subprocess.run([*psql, "CREATE DATABASE shelves"], check=True)
    here = server.replace("dbname=postgres", "dbname=shelves")
    roles = [f"{here} user={role}" for role in ("owner", "service")]
    run_probe(tmp_path, "postgres", "postgresql", roles)
