"""Two behavior contracts of the Foundation, unchanged, on a store the compiler wrote (docs/adr/0048).

``tests/slot_store_probe.py`` runs the generated behavior of a compiled node on a real PostgreSQL, beside the
adapter in memory that the fixture wrote by hand. ``kept`` is the same product with a time limit for its calls
and a refusal that is kept. Prerequisites and skips are those of ``tests/test_port_realization_postgres.py``.
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
import synthetic_behavior_node as sbn
import synthetic_slot_store as sss
from test_port_realization_postgres import _binaries, server

from l9_semantic_compiler.passes.packaging import INCLUDE_VERIFIED_BOUND_SOURCE
from l9_semantic_compiler.product.compiler import compile_node, write_node_build

__all__ = ["server"]
PROBE = sbn.ROOT / "tests/slot_store_probe.py"


def run_probe(
    tmp_path: Path,
    database: str,
    provider: str,
    variant: str,
    addresses: list[str],
    zone: str = "UTC",
) -> None:
    """Compile the product for *provider* and run every check of the probe on it, in the time zone *zone*."""
    installed = compiled(tmp_path, provider, variant)
    done = subprocess.run(
        [os.environ["L9_STORE_PYTHON"], str(PROBE), database, *addresses, variant],
        env={"PATH": os.environ["PATH"], "PYTHONPATH": str(installed), "TZ": zone},
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-3000:]
    found = json.loads(done.stdout)
    assert len(found) >= {"plain": 7, "kept": 12, "claimed": 1}[variant]
    wrong = {k: v for k, v in found.items() if v != "ok"}
    assert not wrong, "\n".join(f"{k}: {v}" for k, v in wrong.items())


def compiled(tmp_path: Path, provider: str, variant: str) -> Path:
    """The sources of the product and of its node, side by side."""
    args = sss.write_slots(tmp_path / "product", variant=variant, provider=provider)
    node = compile_node(
        *sbn.stages(args, None),
        authority_lock_path=args["authority_lock_path"],
        repository_path=args["repository_path"],
        packaging_mode=INCLUDE_VERIFIED_BOUND_SOURCE,
    )
    write_node_build(node, tmp_path / "node")
    (record,) = node.manifest["port_realizations"]
    assert record["product_functions"] == {}, "nothing of the store is left to write"
    installed = tmp_path / "node/src"
    shutil.copytree(tmp_path / "product/src", installed, dirs_exist_ok=True)
    # The package itself registers with Gate, whose SDK this interpreter does not have.
    (installed / f"{node.manifest['package']}/__init__.py").write_text("")
    return installed


@pytest.mark.parametrize("variant", ["plain", "kept", "claimed"])
def test_the_store_keeps_what_the_contracts_ask(server, tmp_path, variant):
    # A database of its own in the server both variants use.
    psql = [str(_binaries() / "psql"), "-d", f"{server} user=owner", "-qc"]
    subprocess.run([*psql, f"CREATE DATABASE slots_{variant}"], check=True)
    here = server.replace("dbname=postgres", f"dbname=slots_{variant}")
    roles = [f"{here} user={role}" for role in ("owner", "service")]
    run_probe(tmp_path, "postgres", "postgresql", variant, roles)


START = """
import asyncio, sys
from example_slots import slot_store
from example_slots.record_store_runtime import Database, StoreNotReady
async def main():
    database = Database(sys.argv[1], connections=1)
    slot_store.SlotStore(database)
    try:
        await database.startup()
    except StoreNotReady:
        return "refused"
    await database.shutdown()
    return "starts"
print(asyncio.run(main()))
"""


def test_a_store_that_holds_data_does_not_open_with_another_identity_space(
    server, tmp_path, monkeypatch
):
    """An identity that was used would count as new under the other name, and a repeat would be committed again."""
    renamed = copy.deepcopy(sss.STORE)
    for name in ("commit_revision", "commit_refusal"):
        renamed["operations"][name]["identity_space"] = "renamed"
    renamed["operations"]["read_receipt"]["rows"]["prior"]["receipt_of"] = "renamed"
    monkeypatch.setitem(sss.VARIANTS, "renamed", renamed)
    for variant in ("plain", "renamed"):
        sss.write_slots(tmp_path / variant, variant=variant)
    psql = [str(_binaries() / "psql"), "-v", "ON_ERROR_STOP=1", "-d"]
    python = os.environ["L9_STORE_PYTHON"]
    subprocess.run(
        [*psql, f"{server} user=owner", "-qc", "CREATE DATABASE slots_renamed"],
        check=True,
    )
    here = server.replace("dbname=postgres", "dbname=slots_renamed")

    def run(variant: str, *command: str) -> str:
        return subprocess.run(
            [python, *command],
            env={"PYTHONPATH": str(tmp_path / variant / "src")},
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()

    schema = run("plain", "-m", "example_slots.slot_store")
    grants = (
        "GRANT USAGE ON SCHEMA example_slots TO service;"
        "GRANT SELECT ON ALL TABLES IN SCHEMA example_slots TO service;"
    )
    subprocess.run(
        [*psql, f"{here} user=owner", "-q"],
        input=schema + grants,
        text=True,
        check=True,
    )
    found = {
        v: run(v, "-c", START, f"{here} user=service")
        for v in sss.VARIANTS
        if v in ("plain", "renamed")
    }
    assert found == {"plain": "starts", "renamed": "refused"}
