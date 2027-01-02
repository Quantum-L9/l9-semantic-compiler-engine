"""Two behavior contracts of the Foundation, unchanged, on a store the compiler wrote (docs/adr/0048).

``tests/slot_store_probe.py`` runs the generated behavior of a compiled node on a real PostgreSQL, beside the
adapter in memory that the fixture wrote by hand. ``kept`` is the same product with a time limit for its calls
and a refusal that is kept. Prerequisites and skips are those of ``tests/test_port_realization_postgres.py``.
"""

from __future__ import annotations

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
    tmp_path: Path, database: str, provider: str, variant: str, addresses: list[str]
) -> None:
    """Compile the product for *provider* and run every check of the probe on it."""
    args = sss.write_slots(
        tmp_path / "product", kept=variant == "kept", provider=provider
    )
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
    done = subprocess.run(
        [os.environ["L9_STORE_PYTHON"], str(PROBE), database, *addresses, variant],
        env={"PATH": os.environ["PATH"], "PYTHONPATH": str(installed)},
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-3000:]
    found = json.loads(done.stdout)
    assert len(found) >= {"plain": 7, "kept": 12}[variant]
    wrong = {k: v for k, v in found.items() if v != "ok"}
    assert not wrong, "\n".join(f"{k}: {v}" for k, v in wrong.items())


@pytest.mark.parametrize("variant", ["plain", "kept"])
def test_the_store_keeps_what_the_contracts_ask(server, tmp_path, variant):
    # A database of its own in the server both variants use.
    psql = [str(_binaries() / "psql"), "-d", f"{server} user=owner", "-qc"]
    subprocess.run([*psql, f"CREATE DATABASE slots_{variant}"], check=True)
    here = server.replace("dbname=postgres", f"dbname=slots_{variant}")
    roles = [f"{here} user={role}" for role in ("owner", "service")]
    run_probe(tmp_path, "postgres", "postgresql", variant, roles)
