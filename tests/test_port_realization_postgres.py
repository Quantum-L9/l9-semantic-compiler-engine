"""The declared adapters of the synthetic register service, on a real PostgreSQL (docs/adr/0036).

``tests/register_probe.py`` runs the compiled service in an interpreter that has what it depends on. It asks for
more than the service answers when all goes well: racing writers, a connection that dies while it commits, another
tenant with its own connection, forged tokens, an issuer that is down.

Prerequisites, each named by the skip that misses it:

* ``L9_STORE_PYTHON``: an interpreter with ``psycopg[binary,pool]``, ``PyJWT`` and ``cryptography``;
* ``L9_POSTGRES_BIN``: the directory of ``initdb``, ``pg_ctl`` and ``psql``; default: the newest under
  ``/usr/lib/postgresql``.

``L9_STORE_ACCEPTANCE_REQUIRED=1`` turns a skip into a failure.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest
import synthetic_register_service as srs
from test_product import _canonical_authority_store

from l9_semantic_compiler.cli import main

PROBE = Path(__file__).with_name("register_probe.py")


def _unavailable(reason: str) -> None:
    if os.environ.get("L9_STORE_ACCEPTANCE_REQUIRED") == "1":
        pytest.fail(f"the acceptance is required and cannot run: {reason}")
    pytest.skip(reason)


def _binaries() -> Path:
    declared = os.environ.get("L9_POSTGRES_BIN")
    found = sorted(
        Path("/usr/lib/postgresql").glob("*/bin"), key=lambda p: int(p.parent.name)
    )
    path = Path(declared) if declared else (found or [Path("/nowhere")])[-1]
    if not (path / "initdb").is_file():
        _unavailable("no PostgreSQL server: set L9_POSTGRES_BIN")
    return path


@pytest.fixture(scope="module")
def server(tmp_path_factory) -> Iterator[str]:
    """A cluster of its own, on a socket only: ``host=… dbname=…`` without a user."""
    if not os.environ.get("L9_STORE_PYTHON"):
        _unavailable("no interpreter with psycopg and PyJWT: set L9_STORE_PYTHON")
    binaries = _binaries()
    # A socket path is at most 107 bytes, and the server refuses to run as root.
    home = Path(subprocess.check_output(["mktemp", "-d"], text=True).strip())
    as_server: list[str] = []
    if os.geteuid() == 0:
        shutil.chown(home, "postgres")
        as_server = ["runuser", "-u", "postgres", "--"]

    def run(*command: str) -> None:
        done = subprocess.run(
            [*as_server, *command], capture_output=True, text=True, check=False
        )
        assert done.returncode == 0, done.stderr

    data = str(home / "data")
    locale = ["-E", "UTF8", "--locale=C.UTF-8"]
    run(str(binaries / "initdb"), "-D", data, "-A", "trust", "-U", "owner", *locale)
    settings = f"-k {home} -c listen_addresses='' -c fsync=off -c max_connections=60"
    control = [str(binaries / "pg_ctl"), "-D", data, "-w"]
    run(*control, "-o", settings, "-l", str(home / "log"), "start")
    try:
        psql = [str(binaries / "psql"), "-h", str(home), "-U", "owner", "postgres"]
        run(*psql, "-qc", "CREATE ROLE service LOGIN")
        yield f"host={home} dbname=postgres"
    finally:
        run(*control, "-m", "immediate", "stop")
        shutil.rmtree(home, ignore_errors=True)


def test_the_compiled_service_keeps_what_its_ports_promise(server, tmp_path):
    authority = _canonical_authority_store(tmp_path / "authority")
    root = srs.write_register(tmp_path / "service", authority)
    argv = ["package-build", "--source-root", str(root), "--authority-root"]
    assert main([*argv, str(authority), "--output-dir", str(tmp_path / "out")]) == 0
    installed = tmp_path / "installed"
    shutil.copytree(root / "src", installed)
    shutil.copytree(tmp_path / "out/package/src", installed, dirs_exist_ok=True)
    metadata = installed / "example_order_service-0.3.0.dist-info/METADATA"
    metadata.parent.mkdir()
    metadata.write_text(
        "Metadata-Version: 2.1\nName: example-order-service\nVersion: 0.3.0\n"
    )
    for module in ("register_store", "access_store"):
        printed = subprocess.run(
            [os.environ["L9_STORE_PYTHON"], "-m", f"{srs.PACKAGE}.{module}"],
            env={"PATH": os.environ["PATH"], "PYTHONPATH": str(installed)},
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert (printed.returncode, printed.stderr) == (0, ""), module
        assert printed.stdout.startswith("CREATE SCHEMA "), module
        assert printed.stdout.endswith("');\n"), module
    done = subprocess.run(
        [os.environ["L9_STORE_PYTHON"], str(PROBE)]
        + [f"{server} user={role}" for role in ("owner", "service")],
        env={"PATH": os.environ["PATH"], "PYTHONPATH": str(installed)},
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-3000:]
    found = json.loads(done.stdout)
    assert len(found) >= 18
    assert {k: v for k, v in found.items() if v != "ok"} == {}
