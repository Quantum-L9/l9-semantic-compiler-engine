"""Fixture product locks (SCE-M2-LOCKED-INSTALL).

A node image installs exactly the closure its product's ``uv.lock`` records, and a product without
a lock emits no Dockerfile (typed Unknown ``packaging.dependency_lock``). Tests that birth a fixture
product therefore give it a real lock with :func:`give_lock`; they never loosen that refusal.

Each lock under ``tests/fixtures/sce_m2/<name>/uv.lock`` and its provenance is listed in
``tests/fixtures/sce_m2/README.md``.
"""

from __future__ import annotations

import shutil
from pathlib import Path

LOCKS = Path(__file__).parent / "fixtures" / "sce_m2"


def lock_bytes(name: str) -> bytes:
    return (LOCKS / name / "uv.lock").read_bytes()


def give_lock(product_root: Path, name: str) -> None:
    """Place the named real lock beside the fixture product's RepositorySpec."""
    shutil.copyfile(LOCKS / name / "uv.lock", Path(product_root) / "uv.lock")
