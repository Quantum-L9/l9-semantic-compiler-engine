"""Audit of Quantum-L9/l9-semantic-compiler-engine#115 (SCU P0) at head 96d587e.

Finding F115-1: the precondition test does not survive lane P2, contrary to the lane spec.

The lane spec (``docs/campaigns/scu-2026-12/P0-auditor-admission-witness.spec.md``, the outcome
table) requires ``test_projection_carries_the_citing_contract`` to give "pass (precondition)"
after P2. After P2 only the strict marker on the witness may change the run's outcome
("remove this marker when P2 merges"). P2 makes the compiler compute invariant closure for
``l9.projection/contracts-conformance@1``. That adds the cited ``L9-AUDIT-001`` to the projected
invariants, so the invariant payload grows from 33 to 34 records. The precondition test asserts
``len(...) == 33``, so it fails on exactly the output P2 is required to produce. After P2, removing
the marker would not be enough: someone would also have to edit or weaken a precondition the spec
calls stable.

This criterion builds the closed projection P2 must emit: the compiler's real projection of the
pinned fixture, with the invariants cited by the projected contracts added in ledger order from
the fixture's own ``invariants.yaml``. It then checks that, given that output, the precondition
passes and the witness reports no closure gap. It fails on the audited revision.
"""

from __future__ import annotations

import copy
import importlib.util
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location(
    "scu_p0_witness_under_audit",
    ROOT / "tests/test_scu_p0_auditor_admission_witness.py",
)
assert _SPEC is not None and _SPEC.loader is not None
witness = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(witness)

INVARIANTS = "l9.source/invariants@1"
CONTRACTS = "l9.source/contracts@1"


@pytest.fixture(scope="module")
def projected(tmp_path_factory: pytest.TempPathFactory) -> dict[str, dict[str, Any]]:
    """The compiler's real projection of the pinned pre-edit fixture (the module's own fixtures)."""
    authority = witness.authority.__wrapped__(tmp_path_factory)
    return witness.projected.__wrapped__(authority, tmp_path_factory)


def _closed_over_cited_invariants(
    projected: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """The output P2 must emit: projected invariants closed over the contracts' source_invariants."""
    closed = copy.deepcopy(projected)
    ledger = yaml.safe_load(
        witness._members()["semantics/invariants.yaml"].decode("utf-8")
    )["invariants"]
    selected = {record["id"] for record in closed[INVARIANTS]["invariants"]}
    cited = {
        invariant
        for contract in closed[CONTRACTS]["contracts"]
        for invariant in contract.get("source_invariants") or ()
    }
    wanted = selected | cited
    closed[INVARIANTS]["invariants"] = [r for r in ledger if r["id"] in wanted]
    assert {r["id"] for r in closed[INVARIANTS]["invariants"]} == wanted
    return closed


def test_audit_115_precondition_survives_computed_closure(
    projected: dict[str, dict[str, Any]],
) -> None:
    closed = _closed_over_cited_invariants(projected)
    # Sanity: closing adds exactly the recorded gap, so this is the P2 output, not another one.
    added = {r["id"] for r in closed[INVARIANTS]["invariants"]} - {
        r["id"] for r in projected[INVARIANTS]["invariants"]
    }
    assert sorted(added) == witness.MANIFEST["witness"]["closure_gap_on_compiler_main"]
    # On P2's output the witness reports no gap (the strict marker then fails the run, as specified) ...
    witness.test_witness_projected_invariants_close_over_projected_contracts(closed)
    # ... and the precondition the spec marks "pass (precondition)" after P2 must still pass.
    witness.test_projection_carries_the_citing_contract(closed)
