"""The store of ``tests/test_store_pages_postgres.py`` in MongoDB, with the same checks (docs/adr/0051).

Prerequisites and skips are those of ``tests/test_slot_store_mongodb.py``. The database ``example_tasks`` is deleted.
"""

from __future__ import annotations

from test_slot_store_mongodb import replica_set
from test_store_pages_postgres import run_probe

__all__ = ["replica_set"]


def test_a_read_answers_with_pages(replica_set, tmp_path):
    run_probe(tmp_path, "mongo", "mongodb", [replica_set, replica_set])
