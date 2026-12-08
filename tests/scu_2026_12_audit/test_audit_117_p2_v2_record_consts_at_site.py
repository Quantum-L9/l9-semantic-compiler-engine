"""Audit of Quantum-L9/l9-semantic-compiler-engine#117 (SCU P2) at head 4741670.

Finding F117-2: the invariant-record NORMATIVE consts are still not carried into /v2.

F117-1 (``test_audit_117_p2_v2_normative_consts.py``) compares ``(field, value)`` pairs anywhere
in a schema document. After the F117-1 remediation it passes because the *contract* records
carry ``scope: const global`` and ``owner: const Quantum-L9/.github``. The *invariant* records
do not. The P2 spec states that residual, and ``test_rendered_v2_carries_v1_normative_consts_at_
their_sites`` asserts that the consts are absent.

The admitted v1 schema (``semantics/strategic_planner_value_{projection,composition}.schema.yaml``
@95015fcb) constrains each selected invariant record to ``scope: const global`` and ``owner:
const Quantum-L9/.github``. P1 census §6 classes these as NORMATIVE (L9-OWNER-001; a local record
must not pose as global law) and says they must be kept in any successor. The ledger does hold a
record they exclude: ``INV-VALIDATION-MONOTONICITY`` (``scope: semantic_foundation_release``, no
``owner``). v1 refuses a payload carrying it. The rendered /v2 accepts one, and under
``reference_closure`` a cited non-global invariant enters the selection without any explicit
selector. The campaign non-goal is never to weaken a normative constraint.

Criterion, site-precise: for both record collections (``invariants`` and ``contracts``), the
rendered /v2 record descriptor carries v1's ``scope`` and ``owner`` consts with v1's values. The
v1 values are read from the lane's own pinned archive.
"""

from __future__ import annotations

import tarfile
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
P2 = ROOT / "tests/fixtures/scu_2026_12/p2"
ARCHIVE = P2 / "semantics.tar.gz"
RENDERED = P2 / "rendered"
COLLECTIONS = ("invariants", "contracts")
FIELDS = ("scope", "owner")


def _v1_record_consts(kind: str, collection: str) -> dict[str, Any]:
    name = f"semantics/strategic_planner_value_{kind}.schema.yaml"
    with tarfile.open(ARCHIVE, "r:gz") as archive:
        member = archive.extractfile(name)
        assert member is not None, name
        document = yaml.safe_load(member.read().decode("utf-8"))
    found: dict[str, Any] = {}

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            items = (node.get(collection) or {}) if collection in node else None
            props = (
                ((items or {}).get("items") or {}).get("properties")
                if isinstance(items, dict)
                else None
            )
            if isinstance(props, dict):
                for field in FIELDS:
                    spec = props.get(field)
                    if isinstance(spec, dict) and "const" in spec:
                        found.setdefault(field, spec["const"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(document)
    return found


def _v2_record_fields(kind: str, collection: str) -> dict[str, Any]:
    document = yaml.safe_load(
        (RENDERED / f"strategic_planner_value_{kind}_v2.schema.yaml").read_text("utf-8")
    )
    shapes = {s["source_class"]: s["descriptor"] for s in document["source_shapes"]}
    return shapes[collection]["fields"][collection]["items"]["fields"]


@pytest.mark.parametrize("collection", COLLECTIONS)
@pytest.mark.parametrize("kind", ("projection", "composition"))
def test_audit_117_v2_record_consts_at_their_v1_site(
    kind: str, collection: str
) -> None:
    v1 = _v1_record_consts(kind, collection)
    assert set(v1) == set(FIELDS), (kind, collection, v1)
    v2 = _v2_record_fields(kind, collection)
    dropped = {
        field: value for field, value in v1.items() if v2[field].get("const") != value
    }
    assert dropped == {}, (kind, collection, dropped)
