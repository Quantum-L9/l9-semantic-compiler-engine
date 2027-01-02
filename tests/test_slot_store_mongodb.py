"""The product of ``tests/test_slot_store_postgres.py`` with MongoDB behind its port (docs/adr/0049).

Its contracts and its declaration are the same but for the name of the provider, and so is every check.

Prerequisites, each named by the skip that misses it:

* ``L9_STORE_PYTHON``: an interpreter with ``pymongo``;
* ``L9_MONGO_URI``, the address of a throwaway replica set of MongoDB 9.0, or ``docker`` to start one.
  The database ``example_slots`` in it is deleted.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from collections.abc import Iterator

import pytest
from test_port_realization_postgres import _unavailable
from test_slot_store_postgres import run_probe

# MongoDB 9.0.9, the image l9-state is deployed with.
IMAGE = "mongo@sha256:0a914fea59146911ea5109112e93a7a2013d8f5c606aae12d86ad3c17b9df4ff"


def _docker(*command: str) -> str:
    done = subprocess.run(
        ["docker", *command], capture_output=True, text=True, timeout=180, check=False
    )
    if done.returncode:
        raise OSError(done.stderr[-500:])
    return done.stdout.strip()


@pytest.fixture(scope="module")
def replica_set() -> Iterator[str]:
    if not os.environ.get("L9_STORE_PYTHON"):
        _unavailable("no interpreter with pymongo: set L9_STORE_PYTHON")
    if os.environ.get("L9_MONGO_URI"):
        yield os.environ["L9_MONGO_URI"]
        return
    if shutil.which("docker") is None:
        pytest.skip("no MongoDB: set L9_MONGO_URI, or install docker")
    try:
        name = _docker(
            *("run", "-d", "--rm", "-p", "127.0.0.1::27017", IMAGE),
            *("--replSet", "rs0", "--bind_ip_all"),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        pytest.skip(f"docker starts no MongoDB here: {exc}")
    try:
        port = _docker("port", name, "27017").rpartition(":")[2]
        begun = (
            "try { rs.status() } catch (e) { rs.initiate({_id: 'rs0',"
            " members: [{_id: 0, host: '127.0.0.1:27017'}]}) }; db.hello().isWritablePrimary"
        )
        for _ in range(60):
            try:
                if (
                    _docker("exec", name, "mongosh", "--quiet", "--eval", begun)
                    == "true"
                ):
                    break
            except OSError:
                pass  # not listening yet
            time.sleep(0.5)
        else:
            raise AssertionError("the replica set has no primary")
        yield f"mongodb://127.0.0.1:{port}/?directConnection=true"
    finally:
        _docker("rm", "-f", name)


@pytest.mark.parametrize("variant", ["plain", "kept"])
def test_the_store_keeps_what_the_contracts_ask(replica_set, tmp_path, variant):
    drop = "import sys, pymongo; pymongo.MongoClient(sys.argv[1]).drop_database('example_slots')"
    subprocess.run([os.environ["L9_STORE_PYTHON"], "-c", drop, replica_set], check=True)
    run_probe(tmp_path, "mongo", "mongodb", variant, [replica_set, replica_set])
