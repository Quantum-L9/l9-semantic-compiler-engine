"""Acceptance: the one command produces a node that serves State's real contract.

This is the campaign's end-to-end gate, and it is deliberately the most expensive test in the
repository. It compiles the *real* l9-state source, installs the generated package, starts the
runtime against a real MongoDB replica set, and drives a Gate-signed create/get round trip through
the admitted contract catalog.

Prerequisites are declared, never guessed silently:

* ``L9_STATE_SOURCE`` -- an l9-state checkout (default: ``../l9-state`` beside this repository);
* ``L9_STATE_PYTHON`` -- an interpreter with l9-state's own dependencies (default:
  ``<source>/.venv/bin/python``);
* ``mongod`` -- ``L9_STATE_MONGOD``, or ``mongod`` on ``PATH``.

When one is absent the test skips with the exact variable to set. It never weakens itself into a
mock: a green run means a real server served a real round trip.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
PROBE = Path(__file__).with_name("state_runtime_probe.py")


def _state_source() -> Path:
    declared = os.environ.get("L9_STATE_SOURCE")
    candidate = Path(declared) if declared else REPO_ROOT.parent / "l9-state"
    if not (candidate / "repository-spec.yaml").is_file():
        pytest.skip(
            "l9-state checkout not provided: set L9_STATE_SOURCE to a checkout with "
            "repository-spec.yaml"
        )
    return candidate.resolve()


def _state_python(source: Path) -> Path:
    declared = os.environ.get("L9_STATE_PYTHON")
    candidate = Path(declared) if declared else source / ".venv" / "bin" / "python"
    if not candidate.is_file():
        pytest.skip("l9-state interpreter not provided: set L9_STATE_PYTHON")
    return candidate


def _mongod() -> Path:
    declared = os.environ.get("L9_STATE_MONGOD")
    found = Path(declared) if declared else shutil.which("mongod")
    if not found or not Path(found).is_file():
        pytest.skip("mongod not available: set L9_STATE_MONGOD to a mongod binary")
    return Path(found)


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _start_replica_set(mongod: Path, dbpath: Path, port: int) -> subprocess.Popen:
    process = subprocess.Popen(
        [
            str(mongod),
            "--dbpath",
            str(dbpath),
            "--port",
            str(port),
            "--bind_ip",
            "127.0.0.1",
            "--replSet",
            "rs-e2e",
            "--quiet",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    return process


def _initiate(port: int) -> None:
    from pymongo import MongoClient

    deadline = time.monotonic() + 60
    client = MongoClient(
        f"mongodb://127.0.0.1:{port}/?directConnection=true",
        serverSelectionTimeoutMS=1000,
    )
    while True:
        try:
            client.admin.command(
                "replSetInitiate",
                {"_id": "rs-e2e", "members": [{"_id": 0, "host": f"127.0.0.1:{port}"}]},
            )
            break
        except Exception:  # noqa: BLE001 - the server may not be listening yet
            if time.monotonic() > deadline:
                raise
            time.sleep(0.2)
    while True:
        status = client.admin.command("replSetGetStatus")
        if status.get("myState") == 1:
            break
        if time.monotonic() > deadline:
            raise RuntimeError(
                f"replica set did not reach PRIMARY: {status.get('myState')}"
            )
        time.sleep(0.2)
    client.close()


def _catalog(directory: Path) -> tuple[Path, dict[str, str]]:
    import hashlib

    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "required": ["value"],
        "properties": {"value": {"type": "integer"}},
        "additionalProperties": False,
    }
    retention = {"ref": "urn:l9:state:retention:e2e:1.0", "retain_for_seconds": 3600}
    (directory / "contracts").mkdir(parents=True, exist_ok=True)
    schema_raw = json.dumps(schema, sort_keys=True).encode()
    retention_raw = json.dumps(retention, sort_keys=True).encode()
    (directory / "contracts" / "payload.json").write_bytes(schema_raw)
    (directory / "contracts" / "retention.json").write_bytes(retention_raw)
    schema_digest = hashlib.sha256(schema_raw).hexdigest()
    retention_digest = hashlib.sha256(retention_raw).hexdigest()
    document = {
        "schema": "l9.state-contract-catalog/v1",
        "schemas": [
            {
                "ref": "urn:l9:state:contract:E2EPayload:1.0",
                "digest": f"sha256:{schema_digest}",
                "document": "contracts/payload.json",
            }
        ],
        "retention": [
            {
                "ref": retention["ref"],
                "digest": f"sha256:{retention_digest}",
                "document": "contracts/retention.json",
            }
        ],
    }
    path = directory / "catalog.json"
    path.write_text(json.dumps(document))
    return path, {
        "schema_ref": "urn:l9:state:contract:E2EPayload:1.0",
        "schema_digest": schema_digest,
        "retention_ref": retention["ref"],
        "retention_digest": retention_digest,
    }


def test_the_generated_node_serves_a_state_round_trip(tmp_path: Path) -> None:
    source = _state_source()
    python = _state_python(source)
    mongod = _mongod()

    out = tmp_path / "build"
    revision = subprocess.run(
        ["git", "-C", str(source), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    from l9_semantic_compiler.cli import main

    exit_code = main(
        [
            "node-build",
            "--source-root",
            str(source),
            "--output-dir",
            str(out),
            "--birth-ready",
            "--source-revision",
            revision,
        ]
    )
    assert exit_code == 0, "node-build --birth-ready refused the real State source"
    requirements = json.loads((out / "birth-requirements.json").read_text())
    assert requirements["birth_ready"]["missing"] == []
    assert requirements["conformance"]["status"] == "closure_compiled"

    site = tmp_path / "site"
    subprocess.run(
        [
            str(python),
            "-m",
            "pip",
            "install",
            "-q",
            "--no-deps",
            "--target",
            str(site),
            str(out / "node"),
        ],
        check=True,
    )

    dbpath = tmp_path / "mongo"
    dbpath.mkdir()
    port = _free_port()
    process = _start_replica_set(mongod, dbpath, port)
    try:
        _initiate(port)
        catalog, digests = _catalog(tmp_path)
        environment = {
            **os.environ,
            "PYTHONPATH": os.pathsep.join([str(site), str(source / "src")]),
            "L9_STATE_MONGO_URI": f"mongodb://127.0.0.1:{port}/?replicaSet=rs-e2e",
            "L9_STATE_MONGO_DATABASE": "l9_state_e2e",
            "L9_STATE_CURSOR_SECRET": "e2e-cursor-secret-that-is-long-enough",
            "L9_STATE_CONTRACT_CATALOG": str(catalog),
            "L9_REQUIRE_SIGNATURE": "true",
            "L9_SIGNING_KEY": "state-e2e-hmac-key-0001",
            "L9_SIGNING_KEY_ID": "gate-e2e",
            "L9_SIGNING_ALGORITHM": "hmac-sha256",
            "L9_NODE_NAME": "l9-state",
            "L9_ENVIRONMENT": "test",
        }
        environment.pop("GATE_URL", None)
        config = {
            "mongo_uri": f"mongodb://127.0.0.1:{port}/?replicaSet=rs-e2e",
            "mongo_database": "l9_state_e2e",
            **digests,
        }
        probe = subprocess.run(
            [str(python), str(PROBE), json.dumps(config)],
            capture_output=True,
            text=True,
            env=environment,
            timeout=300,
        )
        assert probe.returncode == 0, (
            f"probe failed:\nSTDOUT:\n{probe.stdout}\nSTDERR:\n{probe.stderr}"
        )
        result = json.loads(probe.stdout.strip().splitlines()[-1])
        assert result["ok"], result["failures"]
    finally:
        process.terminate()
        try:
            process.wait(timeout=30)
        except subprocess.TimeoutExpired:  # pragma: no cover - defensive
            process.kill()
