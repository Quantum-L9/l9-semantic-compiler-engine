"""The product of ``tests/test_slot_store_postgres.py`` with MongoDB behind its port (docs/adr/0049).

Its contracts and its declaration are the same but for the name of the provider, and so is every check.

Prerequisites, each named by the skip that misses it:

* ``L9_STORE_PYTHON``: an interpreter with ``pymongo``;
* ``L9_MONGO_URI``, the address of a throwaway replica set of MongoDB 9.0, or ``docker`` to start one.
  The database ``example_slots`` in it is deleted.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import uuid
from collections.abc import Iterator

import pytest
from test_port_realization_postgres import _unavailable
from test_slot_store_postgres import PROBE, compiled, run_probe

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


# The server's time comes without a zone. West of it the clock would be ahead by hours.
@pytest.mark.parametrize(
    ("variant", "zone"),
    [
        ("plain", "UTC"),
        ("kept", "UTC"),
        ("kept", "America/New_York"),
        ("claimed", "UTC"),
    ],
)
def test_the_store_keeps_what_the_contracts_ask(replica_set, tmp_path, variant, zone):
    drop = "import sys, pymongo; pymongo.MongoClient(sys.argv[1]).drop_database('example_slots')"
    subprocess.run([os.environ["L9_STORE_PYTHON"], "-c", drop, replica_set], check=True)
    run_probe(tmp_path, "mongo", "mongodb", variant, [replica_set, replica_set], zone)


@pytest.fixture
def three_members() -> Iterator[list[str]]:
    """Three containers that are one replica set. The first of them is its primary."""
    if not os.environ.get("L9_STORE_PYTHON"):
        _unavailable("no interpreter with pymongo: set L9_STORE_PYTHON")
    if shutil.which("docker") is None:
        pytest.skip("no majority to lose: three members need docker")
    network = f"l9-slots-{uuid.uuid4().hex[:8]}"
    members = [f"{network}-{n}" for n in range(3)]
    started: list[str] = []
    try:
        try:
            _docker("network", "create", network)
            for member in members:
                _docker(
                    *("run", "-d", "--name", member, "--network", network, IMAGE),
                    *("--replSet", "rs0", "--bind_ip_all"),
                )
                started.append(member)
        except (OSError, subprocess.TimeoutExpired) as exc:
            pytest.skip(f"docker starts no MongoDB here: {exc}")
        hosts = [
            {"_id": n, "host": f"{member}:27017", "priority": 5 if n == 0 else 1}
            for n, member in enumerate(members)
        ]
        begun = (
            f"try {{ rs.status() }} catch (e) {{ rs.initiate({{_id: 'rs0', members: {json.dumps(hosts)}}}) }};"
            " db.hello().isWritablePrimary && rs.status().members.every(m => m.state < 3)"
        )
        for _ in range(120):
            try:
                if _docker(
                    "exec", members[0], "mongosh", "--quiet", "--eval", begun
                ).endswith("true"):
                    break
            except OSError:
                pass  # not listening yet
            time.sleep(0.5)
        else:
            raise AssertionError("the replica set has no primary")
        yield members
    finally:
        for member in started:
            _docker("rm", "-f", "-v", member)
        subprocess.run(["docker", "network", "rm", network], check=False)


@pytest.mark.parametrize("variant", ["plain", "kept"])
def test_a_server_without_its_majority_answers_nothing_it_could_take_back(
    three_members, tmp_path, variant
):
    """What it did alone is gone after the failover, and so would be the reason of every answer it gave."""
    done = subprocess.run(
        [
            os.environ["L9_STORE_PYTHON"],
            str(PROBE.with_name("slot_store_failover.py")),
            variant,
            *three_members,
        ],
        env={
            "PATH": os.environ["PATH"],
            "PYTHONPATH": str(compiled(tmp_path, "mongodb", variant)),
        },
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-3000:]
    found = json.loads(done.stdout)
    alone = {k: v for k, v in found.items() if "after" not in k and "once" not in k}
    assert alone.pop("what is left") == "[0, 0]"
    for behavior in ("the behavior", "the reconciling behavior"):
        assert alone.pop(behavior) == "store_unavailable"
    assert len(alone) == 5
    assert all(said.startswith("no answer") for said in alone.values()), alone
    if variant == "plain":
        # Without a limit of its own a call has the one of its connection, and not only that of this script.
        assert "no answer: TimeoutError" not in alone.values(), alone
    assert found["the same call afterwards"] == "committed"
    assert found["and once more"] == "identity_known"
